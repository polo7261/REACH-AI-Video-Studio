"""Production Package（M1）：Schema 驗證、ZIP 安全解壓、provenance 降級、dry_run Preview、
冪等匯入、提交順序（媒體先、JSON 後）。設計：PRODUCTION_PACKAGE.md。

安全模型（§7）：
- Zip Slip：拒絕絕對路徑、`..`、反斜線、NUL、符號連結、裝置檔。
- Zip bomb：串流解壓計數（總量／檔數／單檔壓縮比）。
- 內容類型偽裝：magic bytes 驗證＋副檔名白名單（沿用 ALLOWED_UPLOAD_EXT）。
- SSRF：不支援 URL 抓取（assets 只能 ZIP 內路徑或既有 asset_version_id）。
- 跨專案素材：existing_asset_version_id 必須通過 authorize("read", owner_workspace)。
- Checksum：所有檔案 sha256 由 Server 重算。
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import re
import shutil
import stat
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from reach_video import store, workspace

from . import authz, director, idempotency, schema

OPERATION = "director.import_package"

# 副檔名白名單（與 app.ALLOWED_UPLOAD_EXT 一致，§7 沿用）。
EXT_KIND = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
            ".mp4": "video", ".mov": "video", ".webm": "video",
            ".mp3": "audio", ".wav": "audio", ".m4a": "audio"}
ALLOWED_MEDIA_EXT = frozenset(EXT_KIND)

# block -> (container_key, id_field, id_prefix, merge_key_field)
LIST_BLOCKS: dict[str, tuple[str, str, str, str]] = {
    "source_documents": ("source_documents", "id", "src", "source_id"),
    "shots": ("shots", "shot_id", "sh", "shot_id"),
    "characters": ("characters", "character_id", "chr", "character_id"),
    "scenes": ("scenes", "scene_id", "scn", "scene_id"),
    "narration": ("narration", "narration_id", "nar", "narration_id"),
    "skill_references": ("skill_references", "id", "skr", "slug"),
}
SINGLETONS = ("script", "visual_bible")
REPLACE_SINGLETONS = ("model_preferences", "production_settings")


@dataclass
class ExtractLimits:
    max_total: int = 1_000_000_000     # 解壓總量 1 GB
    max_files: int = 2000              # 檔案數 2,000
    max_ratio: int = 100               # 單檔壓縮比 ≤ 100
    max_single: int = 400_000_000      # 單檔 400 MB


class ImportAbort(Exception):
    """匯入途中注入例外（測試模擬崩潰用；不影響正常流程）。"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _canonical_json(obj: dict) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def content_hash(package: dict) -> str:
    """§2：除 manifest.content_sha256 以外整包 canonical JSON 的 sha256。"""
    d = json.loads(json.dumps(package))  # deep copy
    if isinstance(d.get("manifest"), dict):
        d["manifest"].pop("content_sha256", None)
    return hashlib.sha256(_canonical_json(d).encode()).hexdigest()


def request_hash(package: dict, target_project_id: Optional[str], workspace_id: Optional[str],
                 expected_revision: Optional[int], media: list[dict]) -> str:
    """F-02：request envelope 雜湊——{operation, target_project_id, workspace_id,
    expected_revision, package(正規化), media:[{name, sha256(實際內容)}]}。
    目標／版本／媒體位元組任一改變 → 同鍵 409（不回原 receipt）。"""
    env = {"operation": OPERATION, "target_project_id": target_project_id,
           "workspace_id": workspace_id, "expected_revision": expected_revision,
           "package": package, "media": media}
    return hashlib.sha256(_canonical_json(env).encode()).hexdigest()


def _media_digests(package: dict, zip_entries: dict[str, bytes]) -> list[dict]:
    """ZIP 內實際媒體內容的摘要（不落盤；F-02/F-08：授權與搶佔前即可計算）。"""
    out: list[dict] = []
    for a in (package.get("assets") or []):
        if isinstance(a, dict) and a.get("path") and a["path"] in zip_entries:
            out.append({"name": a["path"], "sha256": hashlib.sha256(zip_entries[a["path"]]).hexdigest()})
    return sorted(out, key=lambda m: (m["name"], m["sha256"]))


