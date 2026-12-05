"""SKL-04E r3 守衛共用程式庫（GUARD-02-01／02-02）。

核心機制：**span 重放**——從 Approved Patch Manifest（逐 byte offset 的批准
替換）對固定基準 08bdb6f 重放，產生 expected bytes，再與 Target 實際內容
逐位元組比對。不再使用無上下文的全文 Regex 作為授權修改守衛。

所有步驟 fail-closed：artifact 缺失、blob hash 不符、span bytes 不符、
路徑集合不一致——一律回報錯誤，不得靜默略過。
"""
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "08bdb6f"
PATCH_MANIFEST = ROOT / "docs" / "audit" / "skl04e_approved_patches.json"
BRAND_MANIFEST = ROOT / "docs" / "audit" / "skl04e_brand_manifest.json"
NAME_MAP = ROOT / "docs" / "audit" / "skl04a_name_map.json"
PROVIDER_MAPPING = ROOT / "docs" / "audit" / "skl04e_provider_mapping.yaml"


# ---------- artifact 存在性（GUARD-02-02：缺失即 fail，不得 skip） ----------

REQUIRED_ARTIFACTS = {
    "legacy_name_mapping": NAME_MAP,
    "approved_patch_manifest": PATCH_MANIFEST,
    "brand_audit_manifest": BRAND_MANIFEST,
    "provider_mapping": PROVIDER_MAPPING,
}


def assert_artifacts() -> None:
    """必要 artifact 缺失 → AssertionError（不得 SkipTest）。"""
    missing = [k for k, p in REQUIRED_ARTIFACTS.items() if not p.is_file()]
    if missing:
        raise AssertionError(f"必要 artifact 缺失（fail-closed）：{missing}")


def assert_base_commit() -> None:
    r = subprocess.run(["git", "rev-parse", "--verify", f"{BASE_COMMIT}^{{commit}}"],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"固定基準 {BASE_COMMIT} 無法解析（fail-closed）")


def load_patch_manifest() -> dict:
    assert_artifacts()
    return json.loads(PATCH_MANIFEST.read_text(encoding="utf-8"))


# ---------- git 基礎 ----------

def _unquote_path(p: str) -> str:
    """git 對非 ASCII 路徑的 C-style quoting 防禦（N2 隔離 HOME 後全域設定不可依賴）。"""
    if p.startswith('"') and p.endswith('"'):
        return p[1:-1].encode("utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8", errors="replace")
    return p


def git_bytes(*args: str) -> bytes:
    # N2/N3：core.quotepath 明確關閉——執行器 env -i 隔離 HOME 後讀不到全域
    # ~/.gitconfig，git 會退回預設 quoting 非 ASCII 路徑；不讓環境差異影響守衛行為
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True)
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} 失敗：{r.stderr.decode()[:200]}")
    return r.stdout


def base_blob_sha(path: str) -> str:
    return git_bytes("rev-parse", f"{BASE_COMMIT}:{path}").decode().strip()


def base_tree_paths() -> set[str]:
    return set(git_bytes("ls-tree", "-r", "--name-only", BASE_COMMIT, "--", "skill/")
               .decode().splitlines())


def target_tree_paths() -> set[str]:
    return set(git_bytes("ls-files", "skill/").decode().splitlines())


def target_untracked() -> list[str]:
    r = subprocess.run(["git", "status", "--porcelain", "--", "skill/"],
                       cwd=ROOT, capture_output=True, text=True)
    return [l[3:] for l in r.stdout.splitlines() if l.startswith("??")]


# ---------- span 重放 ----------

def apply_spans(base: bytes, spans: list[dict]) -> bytes:
    """把批准 span（byte offset／length／replacement）重放到基準 bytes 上。

    - span 依 offset 排序後依序套用；重疊 → AssertionError。
    - 原始 bytes 驗證由呼叫端以 base[offset:offset+length] 對 original 比對。
    """
    out = bytearray()
    pos = 0
    for s in sorted(spans, key=lambda x: x["byte_offset"]):
        off, ln = s["byte_offset"], s["byte_length"]
        if off < pos:
            raise AssertionError(f"span 重疊：{off} < {pos}")
        out += base[pos:off]
        out += s["replacement"].encode("utf-8")
        pos = off + ln
    out += base[pos:]
    return bytes(out)