def _reauthorize_result_target(principal: authz.Principal, receipt: dict) -> None:
    """F-07：所有提前返回（DONE／TAKEOVER／鎖內 receipt 命中）先讀 receipt 目標現值、
    重新授權 write；失敗 → 404（非成員＝不存在）。"""
    dp_id = (receipt or {}).get("project_id")
    if not dp_id:
        return
    dp = director._load(dp_id)
    director._require(principal, "write", dp)


def _resolve_target_workspace(principal: authz.Principal, project_id: Optional[str]) -> Optional[str]:
    """流程 step 2：解析最終目標現值（既有＝讀 dp 現值；新建＝personal）。
    授權 write 於此執行（F-06：personal 亦不得繞過）。dev 匿名回 None。
    revision 預檢在 claim 之後（同鍵 DONE replay 帶的是第一次請求的 expected_revision，
    此時目標 rev 已推進——先驗會把合法冪等重試擋成 409；權威檢查在鎖內）。"""
    if project_id is not None:
        dp = director._load(project_id)
        director._require(principal, "write", dp)
        return dp.get("workspace_id")
    if director._dev_anonymous() or principal.user_id is None:
        return None
    me = workspace.personal_workspace(principal.user_id)
    if me is None:
        raise director.DirectorError(409, "personal_workspace_missing", "個人工作區尚未建立")
    # F-06：personal 分支同樣過 authz 交集（allowlist ∩ 即時成員）
    authz.authorize(principal, "write", me["id"])
    return me["id"]


def validate_package(package: dict) -> None:
    """Schema 驗證（additionalProperties:false、字串上限、shot/character/scene id 格式）。"""
    try:
        schema.validate(package)
    except schema.ValidationError as exc:
        raise director.DirectorError(422, "validation_failed", str(exc))
    sha = (package.get("manifest") or {}).get("content_sha256")
    if sha and sha != content_hash(package):
        raise director.DirectorError(422, "validation_failed", "content_sha256 不符")


def _line_count(text: str) -> int:
    return text.count("\n") + (1 if text else 0)


def normalize_provenance(package: dict) -> list[str]:
    """§4：fact 必須有合法 span（source_refs 非空且 span 落在來源行數範圍內），
    否則降級 derived 並警告；Server 永不設 verified_by。回傳 warnings。"""
    warnings: list[str] = []
    sources = {s.get("source_id"): s for s in (package.get("source_documents") or [])
               if isinstance(s, dict)}
    line_counts: dict[str, int] = {}
    for sid, s in sources.items():
        body = s.get("content") or ""
        if isinstance(body, str):
            line_counts[sid] = _line_count(body)

    def fix(node: dict) -> None:
        if not isinstance(node, dict):
            return
        prov = node.get("provenance")
        if isinstance(prov, dict):
            if prov.get("kind") == "fact":
                refs = [r for r in (prov.get("source_refs") or []) if isinstance(r, dict)]
                if not refs:
                    prov["kind"] = "derived"
                    warnings.append("fact 無 source_refs，降級為 derived")
                else:
                    ok = True
                    for r in refs:
                        span = r.get("span") or {}
                        sid = r.get("source_id")
                        if not isinstance(span, dict):
                            ok = False
                            break
                        if sid not in line_counts:
                            ok = False
                            break
                        start = span.get("start_line") or 1
                        end = span.get("end_line") or start
                        if not (1 <= int(start) <= int(end) <= line_counts[sid]):
                            ok = False
                            break
                    if not ok:
                        prov["kind"] = "derived"
                        warnings.append("fact 的 span 超出來源行數範圍，降級為 derived")
            if prov.get("verified_by") is not None:
                prov["verified_by"] = None
                warnings.append("verified_by 由 Server 清除（只有使用者 UI 確認才寫入）")

    fix(package.get("script") or {})
    for key in ("source_documents", "narration", "shots", "characters", "scenes"):
        for item in (package.get(key) or []):
            fix(item)
    for sec in ((package.get("script") or {}).get("sections") or []):
        fix(sec)
    return warnings


# ------------------------------------------------------------------ ZIP 安全解壓
def _bad_member_name(name: str) -> bool:
    if not name or "\x00" in name:
        return True
    if name.startswith(("/", "\\")):
        return True
    if "\\" in name:  # 反斜線一律拒（Zip Slip 向量）
        return True
    if re.match(r"^[A-Za-z]:", name):  # Windows 磁碟絕對路徑
        return True
    parts = re.split(r"/", name)
    if any(p == ".." for p in parts):
        return True
    return False


def safe_extract(zip_bytes: bytes, limits: Optional[ExtractLimits] = None) -> dict[str, bytes]:
    """串流解壓 ZIP，套用 §7 全部路徑／體積檢查。回傳 {member_name: bytes}。"""
    limits = limits or ExtractLimits()
    out: dict[str, bytes] = {}
    total = 0
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise director.DirectorError(422, "validation_failed", f"非有效 ZIP：{exc}")
    for info in zf.infolist():
        name = info.filename
        if _bad_member_name(name):
            raise director.DirectorError(422, "validation_failed", f"不安全路徑：{name}")
        mode = (info.external_attr >> 16) & 0xFFFF
        # 只取檔案型別位元（S_IFREG=0o100000 與 S_IFLNK=0o120000 位元重疊，直接 & 會誤判一般檔）。
        ft = stat.S_IFMT(mode)
        if ft not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise director.DirectorError(422, "validation_failed",
                                         f"拒絕符號連結／裝置檔：{name}")
        if name.endswith("/"):
            continue  # 目錄項
        # header 先擋壓縮比與單檔上限（但不能信 file_size 為實際解壓上限）
        if info.compress_size > 0 and info.file_size / info.compress_size > limits.max_ratio:
            raise director.DirectorError(422, "validation_failed",
                                         f"壓縮比超限：{name}")
        if info.file_size > limits.max_single:
            raise director.DirectorError(422, "validation_failed", f"單檔超限：{name}")
        if len(out) >= limits.max_files:
            raise director.DirectorError(422, "validation_failed", "檔案數超限")
        # 串流解壓並累計「實際」解壓位元組（防假標頭 zip bomb：實際 > 宣告或上限即中止）
        data = bytearray()
        try:
            with zf.open(info) as fh:
                while True:
                    chunk = fh.read(1 << 16)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > limits.max_total:
                        raise director.DirectorError(422, "validation_failed", "解壓總量超限")
                    if len(data) + len(chunk) > limits.max_single:
                        raise director.DirectorError(422, "validation_failed", f"單檔超限：{name}")
                    if info.file_size > 0 and len(data) + len(chunk) > info.file_size:
                        raise director.DirectorError(422, "validation_failed",
                                                     f"解壓超過宣告大小：{name}")
                    data += chunk
        except zipfile.BadZipFile as exc:
            raise director.DirectorError(422, "validation_failed", f"ZIP 內容損毀：{name}") from exc
        out[name] = bytes(data)
    return out