def verify_file(path: str, spans: list[dict], target: bytes | None = None) -> list[str]:
    """單檔驗證（GUARD-02-01）：回傳錯誤訊息清單（空＝通過）。

    - 基準 blob 存在且 SHA256 與 manifest 一致。
    - 每個 span 的原始 bytes 與 manifest original 一致。
    - span 重放結果與 Target 實際內容逐位元組相等。
    """
    errs: list[str] = []
    try:
        base = git_bytes("show", f"{BASE_COMMIT}:{path}")
    except AssertionError as e:
        return [str(e)]
    if target is None:
        p = ROOT / path
        if not p.is_file():
            return [f"{path}: Target 檔案缺失（未批准刪除）"]
        target = p.read_bytes()
    return verify_bytes(base, spans, target, path)


def verify_bytes(base: bytes, spans: list[dict], target: bytes, path: str = "<bytes>") -> list[str]:
    """對給定 base/target/spans 做重放比對（供負向測試注入篡改資料）。"""
    errs: list[str] = []
    for s in spans:
        off, ln = s["byte_offset"], s["byte_length"]
        seg = base[off:off + ln]
        if seg.decode("utf-8", errors="replace") != s["original"]:
            errs.append(f"{path}: span @{off} 原始 bytes 不符：{seg[:40]!r} ≠ {s['original'][:40]!r}")
    try:
        expected = apply_spans(base, spans)
    except AssertionError as e:
        return errs + [f"{path}: {e}"]
    if expected != target:
        # 找出第一個差異位置輔助診斷
        i = next((k for k, (a, b) in enumerate(zip(expected, target)) if a != b),
                 min(len(expected), len(target)))
        errs.append(
            f"{path}: 重放結果與 Target 不一致（@{i}，"
            f"期望 {expected[max(0, i - 20):i + 20]!r}，"
            f"實際 {target[max(0, i - 20):i + 20]!r}）")
    return errs


def verify_full_tree() -> list[str]:
    """完整性守衛（GUARD-02-02）：回傳錯誤訊息清單（空＝通過）。

    - 必要 artifact 存在、基準 commit 可解析。
    - 路徑集合：基準樹 == Target tracked 樹；無未批准新增／刪除／改名。
    - Approved Patch Manifest 內 74 檔：span 重放逐位元組相等。
    - 其餘檔案：與基準逐位元組相等（未批准修改即拒）。
    - meta.json／SOURCE.md／LICENSE 一律與基準相等。
    - SKILL.md 數量維持 297。
    """
    assert_artifacts()
    assert_base_commit()
    errs: list[str] = []

    base_paths = base_tree_paths()
    tgt_paths = target_tree_paths()
    for p in sorted(base_paths - tgt_paths):
        errs.append(f"未批准刪除／改名：{p}")
    for p in sorted(tgt_paths - base_paths):
        errs.append(f"未批准新增：{p}")
    if target_untracked():
        errs.append(f"skill/ 有未追蹤檔案：{target_untracked()[:5]}")

    patch = load_patch_manifest()
    span_by_path = {f["path"]: f for f in patch["files"]}

    # 74 個變更檔必須全部在 manifest 覆蓋內
    changed = subprocess.run(
        ["git", "-c", "core.quotepath=false", "diff", "--numstat", f"{BASE_COMMIT}..HEAD", "--", "skill/"],
        cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    changed_paths = {_unquote_path(l.split("\t")[2]) for l in changed if l.strip()}
    for p in sorted(changed_paths - set(span_by_path)):
        errs.append(f"檔案有差異但不在 Approved Patch Manifest：{p}")
    for p in sorted(set(span_by_path) - changed_paths):
        errs.append(f"Manifest 記錄的檔案與基準無差異（過期條目）：{p}")

    for path, entry in sorted(span_by_path.items()):
        if base_blob_sha(path) != entry["base_blob_sha"]:
            errs.append(f"{path}: 基準 blob SHA 不符（manifest 過期或基準漂移）")
        errs.extend(verify_file(path, entry["spans"]))

    # 其餘檔案逐位元組相等
    for path in sorted(tgt_paths & base_paths - set(span_by_path)):
        p = ROOT / path
        if git_bytes("show", f"{BASE_COMMIT}:{path}") != p.read_bytes():
            errs.append(f"{path}: 未批准修改（與基準不一致）")

    # SKILL.md 數量
    n_skill = sum(1 for p in tgt_paths if p.endswith("/SKILL.md"))
    if n_skill != 297:
        errs.append(f"SKILL.md 數量 {n_skill} ≠ 297")

    # meta.json／SOURCE.md／LICENSE 一律不變（這些不會出現在 approved spans）
    for path in sorted(tgt_paths & base_paths):
        if path.endswith(("meta.json", "SOURCE.md", "LICENSE")):
            if git_bytes("show", f"{BASE_COMMIT}:{path}") != (ROOT / path).read_bytes():
                errs.append(f"{path}: 來源完整性檔案不得修改（meta.json／SOURCE.md／LICENSE）")
    return errs