def package_from_entries(entries: dict[str, bytes]) -> dict:
    """F-11：從「已通過 safe_extract 驗證的成員」取 package.json（不得自行 zf.read 無界解壓）。"""
    if "package.json" not in entries:
        raise director.DirectorError(422, "validation_failed", "ZIP 缺少 package.json")
    try:
        return json.loads(entries["package.json"].decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise director.DirectorError(422, "validation_failed", f"package.json 非有效 JSON：{exc}")


def load_package_from_zip(zip_bytes: bytes) -> dict:
    """§1 承載格式：從 ZIP 取出 package.json（完整 §7 檢查由 import_package 的 safe_extract 執行）。"""
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise director.DirectorError(422, "validation_failed", f"非有效 ZIP：{exc}")
    if "package.json" not in zf.namelist():
        raise director.DirectorError(422, "validation_failed", "ZIP 缺少 package.json")
    try:
        return json.loads(zf.read("package.json").decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise director.DirectorError(422, "validation_failed", f"package.json 非有效 JSON：{exc}")


def sniff_kind(data: bytes) -> Optional[str]:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image"
    if data[:3] == b"\xff\xd8\xff":
        return "image"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image"
    if data[4:8] == b"ftyp":
        return "audio" if data[8:12] == b"M4A " else "video"
    if data[:4] == b"\x1aE\xdf\xa3":
        return "video"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio"
    if data[:4] == b"fLaC":
        return "audio"
    return None


def check_media(data: bytes, ext: str, declared_kind: Optional[str]) -> str:
    """magic bytes 驗證；副檔名與內容型別須一致（§7 內容類型偽裝）。回傳實際 kind。"""
    ext = (ext or "").lower()
    kind = sniff_kind(data)
    if kind is None:
        raise director.DirectorError(422, "validation_failed", "無法辨識媒體型別")
    if ext not in ALLOWED_MEDIA_EXT:
        raise director.DirectorError(422, "validation_failed", f"不支援的副檔名：{ext or '(無)'}")
    if EXT_KIND[ext] != kind:
        raise director.DirectorError(422, "validation_failed",
                                     f"副檔名 {ext} 與內容型別 {kind} 不符（偽裝副檔名）")
    if declared_kind and declared_kind != kind:
        raise director.DirectorError(422, "validation_failed",
                                     f"宣告 kind {declared_kind} 與內容 {kind} 不符")
    return kind


def _principal_key(principal: authz.Principal) -> str:
    if principal.token_id:
        return f"token:{principal.token_id}"
    if principal.user_id is not None:
        return f"user:{principal.user_id}"
    return "dev:anonymous"


def _find_asset_owner_workspace(av_id: str) -> Optional[str]:
    """掃描 projects 與 director 找 asset_version_id 的 owner workspace_id（M1 無全域索引）。

    F-09：只在正式 AssetVersion 容器精確比對——dict 位於鍵名以 ``_versions`` 結尾的
    list（image_versions／video_versions 等，任意深度）內、其 ``asset_version_id``
    與 av_id 相等。不做全文子字串搜尋（title／body 出現 id 不代表擁有）。"""
    import os as _os

    def _hit(node: object, in_versions: bool) -> bool:
        if isinstance(node, dict):
            if in_versions and node.get("asset_version_id") == av_id:
                return True
            for k, v in node.items():
                child_versions = isinstance(k, str) and k.endswith("_versions") and isinstance(v, list)
                if _hit(v, child_versions):
                    return True
            return False
        if isinstance(node, list):
            return any(_hit(i, in_versions) for i in node)
        return False

    for root in (store.PROJECTS, store.DIRECTOR):
        if not _os.path.isdir(root):
            continue
        for p in Path(root).glob("*.json"):
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if _hit(doc, False):
                return doc.get("workspace_id")
    return None


def _require_existing_asset(principal: authz.Principal, av_id: str) -> None:
    """跨專案素材：existing_asset_version_id 必須通過 read 授權（§5/§7）。"""
    wid = _find_asset_owner_workspace(av_id)
    if wid is None:
        raise director.DirectorError(404, "not_found", "asset_version_id 不存在")
    if director._dev_anonymous():
        return
    authz.authorize(principal, "read", wid)


# ------------------------------------------------------------------ 匯入 merge
def _source_content_key(sd: dict) -> str:
    """F-05/r2-medium：SourceDocument 內容身份。
    實際 content 存在 → 以 sha256(content) 為準（宣告的 content_hash 可被保留舊值繞過）；
    無 content 才退回宣告 content_hash。回傳帶型別前綴，避免 c:/h: 誤相等。"""
    content = sd.get("content")
    if content is not None:
        return "c:" + hashlib.sha256(content.encode()).hexdigest()
    ch = sd.get("content_hash")
    return "h:" + ch if ch else "c:" + hashlib.sha256(b"").hexdigest()


def _source_immutable_conflict(old: dict, new: dict) -> bool:
    """r2-medium：不可變衝突判定。同型別直接比較；跨型別（一方實際內容、一方宣告
    hash）以內容 sha 對宣告值互比——hash-only 重送正確宣告值不算衝突。"""
    ko, kn = _source_content_key(old), _source_content_key(new)
    if ko == kn:
        return False
    if ko.startswith("c:") and kn.startswith("h:"):
        return kn[2:] != ko[2:]
    if ko.startswith("h:") and kn.startswith("c:"):
        return ko[2:] != kn[2:]
    return True


def _apply_merge(dp: dict, package: dict, warnings: list[str],
                 id_map: dict) -> tuple[list[str], list[str], list[str]]:
    """§6 merge：以穩定 id 合併；未提供區塊保留原值；deleted:true 刪除。回傳 created/updated/deleted。"""
    created: list[str] = []
    updated: list[str] = []
    deleted: list[str] = []
    uid = dp.get("created_by")
    for block, (key, id_field, prefix, merge_key) in LIST_BLOCKS.items():
        items = package.get(block) or []
        container = dp.setdefault(key, [])
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("deleted"):
                # F-04：刪除必須帶非空 id（id_field；merge_key 僅作第二精確比對鍵），
                # 不得無識別清空整個集合。
                idv = item.get(id_field) or (item.get(merge_key) if merge_key != id_field else None)
                if not idv:
                    raise director.DirectorError(422, "deleted_missing_id",
                                                 f"{block} 刪除項必須帶非空 {id_field}")
                before = len(container)
                container[:] = [e for e in container
                                if e.get(id_field) != idv
                                and (merge_key == id_field or e.get(merge_key) != idv)]
                if len(container) < before:
                    deleted.append(idv)
                continue
            mid = item.get(id_field)
            idx = None
            if mid:
                idx = next((i for i, e in enumerate(container) if e.get(id_field) == mid), None)
            if idx is None and item.get(merge_key):
                idx = next((i for i, e in enumerate(container)
                            if e.get(merge_key) == item.get(merge_key)), None)
            if idx is None:
                if not mid:
                    mid = director.new_id(prefix)
                    item[id_field] = mid
                director._stamp(item, uid, create=True, origin="import")
                container.append(item)
                created.append(mid)
                if item.get(merge_key) and item.get(merge_key) != mid:
                    id_map[item[merge_key]] = mid
            elif block == "source_documents":
                # F-05：同 source_id 內容不可變（provenance 穩定性）；內容相同僅合併 metadata
                old = container[idx]
                if _source_immutable_conflict(old, item):
                    raise director.DirectorError(422, "source_immutable",
                                                 f"source_document {old.get(merge_key) or old.get(id_field)} "
                                                 "內容不可原地覆寫；修訂請建立新 source_id")
                for mk in ("classification", "authority"):
                    if mk in item:
                        old[mk] = item[mk]
                # r2-high：metadata merge 同樣是寫入 → 遞增 revision（F-03 契約）
                old["updated_at"] = director._now()
                old["revision"] = int(old.get("revision") or 0) + 1
            else:
                if not mid:
                    item[id_field] = container[idx][id_field]
                director._stamp(item, uid, create=False,
                                base_revision=int(container[idx].get("revision") or 0))  # F-03
                container[idx] = item
                updated.append(item[id_field])
    # storyboard（單一物件 → storyboards 清單）
    sb = package.get("storyboard")
    if isinstance(sb, dict):
        sbs = dp.setdefault("storyboards", [])
        sid = sb.get("storyboard_id")
        idx = next((i for i, e in enumerate(sbs) if e.get("storyboard_id") == sid), None) if sid else None
        if idx is None:
            if not sid:
                sid = director.new_id("sb")
                sb["storyboard_id"] = sid
            director._stamp(sb, uid, create=True, origin="import")
            sbs.append(sb)
            created.append(sid)
        else:
            director._stamp(sb, uid, create=False,
                            base_revision=int(sbs[idx].get("revision") or 0))  # F-03
            sbs[idx] = sb
            updated.append(sid)
    # 單例
    for skey in SINGLETONS:
        obj = package.get(skey)
        if obj is None:
            continue
        existing_obj = dp.get(skey)
        existed = existing_obj is not None
        director._stamp(obj, uid, create=not existed, origin="import",
                        base_revision=int((existing_obj or {}).get("revision") or 0) if existed else None)  # F-03
        dp[skey] = obj
        (updated if existed else created).append(obj.get("id") or skey)
    for rkey in REPLACE_SINGLETONS:
        if package.get(rkey) is not None:
            dp[rkey] = package[rkey]
    if package.get("timeline_draft") is not None:
        dp["timeline_draft"] = package["timeline_draft"]
    return created, updated, deleted


def preview(principal: authz.Principal, package: dict, project_id: Optional[str] = None) -> dict:
    """dry_run：回傳將新增/修改/刪除清單、警告、估計磁碟用量；不落盤、不搶佔。"""
    package = copy.deepcopy(package)
    validate_package(package)
    warnings = normalize_provenance(package)
    if project_id is not None:
        dp = director._load(project_id)
        director._require(principal, "write", dp)
    else:
        dp = director._empty_document("dp_000000000000", (package.get("manifest") or {}).get("title") or "",
                                      None, principal.user_id, None)
    base = dict(dp)
    created, updated, deleted = _apply_merge(base, package, warnings, {})
    est = sum(len(json.dumps(a, ensure_ascii=False)) for a in (package.get("assets") or []))
    return {"created": created, "updated": updated, "deleted": deleted,
            "warnings": warnings, "estimated_bytes": est}


# ------------------------------------------------------------------ 媒體（提交順序 §6.2）
def referenced_media_files(dp: dict) -> set[str]:
    out: set[str] = set()
    for receipt in (dp.get("import_receipts") or {}).values():
        if not isinstance(receipt, dict):
            continue
        for m in (receipt.get("media") or []):
            if isinstance(m, dict) and m.get("file"):
                out.add(m["file"])
    return out


def orphan_media(dp_id: str) -> list[str]:
    """未被任何 receipt 引用的媒體檔（§6.2 清理函式辨識）；dp 檔不存在時全部媒體皆 orphan。"""
    referenced: set[str] = set()
    try:
        dp = director._load(dp_id)
        referenced = referenced_media_files(dp)
    except FileNotFoundError:
        pass  # dp 不存在（匯入崩潰於 JSON 前）→ 全部媒體皆 orphan
    except workspace.AuthzError:
        return []
    root = director.media_root(dp_id)
    return sorted(p.name for p in root.iterdir()
                  if p.is_file() and p.name not in referenced)


def _plan_media(principal: authz.Principal, package: dict, zip_entries: dict[str, bytes]) -> list[dict]:
    """F-08：只驗證與規劃媒體（跨專案授權、magic bytes、sha256），不落盤。"""
    plan: list[dict] = []
    for a in (package.get("assets") or []):
        if not isinstance(a, dict):
            continue
        ref = a.get("asset_ref")
        if a.get("existing_asset_version_id"):
            av = a["existing_asset_version_id"]
            _require_existing_asset(principal, av)
            plan.append({"asset_ref": ref, "existing_asset_version_id": av,
                         "role": a.get("role"), "kind": a.get("kind")})
            continue
        path = a.get("path")
        if not path:
            raise director.DirectorError(422, "validation_failed",
                                         f"asset {ref} 缺 path 或 existing_asset_version_id")
        if path not in zip_entries:
            raise director.DirectorError(422, "validation_failed", f"asset {ref} 引用不存在的 ZIP 成員 {path}")
        data = zip_entries[path]
        sha = hashlib.sha256(data).hexdigest()
        if a.get("sha256") and a["sha256"] != sha:
            raise director.DirectorError(422, "validation_failed", f"asset {ref} sha256 不符")
        ext = Path(path).suffix
        kind = check_media(data, ext, a.get("kind"))
        plan.append({"asset_ref": ref, "zip_path": path, "sha256": sha, "ext": ext,
                     "kind": kind, "role": a.get("role")})
    return plan


def staging_root(dp_id: str) -> Path:
    """媒體 staging 根（data/media/director/.staging/<import_id>/；正式目錄之外）。"""
    return director.media_root(dp_id).parent / ".staging"


def _stage_media(plan: list[dict], zip_entries: dict[str, bytes], dp_id: str,
                 import_id: str) -> Path:
    """流程 step 5：寫入 .staging/<import_id>/ 並逐檔驗證（F-01/F-08：正式目錄零新檔）。"""
    staging = staging_root(dp_id) / import_id
    staging.mkdir(parents=True, exist_ok=True)
    for m in plan:
        if "zip_path" not in m:
            continue
        data = zip_entries[m["zip_path"]]
        sp = staging / f"{m['sha256'][:16]}{m['ext'].lower()}"
        sp.write_bytes(data)
        if hashlib.sha256(sp.read_bytes()).hexdigest() != m["sha256"]:
            raise director.DirectorError(422, "validation_failed",
                                         f"staging 寫入驗證失敗：{m['zip_path']}")
    return staging


def _publish_media(plan: list[dict], dp_id: str, staging: Path) -> list[dict]:
    """流程 step 6（鎖內）：staging → 內容定址正式位置（os.replace 原子發布）。
    正式位置已有同名檔：驗 sha256，不符以 staging 版本覆蓋（F-01：修復截斷殘檔）。"""
    media: list[dict] = []
    for m in plan:
        if "zip_path" not in m:
            media.append({k: m[k] for k in ("asset_ref", "existing_asset_version_id",
                                            "role", "kind") if k in m})
            continue
        fname = f"{m['sha256'][:16]}{m['ext'].lower()}"
        dest = director.media_root(dp_id) / fname
        intact = False
        if dest.exists():
            try:
                intact = hashlib.sha256(dest.read_bytes()).hexdigest() == m["sha256"]
            except OSError:
                intact = False
        if not intact:
            os.replace(staging / fname, dest)  # F-01：截斷／損毀殘檔以 staging 版本原子修復
        media.append({"asset_ref": m["asset_ref"], "file": fname, "sha256": m["sha256"],
                      "kind": m["kind"], "role": m["role"]})
    return media


def _content_address(data: bytes, ext: str, dp_id: str) -> str:
    """內容定址檔名 <sha256前16碼>.<ext>；同內容重複 rename 冪等。"""
    name = f"{hashlib.sha256(data).hexdigest()[:16]}{ext.lower()}"
    dest = director.media_root(dp_id) / name
    if not dest.exists():
        dest.write_bytes(data)
    return name


def _materialize_assets(principal: authz.Principal, package: dict, zip_entries: dict[str, bytes],
                        dp_id: str) -> list[dict]:
    """（F-08 前的舊路徑，保留給直接呼叫端；REST/新流程走 _plan_media＋staging。）"""
    plan = _plan_media(principal, package, zip_entries)
    for m in plan:
        if "zip_path" not in m:
            continue
        data = zip_entries[m["zip_path"]]
        fname = _content_address(data, m["ext"], dp_id)
        m["file"] = fname
    return [{k: m[k] for k in ("asset_ref", "file", "sha256", "kind", "role",
                               "existing_asset_version_id") if k in m}
            for m in plan]


def import_package(principal: authz.Principal, package: dict, *,
                   project_id: Optional[str] = None, idempotency_key: Optional[str] = None,
                   expected_revision: Optional[int] = None, dry_run: bool = False,
                   zip_bytes: Optional[bytes] = None,
                   zip_entries: Optional[dict[str, bytes]] = None) -> dict:
    """匯入 Production Package。

    - dry_run=True：只回 Preview（不落盤、不搶佔）。
    - 冪等（§6.1）：Idempotency-Key（或 manifest.package_id）去重；同鍵同內容回第一次結果、
      同鍵不同內容 409；建立前原子搶佔（reserved_ids 固定）。
    - 提交順序（§6.2）：媒體先（內容定址）、JSON（import_receipts）最後為唯一提交點。
    """
    if not director._dev_anonymous() and principal.user_id is None:
        raise workspace.not_found()
    package = copy.deepcopy(package)
    validate_package(package)
    warnings = normalize_provenance(package)
    idem_key = idempotency_key or (package.get("manifest") or {}).get("package_id")
    principal_key = _principal_key(principal)

    if dry_run:
        return preview(principal, package, project_id)

    # 解壓 ZIP（媒體先於任何 JSON；§6.2 step 1）。REST 已先 safe_extract → 重用其結果，
    # 不得二次解壓；直接呼叫端仍可傳 zip_bytes（內部串流解壓，同樣受限）。
    if zip_entries is None:
        zip_entries = safe_extract(zip_bytes) if zip_bytes is not None else {}

    # 流程 step 2：解析最終目標現值＋授權；step 3：request envelope 雜湊（F-02）
    target_wid = _resolve_target_workspace(principal, project_id)
    request_sha = request_hash(package, project_id, target_wid, expected_revision,
                               _media_digests(package, zip_entries))

    # 冪等搶佔（建立專案／檔案之前）
    import_id = director.new_id("imp")
    reserved_dp = project_id
    if idem_key:
        if reserved_dp is None:
            reserved_dp = director.new_id("dp")
        status, rec = idempotency.claim(principal_key, OPERATION, idem_key, request_sha,
                                        {"project_id": reserved_dp, "import_id": import_id})
        if status == idempotency.DONE:
            _reauthorize_result_target(principal, rec.get("result_ref"))  # F-07
            return {"status": "done", "result": rec["result_ref"]}
        if status == idempotency.CONFLICT:
            raise director.DirectorError(409, "conflict", "同 Idempotency-Key 但內容不同")
        if status == idempotency.IN_PROGRESS:
            raise director.DirectorError(409, "in_progress", "相同請求進行中")
        if status == idempotency.TAKEOVER:
            reserved_dp = rec["reserved_ids"].get("project_id") or reserved_dp
            import_id = rec["reserved_ids"].get("import_id") or import_id
            # 崩潰恢復：若 JSON 已提交（receipt 存在）→ 直接回原 receipt，不重做
            try:
                existing = director._load(reserved_dp)
                if (existing.get("import_receipts") or {}).get(import_id):
                    receipt = existing["import_receipts"][import_id]
                    _reauthorize_result_target(principal, receipt)  # F-07
                    idempotency.complete(principal_key, OPERATION, idem_key, receipt)
                    return {"status": "done", "result": receipt}
            except (FileNotFoundError, ValueError):
                pass
    dp_id = reserved_dp
    if dp_id is None:
        dp_id = director.new_id("dp")  # 新專案且無冪等鍵 → 現產生

    create_new = project_id is None

    # 既有專案 revision 預檢（claim 之後、staging 之前——F-08：stale revision 不得落盤；
    # 同鍵 DONE replay 已在上面返回，不會被此檔；權威檢查仍在鎖內）
    if not create_new:
        dp_pre = director._load(dp_id)
        director._check_revision(dp_pre.get("rev"), expected_revision)

    # 媒體：F-08——授權/revision 預檢已過 → 只規劃＋寫 staging（鎖外）；正式位置在鎖內發布
    # r2-medium-2：staging 亦在 try/finally 內——寫入失敗同樣清理，不殘留
    plan = _plan_media(principal, package, zip_entries)
    staging: Path | None = None
    try:
        staging = _stage_media(plan, zip_entries, dp_id, import_id)
        with store.document_lock(director.NS, dp_id):
            # 6b：鎖內再查——已提交本 import_id 的 receipt → 回原 receipt，不重做；
            # create_new 但檔案已存在且無此 receipt → 409，不得覆寫。
            try:
                existing = store.load_document(director.NS, dp_id)
            except (FileNotFoundError, ValueError):
                existing = None
            if existing is not None:
                rec = (existing.get("import_receipts") or {}).get(import_id)
                if rec is not None:
                    _reauthorize_result_target(principal, rec)  # F-07
                    if idem_key:
                        idempotency.complete(principal_key, OPERATION, idem_key, rec)
                    return {"status": "done", "result": rec}
                if create_new:
                    raise director.DirectorError(409, "conflict", "專案已存在，不得覆寫")
            if create_new:
                title = (package.get("manifest") or {}).get("title") or "匯入專案"
                target = (package.get("manifest") or {}).get("target")
                dp = director._empty_document(dp_id, title, None, principal.user_id, target)
                if not director._dev_anonymous() and principal.user_id is not None:
                    # r2-high：鎖內重用 step-2 解析的 workspace（與 request hash 同值）並重新授權
                    if not target_wid:
                        raise director.DirectorError(409, "personal_workspace_missing",
                                                     "個人工作區尚未建立")
                    authz.authorize(principal, "write", target_wid)
                    dp["workspace_id"] = target_wid
            else:
                dp = director._load(dp_id)  # 鎖內重讀
                director._require(principal, "write", dp)
                director._check_revision(dp.get("rev"), expected_revision)
            # 鎖內發布媒體（§6.2 step 2）：revision 授權檢查通過後 staging → 正式位置
            media = _publish_media(plan, dp_id, staging)
            id_map: dict = {}
            created, updated, deleted = _apply_merge(dp, package, warnings, id_map)
            rev_before = int(dp.get("rev") or 0)
            receipt = {
                "import_id": import_id,
                "idempotency_key": idem_key,
                "request_sha256": request_sha,
                "project_id": dp_id,
                "id_map": id_map,
                "created": created,
                "updated": updated,
                "deleted": deleted,
                "warnings": warnings,
                "media": media,
                "revision_after": rev_before + 1,  # 預先計算（值未變時在校正分支調整）
                "committed_at": _now(),
            }
            dp.setdefault("import_receipts", {})[import_id] = receipt
            # 唯一提交點：JSON 原子寫（§6.2 step 3）
            saved = store.save_document(director.NS, dp_id, dp, create=create_new)
            if saved.get("rev") != rev_before + 1:
                # save_document 因值未變未推進 rev → 以實際值校正並一併持久化（同一鎖內）
                receipt["revision_after"] = saved.get("rev")
                store.save_document(director.NS, dp_id, dp, create=create_new)
    finally:
        # r2-medium-2：無論成功（已發布）或失敗（含 _stage_media 中途 raise）皆清該次 staging
        shutil.rmtree(staging_root(dp_id) / import_id, ignore_errors=True)

    if idem_key:
        idempotency.complete(principal_key, OPERATION, idem_key, receipt)
    return {"status": "imported", "result": receipt, "project_id": dp_id}
