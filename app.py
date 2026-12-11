"""REACH AI Video Studio — 本機影片工作室（Flask）。

啟動：.venv/bin/python app.py（預設 127.0.0.1:35350）
不影響既有 REACH-AI-Image（35320）與其他服務。
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path

from flask import Flask, abort, g, jsonify, redirect, render_template, request, send_file, send_from_directory
import yaml

from reach_video import film, pipeline, providers, voices
from reach_video import workspace as ws  # S2：工作區授權（D16a 預設拒絕）
from reach_video.config import DATA, PROJECTS, PROVIDERS, image_size_allowed, is_comfy, is_tela, load_routing, public_config, resolve, save_routing, valid_choice
from reach_video.providers import ProviderError
from reach_video import quota as svc_quota  # M4：額度不足偵測（不新增 PG 表）
from reach_video.store import (
    CREATION_SOURCES,
    VISIBILITIES,
    _safe,
    list_jobs,
    list_projects,
    load_job,
    load_project,
    media_dir,
    project_lock,
    project_visibility,
    save_job,
    save_project,
)
from reach_video.services import authz as svc_authz
from reach_video.services import idempotency as svc_idem  # START-01 P0：建立專案冪等
from reach_video.services import skill_access  # SKL-02
from reach_video.services import director as svc_director
from reach_video.services import package as svc_package
from reach_video.services import wtemplates as svc_wtemplates

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
SKILLS = ROOT / "skill"

_orig_save_job = save_job


def save_job(job: dict) -> dict:
    """S2 §2.3：job 檔記錄受理時的實際發起者（created_by）與受理當下專案檔的
    workspace_id 現值（衍生欄位，僅供顯示／建立者判定，不作授權依據）。"""
    try:
        from flask import has_app_context

        if has_app_context() and g.get("user"):
            job.setdefault("created_by", g.user["id"])
            pid = job.get("project_id")
            if pid and not job.get("workspace_id"):
                try:  # workspace_id 衍生自專案現值；專案已不存在時不阻斷 job 寫入
                    job["workspace_id"] = _project_ws(pid)
                except ws.AuthzError:
                    pass
    except RuntimeError:
        pass
    return _orig_save_job(job)

app = Flask(__name__)


def service_addr_from_env(environ=None) -> str:
    """R2/S6：頁尾顯示的服務位址——依實際 REACH_HOST／REACH_PORT（預設 127.0.0.1:35350）。
    0.0.0.0（監聽所有介面）對使用者無意義，顯示 127.0.0.1。"""
    env = os.environ if environ is None else environ
    port = int(env.get("REACH_PORT") or 35350)
    host = (env.get("REACH_HOST") or "").strip()
    return f"{'127.0.0.1' if host in ('', '0.0.0.0') else host}:{port}"


SERVICE_ADDR = service_addr_from_env()


@app.context_processor
def _inject_service_addr():
    return {"service_addr": SERVICE_ADDR}


app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024  # 512 MB（影片上傳）
app.config["TEMPLATES_AUTO_RELOAD"] = True  # 改模板不必重啟

from reach_video.iam import http as iam_http  # noqa: E402

iam_http.init_app(app)  # Default-deny gate：未登入一律拒絕（allowlist 除外）


@app.before_request
def _ws_enforce():
    """S2：依 @requires 政策類別做集中授權（設計 §3/§7）。

    - project:read/write/delete/list —— 由 view_args 解析 pid（/api/jobs/<jid> 經 job 檔
      解析專案）→ 授權一律隨專案現值（§2.3）。
    - to-project —— 來源 read（§4；目標 write 由 handler 鎖內重驗）。
    - 其餘政策（create/voice/system/self）由 iam gate 與 handler 內檢查。
    """
    policy = ws.POLICIES.get(request.endpoint or "")
    # M2-3/M2-5：Bearer 請求的 scope 檢查（集中、先於任何放行）——只能打有宣告
    # token_scopes 的路由，且 principal.scopes 須涵蓋宣告；否則 403。
    principal = g.get("principal")
    if principal is not None and principal.scopes is not None:
        need = ws.TOKEN_SCOPES.get(request.endpoint or "")
        if not need or not principal.scopes.issuperset(need):
            raise ws.forbidden()
    if policy is None:
        return
    if iam_http._dev_anonymous():  # 無 DB 開發模式：維持 S1 行為（僅本機）
        return
    v = request.view_args or {}
    # 編號23/40：policy→action 走 workspace.POLICY_ACTIONS；不在表內的政策（system/self/
    # voice:*/account:*/create/page）由 iam gate 或 handler 檢查；完全未知 → 拒絕，不放行。
    action = ws.POLICY_ACTIONS.get(policy)
    if policy not in ws.KNOWN_POLICIES:
        raise ws.forbidden()
    if action:
        wid = None
        if "jid" in v:  # job 一律解析專案現值（設計 §3 Resource.job）
            try:
                job = load_job(v["jid"])
            except (FileNotFoundError, ValueError):
                raise ws.not_found()
            wid = _project_ws(job.get("project_id"))
        elif "pid" in v:
            wid = _project_ws(v["pid"])
        else:
            return
        if wid is None:  # C1：未標記 workspace_id＝未遷移 → fail-closed 404（I4/§2.2，不得回退請求者 personal）
            raise ws.not_found()
        if principal is not None and principal.workspace_allowlist is not None \
                and wid not in principal.workspace_allowlist:  # M2-5：token 限縮工作區（I4：404 同非成員）
            raise ws.not_found()
        if not g.get("user"):
            # PUB-01：匿名唯讀——gate 僅放行列表（無 pid，由 handler 過濾 public）與
            # 帶 pid 的讀取路由；此處僅放行 public 專案的 read，其餘一律 404（不洩漏存在）。
            if action == "read" and "pid" in v and _pid_is_public(v["pid"]):
                return
            raise ws.not_found()
        try:
            ws.authorize(action, wid)
        except ws.AuthzError:
            # PUB-01：非成員唯讀後備——public 專案的 read 動作放行（唯讀檢視；
            # 寫入副作用由 _user_can_write 擋，write/delete 維持原分流：非成員 404、viewer 403）。
            if action == "read" and "pid" in v and _pid_is_public(v["pid"]):
                return
            raise
    elif policy == "to-project" and "pid" in v:  # §4：來源 read＋目標 write（handler 鎖內重驗）
        wid = _project_ws(v["pid"])
        if wid is None:  # C1：同上，來源未標記 → fail-closed
            raise ws.not_found()
        if principal is not None and principal.workspace_allowlist is not None \
                and wid not in principal.workspace_allowlist:
            raise ws.not_found()
        ws.authorize("read", wid)
    elif policy in ("system:admin", "account:admin"):
        # D46（矩陣 P2-1 抓漏）：admin 類政策不得只靠 handler 自查（api_comfy_import 等無
        # 自查＝任何登入者可打）→ 集中在 gate 擋；iam bp 的 _need_admin 維持雙保險。
        if not iam_http._is_admin(g.user):
            raise ws.forbidden()


def _project_ws(pid) -> str | None:
    """專案 → 目前 workspace_id（唯讀：直接讀檔，不觸發惰性遷移落盤——設計 §3）。

    pid 驗證與 store._safe 同規則（編號41：不得比 store 寬鬆）；workspace_id 為不透明
    字串（§2.1）。走 app 的 DATA（測試以 mock.patch.object(app, "DATA") 隔離時同步生效）。
    """
    if not isinstance(pid, str):
        raise ws.not_found()
    try:
        _safe(pid)
    except ValueError:
        raise ws.not_found()
    path = DATA / "projects" / f"{pid}.json"
    if not path.is_file():
        raise ws.not_found()
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ws.not_found()
    return plan.get("workspace_id")


def _pid_is_public(pid) -> bool:
    """PUB-01：pid → 專案是否 public（唯讀檔查，不觸發惰性遷移落盤）。

    fail-closed：pid 不合法／檔案缺損／未標記 workspace_id（C1 未遷移）→ False
    （一律 404，不洩漏存在）；僅「已遷移＋visibility=public」回 True。
    """
    if not isinstance(pid, str):
        return False
    try:
        _safe(pid)
    except ValueError:
        return False
    path = DATA / "projects" / f"{pid}.json"
    if not path.is_file():
        return False
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not plan.get("workspace_id"):
        return False
    return project_visibility(plan) == "public"


def _ws_target_auth(target_pid: str) -> str | None:
    """to-project／preview：目標專案 write 授權（§4 契約：非成員 404、viewer 403）。

    回傳目標 workspace_id；目標不存在或未標記 workspace_id → ws.not_found
    （編號25/C1：不得回退請求者 personal）；無權限直接 raise。
    """
    if iam_http._dev_anonymous():  # 無 DB 開發模式：不做 workspace 授權
        return 0
    tws = _project_ws(target_pid)
    if tws is None:
        raise ws.not_found()
    ws.authorize("write", tws)
    return tws


def _locks_for(*pids):
    """§3.1：多鎖以 pid 字典序取得，避免並發交叉等待。"""
    import contextlib

    stack = contextlib.ExitStack()
    for p in sorted(set(pids)):
        stack.enter_context(project_lock(p))
    return stack


def _ws_reverify(action: str, plan: dict) -> None:
    """§3.1：鎖內重讀專案後重驗授權（編號13/20：鎖外的 _ws_enforce 僅預檢，移轉可能
    發生在兩者之間 → 授權綁鎖內現值）。workspace_id 未標記 → 404（C1 fail-closed）；
    dev anon 維持跳過（S1 行為）。"""
    if iam_http._dev_anonymous():
        return
    wid = plan.get("workspace_id")
    if wid is None:
        raise ws.not_found()
    ws.authorize(action, wid)


def _user_can_write(plan: dict | None) -> bool:
    """Finding C／C-2（s2a r1-omp P2）：GET 類 read 路由的副作用閘——requester 具
    project:write 才允許「查詢觸發」的狀態推進／落盤；viewer 純唯讀（零副作用）。
    plan 無法取得（專案已刪）→ False（fail-closed，不推進不落盤）。"""
    try:
        _ws_reverify("write", plan or {})
        return True
    except ws.AuthzError:
        return False


@app.context_processor
def _asset_helper():
    """/static 檔案加上修改時間當版本號，避免瀏覽器快取舊檔。"""
    def asset(name: str) -> str:
        f = ROOT / "static" / name
        v = int(f.stat().st_mtime) if f.is_file() else 0
        return f"/static/{name}?v={v}"
    return {"asset": asset, "PLUGIN_DL": PLUGIN_DL}


# Blender 插件 zip 的下載直鏈（GitHub Release 資產；attachment header 直接觸發下載）
# 注意：repo 目前是 private——匿名訪客需 repo 公開（或協作者已登入 GitHub）才下載得到。
PLUGIN_DL = {
    "macos": "https://github.com/polo7261/REACH-AI-Video-Studio/releases/download/plugins-v0.1.26/blender-macos.zip",
    "windows": "https://github.com/polo7261/REACH-AI-Video-Studio/releases/download/plugins-v0.1.26/blender-windows-x64.zip",
}


@app.get("/download/blender")
def download_blender():
    """依訪客 User-Agent 直接導到對應平台的插件 zip；無法判別（如 Linux）→ /plugins 選擇頁。"""
    ua = request.headers.get("User-Agent", "")
    if "Windows" in ua:
        return redirect(PLUGIN_DL["windows"])
    if "Mac OS" in ua or "Macintosh" in ua:
        return redirect(PLUGIN_DL["macos"])
    return redirect("/plugins")


@app.get("/download/skill/<slug>")
def download_skill(slug: str):
    """把 skills/<slug>（Agent Skill 手冊）即時打包成 zip；永遠是伺服器上的最新版。"""
    if not re.fullmatch(r"[\w-]+", slug):
        abort(404)
    src = ROOT / "skills" / slug
    if not src.is_dir():
        abort(404)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(src.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                z.write(p, arcname=p.relative_to(ROOT).as_posix())
    buf.seek(0)
    return send_file(buf, mimetype="application/zip", as_attachment=True,
                     download_name=f"{slug}-skill.zip")


# --------------------------------------------------------------------- pages
@app.get("/")
def page_home():
    return render_template("home.html")


@app.get("/studio")
def page_studio():
    return render_template("studio.html")


@app.get("/assets")
def page_assets():
    return render_template("assets.html")


@app.get("/canvas")
def page_canvas():
    # CANVAS-SHELL-01 R2：伺服器端先標記沉浸模式（body class 於解析時即帶，避免閃爍；
    # 比照 DIRRENDER dv3-immersive——merge 後統一成同一套機制）
    return render_template("canvas.html", immersive=True)


@app.get("/workbench")
def page_workbench():
    return render_template("workbench.html")


@app.get("/director")
def page_director():
    from reach_video.services import flags

    if flags.director_v3():
        # M3：V3 列表；Legacy 深連結（?pid&conv）轉址到唯讀檢視（MIGRATION_PLAN §1/§7）
        if request.args.get("pid"):
            q = request.query_string.decode("utf-8", "replace")
            return redirect(f"/director/legacy?{q}")
        return render_template("director3.html")
    return render_template("director_legacy.html")


@app.get("/director/legacy")
def page_director_legacy():
    """Legacy 對話唯讀檢視（V3 啟用後的舊深連結落點；升級入口在頁內）。"""
    from reach_video.services import flags

    return render_template("director_legacy.html", dv3_on=flags.director_v3(),
                           legacy_write=flags.legacy_write())


@app.get("/director/<dp_id>")
def page_director_workspace(dp_id: str):
    """M3：V3 導演專案工作區（三欄）。id 格式不對 → 導回列表。"""
    if not re.fullmatch(r"dp_[0-9a-f]{12}", dp_id or ""):
        return redirect("/director")
    # UI-IMMERSIVE R2：伺服器端先標記工作區——body_class 於解析時即帶 dv3-immersive，避免閃爍
    return render_template("director3.html", dv3_ws=True)


@app.get("/plugins")
def page_plugins():
    return redirect("/plugins/blender", 302)


@app.get("/plugins/blender")
def page_plugins_blender():
    return render_template("plugins.html")


@app.get("/plugins/each-cli")
def page_plugins_each_cli():
    """each-cli（reach-video CLI）Skill 頁：使用法與 Skill 下載。"""
    return render_template("plugin_each_cli.html")


@app.get("/plugin")
def page_plugin():
    """REACH Video Plugin：把本機 MCP server（reach_mcp.py）接到外部 Agent CLI 的安裝頁。"""
    norm = lambda p: str(p).replace("\\", "/")
    return render_template(
        "plugin.html",
        mcp_python=norm(sys.executable),  # 帶 reach_video 依賴的同一個直譯器
        mcp_script=norm(ROOT / "reach_mcp.py"),
    )


@app.get("/libtv")
def page_libtv():
    return redirect("/plugin", 301)


@app.get("/api-page")
def page_api():
    return render_template("api.html")


@app.get("/members")
@ws.requires("account:admin")
def page_members():
    """成員管理（Owner／Admin）：核准申請、改角色、停用、邀請。資料走既有 /api/admin/*。"""
    return render_template("members.html")


@app.get("/docs/")
@app.get("/docs")
def page_docs():
    return render_template("docs.html", slugs=_doc_slugs())


@app.get("/skills/")
@app.get("/skills")
def page_skills():
    return render_template("skills.html")


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """SKL-01 r1：YAML frontmatter 以 ``yaml.safe_load`` 解析——LF／CRLF／BOM 都吃；
    支援折疊純量（``>``）、字面區塊（``|``）、引號內冒號與巢狀鍵。
    safe_load 不執行任意 Python 物件（``!!python/object`` 等標籤直接拒絕）。
    無 frontmatter、解析失敗或結果非 dict → ({}, 原文)（不猜、不擋瀏覽）。"""
    t = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", t, re.S)
    if not m:
        return {}, text
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        return {}, text
    if not isinstance(data, dict):
        return {}, text
    return data, t[m.end():].lstrip("\n")


def _skill_dirs() -> dict[str, dict]:
    """slug -> {meta, dir, category}，結構 skill/<分類>/<slug>/。"""
    out: dict[str, dict] = {}
    if not SKILLS.is_dir():
        return out
    for cat in sorted(SKILLS.iterdir()):
        if not cat.is_dir():
            continue
        for d in sorted(cat.iterdir()):
            meta = d / "meta.json"
            if d.is_dir() and meta.is_file():
                try:
                    m = json.loads(meta.read_text(encoding="utf-8"))
                except (ValueError, OSError):
                    m = {}
                out[d.name] = {"meta": m, "dir": d, "category": cat.name}
    return out


@app.get("/api/skills")
@ws.requires("page", token_scopes=("skill:read",))
def api_skills_list():
    items = []
    for slug, info in _skill_dirs().items():
        meta, d = info["meta"], info["dir"]
        sk = d / "SKILL.md"
        if not sk.is_file():
            continue
        text = sk.read_text(encoding="utf-8")
        fm, _body = _parse_frontmatter(text)  # BUG-1：YAML 解析（LF／CRLF／BOM）
        meta_cat = fm.get("metadata").get("category") if isinstance(fm.get("metadata"), dict) else ""
        cover = next(
            (
                f"cover{ext}"
                for ext in (".webp", ".png", ".jpg", ".jpeg", ".svg")
                if (d / f"cover{ext}").is_file()
            ),
            None,
        )
        items.append(
            {
                "slug": slug,
                "name": fm.get("name") or slug,  # BUG-2：單一事實來源＝frontmatter name
                "name_mismatch": bool(fm.get("name") and fm.get("name") != slug),
                "category": meta_cat or info["category"],  # 類別：frontmatter metadata.category 優先
                "cn": meta.get("cn_tc") or meta.get("cn") or slug,
                "cn_sc": meta.get("cn_sc") or "",
                "version": meta.get("version") or fm.get("version"),
                "restricted": not skill_access.can_view(g.get("user"), meta),  # SKL-02
                "description": {
                    "tc": meta.get("desc_tc") or (fm.get("description") or ""),
                    "sc": meta.get("desc_sc") or meta.get("description") or "",
                    "en": meta.get("desc_en") or "",
                },
                "bytes": sk.stat().st_size,
                "cover": cover,
                "extras": sorted(
                    p.name
                    for p in d.glob("*.md")
                    if p.name != "SKILL.md"
                    and not re.search(r"\.(zh-Hans|en)\.md$", p.name)
                ),
            }
        )
    items.sort(key=lambda x: (x["category"], -x["bytes"]))
    return jsonify(skills=items)


_SKILL_LANG_FILES = {"tc": "SKILL.md", "sc": "SKILL.zh-Hans.md", "en": "SKILL.en.md"}


@app.get("/api/skills/<slug>")
@ws.requires("page", token_scopes=("skill:read",))
def api_skill_detail(slug: str):
    lang = request.args.get("lang", "tc")
    if lang not in _SKILL_LANG_FILES:
        return jsonify(error="invalid lang"), 400
    info = _skill_dirs().get(slug)
    if not re.fullmatch(r"[a-z0-9\-]+", slug) or info is None:
        return jsonify(error="invalid slug"), 404
    if not skill_access.can_view(g.get("user"), info["meta"]):  # SKL-02：授權未確認 → 僅管理員
        return jsonify(error=skill_access.RESTRICTED_MESSAGE, restricted=True), 403
    path = info["dir"] / _SKILL_LANG_FILES[lang]
    if not path.is_file():  # 缺翻譯時退回繁中
        path = info["dir"] / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    fm, body = _parse_frontmatter(text)  # BUG-1：YAML 解析（LF／CRLF／BOM），鍵值回傳
    return jsonify(
        slug=slug,
        lang=lang,
        name=fm.get("name") or slug,  # BUG-2：單一事實來源＝frontmatter name
        name_mismatch=bool(fm.get("name") and fm.get("name") != slug),
        frontmatter=fm,
        markdown=body,
    )


@app.get("/api/skills/<slug>/<name>")
@ws.requires("page", token_scopes=("skill:read",))
def api_skill_extra(slug: str, name: str):
    lang = request.args.get("lang", "tc")
    if lang not in _SKILL_LANG_FILES:
        return jsonify(error="invalid lang"), 400
    info = _skill_dirs().get(slug)
    if not re.fullmatch(r"[a-z0-9\-]+", slug) or info is None:
        return jsonify(error="invalid slug"), 404
    if not re.fullmatch(r"[A-Za-z0-9._\-]+", name) or name.startswith("SKILL"):
        return jsonify(error="invalid file"), 404
    if not skill_access.can_view(g.get("user"), info["meta"]):  # SKL-02
        return jsonify(error=skill_access.RESTRICTED_MESSAGE, restricted=True), 403
    path = info["dir"] / name
    if lang == "sc":
        alt = path.with_name(path.stem + ".zh-Hans.md")
        if alt.is_file():
            path = alt
    elif lang == "en":
        alt = path.with_name(path.stem + ".en.md")
        if alt.is_file():
            path = alt
    if not path.is_file() or path.suffix != ".md":
        return jsonify(error="invalid file"), 404
    return jsonify(slug=slug, name=name, markdown=path.read_text(encoding="utf-8"))


@app.get("/api/skills/<slug>/cover")
@ws.requires("page", token_scopes=("skill:read",))
def api_skill_cover(slug: str):
    info = _skill_dirs().get(slug)
    if not re.fullmatch(r"[a-z0-9\-]+", slug) or info is None:
        abort(404)
    for ext in (".webp", ".png", ".jpg", ".jpeg", ".svg"):
        path = info["dir"] / f"cover{ext}"
        if path.is_file():
            return send_from_directory(path.parent, path.name)
    abort(404)


# --------------------------------------------------------------------- config
@app.get("/api/config")
@ws.requires("page", token_scopes=("model:read",))
def api_config():
    body = public_config()
    # M4-1：UI 改讀 Registry——比例清單與 ratio→size 對照由 server 提供，前端不再寫死
    body["ratios"] = list(CANVAS_RATIOS)
    body["ratio_sizes"] = dict(CANVAS_RATIOS)
    return jsonify(body)


@app.post("/api/providers")
@ws.requires("system:admin")
def api_providers_add():
    """新增自訂供應商（雲端/地端 OpenAI 相容端點）：驗連通→存 json＋.env。"""
    body = request.get_json(silent=True) or {}
    try:
        out = providers.custom_add(str(body.get("name", "")), str(body.get("base_url", "")),
                                   str(body.get("api_key", "")), str(body.get("scope", "cloud")),
                                   note=str(body.get("note", ""))[:120])
    except providers.ProviderError as exc:
        return jsonify(ok=False, error=str(exc)[:200]), 400
    return jsonify(ok=True, **out)


@app.delete("/api/providers/<pid>")
@ws.requires("system:admin")
def api_providers_delete(pid: str):
    """刪除供應商（自訂→移除 entry；內建→記入 hidden 清單，啟動時跳過）。"""
    from reach_video.config import delete_provider

    try:
        delete_provider(pid)
    except ValueError as exc:
        return jsonify(ok=False, error=str(exc)), 400
    return jsonify(ok=True)


@app.get("/api/routing")
@ws.requires("system:admin")
def api_routing_get():
    return jsonify(routing=load_routing())


@app.put("/api/routing")
@ws.requires("system:admin")
def api_routing_put():
    body = request.get_json(silent=True) or {}
    try:
        routing = save_routing(str(body.get("step", "")), str(body.get("provider", "")), str(body.get("model", "")))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(routing=routing)


@app.put("/api/projects/<pid>/models")
@ws.requires("project:write")
def api_project_models(pid: str):
    """專案層級模型覆寫；provider/model 留空 = 沿用全域設定。"""
    body = request.get_json(silent=True) or {}
    step = str(body.get("step", ""))
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        models = plan.setdefault("models", {})
        if not body.get("provider") and not body.get("model"):
            models.pop(step, None)
        elif valid_choice(step, str(body.get("provider")), str(body.get("model"))):
            models[step] = {"provider": body["provider"], "model": body["model"]}
        else:
            return jsonify(error="模型類型與步驟不符或不可用"), 400
        save_project(plan)
        return jsonify(models=models)


@app.put("/api/config/local")
@ws.requires("system:admin")
def api_config_local():
    """Provider 網址／金鑰：存本機 .env（雲端、地端皆可），即時生效。"""
    from reach_video.config import set_provider_config

    body = request.get_json(silent=True) or {}
    try:
        out = set_provider_config(str(body.get("provider", "")),
                                  str(body.get("base_url", "")),
                                  str(body.get("api_key", "")))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(ok=True, **out)


@app.get("/api/comfy/models")
def api_comfy_models():
    provider = request.args.get("provider", "local-comfy")
    try:
        return jsonify(ok=True, models=providers.comfyui.installed(provider))
    except providers.comfyui.ComfyError as exc:
        return jsonify(ok=False, error=str(exc)[:200]), 502


@app.post("/api/comfy/workflows")
@ws.requires("system:admin")
def api_comfy_import():
    """上傳 ComfyUI「Export (API)」JSON → workflows/comfyui/<id>.json。"""
    import importlib.util

    f = request.files.get("file")
    wid = re.sub(r"[^\w.\-]", "-", (request.form.get("id") or "").strip())[:60]
    kind = request.form.get("kind", "image")
    if not f or not wid or kind not in ("image", "video"):
        return jsonify(error="需要 file、id、kind(image|video)"), 400
    try:
        graph = json.loads(f.read().decode("utf-8"))
        spec_mod = importlib.util.spec_from_file_location("comfy_import", Path(__file__).parent / "scripts" / "comfy_import.py")
        mod = importlib.util.module_from_spec(spec_mod)
        spec_mod.loader.exec_module(mod)
        spec, log = mod.build_spec(graph, wid, kind, request.form.get("note", ""))
    except (ValueError, UnicodeDecodeError) as exc:
        return jsonify(error=str(exc)[:300]), 400
    from reach_video.config import WORKFLOWS_DIR  # 呼叫時取值（測試可指向暫存資料夾，設計 §7c②；編號33）

    out = WORKFLOWS_DIR / "comfyui" / f"{wid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return jsonify(ok=True, id=wid, log=log)


# --------------------------------------------------------------------- voices
@app.get("/api/voices")
@ws.requires("voice:list")
def api_voices():
    data = voices.catalog(refresh=request.args.get("refresh") == "1")
    # 公開端點不洩漏私人克隆音色：僅「已登入者」可見 cloned。fail-closed——DB 未設定或登入態無法驗證時一律剝除。
    # 登入態沿用 gate 已解析的 g.user（gate 內已 try-catch），不得在此二次查詢：
    # PG 暫時不可用時二次查詢會拋例外使公開端點 500（Codex R2 複審 blocker B4）。
    if not getattr(g, "user", None):
        data = {**data, "cloned": []}
    elif not iam_http._dev_anonymous():
        # D29 §6.1：cloned 清單只見本人的克隆（builtin 公開不受限）
        uid = g.user["id"]
        data = {**data, "cloned": [v for v in data.get("cloned") or []
                                   if not voices.is_clone(str(v.get("id") or "")) or voices.clone_owned_by(str(v.get("id") or ""), uid)]}
    resp = jsonify(**data, emotions=voices.EMOTIONS)
    # 快取隔離：登入者回應含 cloned，若上游代理/CDN 依 URL 快取 GET，匿名請求可能直接命中該回應而繞過剝除。
    # no-store 禁止共用快取；Vary: Cookie 讓快取層依身分分桶。
    resp.headers["Cache-Control"] = "private, no-store"
    resp.headers["Vary"] = "Cookie"
    return resp


@app.post("/api/voices/clone")
@ws.requires("voice:clone")
def api_voice_clone():
    f = request.files.get("file")
    if not f:
        return jsonify(error="請選擇音檔（10 秒～5 分鐘，mp3/m4a/wav）"), 400
    data = f.read()
    if len(data) > 20 * 1024 * 1024:
        return jsonify(error="音檔超過 20MB"), 400
    try:
        res = voices.clone(data, f.filename or "voice.mp3", str(request.form.get("voice_id") or "").strip(),
                           str(request.form.get("preview_text") or ""),
                           created_by=g.user["id"] if g.get("user") else None)  # D29
    except voices.VoiceError as exc:
        # M4：額度不足 → 402 + 明確訊息（不再混進一般 400 錯誤）
        payload = svc_quota.error_payload(exc, "minimax", str(request.form.get("model") or "speech-2.5-hd-preview"))
        if payload is not None:
            return jsonify(payload), svc_quota.HTTP_STATUS[payload["code"]]
        return jsonify(error=str(exc)), 400
    return jsonify(ok=True, **res)


def _voice_guard(plan: dict) -> None:
    """D29 §6.1：plan 綁定的克隆音色僅建立者本人可用——他人 → 404（不得借用）。

    編號51 fail-closed：非 dev anon 而登入態無法驗證 → 404，不得放行。
    克隆判定（編號50）由 voices.is_clone 涵蓋本地索引＋目錄 cloned。
    """
    if iam_http._dev_anonymous():
        return
    if not g.get("user"):
        raise ws.not_found()
    uid = g.user["id"]
    for r in (plan.get("voices") or {}).get("roles") or []:
        if not isinstance(r, dict):
            continue
        vid = str(r.get("voice_id") or "")
        if vid and voices.is_clone(vid) and not voices.clone_owned_by(vid, uid):
            raise ws.not_found()


@app.get("/api/projects/<pid>/voices")
@ws.requires("project:read")
def api_project_voices(pid: str):
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    return jsonify(roles=voices.roles(plan))


@app.put("/api/projects/<pid>/voices")
@ws.requires("project:write")
def api_project_voices_put(pid: str):
    body = request.get_json(silent=True) or {}
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        roles = [r for r in (voices.clean_role(x) for x in (body.get("roles") or [])[:30] if isinstance(x, dict)) if r]
        seen, uniq = set(), []
        for r in roles:
            if r["id"] not in seen:
                seen.add(r["id"]); uniq.append(r)
        _voice_guard({"voices": {"roles": uniq}})  # D29：他人克隆音色 → 404
        plan["voices"] = {"roles": uniq}
        save_project(plan)
        return jsonify(roles=uniq)


@app.post("/api/projects/<pid>/voices/preview")
@ws.requires("project:write")
def api_project_voice_preview(pid: str):
    body = request.get_json(silent=True) or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    role = voices.clean_role(body.get("role") or {}) or voices.clean_role({"id": "narrator"})
    _voice_guard({"voices": {"roles": [role]}})  # D29：他人克隆 → 404（編號50/51：含遠端克隆判定）
    text = str(body.get("text") or "").strip()[:200] or f"你好，我是{role['name']}。這是我在這部片裡的聲音。"
    prov, model = resolve("tts", plan)
    try:
        name = _tts_cached(pid, prov, model, text, role)
    except ProviderError as exc:
        return jsonify(error=str(exc)[:300]), 502
    return jsonify(url=f"/media/{pid}/{name}")


AUDIO_PLAN_PROMPT = """你是影片的聲音導演。依劇本與每段畫面，決定「角色聲音表」與「每段台詞／口白」。
只輸出 JSON（不要其他文字）：
{"roles":[{"id":"英文小寫id","name":"中文角色名","desc":"年齡性別個性","voice_id":"從音色清單挑","speed":1.0,"emotion":"","reason":"為何選這個音色"}],
 "clips":[{"node_id":"N3","orig":"keep|duck|mute","lines":[{"role":"角色id","text":"台詞"}]}]}
規則：
1. 一定要有 id 為 narrator 的旁白角色；主角、配角各一個 id。同一角色整部片只用一個音色，音色需符合年齡、性別、個性。
2. voice_id 只能從【音色清單】中挑；標記「鎖定」的角色維持原音色不要改。
3. 台詞要符合劇本與該段畫面，中文約每秒 4 字，總長不可超過該段秒數減 0.5 秒；不需要台詞的段落 lines 給空陣列。
4. 有台詞或口白的段落 orig 用 duck（原聲壓低）；畫面原聲是重點（環境音、音樂）時用 keep；原聲雜亂時用 mute。
5. emotion 只能是：""、neutral、happy、sad、angry、fearful、disgusted、surprised。"""


@app.post("/api/projects/<pid>/canvas/<nid>/audio-plan")
@ws.requires("project:write")
def api_audio_plan(pid: str, nid: str):
    """AI 依劇本＋場景：配角色音色、寫每段台詞／口白，寫回專案聲音表與合成節點。"""
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    _voice_guard(plan)  # D29：專案綁他人的克隆音色 → 404
    canvas = plan.get("canvas") or {}
    node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid and n["kind"] == "compose"), None)
    if not node:
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    clips = _compose_clips(canvas, node)
    if not clips:
        return jsonify(error="請先把影片節點連到合成節點"), 400
    seg = []
    for c in clips:
        n = c["node"]
        f = (n.get("output") or {}).get("file") or ""
        dur = _ffprobe(media_dir(pid) / f)[0] if f and (media_dir(pid) / f).is_file() else float((n.get("params") or {}).get("duration") or 5)
        dur = max(0.5, dur - c["cut_in"] - c["cut_out"])
        seg.append({"node_id": n["id"], "title": n.get("title"), "seconds": round(dur, 1), "畫面": (n.get("prompt") or "")[:600]})
    sessions = ((plan.get("workbench") or {}).get("sessions") or {}).values()
    script = next((x.get("script") for x in sessions if x.get("script")), "") or json.dumps(plan.get("script") or {}, ensure_ascii=False)
    cat = voices.catalog()
    vlist = "\n".join(f"- {v['id']}：{v['name']} {v['desc']}"[:120] for v in cat["builtin"][:80])
    vlist += "".join(f"\n- {v['id']}：（克隆音色）{v['desc']}"[:120] for v in cat["cloned"][:30])
    current = voices.roles(plan)
    locked = [r for r in current if r.get("locked")]
    user = (f"【劇本】\n{script[:8000]}\n\n【專案】{plan.get('title')}；角色設定：{json.dumps(plan.get('cast') or [], ensure_ascii=False)[:1500]}\n\n"
            f"【鎖定角色】{json.dumps([{k: r[k] for k in ('id', 'name', 'voice_id')} for r in locked], ensure_ascii=False)}\n\n"
            f"【音色清單】\n{vlist}\n\n【段落】\n{json.dumps(seg, ensure_ascii=False)}")
    prov, model = resolve("script", plan)
    try:
        raw = providers.chat(prov, model, [{"role": "system", "content": AUDIO_PLAN_PROMPT}, {"role": "user", "content": user}],
                             max_tokens=3000, timeout=180)
    except ProviderError as exc:
        return jsonify(error=str(exc)[:300]), 502
    data = _wb_json(raw) or {}
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        _voice_guard(plan)  # D29：專案綁他人的克隆音色 → 404
        canvas = plan.get("canvas") or {}
        node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid and n["kind"] == "compose"), None)
        if not node:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        clips = _compose_clips(canvas, node)
        valid_ids = {v["id"] for v in cat["builtin"] + cat["cloned"]}
        current = voices.roles(plan)
        roles = {r["id"]: r for r in current}
        for x in data.get("roles") or []:
            r = voices.clean_role(x if isinstance(x, dict) else {})
            if not r:
                continue
            old = roles.get(r["id"])
            if old and old.get("locked"):
                continue
            if r["voice_id"] not in valid_ids and cat["source"] == "api":
                r["voice_id"] = (old or {}).get("voice_id") or voices.DEFAULT_ROLE["voice_id"]
            roles[r["id"]] = r
        if "narrator" not in roles:
            roles["narrator"] = voices.roles({})[0]
        plan["voices"] = {"roles": list(roles.values())}
        by_node = {x.get("node_id"): x for x in data.get("clips") or [] if isinstance(x, dict)}
        pc = node.setdefault("params", {}).setdefault("clips", [])
        for c in clips:
            x = by_node.get(c["node"]["id"]) or {}
            ent = next((e for e in pc if e["id"] == c["node"]["id"]), None)
            if ent is None:
                ent = {"id": c["node"]["id"], "on": True, "cut_in": 0.0, "cut_out": 0.0}
                pc.append(ent)
            ent["lines"] = [{"role": ln.get("role") if ln.get("role") in roles else "narrator", "text": str(ln.get("text") or "")[:500]}
                            for ln in (x.get("lines") or []) if isinstance(ln, dict) and ln.get("text")][:20]
            ent["orig"] = x.get("orig") if x.get("orig") in ("keep", "duck", "mute") else ("duck" if ent["lines"] else "keep")
        save_project(plan)
        return jsonify(roles=plan["voices"]["roles"], node=node)


@app.post("/api/config/test")
@ws.requires("system:admin")
def api_config_test():
    body = request.get_json(silent=True) or {}
    provider = body.get("provider")
    if provider not in PROVIDERS:  # 單一來源：provider 註冊表（含自訂），不再維護寫死清單
        return jsonify(error="unknown provider"), 400
    out = providers.probe(provider)
    # M4：試探結果屬額度不足／未開通 → 回寫 model_status（帶發生時間），供 Model Center 顯示；
    # 試探成功（儲值後）→ 只解除「該 provider 這支模型」的 quota 紀錄，不做背景定時試探（裁決 Q3）。
    from reach_video.config import clear_quota, mark_model

    known = {m.get("id") for m in PROVIDERS[provider]["models"]}
    model_id = str(out.get("model") or "") if not out.get("ok") else ""
    model_id = model_id if model_id in known else ""
    kind = None
    cleared = False
    if out.get("ok"):
        rec = _model_status_rec(provider, model_id) if model_id else None
        if model_id and rec and rec.get("status") == "quota":
            cleared = bool(clear_quota(provider, model_id, by="probe"))
    elif out.get("error"):
        kind = svc_quota.classify_message(str(out["error"]))
        if kind in (svc_quota.QUOTA_EXHAUSTED, svc_quota.NOT_PROVISIONED) and model_id:
            mark_model(provider, model_id, "quota",
                       note=svc_quota.user_message(kind, provider, model_id)[:100],
                       kind=kind, raw=str(out["error"])[:120])
    return jsonify({**out, "quota_kind": kind, "cleared": cleared})


@app.post("/api/models/<pid>/<mid>/quota-clear")
@ws.requires("system:admin")
def api_model_quota_clear(pid: str, mid: str):
    """M4：手動解除額度狀態（Model Center「清除」；2026-12-09 社長裁示：影響全站
    所有使用者看到的模型狀態 → 比照 POST /api/providers 收 system:admin）。"""
    if pid not in PROVIDERS:
        return jsonify(error="unknown provider", code="not_found"), 404
    if not any(m.get("id") == mid for m in PROVIDERS[pid]["models"]):
        return jsonify(error="unknown model", code="not_found"), 404
    from reach_video.config import clear_quota

    rec = clear_quota(pid, mid, by="manual")
    if rec is None:
        return jsonify(error="此模型沒有額度紀錄", code="not_found"), 404
    return jsonify(ok=True, provider=pid, model=mid, quota_at=rec.get("cleared_at"))


@app.get("/api/settings/quota-codes")
@ws.requires("page", token_scopes=("model:read",))
def api_quota_codes():
    """M4：額度錯誤碼對照表（Q2：無官方文件 → 可設定；data/quota_codes.json 覆寫預設）。"""
    from reach_video.config import quota_codes

    return jsonify(quota_codes())


def _visible_wids() -> set[str] | None:
    """本人可見 workspace 集合（不透明字串，§2.1）；None = 不過濾（dev anon）。

    M2a r1 P1：Bearer 帶 workspace_allowlist 時取交集（MCP_SERVER.md §5.1——清單型
    API 也必須以同一交集過濾；交集為空集＝什麼都不回，不得回退成員全集）。"""
    if iam_http._dev_anonymous() or not g.get("user"):
        return None
    wids = set(ws._roles_of(g.user["id"]).keys())
    principal = g.get("principal")
    if principal is not None and principal.workspace_allowlist is not None:
        wids &= principal.workspace_allowlist
    return wids


def _personal_wid() -> str | None:
    if not g.get("user"):
        return None
    me = ws.personal_workspace(g.user["id"])
    return me["id"] if me else None


def _s2_audit(action: str, target: str, detail: dict | None = None) -> None:
    """S2 稽核（project_delete/job_cancel 等，設計 §5 audit-first）。

    復用 reach_video.iam.service.audit 於交易內寫入（state 沿用欄位預設 'done'，
    直接記為已完成事件）；dev anon／無使用者 → 靜默略過（S1 行為）。DB 失敗時上拋，
    由呼叫端 fail-closed 中止操作（F1：不再 except: pass 吞掉）。"""
    if iam_http._dev_anonymous() or not g.get("user"):
        return
    from reach_video.iam import db as iam_db
    from reach_video.iam import service as iam_service

    with iam_db.tx() as cur:
        iam_service.audit(cur, action, g.user["id"], target,
                          request.remote_addr or "", detail or {})


# --------------------------------------------------------------------- projects
@app.get("/api/projects")
@ws.requires("project:list", token_scopes=("project:read",))
def api_projects():
    # START-01 P2-1：每筆專案附 lifecycle（後端唯讀推導；匿名與 PAT 無 job:read 的分支
    # 只回狀態字串，不含任何 job 內容）。job 檔讀取僅為推導，不隨回應外洩。
    latest_script = _latest_script_job_states()
    # PUB-01：匿名（已登入牆放行的唯讀）只列 public 專案、不附 jobs（jobs 內含
    # created_by 等內部欄位）；?workspace_id 篩選對匿名無意義，忽略不放大可見範圍。
    if not iam_http._dev_anonymous() and not g.get("user"):
        projects = [p for p in list_projects()
                    if p.get("workspace_id") and project_visibility(p) == "public"]
        for p in projects:
            p["role"] = None
            p["lifecycle"] = _project_lifecycle(p, latest_script.get(p.get("id")))
        return jsonify(projects=projects, jobs=[])
    wids = _visible_wids()
    # D46 P2-3（Codex r1）：?workspace_id 篩選——指定本人所屬 workspace 才縮限；
    # 非成員或不存在 → 404（不得回 200 空集合）。dev anon（wids None）照套縮限。
    wid_filter = request.args.get("workspace_id")
    if wid_filter:
        if wids is not None and wid_filter not in wids:
            raise ws.not_found()
        wids = {wid_filter}
    projects = list_projects()
    # r2 AUTH-05：Bearer 未宣告 job:read → 回應不含 jobs 內容（PAT scope 限縮；session 照舊）
    principal = g.get("principal")
    include_jobs = principal is None or "job:read" in (principal.scopes or frozenset())
    if wids is not None:
        # §3：先過濾可見性、後排序截斷；未標記（遷移前）專案在 DB 模式一律不可見（fail-closed）
        # PUB-01：其他工作區的 public 專案一併可見（唯讀；role=None 供前端標示）
        # r1 P1：public 過濾不得繞過 PAT workspace_allowlist（與 _ws_enforce 單筆讀取
        # 同語意：allowlist 外的 public 專案——列表不列、單筆 404）。
        allow = principal.workspace_allowlist if principal is not None else None
        projects = [p for p in projects
                    if p.get("workspace_id") in wids
                    or (project_visibility(p) == "public"
                        and (allow is None or p.get("workspace_id") in allow))]
        jobs = list_jobs(predicate=lambda j: _project_ws_ok(j.get("project_id"), wids)) if include_jobs else []
        # PUB-01：附請求者對各專案工作區的角色（非成員 public → None＝唯讀標示）
        if g.get("user"):
            roles = ws._roles_of(g.user["id"])
            for p in projects:
                p["role"] = roles.get(p.get("workspace_id"))
    else:
        jobs = list_jobs() if include_jobs else []
    # START-01 P2-1：lifecycle 字串（PAT 無 job:read 也回——只有狀態，無 job 內容）
    for p in projects:
        p["lifecycle"] = _project_lifecycle(p, latest_script.get(p.get("id")))
    return jsonify(projects=projects, jobs=jobs)


def _project_ws_ok(pid, wids: set) -> bool:
    if not isinstance(pid, str):
        return False
    try:
        return _project_ws(pid) in wids  # 唯讀載入（不觸發惰性遷移落盤，§3）
    except ws.AuthzError:
        return False


@app.delete("/api/projects/<pid>")
@ws.requires("project:delete")
def api_project_delete(pid: str):
    """§4 新契約：hard delete（不可復原）——鎖內刪專案檔、全部 job 檔、media 目錄。"""
    from reach_video.store import JOBS

    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("delete", plan)  # 編號20：鎖內重讀後重驗（§3.1）
        # F1/§5 audit-first：刪除前先寫稽核；DB 失敗 → 上拋、整體中止，不動專案檔
        _s2_audit("project_delete", pid, {"project_id": pid})
        for jf in JOBS.glob("*.json"):
            try:
                if json.loads(jf.read_text(encoding="utf-8")).get("project_id") == pid:
                    jf.unlink(missing_ok=True)
            except (OSError, ValueError):
                continue
        shutil.rmtree(media_dir(pid), ignore_errors=True)
        (PROJECTS / f"{pid}.json").unlink(missing_ok=True)
    return jsonify(ok=True)


@app.post("/api/projects/<pid>/jobs/<jid>/cancel")
@ws.requires("project:write")
def api_job_cancel(pid: str, jid: str):
    """§4 新契約：僅發起者可取消（owner 亦不可取消他人 job）；未開始→cancelled、執行中→cancelling。"""
    with project_lock(pid):
        try:
            job = load_job(jid)
        except (FileNotFoundError, ValueError):
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        if job.get("project_id") != pid:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        try:
            _ws_reverify("write", load_project(pid))  # 編號13：鎖內重讀專案並重驗（§3.1）
        except (FileNotFoundError, ValueError):
            raise ws.not_found()  # 專案已刪 → job 一併視為不存在（§10 T4）
        if job.get("created_by") != (g.user["id"] if g.get("user") else None):
            return jsonify(error="僅發起者可取消"), 403
        state = job.get("state")
        if state in ("succeeded", "error", "failed", "done", "cancelled"):  # P0／R-06b：終態一律不可取消
            return jsonify(error="job_finished"), 409
        job["state"] = "cancelled" if state == "queued" else "cancelling"
        from reach_video.store import _atomic_write, JOBS

        # F1/§5 audit-first：寫回前先寫稽核；DB 失敗 → 上拋、整體中止、不寫回
        _s2_audit("job_cancel", jid, {"project_id": pid})
        _atomic_write(JOBS / f"{jid}.json", job)
    return jsonify(job=job)


def _job_terminal_guard(jid: str, known: dict | None = None) -> dict | None:
    """§4 worker 終態協定（polling 側）：已 cancelled／cancelling 或 job 檔已隨專案刪除
    → 不再推進（不向 Provider 輪詢、不回寫、不重建）；回傳應回覆的 job，None = 未終結。

    編號17：load_job 失敗（hard delete）視為已終結——以最後已知狀態回覆，不重建；
    cancelling→cancelled 的落盤改在 project_lock 內重讀後寫（§3.1）。"""
    try:
        fresh = load_job(jid)
    except (FileNotFoundError, ValueError):
        return known
    if fresh.get("state") in ("cancelled", "cancelling"):
        if fresh.get("state") == "cancelling":
            try:
                with project_lock(fresh.get("project_id")):
                    latest = load_job(jid)
                    if latest.get("state") == "cancelling":
                        latest["state"] = "cancelled"
                        save_job(latest)
                        fresh = latest
            except (FileNotFoundError, ValueError):
                pass
        return fresh
    return None


def _job_apply(jid: str, known: dict, updates: dict) -> dict:
    """§4 終態守衛（polling 寫回，編號18）：鎖內重讀 job 檔；檔案已隨 hard delete 消失
    或已進終態（取消）→ 丟棄 updates、不重建不覆寫，回傳最後已知狀態。"""
    try:
        with project_lock(known.get("project_id")):  # F3：終態判定與寫回一併放鎖內
            fresh = load_job(jid)
            if fresh.get("state") not in ("queued", "running"):
                return fresh  # 已進終態 → 丟棄 updates、不覆寫
            fresh.update(updates)
            save_job(fresh)
            if fresh.get("state") in ("error", "failed"):
                _shot_job_failed(fresh)
            return fresh
    except (FileNotFoundError, ValueError):
        return known


def _all_indexof(s: str, ch: str) -> list[int]:
    out, i = [], s.find(ch)
    while i >= 0:
        out.append(i)
        i = s.find(ch, i + 1)
    return out


def _llm_json(text: str):
    """解析 LLM 回應的 JSON（LLM-JSON-TOLERANT）。

    實測部分模型（custom JEV-27B-VL、火山 doubao 深度思考關不掉的版本）會在
    JSON 前面自言自語（推理文字／前導句），甚至用 ```json 圍籬包住。
    原本 json.loads 直接炸「Expecting value: line 1 column 1 (char 0)」，
    使用者看不懂。這裡依序嘗試：圍籬剝除 → 直接解析 → 抓第一個 { 或 [ 起解析。
    都失敗就 raise ValueError，訊息帶回應前 80 字方便判讀。
    """
    clean = re.sub(r"```(?:json)?|```", "", text or "").strip()
    try:
        return json.loads(clean)
    except ValueError:
        pass
    # 自言自語前綴：逐候選起點解析。前綴文字本身可能含 { 符號（find 只給第一個），
    # 所以枚舉所有 { 與 [ 的出現位置，任一起點能完整解析到尾即採用。
    opens = sorted(ix for ch in "{[" for ix in _all_indexof(clean, ch))
    for i in opens:
        try:
            return json.loads(clean[i:])
        except ValueError:
            continue
    snippet = (clean or "(空回應)")[:80]
    raise ValueError(f"回應不是有效 JSON（前 80 字：{snippet}）")


def explain_failure(raw: str, provider: str = "") -> str:
    """把底層例外文字轉成看得懂的失敗原因（保留原文於括號，方便除錯）。舊資料顯示時也套用。"""
    msg = str(raw or "").strip()
    prov = provider or ""
    if "（原始訊息：" in msg or msg.startswith("系統設定找不到"):
        return msg[:400]  # 已轉換過 → 冪等
    m = re.fullmatch(r"\[?([\w.-]+)?\]?\s*'([\w.-]+)'", msg) or re.fullmatch(r"'([\w.-]+)'", msg)
    if m:  # KeyError repr，例如 'local-h3'
        key = m.group(m.lastindex)
        return f"系統設定找不到「{key}」（未知的影片來源或缺少設定，請檢查 config／.env 後重送）"
    # R2/S5：金鑰無效／未授權——各家雲端措辭不一（aliyun「Invalid API-key provided」、
    # minimax/volcano「Unauthorized」「invalid_api_key」「Incorrect API key」、HTTP 401），
    # 通用一條（不分大小寫），圖片／影片／劇本 job 共用；原文保留供除錯。
    # ScriptExpandError 先包過一層「LLM 產生劇本失敗：…」——金鑰規則比對與引用時剝掉，
    # 讓「原始訊息」貼近 Provider 原文；其餘規則與未命中的 passthrough 維持原訊息。
    key_raw = msg
    for _pfx in ("LLM 產生劇本失敗：", "LLM 產生創作提案失敗："):  # NOVICE-01：提案失敗同規則剝前綴
        if msg.startswith(_pfx):
            key_raw = msg[len(_pfx):]
            break
    if re.search(r"invalid[\s_-]*api[\s_-]*key|incorrect[\s_-]*api[\s_-]*key|unauthorized|401", key_raw, re.I):
        return (f"{prov or '服務'} API Key 無效或未授權，"
                f"請到『API 與網址』（/api-page）檢查金鑰（原始訊息：{key_raw[:160]}）")
    rules = [
        ("sensitive information", f"{prov or '模型'} 內容審核未通過：描述可能含敏感或不雅字詞（例如粗俗俚語、暴力、性暗示），請改用中性描述後重試"),
        ("sensitive content", f"{prov or '模型'} 內容審核未通過：描述可能含敏感或不雅字詞，請改用中性描述後重試"),
        ("content policy", f"{prov or '模型'} 內容審核未通過：描述違反平台內容政策，請改寫後重試"),
        ("ReadTimeout", f"{prov or '服務'} 在時限內沒有回應（逾時）。遠端可能仍在生成，請稍後確認 GPU 狀態再重送，避免重複佔用"),
        ("ConnectTimeout", f"連不上 {prov or '服務'}（連線逾時）：主機可能關機、斷網或埠號錯誤"),
        ("ConnectionError", f"連不上 {prov or '服務'}：主機未開機、服務未啟動或網路不通"),
        ("engine busy", f"{prov or '地端'} GPU 正在處理其他生成（單 GPU 一次一個），請等前一個完成後再送"),
        ("服務重啟", "伺服器重新啟動，地端生成被中斷，請重新生成"),
        ("insufficient", "雲端額度不足，請儲值或改用其他來源"),
        ("額度", "雲端額度不足，請儲值或改用其他來源"),
        ("403", f"{prov or '服務'} 拒絕存取（403），請檢查權限或額度"),
        ("429", f"{prov or '服務'} 請求過於頻繁（429），請稍後再試"),
        ("沒有 URL", f"{prov or '服務'} 回報成功但沒有提供影片網址"),
    ]
    for needle, text in rules:
        if needle in msg:
            return f"{text}（原始訊息：{msg[:160]}）"
    return msg[:300] or "未知原因（服務沒有回傳錯誤訊息）"


def _shot_job_failed(job: dict) -> None:
    """影片任務失敗 → 分鏡退回 image_ready 並記下原因（否則卡在 video_queued，無法重送／合成）。
    須在 project_lock 內呼叫；只處理仍指向這個 job 的分鏡。"""
    sid, pid = job.get("shot_id"), job.get("project_id")
    if not sid or not pid or job.get("node_id"):
        return
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return
    shot = next((x for x in plan.get("shots") or [] if x["id"] == sid), None)
    if not shot or shot.get("video_job") != job.get("id") or shot.get("status") != "video_queued":
        return
    shot["status"] = "image_ready" if shot.get("image") else "planned"
    shot["video_error"] = explain_failure(job.get("message") or job.get("state"), job.get("provider", ""))[:400]
    shot["video_error_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    shot["video_error_provider"] = job.get("provider")
    shot["video_error_job"] = job.get("id")
    save_project(plan)


def _ai_title(idea: str) -> str:
    """用劇本模型為一段描述取片名（4–12 字）。抓核心意象與氛圍、不照抄原句。
    任何失敗／不合格輸出 → 回 ""（呼叫端退回截句）。測試環境預設不呼叫付費模型。"""
    import os

    if os.environ.get("PYTEST_CURRENT_TEST") and os.environ.get("REACH_AI_TITLE") != "1":
        return ""
    if os.environ.get("REACH_AI_TITLE") == "0":
        return ""
    prompt = ("請依下面這段描述，取一個繁體中文片名。\n"
              "要求：4 到 12 個字；抓住核心意象與氛圍（例如場景、情緒、懸念），不要照抄或截取原句；"
              "不要標點、引號、書名號或解釋。只輸出片名本身。\n\n描述：" + idea[:500])
    try:
        provider, model = resolve("script", None, {})
        out = providers.chat(provider, model, [{"role": "user", "content": prompt}], max_tokens=40, timeout=15)
    except Exception:  # noqa: BLE001 — 命名失敗不影響建專案
        return ""
    line = next((ln for ln in str(out or "").splitlines() if ln.strip()), "")
    line = re.sub(r"^(片名|標題)\s*[:：]\s*", "", line.strip())
    title = re.sub(r"[「」『』《》〈〉\"'“”‘’。，、！？!?,.:：;；\s]", "", line)
    if not (2 <= len(title) <= 14) or "{" in line:
        return ""
    return title


def _auto_title(idea: str, limit: int = 16) -> str:
    """暫定標題：取第一個完整句段（遇標點即止），過長才截斷並加「…」，不在詞中間硬切。"""
    text = re.sub(r"\s+", " ", idea).strip()
    first = re.split(r"[，。！？；、,.!?;\n]", text, maxsplit=1)[0].strip() or text
    return first if len(first) <= limit else first[:limit].rstrip() + "…"


IDEM_OP_CREATE = "project:create"  # START-01 P0：建立專案的冪等 operation 名稱


def _create_request_sha(body: dict, idea: str, duration: float) -> str:
    """START-01 P0-2：正規化 body 的 sha256——只取建立端點實際消費的欄位，排序後雜湊。
    endpoint 與測試共用，避免兩處正規化漂移。"""
    return hashlib.sha256(json.dumps({
        "idea": idea, "duration": duration,
        "duration_auto": str(body.get("duration", "")).strip().lower() == "auto",
        "title": str(body.get("title", "")).strip(),
        "style": str(body.get("style", "電影感寫實")).strip() or "電影感寫實",
        "ratio": str(body.get("ratio", "16:9")),
        "character": str(body.get("character", "")).strip(),
        "location": str(body.get("location", "")).strip(),
        "creation_source": str(body.get("creation_source") or "").strip(),
        "workspace_id": body.get("workspace_id"),
        "auto_proposal": bool(body.get("auto_proposal")),
    }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _create_pending_timeout() -> float:
    """START-01 F1（R1）：建立專案 pending 的接手時限（秒）。預設 60；env
    REACH_IDEM_CREATE_PENDING_SECONDS 可設定（<=0 = 立即允許接手；非法值回 60）。
    超過時限的 pending 視為建立程序已崩潰，同鍵重送可接手重做，不再卡 24 小時。"""
    import os
    raw = (os.environ.get("REACH_IDEM_CREATE_PENDING_SECONDS") or "").strip()
    if not raw:
        return 60.0
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 60.0


def _project_lifecycle(summary: dict, latest_script_state: str | None) -> str:
    """START-01 P2-1：專案生命週期（唯讀推導，不寫檔；/api/projects 每筆附 lifecycle 字串）。

    輸入為 list_projects 的摘要投影（script_expanded／has_film 布林，不帶內容）。
    - preparing：最新 script job queued（已建立、等 worker 接手）
    - scripting：最新 script job running
    - failed：最新 script job error/failed 且還沒有展開出的劇本分鏡（script_expanded=False；
      註：make_plan 一定先給 4 鏡「模板分鏡」，故以 script 展開與否判定，而非 shots 是否為空）
    - done：有分鏡且已合成影片（has_film）
    - awaiting：其餘（含新舊專案無 job、無分鏡、成功展開但未合成）
    """
    state = latest_script_state
    if state == "queued":
        return "preparing"
    if state == "running":
        return "scripting"
    if state in ("error", "failed") and not summary.get("script_expanded"):
        return "failed"
    if summary.get("shots") and summary.get("has_film"):
        return "done"
    return "awaiting"


def _latest_script_job_states() -> dict[str, str]:
    """pid → 該專案最新一筆 script job 的 state（list_jobs 以 mtime 新→舊，取首見）。

    START-01 S2（R1）：limit=None 全掃——預設 limit=30 會讓第 31 筆起的較舊失敗專案
    誤顯 awaiting。代價是 /api/projects 每次讀全部 job 檔（本機 JSON，量級見回報）。"""
    latest: dict[str, str] = {}
    # NOVICE-01：proposal job 同樣影響生命週期（queued→preparing、running→scripting、
    # 失敗且尚無劇本→failed）；取 script／proposal 中最新一筆。
    for j in list_jobs(predicate=lambda j: j.get("kind") in ("script", "proposal"), limit=None):
        pid = j.get("project_id")
        if pid and pid not in latest:
            latest[pid] = j.get("state")
    return latest


@app.post("/api/projects")
@ws.requires("project:create")
def api_project_create():
    # 登入後原地重送的身分比對（D23，關閉 Codex S1.1 r7 finding 的跨分頁登入競態）：
    # 重送請求帶 X-Expected-User；與目前 session 使用者不符（含空值／非數字）→ 409、
    # 不建立任何東西。沒帶 header → 行為不變。CSRF 維持 _csrf_ok（X-Requested-With），
    # 本 header 不放寬任何檢查、不新增儲存。
    expected = request.headers.get("X-Expected-User")
    if expected is not None:
        current_uid = str(g.user["id"]) if g.user and g.user.get("id") is not None else None
        if current_uid is None or expected != current_uid:
            return jsonify(error="identity_changed"), 409
    body = request.get_json(silent=True) or {}
    idea = str(body.get("idea", "")).strip()
    if not idea:
        return jsonify(error="請輸入一句話故事"), 400
    # NOVICE-01：duration="auto"（智慧片長）→ 先用 30 秒暫定，提案完成後由提案值取代；
    # 使用者指定秒數則沿用。duration_auto 記在 plan，採用提案時轉為確定值。
    raw_duration = body.get("duration", 24)
    duration_auto = isinstance(raw_duration, str) and raw_duration.strip().lower() == "auto"
    if duration_auto:
        duration = 30.0
    else:
        try:
            duration = float(raw_duration or 24)
        except (TypeError, ValueError):
            return jsonify(error="duration 必須是數字"), 400
    duration = max(6.0, min(180.0, duration))
    # START-01 P0-2：Idempotency-Key 冪等（缺少時行為不變）。principal＝目前使用者 id；
    # request_sha256＝正規化 body 的 sha256（只取本端點實際消費的欄位，排序後雜湊）。
    # 400 類驗證錯誤在上面的 claim 之前擋下，不消耗鍵。
    idem_key = (request.headers.get("Idempotency-Key") or "").strip()
    if len(idem_key) > 200:
        return jsonify(error="Idempotency-Key 過長（上限 200 字元）"), 400
    principal = str(g.user["id"]) if g.get("user") else "anonymous"
    user_title = str(body.get("title", "")).strip()
    # START-01 P0-1：建立時不再同步呼叫 LLM 命名——一律截句暫定標題（_auto_title）、
    # title_auto=True、title_source="cut"；AI 命名維持在劇本展開時（社長裁示 2026-12-10）。
    # NOVICE-01：style="auto"（智慧風格）→ 由提案決定；顯示暫以「智慧」標示，
    # 提案完成／採用後寫入實際風格（劇本 prompt 不會用到「智慧」字樣，見 _run_script_expand）。
    raw_style = str(body.get("style", "")).strip() or "電影感寫實"
    style_auto = raw_style == "auto"
    plan = pipeline.make_plan(
        title=user_title or _auto_title(idea),
        idea=idea,
        style="智慧" if style_auto else raw_style,
        duration=duration,
        ratio=str(body.get("ratio", "16:9")),
        character=str(body.get("character", "")).strip(),
        location=str(body.get("location", "")).strip(),
    )
    plan["title_source"] = "user" if user_title else "cut"
    if not user_title:
        plan["title_auto"] = True  # 截句暫定標題：劇本展開時再由 AI 依內容命名（使用者自訂標題不動）
    plan["style_auto"] = style_auto
    plan["duration_auto"] = duration_auto
    source = str(body.get("creation_source") or "").strip()
    if source in CREATION_SOURCES:
        plan["creation_source"] = source
    # S2 §2.2 初建 ownership：S2a 預設落建立者 personal；body 帶 workspace_id（team）時
    # 需對該 workspace 有 write 角色（非成員 404／viewer 403）。
    # START-01 F1（R1）：整段 workspace 判定／授權移到 claim 之前——原本 claim 之後的
    # 三個出口（authorize 403/404、workspace_id 無效 400、個人工作區尚未建立 409）不會
    # 呼叫 fail()，鍵會卡在 pending 24 小時；移到前面後這些出口不再消耗鍵。
    twid = body.get("workspace_id")
    if _visible_wids() is not None:
        if isinstance(twid, str) and re.fullmatch(r"w_[0-9a-f]{10}", twid):
            # §2.2：body 指定 team workspace → 須對該 workspace 有 write（非成員 404／viewer 403）
            ws.authorize("write", twid)
            plan["workspace_id"] = twid
        elif twid is not None:
            # 編號28：嚴格格式（排除 bool／"5"／亂值），不靜默回退 personal
            return jsonify(error="workspace_id 無效"), 400
        else:
            me = _personal_wid()
            if me is None:
                return jsonify(error="個人工作區尚未建立"), 409
            plan["workspace_id"] = me
    # START-01 P0-2＋F1（R1）：Idempotency-Key 冪等（缺少時行為不變）。claim 在所有
    # 驗證／授權之後、save_project 之前；reserved pid＝本次 plan id——崩潰接手（TAKEOVER）
    # 時先看該 pid 是否已落盤，避免重建出第二個專案。pending 接手時限預設 60 秒
    # （env REACH_IDEM_CREATE_PENDING_SECONDS 可設定），不再等 24 小時 TTL。
    if idem_key:
        request_sha = _create_request_sha(body, idea, duration)
        status, rec = svc_idem.claim(principal, IDEM_OP_CREATE, idem_key, request_sha,
                                     {"pid": plan["id"]}, pending_timeout=_create_pending_timeout())
        if status == svc_idem.DONE:  # 同鍵同內容 → 回第一次結果，不再建第二個專案
            result = (rec or {}).get("result_ref") or {}
            if result.get("plan"):
                return jsonify(**result)
            return jsonify(error="建立紀錄不完整，請換一組 Idempotency-Key 重送", code="idempotency_conflict"), 409
        if status == svc_idem.CONFLICT:  # 同鍵不同內容
            return jsonify(error="同一 Idempotency-Key 已用於不同內容", code="idempotency_conflict"), 409
        if status == svc_idem.IN_PROGRESS:  # 另一個請求正在建立 → 409 可重試
            try:
                wait_s = max(1, min(5, int(float((rec or {}).get("expires_at") or 0) - time.time())))
            except (TypeError, ValueError):
                wait_s = 2
            return jsonify(error="專案建立進行中，請稍候重試", code="idempotency_pending", retry_after=wait_s), 409
        if status == svc_idem.TAKEOVER:
            # 崩潰接手：該鍵預留的 pid 已落盤 → 視同完成，回既有專案（不重建第二個）
            rpid = ((rec or {}).get("reserved_ids") or {}).get("pid")
            if rpid:
                try:
                    done_plan = load_project(rpid)
                except (FileNotFoundError, ValueError):
                    done_plan = None
                if done_plan is not None:
                    result = {"plan": done_plan}
                    svc_idem.complete(principal, IDEM_OP_CREATE, idem_key, result)
                    return jsonify(**result)
                plan["id"] = rpid  # 未落盤 → 沿用預留 id 重做（不產生新 id）
    try:
        save_project(plan, create=True)  # §2.2 入口：首次建立
        # START-01 P1-4：auto_script=true → 建立後在同一請求排入背景 script job，回
        # {plan, job}。冪等重送（DONE 分支）直接回第一次的 plan 與 job，不再排第二個。
        if body.get("auto_proposal"):
            # NOVICE-01：新手流程——先產生 AI 創作提案（採用後才寫劇本）
            job, existing = _enqueue_proposal_job(plan["id"])
            result = {"plan": plan, "job": job or existing}
        elif body.get("auto_script"):
            job, existing = _enqueue_script_job(plan["id"], {})
            result = {"plan": plan, "job": job or existing}
        else:
            result = {"plan": plan}
    except BaseException:  # noqa: BLE001 — 建立失敗 → 釋放鍵（failed 可接手重做；含 KeyboardInterrupt）
        if idem_key:
            svc_idem.fail(principal, IDEM_OP_CREATE, idem_key)
        raise
    if idem_key:
        svc_idem.complete(principal, IDEM_OP_CREATE, idem_key, result)
    return jsonify(**result)


@app.get("/api/projects/<pid>")
@ws.requires("project:read")
def api_project_get(pid: str):
    try:
        # r1 P2：唯讀路由不得觸發惰性遷移落盤（匿名／非成員讀 public 寫專案檔）——
        # 記憶體內補欄位（timeline 依賴的 *_versions／active_* 一致），寫回留給寫入路由。
        plan = load_project(pid, persist_migration=False)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    for sh in plan.get("shots") or []:  # 影片生成耗時：新資料存於 video_meta；舊資料以 job 檔（created_at→finished_at／檔案時間）推算
        if not sh.get("video"):
            continue
        meta = sh.get("video_meta") or {}
        secs = meta.get("gen_seconds")
        if secs is None and sh.get("video_job"):
            try:
                from reach_video.store import JOBS as _JOBS
                jb = load_job(sh["video_job"])
                if jb.get("state") == "succeeded" and jb.get("video") == sh.get("video"):
                    secs = _job_elapsed(jb, end=(_JOBS / f"{sh['video_job']}.json").stat().st_mtime)
            except (FileNotFoundError, ValueError, OSError):
                secs = None
        sh["video_gen_seconds"] = secs
        sh["video_gen_provider"] = meta.get("provider")
    for sh in plan.get("shots") or []:  # 舊資料的失敗原因也轉成可讀文字（僅回應，不寫檔）
        if sh.get("video_error"):
            sh["video_error"] = explain_failure(sh["video_error"], sh.get("video_error_provider") or "")
    for sh in plan.get("shots") or []:  # 卡在 video_queued 但任務已失敗／取消 → 回應顯示為失敗（不寫檔；啟動時會落盤修正）
        if sh.get("status") == "video_queued" and sh.get("video_job"):
            try:
                jb = load_job(sh["video_job"])
            except (FileNotFoundError, ValueError):
                jb = None
            if jb and jb.get("state") in ("error", "failed", "cancelled"):
                sh["status"] = "image_ready" if sh.get("image") else "planned"
                sh["video_error"] = explain_failure(jb.get("message") or ("任務已取消" if jb.get("state") == "cancelled" else jb.get("state")),
                                                    jb.get("provider", ""))
                sh["video_error_provider"] = jb.get("provider")
    # 進行中的影片任務一併回傳（不寫檔）：重新整理／換頁回來仍看得到「生成中」並可接續輪詢
    active = {}
    for sh in plan.get("shots") or []:
        jid = sh.get("video_job")
        if not jid:
            continue
        try:
            jb = load_job(jid)
        except (FileNotFoundError, ValueError):
            continue
        if jb.get("state") in ("queued", "running", "cancelling"):
            active[sh["id"]] = {"id": jid, "state": jb.get("state"), "provider": jb.get("provider"),
                                "created_at": jb.get("created_at")}
    # START-01 P1-7：進行中的背景 script job 一併回傳（studio 顯示「劇本與分鏡生成中」
    # 並停用「② 生成劇本與分鏡」）；失敗原因在 plan["script_error"]（worker 寫入）。
    active_script = _active_script_job(pid)
    active_proposal = _active_proposal_job(pid)  # NOVICE-01：重新整理／換頁回來提案進度仍可見
    # PUB-01：can_write 供前端決定是否顯示「公開瀏覽」開關（viewer／非成員／匿名＝唯讀）
    return jsonify(plan=plan, timeline=pipeline.timeline(plan), can_write=_user_can_write(plan),
                   active_video_jobs=active, active_script_job=active_script,
                   active_proposal_job=active_proposal)


@app.put("/api/projects/<pid>/title")
@ws.requires("project:write")
def api_project_title(pid: str):
    """修改片名（使用者自訂後，AI 不再自動改名）。"""
    body = request.get_json(silent=True) or {}
    title = re.sub(r"\s+", " ", str(body.get("title") or "")).strip()[:60]
    if not title:
        return jsonify(error="片名不可空白"), 400
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)
        plan["title"] = title
        plan["title_source"] = "user"
        plan.pop("title_auto", None)
        save_project(plan)
    return jsonify(title=title)


@app.put("/api/projects/<pid>/visibility")
@ws.requires("project:write")
def api_project_visibility(pid: str):
    """PUB-01：切換專案公開瀏覽（唯讀）。擁有者定義＝對該工作區有 write 權限者
    （owner/editor；viewer 403、非成員 404、匿名 401）。audit-first（F1）：稽核成功
    才落盤；值未變不寫不稽核（冪等）。"""
    body = request.get_json(silent=True) or {}
    vis = body.get("visibility")
    if vis not in VISIBILITIES:
        return jsonify(error="visibility 必須是 private 或 public"), 400
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            raise ws.not_found()
        _ws_reverify("write", plan)  # 編號13：鎖內重驗（§3.1）
        old = project_visibility(plan)
        if old != vis:
            plan["visibility"] = vis
            _s2_audit("project_visibility_change", pid, {"from": old, "to": vis})
            save_project(plan)
    return jsonify(plan=plan)


@app.patch("/api/projects/<pid>/shots/<sid>")
@ws.requires("project:write")
def api_shot_update(pid: str, sid: str):
    body = request.get_json(silent=True) or {}
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
        if not shot:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        if "positive_prompt" in body:
            shot["positive_prompt"] = str(body["positive_prompt"]).strip()[:2000]
        if "desc_zh" in body:
            shot["desc_zh"] = str(body["desc_zh"]).strip()[:400]
        if "video_provider" in body:
            # comfy-multi（1be5238）＋S2a（local-comfy）：註冊表動態端點併入允許清單
            allowed = {"volcano", "volcano-plan", "minimax", "local-wan", "local-ltx", "local-comfy", "local-h3",
                       *{pid_ for pid_, pp in PROVIDERS.items() if pp.get("kind") == "comfyui"},
                       *{pid_ for pid_, pp in PROVIDERS.items() if pp.get("kind") == "local-tela"}}
            if body["video_provider"] not in allowed:
                return jsonify(error="unsupported video_provider"), 400
            shot["video_provider"] = body["video_provider"]
            for k in ("video_error", "video_error_at", "video_error_provider", "video_error_job"):
                shot.pop(k, None)  # 換來源 → 舊來源的失敗原因不再適用
        if "camera" in body and body["camera"] in pipeline.CAMERAS:
            shot["camera"] = body["camera"]
            shot["camera_zh"] = pipeline.CAMERAS[body["camera"]]["zh"]
        if "duration_seconds" in body:
            try:
                shot["duration_seconds"] = max(1.0, min(30.0, float(body["duration_seconds"])))
            except (TypeError, ValueError):
                pass
        save_project(plan)
        return jsonify(shot=shot)


def _quota_error(exc: ProviderError, provider: str, model: str):
    """M4：額度不足／未開通／限流 → 統一回應（使用者只看到「額度不足，請儲值」）。

    一般錯誤回 None，呼叫端維持原 502。不建立 job、不寫 shot：呼叫端須在 job 建立前使用。
    """
    payload = svc_quota.error_payload(exc, provider, model)
    if payload is None:
        return None
    return jsonify(payload), svc_quota.HTTP_STATUS.get(payload["code"], 502)


def _model_status_rec(provider: str, model_id: str) -> dict | None:
    """M4：讀單一模型的額度紀錄（model_status.json）。"""
    from reach_video.config import _load_status

    rec = _load_status().get(f"{provider}/{model_id}")
    return rec if isinstance(rec, dict) else None


def _save_generated_image(pid: str, data: bytes, url: str, prefix: str) -> str:
    name = f"{prefix}-{uuid.uuid4().hex[:6]}{_ext_from_bytes(data, url)}"
    (media_dir(pid) / name).write_bytes(data)
    return name


def _image_bytes(provider: str, model: str, prompt: str) -> tuple[bytes, str]:
    result = providers.image(provider, model, prompt)
    if result.get("b64"):
        import base64 as _b64

        return _b64.b64decode(result["b64"]), ""
    url = result.get("url") or ""
    if not url:
        raise ProviderError(provider, "回應沒有圖片 URL")
    return providers.download(url), url


CAST_BUSY_TTL = 600  # 秒；角色設定圖生成中標記逾時視為殘留


def _cast_busy_add(pid: str, item: dict) -> str:
    """角色設定圖「生成中」標記寫進專案檔：換頁／重新整理仍看得到進度。回 token。"""
    token = uuid.uuid4().hex[:8]
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return token
        now = time.time()
        pend = [x for x in plan.get("cast_pending") or [] if now - float(x.get("ts") or 0) < CAST_BUSY_TTL]
        pend.append({**item, "token": token, "ts": round(now, 1), "started_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        plan["cast_pending"] = pend
        save_project(plan)
    return token


def _cast_busy_drop(plan: dict, token: str) -> None:
    plan["cast_pending"] = [x for x in plan.get("cast_pending") or [] if x.get("token") != token]
    if not plan["cast_pending"]:
        plan.pop("cast_pending", None)


def _cast_busy_remove(pid: str, token: str) -> None:
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return
        if any(x.get("token") == token for x in plan.get("cast_pending") or []):
            _cast_busy_drop(plan, token)
            save_project(plan)


@app.post("/api/projects/<pid>/characters")
@ws.requires("project:write")
def api_character_add(pid: str):
    """角色階段：產生角色設定圖（turnaround），使用者確認後才進劇本。"""
    body = request.get_json(silent=True) or {}
    name = str(body.get("name", "")).strip() or "角色"
    desc = str(body.get("description", "")).strip()
    if not desc:
        return jsonify(error="請描述角色（外觀、服裝、氣質）"), 400
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404

    prompt = (
        "character design sheet, full body, front / three-quarter / side / back views on a neutral grey background, "
        f"consistent proportions, {desc}, {pipeline.effective_style(plan)}, clean lighting, no text"
    )
    provider, model = resolve("character", plan, body)
    cap_err = image_size_allowed(provider, model, "1024x1024")  # M4-1：預設 size 一併預檢
    if cap_err:
        return jsonify(error=cap_err, code="unsupported_capability"), 422
    token = _cast_busy_add(pid, {"kind": "new", "name": name, "description": desc[:120], "provider": provider})
    try:
        data, url = _image_bytes(provider, model, prompt)
    except ProviderError as exc:
        _cast_busy_remove(pid, token)
        return jsonify(error=explain_failure(str(exc), getattr(exc, "provider", "") or "")), 502
    except BaseException:
        _cast_busy_remove(pid, token)
        raise

    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        cid = f"C{len(plan.get('cast') or []) + 1}"
        sheet = _save_generated_image(pid, data, url, f"sheet-{cid}")
        entry = {"id": cid, "name": name, "description": desc, "sheet": sheet,
                 "status": "draft", "provider": provider, "model": model}
        plan.setdefault("cast", []).append(entry)
        plan["stage"] = "character"
        _cast_busy_drop(plan, token)  # 與新增角色同一次寫入，不會閃爍
        save_project(plan)
        return jsonify(character=entry, image_url=f"/media/{pid}/{sheet}")


@app.post("/api/projects/<pid>/characters/<cid>/approve")
@ws.requires("project:write")
def api_character_approve(pid: str, cid: str):
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        for c in plan.get("cast") or []:
            if c["id"] == cid:
                c["status"] = "approved"
                save_project(plan)
                return jsonify(character=c)
        raise ws.not_found()  # 編號32：統一 404 body（D34）


@app.post("/api/projects/<pid>/characters/<cid>/regenerate")
@ws.requires("project:write")
def api_character_regenerate(pid: str, cid: str):
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    target = next((c for c in plan.get("cast") or [] if c["id"] == cid), None)
    if not target:
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    prompt = (
        "character design sheet, full body, front / three-quarter / side / back views on a neutral grey background, "
        f"consistent proportions, {target['description']}, {pipeline.effective_style(plan)}, clean lighting, no text"
    )
    cap_err = image_size_allowed(target.get("provider", "volcano-plan"),
                                 target.get("model", "doubao-seedream-5.5"), "1024x1024")
    if cap_err:
        return jsonify(error=cap_err, code="unsupported_capability"), 422
    token = _cast_busy_add(pid, {"kind": "regen", "cid": cid, "name": target.get("name"),
                                 "provider": target.get("provider", "volcano-plan")})
    try:
        data, url = _image_bytes(target.get("provider", "volcano-plan"),
                                 target.get("model", "doubao-seedream-5.5"), prompt)
    except ProviderError as exc:
        _cast_busy_remove(pid, token)
        return jsonify(error=explain_failure(str(exc), getattr(exc, "provider", "") or "")), 502
    except BaseException:
        _cast_busy_remove(pid, token)
        raise
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        target = next((c for c in plan.get("cast") or [] if c["id"] == cid), None)
        if not target:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        sheet = _save_generated_image(pid, data, url, f"sheet-{cid}")
        target["sheet"] = sheet
        target["status"] = "draft"
        _cast_busy_drop(plan, token)
        save_project(plan)
        return jsonify(character=target, image_url=f"/media/{pid}/{sheet}")


class ScriptExpandError(Exception):
    """START-01 P1-1：劇本展開失敗（message 可直接回應；status 對應原端點錯誤碼）。"""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.message = message
        self.status = status


def _run_script_expand(pid: str, body: dict | None, *, reverify: bool = True) -> dict:
    """劇本階段：先展開主題元素，再產生劇本節拍、分鏡與旁白（LLM），並重置既有影像。

    START-01 P1-1：自 api_script_expand 抽出——同步端點與背景 script worker（P1-2）共用。
    成功回 {'plan': plan, 'source': 'provider/model'}；失敗 raise ScriptExpandError
    （訊息與 404/400/502 對應原端點回應與錯誤碼，test_script_expand_theme.py 維持綠燈）。
    reverify=False 供背景 worker 使用：授權已在排入端點完成，worker 無 request context。

    主角是選項：有已確認角色 → 角色敘事；完全沒有角色 → 主題短片模式（以場景、在地元素、
    群像與氛圍構成，不出現固定主角）。有角色但尚未確認 → 擋下（避免長相漂移，維持原關卡）。"""
    body = body or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        raise ScriptExpandError("找不到專案", 404)
    all_cast = plan.get("cast") or []
    cast = [c for c in all_cast if c.get("status") == "approved"]
    if all_cast and not cast:
        raise ScriptExpandError("已建立的角色尚未確認：請按「確認」，或刪除角色改用主題短片模式", 400)

    idea = plan.get("idea", "")
    proposal = plan.get("proposal") or {}
    style = pipeline.effective_style(plan)  # NOVICE-01 R1 F2：智慧風格→提案值，無提案回退預設（prompt 不出現「智慧」）
    secs = float(plan.get("duration_seconds") or 24)
    n = int(body.get("shots") or max(3, min(12, round(secs / 6))))
    chars = max(20, int(secs * 3.5))  # 中文旁白約每秒 3.5–4 字，留呼吸
    if cast:
        cast_text = "；".join(f"{c['id']} {c['name']}：{c['description']}" for c in cast)
        who = (f"固定角色（不得改變外觀/服裝）：{cast_text}\n"
               "角色是故事主線，但畫面仍要充分呈現主題場景與在地元素。")
        cid_rule = "character_ids 填出場角色 id（如 [\"C1\"]），未出場填 []"
    else:
        who = ("本片沒有固定主角（主題短片模式）：以場景、物件、群像、動作細節與氛圍構成，"
               "人物只作為路人／群像，不要出現需跨鏡維持長相的主角。")
        cid_rule = "character_ids 一律填 []"
    prop_ctx = ""
    if proposal:  # NOVICE-01：劇本生成時把提案的大綱／起承轉合／調性一併送入 prompt
        syn = "；".join(str(x) for x in (proposal.get("synopsis") or []) if str(x).strip())
        prop_ctx = (f"創作提案（已核可的創作方向，劇本須貼合）：片名《{proposal.get('title', '')}》、"
                    f"調性：{proposal.get('tone', '')}、故事大綱：{proposal.get('logline', '')}、起承轉合：{syn}\n")
    prompt = (
        "你是短影音導演兼編劇、分鏡師。只輸出 JSON，不要解釋。\n"
        f"主題／一句話：{idea}\n視覺風格：{style}\n片長：{secs:.0f} 秒\n{prop_ctx}{who}\n"
        "步驟：1) 先展開這個主題最具代表性、具體可拍的元素（地點特色、招牌物件與食物、人物職業與動作、"
        "聲音、光線與時間、在地文化細節），寫進 elements；2) 依元素安排起承轉合的節拍；"
        "3) 把元素分配到各鏡，每鏡要有明確的主體與可見細節，避免空泛；4) 寫一段可配音的中文旁白。\n"
        "輸出格式：{\"elements\":[\"...\"],\"beats\":[{\"beat\":\"建立\",\"description\":\"...\"}],"
        "\"shots\":[{\"beat\":\"建立\",\"framing\":\"...\",\"camera\":\"locked|pan|tilt|dolly_in|dolly_out|tracking|crane|orbit_180|orbit_360|dolly_zoom|whip_pan|pov|handheld|drone\","
        "\"action\":\"...\",\"lighting\":\"...\",\"desc_zh\":\"繁體中文分鏡說明\",\"positive_prompt\":\"英文提示詞，含主體、具體細節與運鏡\",\"character_ids\":[]}],"
        "\"narration\":\"...\",\"title\":\"...\"}\n"
        f"鏡頭數 {n}。{cid_rule}。positive_prompt 用英文、描述具體可拍。"
        "action、lighting、framing 用繁體中文；desc_zh 用繁體中文 1–2 句寫清楚這一鏡拍什麼（主體、動作、運鏡、氛圍），給人看的分鏡說明。"
        f"narration 為繁體中文、約 {chars} 字以內（配合 {secs:.0f} 秒片長，不可超過）。"
        "title 為繁體中文片名，4–12 字，貼合內容，不要照抄主題句。"
    )
    provider, model = resolve("script", plan, body)
    try:
        text = providers.chat(provider, model, [{"role": "user", "content": prompt}], max_tokens=3000)
        data = _llm_json(text)
    except (ProviderError, ValueError, json.JSONDecodeError) as exc:
        raise ScriptExpandError(f"LLM 產生劇本失敗：{exc}"[:300], 502)

    shots_tpl = data.get("shots") or []
    if not isinstance(shots_tpl, list) or len(shots_tpl) < 2:
        raise ScriptExpandError("LLM 回傳的分鏡格式不正確", 502)
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            raise ScriptExpandError("找不到專案", 404)
        if reverify:
            _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）；worker 免（無 context）
        per = round(float(plan.get("duration_seconds", 24)) / len(shots_tpl), 2)
        cast_ids = {c["id"] for c in cast}  # 只留已確認角色；主題短片模式一律為空
        shots = []
        for i, item in enumerate(shots_tpl):
            cam = item.get("camera") if item.get("camera") in pipeline.CAMERAS else "locked"
            shots.append({
                "id": f"S{i + 1:02d}",
                "beat": str(item.get("beat", ""))[:20],
                "start_seconds": round(i * per, 2),
                "duration_seconds": per,
                "framing": str(item.get("framing", ""))[:120],
                "camera": cam,
                "camera_zh": pipeline.CAMERAS[cam]["zh"],
                "action": str(item.get("action", ""))[:400],
                "desc_zh": str(item.get("desc_zh") or "")[:400],
                "lighting": str(item.get("lighting", ""))[:200],
                "character_ids": [c for c in (item.get("character_ids") or []) if c in cast_ids],
                "positive_prompt": str(item.get("positive_prompt") or item.get("action") or "")[:2000],
                "negative_prompt": "blurry, distorted hands, extra limbs, watermark, text overlay",
                "image": None, "video": None, "video_job": None, "video_provider": resolve("video", plan)[0],
                "status": "planned",
            })
        plan["shots"] = shots
        elements = [str(x)[:80] for x in (data.get("elements") or []) if str(x).strip()][:30]
        plan["script"] = {"beats": data.get("beats") or [], "synopsis": idea, "elements": elements,
                          "mode": "character" if cast else "theme"}
        new_title = re.sub(r"[「」『』\"]", "", str(data.get("title") or "")).strip()[:20]
        if new_title and plan.get("title_auto"):
            plan["title"] = new_title  # 只取代暫定標題；使用者改過或自訂的不動
        nar = str(data.get("narration") or "").strip()
        if nar and not str(plan.get("narration") or "").strip():
            plan["narration"] = nar[:2000]  # 只在旁白空白時帶入，不覆寫使用者寫的
        plan["stage"] = "storyboard"
        plan.pop("script_error", None)  # START-01 P1：成功 → 清掉上一次的失敗紀錄
        save_project(plan)
    return {"plan": plan, "source": f"{provider}/{model}"}


@app.post("/api/projects/<pid>/script/expand")
@ws.requires("project:write")
def api_script_expand(pid: str):
    """同步劇本展開（契約不變）：主體在 _run_script_expand（START-01 P1-1），錯誤碼不變。
    START-01 S1（R1）：已有進行中的 script job → 409 script_busy（與 /script/jobs 一致），
    避免同步與背景同時呼叫 LLM、互相覆寫劇本。檢查與執行間有極小 TOCTOU 窗口（同步端點
    不持鎖等待），足夠擋掉直接 API 呼叫的常規衝突。"""
    active = _active_script_job(pid)
    if active:
        return jsonify(error="已有劇本與分鏡生成進行中", code="script_busy", job=active), 409
    body = request.get_json(silent=True) or {}
    try:
        result = _run_script_expand(pid, body)
    except ScriptExpandError as exc:
        return jsonify(error=exc.message), exc.status
    return jsonify(**result)


# ------------------------------------------------------------- 背景 script job（START-01 P1）
def _active_script_job(pid: str) -> dict | None:
    """該專案進行中（queued／running）的 script job（新→舊取第一筆）；無則 None。"""
    for job in list_jobs(predicate=lambda j: j.get("kind") == "script" and j.get("project_id") == pid):
        if job.get("state") in ("queued", "running"):
            return job
    return None


def _enqueue_script_job(pid: str, body: dict | None) -> tuple[dict | None, dict | None]:
    """START-01 P1-2：排入背景 script job。鎖內檢查＋寫入（防並發雙送）；
    同一專案已有 queued/running script job → 回 (None, existing)。成功回 (job, None)。"""
    with project_lock(pid):
        existing = _active_script_job(pid)
        if existing:
            return None, existing
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        job = {
            "id": uuid.uuid4().hex[:12],
            "kind": "script",
            "project_id": pid,
            "state": "queued",
            "message": "",
            "attempts": 0,  # 重啟重排次數（P1-5：上限 1）
            "created_at": now,
            "updated_at": now,
        }
        save_job(job)  # app 包裝填 created_by／workspace_id
    threading.Thread(target=_script_job_worker, args=(job, pid, body or {}),
                     daemon=True, name=f"script-{job['id']}").start()
    return job, None


def _script_job_finish_error(job_id: str, pid: str, raw: str, provider: str) -> None:
    """script job 失敗收斂：鎖內重讀 job＋專案（hard delete / 已終態 → 不回寫）；
    job 與 plan["script_error"] 都寫 explain_failure 的中文原因（含時間、provider）。"""
    reason = explain_failure(raw, provider)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with project_lock(pid):
        try:
            fresh = load_job(job_id)
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return  # hard delete → 不重建 job 檔、不寫專案
        if fresh.get("state") not in ("queued", "running"):
            return  # 已取消／終態 → 不覆寫
        fresh.update(state="error", message=reason, updated_at=now)
        save_job(fresh)
        plan["script_error"] = {"message": reason, "at": now, "provider": provider or None}
        save_project(plan)


def _script_job_worker(job: dict, pid: str, body: dict) -> None:
    """START-01 P1-2：背景執行 _run_script_expand（daemon thread，比照 _local_wan_worker）。
    寫回前在 project_lock 內重讀 job 與專案＋終態守衛；失敗寫中文原因到 job 與專案。"""
    with project_lock(pid):
        try:
            fresh = load_job(job["id"])
            load_project(pid)
        except (FileNotFoundError, ValueError):
            return  # hard delete → 不重建
        if fresh.get("state") not in ("queued", "running"):
            return  # 已取消／終態
        fresh.update(state="running", updated_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        save_job(fresh)
    provider = ""
    try:
        _run_script_expand(pid, body, reverify=False)
    except ScriptExpandError as exc:
        try:
            provider = resolve("script", load_project(pid), body)[0]
        except Exception:  # noqa: BLE001 — provider 僅供失敗紀錄顯示
            provider = ""
        _script_job_finish_error(job["id"], pid, exc.message, provider)
        return
    except Exception as exc:  # noqa: BLE001 — 任何失敗都要落成 job.error
        _script_job_finish_error(job["id"], pid, str(exc)[:300], provider)
        return
    with project_lock(pid):  # 成功收斂：鎖內重讀＋終態守衛
        try:
            fresh = load_job(job["id"])
        except (FileNotFoundError, ValueError):
            return
        if fresh.get("state") not in ("queued", "running"):
            return  # 已取消 → 不覆蓋取消狀態
        fresh.update(state="succeeded", updated_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        save_job(fresh)


# ------------------------------------------------------------- AI 創作提案（NOVICE-01）

class ProposalError(Exception):
    """NOVICE-01：提案產生失敗（message 可直接回應；status 對應原端點錯誤碼）。"""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.message = message
        self.status = status


_PROPOSAL_RATIO_ZH = {"16:9": "16:9 橫式", "9:16": "9:16 直式", "1:1": "1:1 方形"}


def _run_proposal(pid: str, body: dict | None, *, reverify: bool = True) -> dict:
    """NOVICE-01：一句話 → AI 創作提案（LLM，劇本模型 resolve("script")），寫入 plan["proposal"]。
    智慧片長（duration_auto）在提案完成時以提案值取代暫定的 30 秒；智慧風格在採用時寫入 plan。
    不寫劇本、不分鏡（採用後才走既有 script job）。成功回 {'plan': plan, 'source': 'provider/model'}；
    失敗 raise ProposalError（訊息經 explain_failure 轉中文，與 script job 同規則）。"""
    body = body or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        raise ProposalError("找不到專案", 404)
    idea = str(plan.get("idea") or "").strip()
    if not idea:
        raise ProposalError("專案沒有一句話故事，無法產生提案", 400)
    user_style = "" if plan.get("style_auto") else str(plan.get("style") or "").strip()
    user_secs = None if plan.get("duration_auto") else float(plan.get("duration_seconds") or 30)
    ratio = str(plan.get("ratio") or "16:9")
    style_line = (f"使用者已指定風格：{user_style}——style 欄位必須沿用此值"
                  if user_style else
                  "風格未指定（智慧）：由你依故事調性建議，限「電影寫實／動畫／紀錄片／廣告感／復古」其一")
    dur_line = (f"使用者已指定片長：{user_secs:.0f} 秒——duration_seconds 必須沿用此值"
                if user_secs else
                "片長未指定（智慧）：依故事節奏建議 15–60 秒的整數")
    prompt = (
        "你是短影音製片的開發總監。只輸出 JSON，不要解釋。\n"
        f"一句話故事：{idea}\n畫面比例：{_PROPOSAL_RATIO_ZH.get(ratio, ratio)}\n{style_line}\n{dur_line}\n"
        "任務：把這句話發展成一份新手也能看懂的「AI 創作提案」。不寫劇本、不分鏡，"
        "只提出片名、調性、風格、片長、故事大綱、起承轉合與建議角色。\n"
        "輸出格式：{\"title\":\"4–12 字繁中片名\",\"tone\":\"調性（例：溫馨治癒）\",\"style\":\"風格\","
        "\"duration_seconds\":30,\"logline\":\"一句故事大綱（繁中 40–80 字）\","
        "\"synopsis\":[\"起\",\"承\",\"轉\",\"合\"],\"needs_protagonist\":true,"
        "\"characters\":[{\"name\":\"角色名\",\"role\":\"主角或配角\",\"description\":\"外觀、服裝、氣質（繁中，可直接當角色描述）\"}]}\n"
        "規則：synopsis 恰好 4 段（起承轉合），每段 1 句繁中。"
        "故事不需要固定主角（純景物、城市、美食、主題類）→ needs_protagonist 填 false、characters 填 []。"
        "角色 description 要具體（年齡感、髮型、服裝顏色、氣質），之後可直接拿去生成角色設定圖。"
    )
    provider, model = resolve("script", plan, body)
    try:
        text = providers.chat(provider, model, [{"role": "user", "content": prompt}], max_tokens=1500)
        data = _llm_json(text)
    except (ProviderError, ValueError, json.JSONDecodeError) as exc:
        raise ProposalError(f"LLM 產生創作提案失敗：{exc}"[:300], 502)
    if not isinstance(data, dict):
        raise ProposalError("LLM 回傳的提案格式不正確", 502)
    title = re.sub(r"[「」『』\"]", "", str(data.get("title") or "")).strip()[:20]
    tone = str(data.get("tone") or "").strip()[:40]
    style = user_style or str(data.get("style") or "").strip()[:40] or "電影感寫實"
    try:
        secs = int(round(float(data.get("duration_seconds"))))
    except (TypeError, ValueError):
        secs = 30
    secs = max(15, min(60, secs))
    if user_secs:
        secs = int(user_secs)
    logline = str(data.get("logline") or "").strip()[:200]
    raw_syn = data.get("synopsis")
    if isinstance(raw_syn, str):
        syn_list = [s.strip() for s in re.split(r"[\n；;。]", raw_syn) if s.strip()]
    elif isinstance(raw_syn, list):
        syn_list = [str(s).strip()[:200] for s in raw_syn if str(s).strip()]
    else:
        syn_list = []
    needs_protagonist = data.get("needs_protagonist")
    needs_protagonist = True if needs_protagonist is None else bool(needs_protagonist)
    characters = []
    if needs_protagonist:
        for c in (data.get("characters") or [])[:6]:
            if not isinstance(c, dict):
                continue
            name = str(c.get("name") or "").strip()[:40]
            if not name:
                continue
            characters.append({"name": name,
                               "role": str(c.get("role") or "配角").strip()[:20] or "配角",
                               "description": str(c.get("description") or "").strip()[:400]})
        if not characters:
            needs_protagonist = False  # 說要主角但沒給 → 當主題短片處理
    if not logline or not title:
        raise ProposalError("LLM 回傳的提案格式不正確（缺片名或故事大綱）", 502)
    proposal = {
        "title": title, "tone": tone, "style": style, "duration_seconds": secs,
        "logline": logline, "synopsis": syn_list[:4],
        "ratio": ratio,  # ratio 沿用使用者選擇（新手表單必選，不由提案變更）
        "needs_protagonist": needs_protagonist, "characters": characters,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "provider": provider, "model": model,
    }
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 _run_script_expand）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            raise ProposalError("找不到專案", 404)
        if reverify:
            _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗；worker 免（無 context）
        plan["proposal"] = proposal
        plan.pop("proposal_error", None)
        plan.pop("proposal_adopted", None)  # 重新提案 → 回到未採用狀態（舊草稿保留不動）
        if plan.get("duration_auto"):
            plan["duration_seconds"] = float(secs)  # 智慧片長：提案值取代暫定 30 秒（使用者指定不動）
        save_project(plan)
    return {"plan": plan, "source": f"{provider}/{model}"}


@app.post("/api/projects/<pid>/proposal/jobs")
@ws.requires("project:write")
def api_proposal_job_create(pid: str):
    """NOVICE-01：排入背景 proposal job（project:write）。同一專案已有 queued/running
    proposal job → 409 並附既有 job（code=proposal_busy）。"""
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    _ws_reverify("write", plan)  # 授權在排入前完成；worker 內不再驗（無 request context）
    job, existing = _enqueue_proposal_job(pid)
    if job is None:
        return jsonify(error="已有創作提案生成進行中", code="proposal_busy", job=existing), 409
    return jsonify(job=job)


@app.post("/api/projects/<pid>/proposal/adopt")
@ws.requires("project:write")
def api_proposal_adopt(pid: str):
    """NOVICE-01：採用提案——套用片名（使用者未自訂時）、風格（智慧時）、片長（智慧時，
    提案完成時已先行取代暫定值）；建議角色寫入 plan["character_drafts"]（只是草稿：
    不自動生圖、不自動確認，由使用者逐一手動生成）；stage 設「character」（有建議主角）
    或「script」（主題短片，可直接生成劇本、不被角色關卡擋住）。"""
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)
        proposal = plan.get("proposal")
        if not proposal:
            return jsonify(error="尚無創作提案可採用"), 400
        active = _active_proposal_job(pid)
        if active:
            return jsonify(error="創作提案生成中，請等完成後再採用", code="proposal_busy", job=active), 409
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        if plan.get("title_auto") and str(proposal.get("title") or "").strip():
            plan["title"] = str(proposal["title"]).strip()[:20]
            plan["title_auto"] = False
            plan["title_source"] = "proposal"
        if plan.get("style_auto") and str(proposal.get("style") or "").strip():
            plan["style"] = str(proposal["style"]).strip()[:40]
            plan["style_auto"] = False
        if plan.get("duration_auto") and proposal.get("duration_seconds"):
            plan["duration_seconds"] = float(proposal["duration_seconds"])
            plan["duration_auto"] = False
        plan["character_drafts"] = [
            {"name": str(c.get("name") or "").strip()[:40],
             "role": str(c.get("role") or "配角").strip()[:20] or "配角",
             "description": str(c.get("description") or "").strip()[:400],
             "source": "proposal", "created_at": now}
            for c in (proposal.get("characters") or [])
            if isinstance(c, dict) and str(c.get("name") or "").strip()
        ]
        plan["proposal_adopted"] = True
        plan["stage"] = "character" if (proposal.get("needs_protagonist") and plan["character_drafts"]) else "script"
        save_project(plan)
    return jsonify(plan=plan)


@app.patch("/api/projects/<pid>/proposal")
@ws.requires("project:write")
def api_proposal_patch(pid: str):
    """NOVICE-01：使用者修改提案欄位（行內編輯）。只接受白名單欄位並清理長度；
    生成進行中 → 409（避免與 worker 互相覆寫）。"""
    data = request.get_json(silent=True) or {}
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)
        proposal = plan.get("proposal")
        if not proposal:
            return jsonify(error="尚無創作提案可修改"), 400
        active = _active_proposal_job(pid)
        if active:
            return jsonify(error="創作提案生成中，請等完成後再修改", code="proposal_busy", job=active), 409
        for k in ("title", "tone", "logline"):
            if k in data:
                proposal[k] = str(data[k] or "").strip()[:200]
        if "style" in data:
            proposal["style"] = str(data["style"] or "").strip()[:40]
        if "duration_seconds" in data:
            try:
                proposal["duration_seconds"] = max(15, min(60, int(round(float(data["duration_seconds"])))))
            except (TypeError, ValueError):
                return jsonify(error="duration_seconds 必須是數字"), 400
        if "needs_protagonist" in data:
            proposal["needs_protagonist"] = bool(data["needs_protagonist"])
        if "synopsis" in data:
            syn = data["synopsis"]
            if not isinstance(syn, list):
                return jsonify(error="synopsis 必須是字串陣列"), 400
            proposal["synopsis"] = [str(s).strip()[:200] for s in syn if str(s).strip()][:4]
        if "characters" in data:
            chars = data["characters"]
            if not isinstance(chars, list):
                return jsonify(error="characters 必須是陣列"), 400
            proposal["characters"] = [
                {"name": str(c.get("name") or "").strip()[:40],
                 "role": str(c.get("role") or "配角").strip()[:20] or "配角",
                 "description": str(c.get("description") or "").strip()[:400]}
                for c in chars if isinstance(c, dict) and str(c.get("name") or "").strip()
            ][:6]
        proposal["edited_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        # NOVICE-01：已採用後修改提案 → 同步「由提案衍生」的製作欄位，否則使用者改了
        # 提案片長／風格後沒有任何路徑能套用到製作（style_auto／duration_auto 在採用時
        # 已轉 False，重新採用也不會再套）。片名僅在仍屬提案來源時跟隨（手改過 = "user"，
        # 不覆蓋使用者自訂片名）；片長／風格在 Studio 無其他編輯入口，一律跟隨提案。
        if plan.get("proposal_adopted"):
            if plan.get("title_source") == "proposal" and str(proposal.get("title") or "").strip():
                plan["title"] = str(proposal["title"]).strip()[:20]
            if str(proposal.get("style") or "").strip():
                plan["style"] = str(proposal["style"]).strip()[:40]
            if proposal.get("duration_seconds"):
                plan["duration_seconds"] = float(proposal["duration_seconds"])
            if "needs_protagonist" in data:
                # 主題短片切換比照採用：不需要主角 → 直接可生成劇本（不被角色關卡擋住）
                plan["stage"] = "character" if (proposal.get("needs_protagonist") and plan["character_drafts"]) else "script"
        save_project(plan)
    return jsonify(plan=plan)


def _active_proposal_job(pid: str) -> dict | None:
    """NOVICE-01：該專案進行中（queued／running）的 proposal job（新→舊取第一筆）；無則 None。"""
    for job in list_jobs(predicate=lambda j: j.get("kind") == "proposal" and j.get("project_id") == pid):
        if job.get("state") in ("queued", "running"):
            return job
    return None


def _enqueue_proposal_job(pid: str) -> tuple[dict | None, dict | None]:
    """NOVICE-01：排入背景 proposal job。鎖內檢查＋寫入（防並發雙送，比照 _enqueue_script_job）；
    同一專案已有 queued/running proposal job → 回 (None, existing)。成功回 (job, None)。"""
    with project_lock(pid):
        existing = _active_proposal_job(pid)
        if existing:
            return None, existing
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        job = {
            "id": uuid.uuid4().hex[:12],
            "kind": "proposal",
            "project_id": pid,
            "state": "queued",
            "message": "",
            "attempts": 0,  # 重啟重排次數（與 script job 同規則：上限 1）
            "created_at": now,
            "updated_at": now,
        }
        save_job(job)  # app 包裝填 created_by/workspace_id
        threading.Thread(target=_proposal_job_worker, args=(job, pid),
                         daemon=True, name=f"proposal-{job['id']}").start()
        return job, None


def _proposal_job_finish_error(job_id: str, pid: str, raw: str, provider: str) -> None:
    """proposal job 失敗收斂：鎖內重讀 job＋專案（hard delete／已終態 → 不回寫）；
    job 與 plan["proposal_error"] 都寫 explain_failure 的中文原因（含時間、provider）。"""
    reason = explain_failure(raw, provider)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    with project_lock(pid):
        try:
            jb = load_job(job_id)
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return
        if jb.get("state") not in ("queued", "running"):
            return  # 已取消／終態 → 不覆蓋
        jb.update(state="error", message=reason, updated_at=now)
        save_job(jb)
        plan["proposal_error"] = {"message": reason, "at": now, "provider": provider}
        save_project(plan)


def _proposal_job_worker(job: dict, pid: str) -> None:
    """NOVICE-01：背景執行 _run_proposal（daemon thread，比照 _script_job_worker）。
    寫回前在 project_lock 內重讀 job 與專案＋終態守衛；失敗寫中文原因到 job 與專案。"""
    with project_lock(pid):
        try:
            fresh = load_job(job["id"])
            load_project(pid)
        except (FileNotFoundError, ValueError):
            return  # hard delete → 不重建
        if fresh.get("state") not in ("queued", "running"):
            return  # 已取消／終態
        fresh.update(state="running", updated_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        save_job(fresh)
    provider = ""
    try:
        _run_proposal(pid, {}, reverify=False)
    except ProposalError as exc:
        try:
            provider = resolve("script", load_project(pid), {})[0]
        except Exception:  # noqa: BLE001 — provider 僅供失敗紀錄顯示
            provider = ""
        _proposal_job_finish_error(job["id"], pid, exc.message, provider)
        return
    except Exception as exc:  # noqa: BLE001 — 任何失敗都要落成 job.error
        _proposal_job_finish_error(job["id"], pid, str(exc)[:300], provider)
        return
    with project_lock(pid):  # 成功收斂：鎖內重讀＋終態守衛（比照 _script_job_worker）
        try:
            fresh = load_job(job["id"])
        except (FileNotFoundError, ValueError):
            return
        if fresh.get("state") not in ("queued", "running"):
            return  # 已取消 → 不覆蓋取消狀態
        fresh.update(state="succeeded", updated_at=time.strftime("%Y-%m-%d %H:%M:%S"))
        save_job(fresh)


@app.post("/api/projects/<pid>/script/jobs")
@ws.requires("project:write")
def api_script_job_create(pid: str):
    """START-01 P1-3：排入背景 script job（project:write）。同一專案已有 queued/running
    script job → 409 並附既有 job（code=script_busy）。"""
    body = request.get_json(silent=True) or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    _ws_reverify("write", plan)  # 授權在排入前完成；worker 內不再驗（無 request context）
    job, existing = _enqueue_script_job(pid, body)
    if job is None:
        return jsonify(error="已有劇本與分鏡生成進行中", code="script_busy", job=existing), 409
    return jsonify(job=job)


@app.post("/api/projects/<pid>/shots/describe-zh")
@ws.requires("project:write")
def api_shots_describe_zh(pid: str):
    """為沒有中文說明的分鏡補上 desc_zh（依英文提示詞翻成給人看的分鏡說明）。只填空白欄位，不改提示詞。"""
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    todo = [s for s in plan.get("shots") or [] if not str(s.get("desc_zh") or "").strip()]
    if not todo:
        return jsonify(updated=0, shots=plan.get("shots") or [])
    items = [{"id": s["id"], "camera": s.get("camera_zh") or s.get("camera"), "prompt": (s.get("positive_prompt") or "")[:800]}
             for s in todo]
    prompt = ("把每個分鏡的英文提示詞寫成給人看的繁體中文分鏡說明（1–2 句：主體、動作、運鏡、氛圍），"
              "不要逐字翻譯、不要加入原文沒有的內容。只輸出 JSON 物件 {\"S01\":\"說明\", ...}。\n"
              + json.dumps(items, ensure_ascii=False))
    provider, model = resolve("script", plan, {})
    try:
        text = providers.chat(provider, model, [{"role": "user", "content": prompt}], max_tokens=1500)
        data = _llm_json(text)
        if not isinstance(data, dict):
            raise ValueError("格式不正確")
    except (ProviderError, ValueError, json.JSONDecodeError) as exc:
        return jsonify(error=explain_failure(f"中文說明產生失敗：{exc}", provider)), 502
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)
        n = 0
        for sh in plan.get("shots") or []:
            txt = str(data.get(sh["id"]) or "").strip()
            if txt and not str(sh.get("desc_zh") or "").strip():
                sh["desc_zh"] = txt[:400]
                n += 1
        save_project(plan)
    return jsonify(updated=n, shots=plan.get("shots") or [])


@app.post("/api/projects/<pid>/script")
@ws.requires("project:write")
def api_project_script(pid: str):
    """用 LLM 重寫分鏡（六鏡），失敗時原樣保留。"""
    body = request.get_json(silent=True) or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    provider, model = resolve("script", plan, body)
    idea = plan["idea"]
    style = pipeline.effective_style(plan)  # NOVICE-01 R1 F2：智慧風格→提案值，無提案回退預設
    prompt = (
        "你是電影分鏡師。把下面的一句話故事擴寫成 6 個鏡頭的 JSON 陣列，只輸出 JSON，不要解釋。\n"
        f"故事：{idea}\n風格：{style}\n"
        '每個元素格式：{"beat":"建立|衝突|轉折|收束","framing":"景別描述","camera":"locked|pan|tilt|dolly_in|dolly_out|tracking|crane|orbit_180|orbit_360|dolly_zoom|whip_pan|pov|handheld|drone",'
        '"action":"畫面動作（繁體中文）","lighting":"光線（繁體中文）","desc_zh":"繁體中文分鏡說明 1–2 句：主體、動作、運鏡、氛圍",'
        '"positive_prompt":"英文提示詞，含風格與運鏡"}'
    )
    try:
        text = providers.chat(provider, model, [{"role": "user", "content": prompt}], max_tokens=1200)
        data = _llm_json(text)
        if not isinstance(data, list) or len(data) < 3:
            raise ValueError("LLM 回的 JSON 不是鏡頭陣列")
    except (ProviderError, ValueError, json.JSONDecodeError) as exc:
        return jsonify(error=str(exc)[:300]), 502
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        per = round(plan["duration_seconds"] / len(data), 2)
        shots = []
        for i, item in enumerate(data):
            cam = item.get("camera") if item.get("camera") in pipeline.CAMERAS else "locked"
            shots.append(
                {
                    "id": f"S{i + 1:02d}",
                    "beat": str(item.get("beat", ""))[:20],
                    "start_seconds": round(i * per, 2),
                    "duration_seconds": per,
                    "framing": str(item.get("framing", ""))[:120],
                    "camera": cam,
                    "camera_zh": pipeline.CAMERAS[cam]["zh"],
                    "action": str(item.get("action", ""))[:400],
                    "desc_zh": str(item.get("desc_zh") or "")[:400],
                    "lighting": str(item.get("lighting", ""))[:200],
                    "positive_prompt": str(item.get("positive_prompt") or item.get("action") or "")[:2000],
                    "negative_prompt": "blurry, distorted hands, extra limbs, watermark, text overlay",
                    "image": None,
                    "video": None,
                    "video_job": None,
                    "status": "planned",
                }
            )
        plan["shots"] = shots
        save_project(plan)
        return jsonify(plan=plan, source=f"{provider}/{model}")


# --------------------------------------------------------------------- media gen
def _ext_from_bytes(data: bytes, url: str = "") -> str:
    if data[:8].startswith(b"\x89PNG"):
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:4] == b"RIFF":
        return ".webp"
    suffix = Path(url.split("?")[0]).suffix.lower()
    return suffix if suffix in (".png", ".jpg", ".jpeg", ".webp") else ".jpg"


@app.post("/api/projects/<pid>/shots/<sid>/image")
@ws.requires("project:write")
def api_shot_image(pid: str, sid: str):
    body = request.get_json(silent=True) or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    provider, model = resolve("keyframe", plan, body)
    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
    if not shot:
        raise ws.not_found()  # 編號32：統一 404 body（D34）

    prompt = pipeline.compile_prompt(shot, plan)
    size = {"16:9": "1280x720", "9:16": "720x1280", "1:1": "1024x1024", "4:3": "1024x768"}.get(
        plan.get("ratio", "16:9"), "1024x1024")

    # 角色一致性：把設定圖當參考圖送進模型
    import base64 as _b64i

    def _sheet_uri(name: str) -> str | None:
        pth = media_dir(pid) / name
        if not pth.is_file():
            return None
        ext = pth.suffix.lower().lstrip(".") or "png"
        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
        return f"data:image/{mime};base64,{_b64i.b64encode(pth.read_bytes()).decode()}"

    cast_by_id = {c["id"]: c for c in (plan.get("cast") or [])}
    refs: list[str] = []
    for cid in shot.get("character_ids") or []:
        ch = cast_by_id.get(cid)
        if ch and ch.get("sheet"):
            uri = _sheet_uri(ch["sheet"])
            if uri:
                refs.append(uri)
    if not refs:
        for ch in plan.get("cast") or []:
            if ch.get("status") == "approved" and ch.get("sheet"):
                uri = _sheet_uri(ch["sheet"])
                if uri:
                    refs.append(uri)
            if len(refs) >= 2:
                break

    if body.get("chain"):
        shots_all = plan.get("shots") or []
        idx = next((i for i, x in enumerate(shots_all) if x["id"] == sid), None)
        if idx:
            prev = shots_all[idx - 1]
            prev_video = prev.get("video")
            if prev_video:
                vpath = media_dir(pid) / prev_video
                if vpath.is_file() and _ffbin("ffmpeg"):  # 沒裝 ffmpeg 就略過接續首幀
                    chain_path = media_dir(pid) / f"chain-{sid}.jpg"
                    subprocess.run(
                        [_ffbin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-sseof", "-0.15",
                         "-i", str(vpath), "-frames:v", "1", "-q:v", "2", str(chain_path)],
                        check=False,
                    )
                    if chain_path.is_file():
                        refs.insert(0, f"data:image/jpeg;base64,{_b64i.b64encode(chain_path.read_bytes()).decode()}")

    cap_err = image_size_allowed(provider, model, size)  # M4-1：不支援的 size 不呼叫 Provider
    if cap_err:
        return jsonify(error=cap_err, code="unsupported_capability"), 422
    if not _image_busy_claim(pid, sid, force=bool(body.get("force"))):  # P0／R-03：鎖內檢查＋標記
        return jsonify(error=f"{sid} 關鍵影格正在生成中，請稍候", code="image_busy"), 409
    try:
        result = providers.image(provider, model, prompt, size=size, references=refs or None)
        if result.get("b64"):
            import base64

            data = base64.b64decode(result["b64"])
            url = ""
        else:
            url = result.get("url") or ""
            if not url:
                raise ProviderError(provider, "回應沒有圖片 URL")
            data = providers.download(url)
    except ProviderError as exc:
        _image_busy_set(pid, sid, False)
        q = _quota_error(exc, provider, model)
        return q if q is not None else (jsonify(error=str(exc)), 502)
    except BaseException:
        _image_busy_set(pid, sid, False)
        raise

    name = f"{sid}-{uuid.uuid4().hex[:6]}{_ext_from_bytes(data, url)}"
    (media_dir(pid) / name).write_bytes(data)
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
        if not shot:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        shot["image"] = name
        if shot.get("status") != "video_queued":  # 影片任務進行中 → 保留 video_queued（避免看似沒在跑）
            shot["status"] = "image_ready"
        shot.pop("image_busy", None)
        save_project(plan)
        return jsonify(shot=shot, image_url=f"/media/{pid}/{name}", provider=provider, model=model)


IMAGE_BUSY_TTL = 600  # 秒；同步產圖最長等待，超過視為殘留（服務重啟／連線中斷）


def _image_busy_active(shot: dict) -> bool:
    try:
        return time.time() - float(shot.get("image_busy") or 0) < IMAGE_BUSY_TTL
    except (TypeError, ValueError):
        return False


def _image_busy_claim(pid: str, sid: str, force: bool = False) -> bool:
    """鎖內原子「檢查＋標記」：已在生成中（未逾時）且非 force → False。"""
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return False
        shot = next((x for x in plan.get("shots") or [] if x["id"] == sid), None)
        if not shot:
            return False
        if _image_busy_active(shot) and not force:
            return False
        shot["image_busy"] = round(time.time(), 1)
        save_project(plan)
        return True


def _image_busy_set(pid: str, sid: str, on: bool) -> None:
    """關鍵影格「生成中」標記寫進專案檔：換頁／重新整理回來仍顯示生成中，並擋重複送出（避免重複計費）。"""
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return
        shot = next((x for x in plan.get("shots") or [] if x["id"] == sid), None)
        if not shot or (not on and "image_busy" not in shot):
            return
        if on:
            shot["image_busy"] = round(time.time(), 1)
        else:
            shot.pop("image_busy", None)
        save_project(plan)


# STAB-01：地端 GPU 同時生成數上限（預設 1）。超過的任務排隊等候，避免多人同時生成把顯存打爆。
LOCAL_GPU_CONCURRENCY = max(1, int(__import__("os").environ.get("REACH_LOCAL_GPU_CONCURRENCY") or 1))
_LOCAL_GPU_SLOTS = threading.BoundedSemaphore(LOCAL_GPU_CONCURRENCY)
ORPHAN_LOCAL_JOB_MESSAGE = "服務重啟，地端生成已中斷，請重新生成"


def recover_orphan_local_jobs() -> int:
    """STAB-01：地端生成跑在服務內的背景執行緒，服務重啟後必然中斷。
    啟動時把仍標示 queued/running 的地端 job 改為 error，避免前端永遠轉圈。
    雲端 job（遠端 task_id）重啟後仍可輪詢，不動。

    START-01 P1-5：背景 script job（kind=script，無 task_id）重啟後同樣中斷——
    queued/running → 重新排入一次（attempts 上限 1）；超過上限 → error「伺服器重啟中斷」；
    cancelling → cancelled。回傳處理筆數。"""
    from reach_video.store import JOBS, _atomic_write

    n = 0
    reschedule: list[dict] = []
    for jf in sorted(JOBS.glob("*.json")):
        try:
            job = json.loads(jf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if job.get("state") not in ("queued", "running", "cancelling"):
            continue
        if job.get("kind") in ("script", "proposal"):  # NOVICE-01：proposal job 與 script job 同規則
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            if job.get("state") == "cancelling":
                job.update(state="cancelled", updated_at=now)
            elif int(job.get("attempts") or 0) < 1:  # 重啟後重排一次（上限 1）
                job.update(attempts=int(job.get("attempts") or 0) + 1, state="queued", updated_at=now)
                reschedule.append(job)
            else:
                job.update(state="error", message="伺服器重啟中斷", updated_at=now)
            _atomic_write(jf, job)
            n += 1
            continue
        if not str(job.get("task_id") or "").startswith("local-"):
            continue
        job.update(state="error", message=ORPHAN_LOCAL_JOB_MESSAGE)
        _atomic_write(jf, job)
        n += 1
    for job in reschedule:  # 鎖外重排 worker（job 已落盤為 queued）；kind 決定 worker
        if job.get("kind") == "proposal":
            threading.Thread(target=_proposal_job_worker, args=(job, job.get("project_id")),
                             daemon=True, name=f"proposal-{job['id']}").start()
        else:
            threading.Thread(target=_script_job_worker, args=(job, job.get("project_id"), {}),
                             daemon=True, name=f"script-{job['id']}").start()
    return n


def _job_still_active(jid: str) -> bool:
    """§4 worker 終態協定：job 檔仍在且狀態仍是 queued/running 才繼續（取消／隨專案
    hard delete → False，編號16）。"""
    try:
        return load_job(jid).get("state") in ("queued", "running")
    except (FileNotFoundError, ValueError):
        return False


def _local_wan_worker(job: dict, plan_id: str, sid: str, prompt: str, duration: int, ratio: str, provider: str, steps: int | None = None) -> None:
    """地端服務是同步端點（數分鐘），用背景執行緒跑並更新 job/shot。"""
    try:
        if provider == "local-ltx":
            # LTX 對英文短 prompt 明顯較好；用 LLM 轉譯/濃縮，失敗就用原文
            try:
                prompt = providers.chat(
                    "aliyun", "qwen3.7-plus",
                    [{"role": "user", "content": (
                        "Convert this shot description into ONE concise English cinematic video prompt, "
                        "max 60 words, describe only what is visible on screen, no quotes, no explanations:\n" + prompt
                    )}],
                    max_tokens=160,
                ) or prompt
            except ProviderError:
                pass
        with _LOCAL_GPU_SLOTS:  # STAB-01：GPU 排隊
            if not _job_still_active(job["id"]):  # 排隊期間被取消或刪除 → 不佔 GPU
                return
            result = providers.local_wan_generate(
                prompt, provider=provider, duration=duration, ratio=ratio,
                resolution="720P" if provider == "local-wan" else "720p", steps=steps,
            )
        # §4 worker 終態協定：download 前重讀 job 檔——已取消或隨專案 hard delete → 丟棄結果
        if not _job_still_active(job["id"]):
            return
        data = providers.download(result["url"], timeout=900)
        if not _job_still_active(job["id"]):  # 編號16：download 後再重讀一次終態
            return
        with project_lock(plan_id):  # §3.1：寫回前鎖內重讀 job 與 project
            try:
                fresh = load_job(job["id"])
                plan = load_project(plan_id)
            except (FileNotFoundError, ValueError):
                return  # hard delete → 不重建 job 檔、不建 media 目錄、不回寫
            if fresh.get("state") not in ("queued", "running"):
                return  # 已取消 → 丟棄結果：不覆蓋取消狀態、不寫 media
            name = f"{sid}-{uuid.uuid4().hex[:6]}.mp4"
            (media_dir(plan_id) / name).write_bytes(data)
            fresh.update(state="succeeded", video=name, video_url=f"/media/{plan_id}/{name}", meta=result.get("meta"),
                         finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
            save_job(fresh)
            _shot_video_writeback(plan, fresh, name, len(data))  # P0：舊任務只留版本不覆蓋
            save_project(plan)
    except Exception as exc:  # noqa: BLE001 — 任何失敗都要落成 job.error（但不重建已刪除的 job）
        with project_lock(plan_id):  # F2：與成功路徑同守衛——鎖內重讀 job 與 project
            try:
                fresh = load_job(job["id"])
                load_project(plan_id)
            except (FileNotFoundError, ValueError):
                return  # hard delete → 不重建 job 檔、不建 media 目錄、不回寫
            if fresh.get("state") not in ("queued", "running"):
                return  # 已取消／終態 → 不覆寫
            fresh.update(state="error", message=str(exc)[:300])
            save_job(fresh)
            _shot_job_failed(fresh)


VIDEO_PENDING_TTL = 300  # 秒；送出中佔位（雲端 video_create 最長約 120s）逾時視為殘留


def _video_claim(pid: str, sid: str, force: bool = False):
    """P0／R-03：鎖內檢查「進行中任務／送出中佔位」並寫入佔位。回 None＝取得；否則回 409 response。"""
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)
        shot = next((x for x in plan.get("shots") or [] if x["id"] == sid), None)
        if not shot:
            raise ws.not_found()
        try:
            pending = time.time() - float(shot.get("video_pending") or 0) < VIDEO_PENDING_TTL
        except (TypeError, ValueError):
            pending = False
        if pending:  # 送出中（另一個請求正在呼叫 Provider）→ 連 force 也不放行，避免雙計費
            return jsonify(error=f"{sid} 影片任務送出中，請稍候", code="video_busy"), 409
        if shot.get("video_job") and not force:
            try:
                prev = load_job(shot["video_job"])
            except (FileNotFoundError, ValueError):
                prev = None
            if prev and prev.get("state") in ("queued", "running", "cancelling"):
                return jsonify(error=f"{sid} 已有影片任務進行中（{prev.get('provider')}，{prev.get('created_at')}），"
                                     "要改用其他來源請先取消舊任務", code="video_busy", job=prev), 409
        shot["video_pending"] = round(time.time(), 1)
        save_project(plan)
    return None


def _video_release(pid: str, sid: str) -> None:
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return
        shot = next((x for x in plan.get("shots") or [] if x["id"] == sid), None)
        if shot and "video_pending" in shot:
            shot.pop("video_pending", None)
            save_project(plan)


def _job_elapsed(job: dict, end: float | None = None) -> int | None:
    """job 從送出（created_at）到完成（finished_at，無則 end／現在）的秒數；資料不足回 None。"""
    def ts(v):
        try:
            return time.mktime(time.strptime(str(v), "%Y-%m-%d %H:%M:%S"))
        except (TypeError, ValueError):
            return None
    t0 = ts(job.get("created_at"))
    t1 = ts(job.get("finished_at")) or end or time.time()
    if t0 is None or t1 < t0:
        return None
    return int(round(t1 - t0))


def _shot_video_writeback(plan: dict, job: dict, name: str, size_bytes: int | None = None) -> bool:
    """P0／B3：影片結果一律存成 video_versions；僅當 shot.video_job 仍指向此 job 才設為正式影片。
    回 True＝已設為正式；False＝較舊任務，只留版本不覆蓋。須在 project_lock 內呼叫（呼叫端負責 save）。"""
    shot = next((s for s in plan.get("shots") or [] if s["id"] == job.get("shot_id")), None)
    if not shot:
        return False
    versions = shot.setdefault("video_versions", [])
    if not any(isinstance(v, dict) and v.get("source_job_id") == job.get("id") for v in versions):
        versions.append(_shot_version(shot, "video", file=name, provider=job.get("provider", ""),
                                      model=job.get("model") or "", prompt=shot.get("positive_prompt") or "",
                                      params={"duration": job.get("duration")}, source_job_id=job.get("id"),
                                      source_asset_version_ids=job.get("source_asset_version_ids")))
    current = shot.get("video_job")
    if current and current != job.get("id"):
        return False  # 已有較新任務接手 → 不覆蓋正式影片
    ver = next(v for v in versions if isinstance(v, dict) and v.get("source_job_id") == job.get("id"))
    shot["video"] = name
    shot["status"] = "video_ready"
    shot["active_video_version_id"] = ver["asset_version_id"]
    shot.pop("video_error", None)
    shot["video_meta"] = {
        "provider": job.get("provider"), "model": job.get("model"), "task_id": job.get("task_id"),
        "requested_seconds": job.get("duration"), "prompt": shot.get("positive_prompt"),
        "camera": shot.get("camera"), "camera_zh": shot.get("camera_zh"),
        "character_ids": shot.get("character_ids") or [],
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"), "file": name, "size_bytes": size_bytes,
        "gen_seconds": _job_elapsed(job),
    }
    return True


def reconcile_stuck_shots() -> int:
    """分鏡仍標 video_queued、但它指向的 job 已終態失敗／取消（例：重啟把地端任務判中斷）→
    退回 image_ready 並寫入失敗原因，避免「看似在排隊卻沒有任何進度」。冪等；回處理筆數。"""
    from reach_video.store import JOBS

    n = 0
    for jf in sorted(JOBS.glob("*.json")):
        try:
            job = json.loads(jf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if job.get("kind") != "video" or job.get("node_id") or job.get("state") not in ("error", "failed", "cancelled"):
            continue
        pid = job.get("project_id")
        if not pid:
            continue
        try:
            with project_lock(pid):
                plan = load_project(pid)
                shot = next((x for x in plan.get("shots") or [] if x["id"] == job.get("shot_id")), None)
                if shot and shot.get("video_job") == job.get("id") and shot.get("status") == "video_queued":
                    if job.get("state") == "cancelled" and not job.get("message"):
                        job = {**job, "message": "任務已取消"}
                    _shot_job_failed(job)
                    n += 1
        except (FileNotFoundError, ValueError, OSError):
            continue
    return n


def repair_video_writebacks() -> int:
    """P0／R-02：job 已 succeeded（有 video）但 shot 仍指向此 job 而未回寫 → 補寫。冪等；回補寫筆數。"""
    from reach_video.store import JOBS

    n = 0
    for jf in sorted(JOBS.glob("*.json")):
        try:
            job = json.loads(jf.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if job.get("kind") != "video" or job.get("state") != "succeeded" or job.get("node_id"):
            continue
        name, pid = job.get("video"), job.get("project_id")
        if not name or not pid or not _MEDIA_NAME.fullmatch(str(name)):
            continue
        try:
            with project_lock(pid):
                plan = load_project(pid)
                shot = next((s for s in plan.get("shots") or [] if s["id"] == job.get("shot_id")), None)
                if not shot or shot.get("video_job") != job.get("id") or shot.get("video") == name:
                    continue
                path = media_dir(pid) / name
                if not path.is_file():
                    continue
                if _shot_video_writeback(plan, job, name, path.stat().st_size):
                    save_project(plan)
                    n += 1
        except (FileNotFoundError, ValueError, OSError):
            continue
    return n


@app.post("/api/projects/<pid>/shots/<sid>/video")
@ws.requires("project:write")
def api_shot_video(pid: str, sid: str):
    body = request.get_json(silent=True) or {}
    provider = body.get("provider")
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
    if not shot:
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    # P0／R-03：鎖內佔位（檢查＋標記同一臨界區），併發雙擊只會有一個通過；失敗路徑一律釋放
    busy = _video_claim(pid, sid, force=bool(body.get("force")))
    if busy is not None:
        return busy
    try:
        return _api_shot_video_submit(pid, sid, body)
    finally:
        _video_release(pid, sid)


def _api_shot_video_submit(pid: str, sid: str, body: dict):
    """api_shot_video 本體（已持有佔位）。成功時於鎖內寫 video_job；佔位由呼叫端 finally 釋放。"""
    provider = body.get("provider")
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
    if not shot:
        raise ws.not_found()  # 編號32：統一 404 body（D34）

    route_provider, route_model = resolve("video", plan)
    provider = provider or shot.get("video_provider") or route_provider
    model = body.get("model") or (route_model if provider == route_provider else None) or (
        (providers.comfyui.default("video", provider) or "") if is_comfy(provider)
        else {
            "volcano": "doubao-seedance-2-5-flash-261115",
            "volcano-plan": "doubao-seedance-2.5",
            "minimax": "MiniMax-H3",
            "local-wan": "wan2.2-ti2v-5b",
            "local-ltx": "ltxv-2b-0.9.x",
            "local-h3": "minimax-h3-ncnn",
            "local-tela": "minimax-h3",
        }.get(provider, "doubao-seedance-2-5-flash-261115"))
    prompt = pipeline.compile_prompt(shot, plan)
    duration = int(body.get("duration") or min(30, max(3, round(shot["duration_seconds"]))))
    duration = max(1, min(30, duration))
    steps = body.get("steps")

    if provider in ("local-wan", "local-ltx", "local-h3"):
        job = {
            "id": uuid.uuid4().hex[:12],
            "kind": "video",
            "provider": provider,
            "model": {"local-ltx": "ltxv-2b-0.9.x", "local-wan": "wan2.2-ti2v-5b", "local-h3": "minimax-h3-ncnn"}[provider],
            "project_id": pid,
            "shot_id": sid,
            "task_id": f"local-{uuid.uuid4().hex[:8]}",
            "state": "running",
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "duration": duration,
            "source_asset_version_ids": _shot_image_version_ids(shot),
            "note": "地端同步生成，5s 約 2–4 分鐘",
        }
        with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_canvas_put）
            try:
                plan = load_project(pid)
            except (FileNotFoundError, ValueError):
                return jsonify(error="找不到專案"), 404
            _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
            shot = next((s for s in plan["shots"] if s["id"] == sid), None)
            if not shot:
                raise ws.not_found()  # 編號32：統一 404 body（D34）
            save_job(job)
            shot["video_job"] = job["id"]
            shot["status"] = "video_queued"
            shot.pop("video_error", None)
            shot.pop("video_error_at", None)
            shot.pop("video_pending", None)
            save_project(plan)
        threading.Thread(
            target=_local_wan_worker,
            args=(job, pid, sid, prompt, duration, plan.get("ratio", "16:9"), provider, steps),
            daemon=True,
        ).start()
        return jsonify(job=job)

    # 各家的參數規格不同
    resolution = body.get("resolution", "720p")
    if is_tela(provider):
        resolution = body.get("resolution") or "768P"  # Tela 官方格線：0.98MP≈768P
    first_frame_uri = None
    if provider == "minimax":
        if str(model).startswith("MiniMax-H3"):
            duration = max(4, min(15, duration))
            resolution = body.get("resolution") or "768P"
            # I2V 一致性：若該鏡已有關鍵影格，預設當首幀
            if body.get("use_first_frame", True) and shot.get("image"):
                import base64 as _b64

                img_path = media_dir(pid) / shot["image"]
                if img_path.is_file():
                    ext = img_path.suffix.lower().lstrip(".") or "png"
                    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
                    first_frame_uri = f"data:image/{mime};base64,{_b64.b64encode(img_path.read_bytes()).decode()}"
        else:
            duration = 10 if duration > 6 else 6
            resolution = body.get("resolution") or "768P"
    elif is_comfy(provider) and body.get("use_first_frame", True) and shot.get("image"):
        img_path = media_dir(pid) / shot["image"]
        if img_path.is_file():
            first_frame_uri = _data_uri(img_path)  # workflow 沒有 {{image}} 時會自動忽略
    elif is_tela(provider) and body.get("use_first_frame", True) and shot.get("image"):
        img_path = media_dir(pid) / shot["image"]
        if img_path.is_file():
            first_frame_uri = _data_uri(img_path)  # I2V 一致性：上傳關鍵影格當首幀

    try:
        created = providers.video_create(
            provider, model, prompt, duration=duration,
            resolution=resolution, ratio=plan.get("ratio", "16:9"),
            first_frame_data_uri=first_frame_uri,
        )
    except ProviderError as exc:
        # M4：額度不足在 job 建立（下方）之前短路 → 不留下殘缺 job
        q = _quota_error(exc, provider, model)
        return q if q is not None else (jsonify(error=str(exc)), 502)

    job = {
        "id": uuid.uuid4().hex[:12],
        "kind": "video",
        "provider": provider,
        "model": model,
        "project_id": pid,
        "shot_id": sid,
        "task_id": created["task_id"],
        "state": "queued",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "duration": duration,
        "source_asset_version_ids": _shot_image_version_ids(shot),
    }
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
        if not shot:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        save_job(job)
        shot["video_job"] = job["id"]
        shot["status"] = "video_queued"
        shot.pop("video_error", None)
        shot.pop("video_error_at", None)
        shot.pop("video_pending", None)
        save_project(plan)
        return jsonify(job=job)


@app.get("/api/jobs/<jid>")
@ws.requires("project:read")
def api_job_status(jid: str):
    try:
        job = load_job(jid)
    except (FileNotFoundError, ValueError):
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    # Finding C（s2a r1-omp P2）＋Codex r2 P2：viewer 純唯讀——預檢用 raw 讀
    # _project_ws（不觸發 _migrate_plan 落盤）；write 授權通過後，後續 _job_*
    # 內的 load_project（含惰性遷移）才被允許（D48 P2-②）。
    # dev anon（無 IAM，S1 開發模式）維持原 wiring：專案未標記 workspace_id 仍可推進；
    # production（IAM 啟用）fail-closed：未標記／無 write → 不推進、不落盤。
    if not iam_http._dev_anonymous():
        try:
            wid = _project_ws(job["project_id"])
        except ws.AuthzError:
            wid = None
        if wid is None:
            raise ws.not_found()  # P0／R-04：專案不存在或未標記 → 不洩漏 job 中繼資料
        try:
            ws.authorize("read", wid)
        except ws.AuthzError:
            raise ws.not_found()  # 非工作區成員 → 404（與任務清單過濾一致）
        if not _user_can_write({"workspace_id": wid}):
            return jsonify(job=job)
    guarded = _job_terminal_guard(jid, known=job)  # §4 終態守衛：已取消／檔案已刪 → 不再推進
    if guarded is not None:
        return jsonify(job=guarded)
    if job.get("kind") in ("script", "proposal") or job.get("provider") in ("local-wan", "local-ltx", "local-h3"):
        # START-01 P1-8：script job 由背景 worker 直接更新 job 檔（無 provider/task_id，
        # 不需向 Provider 輪詢）；NOVICE-01：proposal job 同規則（否則落進 video_poll →
        # KeyError 'provider' → 500，前端永遠停在「生成中」）。
        # 讀取隔離走既有 wiring（job→專案→workspace→authorize）。
        return jsonify(job=job)
    try:
        state = providers.video_poll(job["provider"], job["task_id"], job.get("model"))
    except ProviderError as exc:
        job = _job_apply(jid, job, {"state": "error", "message": str(exc)[:300]})
        if job.get("node_id"):
            _canvas_job_finish(job)
        return jsonify(job=job)

    if state["state"] == "succeeded":
        url = state.get("url")
        if not url:
            job = _job_apply(jid, job, {"state": "error", "message": "模型回報成功但沒有 URL"})
            if job.get("node_id"):
                _canvas_job_finish(job)
            return jsonify(job=job)
        try:
            data = providers.download(url, timeout=300)
        except ProviderError as exc:
            job = _job_apply(jid, job, {"state": "error", "message": str(exc)[:300]})
            if job.get("node_id"):
                _canvas_job_finish(job)
            return jsonify(job=job)
        guarded = _job_terminal_guard(jid, known=job)  # 下載期間被取消 → 丟棄、不寫 media（§4）
        if guarded is not None:
            return jsonify(job=guarded)
        job = _job_finish_download(jid, job, url, data)
    else:
        updates = {"state": state["state"]}
        if state.get("message"):
            updates["message"] = str(state["message"])[:300]
        job = _job_apply(jid, job, updates)
    if job.get("node_id"):
        _canvas_job_finish(job)
    return jsonify(job=job)


def _job_finish_download(jid: str, job: dict, url: str, data: bytes) -> dict:
    """§4 終態協定（succeeded 寫回，編號18）：鎖內重讀 job 與 project；任一已隨 hard
    delete 消失或 job 已進終態 → 丟棄結果（不重建 job 檔、不建 media 目錄、不回寫專案）。"""
    pid = job["project_id"]
    try:
        with project_lock(pid):  # P0／R-02：媒體、job 終態、shot 回寫同一臨界區
            fresh = load_job(jid)
            plan = load_project(pid)
            if fresh.get("state") not in ("queued", "running"):
                return fresh
            vext = ".webm" if ".webm" in (url or "").lower() else ".mp4"
            name = f"{job['shot_id']}-{uuid.uuid4().hex[:6]}{vext}"
            (media_dir(pid) / name).write_bytes(data)
            fresh.update(state="succeeded", video=name, video_url=f"/media/{pid}/{name}",
                         finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
            save_job(fresh)
            _shot_video_writeback(plan, fresh, name, len(data))  # 舊任務只留版本不覆蓋
            save_project(plan)
    except (FileNotFoundError, ValueError):
        return job
    return fresh


@app.post("/api/projects/<pid>/film")
@ws.requires("project:write")
def api_project_film(pid: str):
    """Studio ④ 合成成片：依分鏡順序串接各鏡影片（轉場／旁白／環境底噪可選），結果記在 plan["film"]。"""
    body = request.get_json(silent=True) or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    ffmpeg = _ffbin("ffmpeg")
    if not ffmpeg or not _ffbin("ffprobe"):
        return jsonify(error="伺服器找不到 ffmpeg／ffprobe（brew install ffmpeg）"), 500
    shots = plan.get("shots") or []
    if not shots:
        return jsonify(error="專案沒有分鏡"), 400
    nar_file = plan.get("narration_audio")
    opts = film.normalize_opts(body, bool(nar_file))
    try:
        out = film.run(media_dir(pid), shots, plan.get("ratio", "16:9"), opts, nar_file, ffmpeg,
                       _ffprobe, lambda f: bool(_MEDIA_NAME.fullmatch(f)))
    except (RuntimeError, OSError, ValueError) as exc:
        return jsonify(error=str(exc)[:400]), 400
    out["url"] = f"/media/{pid}/{out['file']}"
    out["cover_url"] = f"/media/{pid}/{out['cover']}" if out.get("cover") else None
    out["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)
        plan["film"] = out
        save_project(plan)
    return jsonify(film=out)


@app.post("/api/projects/<pid>/tts")
@ws.requires("project:write")
def api_project_tts(pid: str):
    body = request.get_json(silent=True) or {}
    voice = body.get("voice", "male-qn-qingse")
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    _voice_guard(plan)  # D29：專案綁他人的克隆音色 → 404
    if isinstance(voice, str) and voices.is_clone(voice) and not (g.get("user") and voices.clone_owned_by(voice, g.user["id"])):
        return jsonify(error="找不到專案"), 404  # D29：他人克隆 → 404（is_clone 已含目錄 cloned）
    provider, model = resolve("tts", plan, body)
    text = str(body.get("text") or plan.get("narration") or "").strip()
    narration_fallback = False
    if not text:
        text = plan["idea"]
        narration_fallback = True
    try:
        audio = providers.tts(provider, model, text[:2000], voice)
    except ProviderError as exc:
        return jsonify(error=str(exc)), 502
    name = f"narration-{uuid.uuid4().hex[:6]}.mp3"
    (media_dir(pid) / name).write_bytes(audio)
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        if narration_fallback:
            plan["narration"] = text
        plan["narration_audio"] = name
        save_project(plan)
    return jsonify(audio_url=f"/media/{pid}/{name}", bytes=len(audio))


@app.post("/api/projects/<pid>/narration")
@ws.requires("project:write")
def api_project_narration(pid: str):
    body = request.get_json(silent=True) or {}
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        plan["narration"] = str(body.get("text", ""))[:2000]
        save_project(plan)
        return jsonify(ok=True, narration=plan["narration"])


# --------------------------------------------------------------------- media/docs
ALLOWED_UPLOAD_EXT = {".mp4", ".mov", ".webm", ".png", ".jpg", ".jpeg", ".webp", ".mp3", ".wav", ".m4a"}


@app.post("/api/projects/<pid>/uploads")
@ws.requires("project:write")
def api_upload(pid: str):
    """上傳素材（影片/圖片/音訊）到專案的 media 目錄，回傳可直接播放的 URL。"""
    with project_lock(pid):  # §3.1：寫入前鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)  # 確認專案存在
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        files = request.files.getlist("files") or ([request.files["file"]] if "file" in request.files else [])
        if not files:
            return jsonify(error="沒有檔案"), 400
        saved = []
        dest_dir = media_dir(pid)
        for f in files:
            ext = Path(f.filename or "").suffix.lower()
            if ext not in ALLOWED_UPLOAD_EXT:
                return jsonify(error=f"不支援的格式：{ext or '(無副檔名)'}"), 400
            name = f"upload-{uuid.uuid4().hex[:8]}{ext}"
            f.save(dest_dir / name)
            saved.append({"name": name, "url": f"/media/{pid}/{name}",
                          "size": (dest_dir / name).stat().st_size})
        return jsonify(uploads=saved)


@app.get("/api/projects/<pid>/uploads")
@ws.requires("project:read")
def api_uploads_list(pid: str):
    try:
        load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    d = media_dir(pid)
    items = sorted(({"name": p.name, "url": f"/media/{pid}/{p.name}", "size": p.stat().st_size}
                    for p in d.glob("upload-*")), key=lambda x: x["name"], reverse=True)
    return jsonify(uploads=items)


ASSET_TYPES = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
               ".mp4": "video", ".mov": "video", ".webm": "video",
               ".mp3": "audio", ".wav": "audio", ".m4a": "audio"}


@app.get("/api/assets")
@ws.requires("project:list")
def api_assets():
    """素材庫：彙整所有專案 media 目錄下的圖片／影片／音訊（新到舊）。"""
    wids = _visible_wids()  # §3：列表先過本人 workspace 集合過濾（fail-closed）
    # D46 P2-3（Codex r1）：?workspace_id 篩選語義與 /api/projects 一致（非成員→404）
    wid_filter = request.args.get("workspace_id")
    if wid_filter:
        if wids is not None and wid_filter not in wids:
            raise ws.not_found()
        wids = {wid_filter}
    items = []
    for proj in list_projects():
        if wids is not None and proj.get("workspace_id") not in wids:
            continue
        d = media_dir(proj["id"])
        for f in d.iterdir():
            kind = ASSET_TYPES.get(f.suffix.lower())
            if not kind or not f.is_file():
                continue
            st = f.stat()
            items.append({"name": f.name, "type": kind, "size": st.st_size, "mtime": st.st_mtime,
                          "url": f"/media/{proj['id']}/{f.name}",
                          "project_id": proj["id"], "project_title": proj.get("title") or proj["id"]})
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return jsonify(assets=items[:500])


# --------------------------------------------------------------------- canvas（節點工作流）
CANVAS_KINDS = {"text": "script", "image": "keyframe", "video": "video", "audio": "tts", "compose": ""}
COMPOSE_TRANSITIONS = {"cut", "fade", "fadeblack", "dissolve"}
CANVAS_RATIOS = {"16:9": "1280x720", "9:16": "720x1280", "1:1": "1024x1024", "4:3": "1024x768",
                 "3:4": "768x1024", "21:9": "1512x648"}
_NODE_ID = re.compile(r"N\d{1,5}")
_MEDIA_NAME = re.compile(r"[A-Za-z0-9._-]{1,80}")
_KIND_EXTS = {
    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif"},
    "video": {".mp4", ".webm", ".mov", ".m4v"},
    "audio": {".mp3", ".wav", ".m4a", ".ogg"},
}


def _clean_params(kind: str, params: dict) -> dict:
    out = {k: params[k] for k in ("ratio", "duration", "resolution", "voice") if k in params}
    if kind == "video" and "audio" in params:
        out["audio"] = params["audio"] is not False
    if kind == "compose":
        out = {"transition": params.get("transition") if params.get("transition") in COMPOSE_TRANSITIONS else "cut"}
        try:
            out["tdur"] = max(0.2, min(2.0, float(params.get("tdur") or 0.5)))
        except (TypeError, ValueError):
            out["tdur"] = 0.5
        clips = []
        for c in (params.get("clips") or [])[:60]:
            if not isinstance(c, dict) or not _NODE_ID.fullmatch(str(c.get("id", ""))):
                continue
            def num(v):
                try:
                    return max(0.0, float(v or 0))
                except (TypeError, ValueError):
                    return 0.0
            lines = []
            for ln in (c.get("lines") or [])[:20]:
                if isinstance(ln, dict) and str(ln.get("text") or "").strip():
                    lines.append({"role": re.sub(r"[^\w-]", "", str(ln.get("role") or "narrator"))[:40] or "narrator",
                                  "text": str(ln["text"]).strip()[:500]})
            clips.append({"id": str(c["id"]), "on": c.get("on", True) is not False,
                          "cut_in": num(c.get("cut_in")), "cut_out": num(c.get("cut_out")),
                          "orig": c.get("orig") if c.get("orig") in ("keep", "duck", "mute") else "keep",
                          "lines": lines})
        out["clips"] = clips
    return out


def _ffbin(name: str) -> str | None:
    """找 ffmpeg/ffprobe：PATH 找不到時，再找 Homebrew 常見路徑（Finder／背景啟動時 PATH 常不完整）。"""
    hit = shutil.which(name)
    if hit:
        return hit
    for d in ("/usr/local/bin", "/opt/homebrew/bin", str(Path.home() / ".homebrew/bin"), "/usr/bin"):
        p = Path(d) / name
        if p.is_file():
            return str(p)
    return None


def _ffprobe(path: Path) -> tuple[float, bool, tuple[int, int]]:
    """回傳（秒數, 是否有音軌, (寬, 高)）。"""
    import subprocess as _sp

    r = _sp.run([_ffbin("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
                 "-show_entries", "format=duration", "-of", "json", str(path)],
                capture_output=True, text=True, timeout=30)
    info = json.loads(r.stdout or "{}")
    streams = info.get("streams") or []
    v = next((x for x in streams if x.get("codec_type") == "video"), {})
    return (float((info.get("format") or {}).get("duration") or 0),
            any(x.get("codec_type") == "audio" for x in streams),
            (int(v.get("width") or 1280), int(v.get("height") or 720)))


def _compose_clips(canvas: dict, node: dict) -> list[dict]:
    """上游影片節點，依面板排序；沒排過的依「分鏡 N」號碼、再依位置。"""
    by_id = {n["id"]: n for n in canvas.get("nodes") or []}
    ups = [by_id[e["from"]] for e in canvas.get("edges") or [] if e["to"] == node["id"] and e["from"] in by_id]
    ups = [n for n in ups if n["kind"] == "video" and (n.get("output") or {}).get("type") == "video"]
    def natural(n):
        m = re.search(r"分鏡\s*(\d+)", n.get("title") or "")
        return (int(m.group(1)) if m else 9999, n.get("y", 0), n.get("x", 0))
    saved = {c["id"]: (i, c) for i, c in enumerate((node.get("params") or {}).get("clips") or [])}
    ups.sort(key=lambda n: (saved[n["id"]][0] if n["id"] in saved else 10_000, natural(n)))
    out = []
    for n in ups:
        c = saved.get(n["id"], (0, {}))[1]
        out.append({"node": n, "on": c.get("on", True), "cut_in": c.get("cut_in", 0.0), "cut_out": c.get("cut_out", 0.0),
                    "orig": c.get("orig", "keep"), "lines": c.get("lines") or []})
    return out


def _compose_run(pid: str, canvas: dict, node: dict) -> dict:
    import subprocess as _sp

    ffmpeg = _ffbin("ffmpeg")
    if not ffmpeg or not _ffbin("ffprobe"):
        raise RuntimeError("伺服器找不到 ffmpeg／ffprobe（brew install ffmpeg）")
    clips = [c for c in _compose_clips(canvas, node) if c["on"]]
    if not clips:
        raise RuntimeError("請把已生成完成的影片節點連到這個合成節點")
    params = node.get("params") or {}
    trans, tdur = params.get("transition", "cut"), float(params.get("tdur") or 0.5)
    mdir = media_dir(pid)
    items = []
    for c in clips:
        f = (c["node"]["output"] or {}).get("file") or ""
        path = mdir / f
        if not _MEDIA_NAME.fullmatch(f) or not path.is_file():
            raise RuntimeError(f"{c['node'].get('title')} 的影片檔不存在")
        dur, has_a, size = _ffprobe(path)
        a = min(c["cut_in"], max(0.0, dur - 0.5))
        b = max(a + 0.5, dur - c["cut_out"])
        items.append({"path": path, "a": a, "b": b, "d": b - a, "audio": has_a, "size": size,
                      "vol": {"keep": 1.0, "duck": 0.25, "mute": 0.0}.get(c.get("orig"), 1.0), "lines": c.get("lines") or []})
    W, H = items[0]["size"]
    W, H = W - W % 2, H - H % 2
    if trans != "cut" and len(items) > 1:
        tdur = min(tdur, min(it["d"] for it in items) / 2)
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for it in items:
        args += ["-i", str(it["path"])]
    for it in items:  # 沒音軌的片段補靜音
        if not it["audio"]:
            args += ["-f", "lavfi", "-t", f"{it['d']:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
    fc, silent_idx = [], len(items)
    for i, it in enumerate(items):
        fc.append(f"[{i}:v]trim=start={it['a']:.3f}:end={it['b']:.3f},setpts=PTS-STARTPTS,"
                  f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
                  f"setsar=1,fps=24,format=yuv420p[v{i}]")
        if it["audio"]:
            fc.append(f"[{i}:a]atrim=start={it['a']:.3f}:end={it['b']:.3f},asetpts=PTS-STARTPTS,"
                      f"aresample=44100,aformat=channel_layouts=stereo,volume={it['vol']:.2f}[a{i}]")
        else:
            fc.append(f"[{silent_idx}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}]")
            silent_idx += 1
    n = len(items)
    if trans == "cut" or n == 1:
        fc.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vo][ao]")
    else:
        xf = {"fade": "fade", "fadeblack": "fadeblack", "dissolve": "dissolve"}[trans]
        prev_v, prev_a, offset = "v0", "a0", 0.0
        for i in range(1, n):
            offset += items[i - 1]["d"] - tdur
            ov, oa = ("vo", "ao") if i == n - 1 else (f"vx{i}", f"ax{i}")
            fc.append(f"[{prev_v}][v{i}]xfade=transition={xf}:duration={tdur:.3f}:offset={offset:.3f}[{ov}]")
            fc.append(f"[{prev_a}][a{i}]acrossfade=d={tdur:.3f}[{oa}]")
            prev_v, prev_a = ov, oa
    # 台詞／口白：依角色聲音表 TTS，對齊每段在成片中的起點
    dialog = []
    if any(it["lines"] for it in items):
        cast = voices.role_map(load_project(pid))
        tprov, tmodel = resolve("tts", load_project(pid))
        start = 0.0
        for i, it in enumerate(items):
            t = start + 0.3
            for ln in it["lines"]:
                role = cast.get(ln["role"]) or cast.get("narrator") or voices.clean_role({"id": "narrator"})
                f = _tts_cached(pid, tprov, tmodel, ln["text"], role)
                d, _, _ = _ffprobe(mdir / f)
                dialog.append((mdir / f, t))
                t += d + 0.25
            start += it["d"] - (tdur if trans != "cut" and n > 1 else 0)
    base_idx = len(items) + sum(1 for it in items if not it["audio"])
    for k, (path, t) in enumerate(dialog):
        args += ["-i", str(path)]
        ms = int(t * 1000)
        fc.append(f"[{base_idx + k}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[d{k}]")
    out_a = "ao"
    if dialog:
        fc.append("[ao]" + "".join(f"[d{k}]" for k in range(len(dialog)))
                  + f"amix=inputs={len(dialog) + 1}:duration=first:dropout_transition=0:normalize=0[am]")
        out_a = "am"
    name = f"compose-{node['id']}-{uuid.uuid4().hex[:6]}.mp4"
    args += ["-filter_complex", ";".join(fc), "-map", "[vo]", "-map", f"[{out_a}]",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(mdir / name)]
    r = _sp.run(args, capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg 合成失敗：" + (r.stderr or "")[-240:])
    total, _, _ = _ffprobe(mdir / name)
    return {"type": "video", "file": name, "url": f"/media/{pid}/{name}",
            "duration": round(total, 2), "clips": len(items), "transition": trans, "lines": len(dialog)}


def _tts_cached(pid: str, provider: str, model: str, text: str, role: dict) -> str:
    """同一音色＋文字只合成一次（存在專案 media）。"""
    import hashlib

    key = json.dumps([provider, model, text, role.get("voice_id"), role.get("speed"), role.get("pitch"),
                      role.get("vol"), role.get("emotion")], ensure_ascii=False)
    name = f"tts-{hashlib.sha1(key.encode()).hexdigest()[:12]}.mp3"
    path = media_dir(pid) / name
    if not path.is_file():
        path.write_bytes(providers.tts(provider, model, text, role.get("voice_id") or "male-qn-qingse",
                                       role.get("speed", 1.0), role.get("pitch", 0), role.get("vol", 1.0),
                                       role.get("emotion", "")))
    return name


def _default_canvas() -> dict:
    return {"nodes": [{"id": "N1", "kind": "video", "title": "影片節點 1", "x": 0, "y": 0,
                       "prompt": "", "model": "", "mode": "t2v",
                       "params": {"ratio": "16:9", "duration": 5, "resolution": "768P"},
                       "output": None, "status": "idle"}],
            "edges": [], "viewport": {"x": 0, "y": 0, "k": 1}}


def _clean_canvas(raw: dict, old: dict) -> dict:
    """只接受版面與設定；生成結果（output/status/job）以伺服器既有資料為準。"""
    old_nodes = {n["id"]: n for n in (old or {}).get("nodes") or []}
    nodes = []
    for n in (raw.get("nodes") or [])[:200]:
        nid = str(n.get("id", ""))
        kind = n.get("kind")
        if not _NODE_ID.fullmatch(nid) or kind not in CANVAS_KINDS:
            continue
        prev = old_nodes.get(nid, {})
        params = n.get("params") if isinstance(n.get("params"), dict) else {}
        nodes.append({
            "id": nid, "kind": kind,
            "title": str(n.get("title", ""))[:60],
            "x": float(n.get("x") or 0), "y": float(n.get("y") or 0),
            "prompt": str(n.get("prompt", ""))[:4000],
            "model": str(n.get("model", ""))[:120],
            "mode": str(n.get("mode", ""))[:20],
            "params": _clean_params(kind, params),
            "output": prev.get("output"), "status": prev.get("status", "idle"),
            "message": prev.get("message"), "job_id": prev.get("job_id"),
            "ran": prev.get("ran"),
            # 伺服器管理的欄位：client 不管理，從既有節點保留
            "shot_id": prev.get("shot_id"),
            "_source_shot_id": prev.get("_source_shot_id"),
            "_source_rev": prev.get("_source_rev"),
            "_diverged_fields": list(prev.get("_diverged_fields") or []),
        })
    ids = {n["id"] for n in nodes}
    edges, seen = [], set()
    for e in (raw.get("edges") or [])[:400]:
        a, b = str(e.get("from", "")), str(e.get("to", ""))
        if a in ids and b in ids and a != b and (a, b) not in seen:
            seen.add((a, b)); edges.append({"from": a, "to": b})
    vp = raw.get("viewport") if isinstance(raw.get("viewport"), dict) else {}
    viewport = {"x": float(vp.get("x") or 0), "y": float(vp.get("y") or 0),
                "k": max(0.2, min(2.5, float(vp.get("k") or 1)))}
    return {"nodes": nodes, "edges": edges, "viewport": viewport}


@app.get("/api/projects/<pid>/canvas")
@ws.requires("project:read")
def api_canvas_get(pid: str):
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    return jsonify(canvas=plan.get("canvas") or _default_canvas(), title=plan.get("title"))


def _canvas_text_context(plan: dict) -> str:
    """畫布文字節點沒有上游時的專案脈絡：作品腳本＋現有分鏡。

    實際案例（N3）：節點未連接上游，prompt 只有「請補完分鏡 8」，模型沒有任何依據，
    只能憑空杜撰世界觀。把工作台各作品的腳本與分鏡清單帶進 prompt，「補完第 N 鏡」
    這類指示才有對象。回傳空字串代表專案沒有可用的脈絡（維持原行為）。"""
    parts = [f"專案：{str(plan.get('title') or '').strip()}"]
    if str(plan.get("idea") or "").strip():
        parts.append(f"故事構想：{str(plan['idea']).strip()}")
    sessions = sorted(((plan.get("workbench") or {}).get("sessions") or {}).values(),
                      key=lambda s: str(s.get("updated") or ""))
    for ss in sessions:
        name = str(ss.get("title") or "未命名作品")
        script = str(ss.get("script") or "").strip()
        if script:
            parts.append(f"【作品：{name}】劇本：\n{script[:8000]}")
        shots = ss.get("shots") or []
        if shots:
            lines = []
            for i, s in enumerate(shots, 1):
                d = str(s.get("desc") or s.get("prompt") or "").strip()[:100]
                lines.append(f"{i}. {str(s.get('title') or '')}（{s.get('seconds', 5)}秒）{('— ' + d) if d else ''}")
            parts.append(f"【作品：{name}】現有分鏡：\n" + "\n".join(lines))
    return "\n\n".join(parts) if len(parts) > 1 else ""


@app.put("/api/projects/<pid>/canvas")
@ws.requires("project:write")
def api_canvas_put(pid: str):
    body = request.get_json(silent=True) or {}
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        old = plan.get("canvas") or {}
        canvas = _clean_canvas(body, old)
        _track_diverged(old, canvas)
        plan["canvas"] = canvas
        save_project(plan)
        return jsonify(canvas=plan["canvas"])


def _canvas_upstream(canvas: dict, nid: str) -> tuple[list[str], list[str]]:
    """回傳上游節點的 (文字輸出, 圖片檔名)。"""
    by_id = {n["id"]: n for n in canvas.get("nodes") or []}
    texts, images = [], []
    for e in canvas.get("edges") or []:
        if e["to"] != nid:
            continue
        out = (by_id.get(e["from"]) or {}).get("output") or {}
        if out.get("type") == "text" and out.get("text"):
            texts.append(out["text"])
        elif out.get("type") == "image" and _MEDIA_NAME.fullmatch(out.get("file") or ""):
            images.append(out["file"])
    return texts, images


def _canvas_model(node: dict, plan: dict) -> tuple[str, str]:
    step = CANVAS_KINDS[node["kind"]]
    if "|" in (node.get("model") or ""):
        prov, model = node["model"].split("|", 1)
        if valid_choice(step, prov, model):
            return prov, model
    return resolve(step, plan)


def _who() -> str:
    u = getattr(g, "user", None) or {}
    return u.get("display_name") or u.get("email") or "訪客"


def _shot_version(shot: dict, kind: str, *, file: str, provider: str = "", model: str = "",
                  prompt: str = "", negative: str = "", params: dict | None = None,
                  generation_id: str = "", source_node_id: str | None = None,
                  source_job_id: str | None = None, source_asset_version_ids: list[str] | None = None) -> dict:
    """建立一筆 AssetVersion 紀錄。metadata 依實際能力保存，無值留空、不捏造。"""
    return {
        "asset_version_id": f"av_{uuid.uuid4().hex[:12]}",
        "generation_id": generation_id or f"g_{uuid.uuid4().hex[:12]}",
        "asset_type": kind,
        "shot_id": shot.get("shot_id"),
        "file": file,
        "source_node_id": source_node_id,
        "source_job_id": source_job_id,
        "source_asset_version_ids": list(source_asset_version_ids or []),
        "provider": provider or "",
        "model": model or "",
        "prompt": prompt or "",
        "negative": negative or "",
        "params": params or {},
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "adopted_at": None,
        "adopted_by": None,
    }


def _find_shot(plan: dict, shot_id: str) -> dict | None:
    for ss in ((plan.get("workbench") or {}).get("sessions") or {}).values():
        for s in (ss.get("shots") or []):
            if isinstance(s, dict) and s.get("shot_id") == shot_id:
                return s
    return None


def _find_version(shot: dict, kind: str, *, generation_id: str = "", asset_version_id: str = "") -> dict | None:
    for v in (shot.get(f"{kind}_versions") or []):
        if generation_id and v.get("generation_id") == generation_id:
            return v
        if asset_version_id and v.get("asset_version_id") == asset_version_id:
            return v
    return None


def _media_file_ok(pid: str, file: str) -> bool:
    """驗證單一素材檔名合法、存在於本專案媒體根內且為一般檔案（含 symlink 逃逸防護）。"""
    file = str(file or "")
    if not _MEDIA_NAME.fullmatch(file) or file in (".", "..") or "/" in file or "\\" in file:
        return False
    try:
        path = (media_dir(pid) / file).resolve()
    except (OSError, ValueError):
        return False
    try:
        path.relative_to(media_dir(pid).resolve())
    except ValueError:
        return False  # symlink 指向媒體根外
    return path.is_file()


def _media_scope_ok(pid: str, node: dict) -> bool:
    """F07：驗證輸出素材確實存在於本專案媒體根內、為一般檔案（含 symlink 逃逸防護）。"""
    out = node.get("output") or {}
    file = str(out.get("file") or "")
    if not _media_file_ok(pid, file):
        return False
    url = str(out.get("url") or "")
    if url:
        m = re.search(r"/media/([a-f0-9]{10})/", url)
        if m and m.group(1) != pid:
            return False
    return True


def _active_version(shot: dict, kind: str) -> dict | None:
    """正式（active）版本的 version 紀錄：優先 active_*_version_id（F09 唯一指標），
    無指標時退回 file 比對（取最後一筆，相容 legacy/Studio 分鏡）。"""
    versions = shot.get(f"{kind}_versions") or []
    if not versions:
        return None
    active_id = shot.get(f"active_{kind}_version_id")
    if active_id:
        for v in versions:
            if isinstance(v, dict) and v.get("asset_version_id") == active_id:
                return v
    file = shot.get(kind)
    if file:
        matches = [v for v in versions if isinstance(v, dict) and v.get("file") == file]
        if matches:
            return matches[-1]
    return None


def _shot_image_version_ids(shot: dict) -> list[str]:
    """分鏡目前正式圖對應的版本 id（active 唯一指標；無紀錄 → 空清單）。"""
    active = _active_version(shot, "image")
    return [active["asset_version_id"]] if active and active.get("asset_version_id") else []


def _canvas_image_source_ids(canvas: dict, nid: str, limit: int | None = None) -> list[str]:
    """上游圖片節點的 generation_id（依邊序）；limit 限制張數（I2V 首幀 = 1、圖生圖 refs = 4）。"""
    by_id = {n["id"]: n for n in (canvas.get("nodes") or [])}
    out = []
    for e in (canvas.get("edges") or []):
        if e["to"] != nid:
            continue
        up = by_id.get(e["from"]) or {}
        o = up.get("output") or {}
        if o.get("type") != "image" or not _MEDIA_NAME.fullmatch(o.get("file") or ""):
            continue
        gid = (up.get("ran") or {}).get("generation_id") or o.get("generation_id")
        if gid:
            out.append(gid)
        if limit and len(out) >= limit:
            break
    return out


def _canvas_video_sources(canvas: dict, nid: str, mode: str = "t2v") -> list[str]:
    """影片節點「實際傳給 Provider」的上游圖片 generation_id（F10：只記實際使用者）。

    I2V 只傳邊序第一張有效圖片（images[0]）作為首幀；T2V 不傳任何圖片。故 I2V 回傳首幀
    那一張的 gid、其餘忽略；T2V 回傳空清單，不再從整張圖收集所有上游圖。"""
    if mode != "i2v":
        return []
    return _canvas_image_source_ids(canvas, nid, limit=1)


def _video_source_updated(shot: dict, video_version: dict) -> bool:
    """推導「正式圖是否已偏離該影片生成時實際使用的來源圖」（不落 flag，避免漂移）。

    影片 version.source_asset_version_ids 記的是生成時實際來源圖的 id——Workbench I2V 記
    asset_version_id、Canvas I2V 記上游候選圖 generation_id。目前正式圖版本的任一 id 出現在其中
    → 一致（False）；否則來源已更新（True）。無來源紀錄或不含版本時保守回傳 False。

    正式圖以 active_*_version_id 唯一指認（F09），無指標時退回 file 比對。"""
    src = set(video_version.get("source_asset_version_ids") or [])
    if not src:
        return False
    active = _active_version(shot, "image")
    if not active:
        return False
    if active.get("asset_version_id") in src or active.get("generation_id") in src:
        return False
    return True


def _track_diverged(old: dict, canvas: dict) -> None:
    """把 Canvas 端相較既有節點改動的 prompt/model/mode/params 累積進 _diverged_fields。"""
    prev_nodes = {n["id"]: n for n in (old or {}).get("nodes") or []}
    for n in (canvas.get("nodes") or []):
        prev = prev_nodes.get(n["id"])
        if not prev:
            continue
        diverged = set(n.get("_diverged_fields") or [])
        for field in ("prompt", "model", "mode", "params"):
            if prev.get(field) != n.get(field):
                diverged.add(field)
        n["_diverged_fields"] = sorted(diverged)


def _data_uri(path: Path) -> str:
    import base64 as _b64c

    ext = path.suffix.lower().lstrip(".") or "png"
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
    return f"data:image/{mime};base64,{_b64c.b64encode(path.read_bytes()).decode()}"


@app.post("/api/projects/<pid>/canvas/run")
@ws.requires("project:write")
def api_canvas_run(pid: str):
    """執行單一節點：文字／圖片／配音同步完成；影片建立任務後用 /api/jobs/<id> 輪詢。

    Provider 呼叫在鎖外執行；任何寫回（F01）都在 project_lock 內重讀節點後才 save，
    避免以請求開始時的舊快照覆蓋並發提交。"""
    body = request.get_json(silent=True) or {}
    nid = str(body.get("node_id", ""))
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    canvas = plan.get("canvas") or {}
    node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid), None)
    if not node:
        raise ws.not_found()  # 編號32：統一 404 body（D34）

    def commit(mutate):
        """F01：鎖內重讀並寫回節點。回傳 (plan, node)；節點消失回傳 (plan, None)。"""
        with project_lock(pid):
            try:
                p = load_project(pid)
            except (FileNotFoundError, ValueError):
                return None, None
            _ws_reverify("write", p)  # 編號13：鎖內重讀後重驗（§3.1）
            n = next((n for n in (p.get("canvas") or {}).get("nodes") or [] if n["id"] == nid), None)
            if n is None:
                return p, None
            mutate(n)
            save_project(p)
            return p, n

    if node["kind"] == "compose":
        try:
            out = _compose_run(pid, canvas, node)
        except (RuntimeError, OSError, ValueError) as exc:
            _p, n = commit(lambda n: n.update(status="error", message=str(exc)[:300]))
            return jsonify(error=str(exc)[:300], node=n), 400
        _p, n = commit(lambda n: n.update(output=out, status="done", message=None, job_id=None,
                                          ran={"provider": "ffmpeg", "model": out["transition"],
                                               "at": time.strftime("%Y-%m-%d %H:%M:%S")}))
        return jsonify(node=n)

    texts, images = _canvas_upstream(canvas, nid)
    prompt = "\n".join([*texts, node.get("prompt", "")]).strip()
    if not prompt and node["kind"] != "video":
        return jsonify(error="請輸入提示詞，或連接上游文字節點"), 400
    provider, model = _canvas_model(node, plan)
    params = node.get("params") or {}
    ratio = params.get("ratio") if params.get("ratio") in CANVAS_RATIOS else "16:9"

    def done(output: dict, *, negative: str = "", src_ids: list[str] | None = None,
             params: dict | None = None):
        gid = f"g_{uuid.uuid4().hex[:12]}"
        gen = {"provider": provider, "model": model, "prompt": prompt, "negative": negative,
               "params": params or {}, "source_asset_version_ids": list(src_ids or []),
               "source_job_id": None}
        output = {**output, "generation_id": gid, "generation": gen}
        _p, n = commit(lambda n: n.update(output=output, status="done", message=None, job_id=None,
                                          ran={"provider": provider, "model": model, "generation_id": gid,
                                               "at": time.strftime("%Y-%m-%d %H:%M:%S")}))
        return jsonify(node=n)

    try:
        if node["kind"] == "text":
            system = "你是影片編劇與提示詞工程師。依需求直接輸出內容，不要多餘說明。"
            user_prompt = prompt
            if not texts:
                ctx = _canvas_text_context(plan)
                if ctx:
                    user_prompt = (f"以下是本專案的脈絡資料：\n\n{ctx}\n\n---\n"
                                   f"請依據上述脈絡執行使用者指示：{node.get('prompt', '')}")
            text = providers.chat(provider, model, [{"role": "system", "content": system},
                                                    {"role": "user", "content": user_prompt}], max_tokens=1500)
            return done({"type": "text", "text": text.strip()}, params={"max_tokens": 1500})

        if node["kind"] == "image":
            refs = ([_data_uri(media_dir(pid) / f) for f in images[:4]]
                    if (provider in ("volcano", "volcano-plan") or is_comfy(provider)) else None)
            cap_err = image_size_allowed(provider, model, CANVAS_RATIOS[ratio])  # M4-1
            if cap_err:
                return jsonify(error=cap_err, code="unsupported_capability"), 422
            result = providers.image(provider, model, prompt, size=CANVAS_RATIOS[ratio], references=refs)
            url = result.get("url") or ""
            if result.get("b64"):
                import base64 as _b64img

                data = _b64img.b64decode(result["b64"])
            elif url:
                data = providers.download(url)
            else:
                raise ProviderError(provider, "回應沒有圖片")
            name = _save_generated_image(pid, data, url, f"canvas-{nid}")
            return done({"type": "image", "file": name, "url": f"/media/{pid}/{name}"},
                        src_ids=_canvas_image_source_ids(canvas, nid, limit=4) if refs else [],
                        params={"ratio": ratio, "size": CANVAS_RATIOS[ratio]})

        if node["kind"] == "audio":
            voice = params.get("voice") or "male-qn-qingse"
            audio = providers.tts(provider, model, prompt[:2000], voice)
            name = f"canvas-{nid}-{uuid.uuid4().hex[:6]}.mp3"
            (media_dir(pid) / name).write_bytes(audio)
            return done({"type": "audio", "file": name, "url": f"/media/{pid}/{name}"},
                        params={"voice": voice})

        # video
        if provider in ("local-wan", "local-ltx"):
            return jsonify(error="地端影片目前請在專案工作室使用，畫布暫只支援雲端影片模型"), 400
        if not prompt:
            return jsonify(error="請輸入提示詞，或連接上游文字節點"), 400
        duration = int(params.get("duration") or 5)
        resolution = str(params.get("resolution") or "768P")
        first_frame = None
        if node.get("mode") == "i2v" and not images:
            if not prompt:
                return jsonify(error="首幀模式需要連接上游的圖片節點（並已生成圖片）"), 400
            node["mode"] = "t2v"  # 上游沒有圖片：自動改用文字生成影片
        if node.get("mode") == "i2v":
            if not ((provider == "minimax" and model.startswith("MiniMax-H3")) or is_comfy(provider)
                    or is_tela(provider)):
                return jsonify(error="目前只有 MiniMax-H3、Tela Studio 與地端 ComfyUI 支援首幀生成影片"), 400
            first_frame = _data_uri(media_dir(pid) / images[0])
        if provider == "minimax":
            duration = max(4, min(15, duration)) if model.startswith("MiniMax-H3") else (10 if duration > 6 else 6)
        created = providers.video_create(provider, model, prompt, duration=max(1, min(30, duration)),
                                         resolution=resolution, ratio=ratio, first_frame_data_uri=first_frame,
                                         generate_audio=params.get("audio", True) is not False)
    except ProviderError as exc:
        # M4：額度不足不寫節點 status=error、不建 job（job 在下方）；回專屬 code 供 UI 顯示
        q = _quota_error(exc, provider, model)
        if q is not None:
            return q
        _p, n = commit(lambda n: n.update(status="error", message=str(exc)[:300]))
        return jsonify(error=str(exc)[:300], node=n), 502
    except (KeyError, ValueError, OSError) as exc:
        return jsonify(error=f"執行失敗：{exc}"[:300]), 500

    gid = f"g_{uuid.uuid4().hex[:12]}"
    src_ids = _canvas_video_sources(canvas, nid, node.get("mode") or "t2v")
    gen = {"provider": provider, "model": model, "prompt": prompt, "negative": "",
           "params": {"ratio": ratio, "duration": duration, "resolution": resolution,
                      "audio": params.get("audio", True) is not False},
           "source_asset_version_ids": list(src_ids or []),
           "source_job_id": None}  # 先建 job 再回填 id（下方）
    job = {"id": uuid.uuid4().hex[:12], "kind": "video", "provider": provider, "model": model,
           "project_id": pid, "shot_id": nid, "node_id": nid, "task_id": created["task_id"],
           "state": "queued", "created_at": time.strftime("%Y-%m-%d %H:%M:%S"), "duration": duration,
           "generation_id": gid, "source_asset_version_ids": src_ids}
    gen["source_job_id"] = job["id"]
    job["generation"] = gen
    save_job(job)
    _p, n = commit(lambda n: n.update(status="running", message=None, job_id=job["id"],
                                      ran={"generation_id": gid}))
    return jsonify(node=n, job=job)


def _canvas_job_finish(job: dict) -> None:
    """影片任務結束時，把結果寫回畫布節點。

    stale-job 守衛（F06）：鎖內重讀，僅當節點目前的 job_id 與 generation_id 仍對應本 job 時才
    寫回；舊 job 的 completion 只記入 job 檔，不覆蓋新成果。"""
    pid = job["project_id"]
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return
        node = next((n for n in (plan.get("canvas") or {}).get("nodes") or [] if n["id"] == job.get("node_id")), None)
        if not node:
            return
        if node.get("job_id") != job.get("id"):
            return  # 已非目前 job（新 job 已接手）→ 不寫回
        if job.get("generation_id") and (node.get("ran") or {}).get("generation_id") != job["generation_id"]:
            return
        if job.get("state") == "succeeded":
            gid = job.get("generation_id") or f"g_{uuid.uuid4().hex[:12]}"
            node.update(status="done", message=None, job_id=None,
                        output={"type": "video", "file": job["video"], "url": job["video_url"],
                                "generation_id": gid,
                                "source_asset_version_ids": list(job.get("source_asset_version_ids") or []),
                                "generation": job.get("generation")},
                        ran={"provider": job.get("provider"), "model": job.get("model"),
                             "generation_id": gid, "at": time.strftime("%Y-%m-%d %H:%M:%S")})
        elif job.get("state") in ("error", "failed"):
            node.update(status="error", message=job.get("message"))
        else:
            return
        save_project(plan)


def _activate_version(shot: dict, kind: str, version: dict) -> None:
    """把版本標為 active、記錄採用者／時間（一般採用與 F12 歷史還原共用）。"""
    version["adopted_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    version["adopted_by"] = _who()
    shot[kind] = version["file"]
    shot[f"active_{kind}_version_id"] = version["asset_version_id"]
    if kind == "image":
        shot["status"] = "image_ready"
    elif kind == "video":
        shot["status"] = "video_ready"


@app.post("/api/projects/<pid>/canvas/<nid>/adopt")
@ws.requires("project:write")
def api_canvas_adopt(pid: str, nid: str):
    """把 Canvas 節點的生成成果採用為某分鏡的正式版本（image/video/audio）。

    純指標變更：不重新生成、不搬檔、不呼叫 Provider。冪等以 generation_id 判斷；採用歷史
    版本只切回 active，不新增重複版本。OCC：body.rev 與 plan.rev 不符 → 409（鎖內重讀）。
    F12：body.asset_version_id 可明確還原既有版本（不需竄改節點生成紀錄）。"""
    body = request.get_json(silent=True) or {}
    kind = str(body.get("kind") or "")
    if kind not in ("image", "video", "audio"):
        return jsonify(error="kind 必須是 image / video / audio"), 400
    rev = body.get("rev")
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        if isinstance(rev, int) and not isinstance(rev, bool) and rev != int(plan.get("rev") or 0):
            return jsonify(error="專案已在其他分頁更新，請重新載入後再採用", conflict=True), 409
        node = next((n for n in (plan.get("canvas") or {}).get("nodes") or [] if n["id"] == nid), None)
        if not node:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        shot_id = str(body.get("shot_id") or node.get("shot_id") or "")
        shot = _find_shot(plan, shot_id)
        if not shot:
            return jsonify(error="找不到目標分鏡（請先選擇目標分鏡）"), 400
        av_id = str(body.get("asset_version_id") or "")
        if av_id:
            # F12：明確版本 ID 還原歷史——不需讀節點 output／竄改節點生成紀錄。
            version = _find_version(shot, kind, asset_version_id=av_id)
            if not version:
                return jsonify(error="找不到目標版本"), 400
            vfile = str(version.get("file") or "")
            if not _media_file_ok(pid, vfile):
                return jsonify(error="版本素材不屬於本專案媒體範圍，拒絕還原"), 400
            if kind in _KIND_EXTS and Path(vfile).suffix.lower() not in _KIND_EXTS[kind]:
                return jsonify(error="版本素材檔案類型與版本類型不符"), 400
            _activate_version(shot, kind, version)
            save_project(plan)
            return jsonify(ok=True, shot_id=shot.get("shot_id"), kind=kind, version=version)
        out = node.get("output") or {}
        if out.get("type") != kind:
            return jsonify(error=f"節點輸出類型不是 {kind}（請先生成）"), 400
        if node.get("status") != "done":
            return jsonify(error="節點尚未成功生成，無法採用"), 400
        if not _media_scope_ok(pid, node):
            return jsonify(error="素材不屬於本專案媒體範圍，拒絕採用"), 400
        file = str(out.get("file") or "")
        if not _MEDIA_NAME.fullmatch(file):
            return jsonify(error="輸出檔名不合法"), 400
        path = (media_dir(pid) / file).resolve()
        if kind in _KIND_EXTS and path.suffix.lower() not in _KIND_EXTS[kind]:
            return jsonify(error="素材檔案類型與節點類型不符"), 400
        ran = node.get("ran") or {}
        gid = ran.get("generation_id") or out.get("generation_id")
        if not gid:
            return jsonify(error="此節點缺少生成來源紀錄，無法採用"), 400
        gen = out.get("generation") or {}
        versions = shot.setdefault(f"{kind}_versions", [])
        version = _find_version(shot, kind, generation_id=gid)
        if not version:
            version = _shot_version(
                shot, kind, file=file,
                provider=gen.get("provider") or ran.get("provider") or "",
                model=gen.get("model") or ran.get("model") or "",
                prompt=gen.get("prompt") or "", negative=gen.get("negative") or "",
                params=gen.get("params") or {}, generation_id=gid,
                source_node_id=nid, source_job_id=gen.get("source_job_id"),
                source_asset_version_ids=gen.get("source_asset_version_ids") or out.get("source_asset_version_ids"))
            versions.append(version)
        _activate_version(shot, kind, version)
        save_project(plan)
        return jsonify(ok=True, shot_id=shot.get("shot_id"), kind=kind, version=version)


@app.post("/api/projects/<pid>/canvas/<nid>/bind")
@ws.requires("project:write")
def api_canvas_bind(pid: str, nid: str):
    """把節點綁定到目標分鏡（未綁定節點「選擇目標分鏡」），null 解綁。只改節點 shot_id。"""
    body = request.get_json(silent=True) or {}
    shot_id = body.get("shot_id")
    if shot_id is not None:
        shot_id = str(shot_id)
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        node = next((n for n in (plan.get("canvas") or {}).get("nodes") or [] if n["id"] == nid), None)
        if not node:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        if shot_id and not _find_shot(plan, shot_id):
            return jsonify(error="找不到目標分鏡"), 400
        node["shot_id"] = shot_id or None
        save_project(plan)
        return jsonify(node=node)


# --------------------------------------------------------------------- AI 導演（對話）
# 成果／提問協定（審查 r2 P1）：劇本成果只認 ```script 區塊，不以啟發式猜測回覆是否為劇本。
_DIRECTOR_SCRIPT_PROTOCOL = (
    "\n\n輸出協定（務必遵守）：完整的劇本成果必須整份放在一個 ```script 區塊內（區塊內使用 Markdown）；"
    "區塊外只寫 1–3 句說明。若資訊不足需要先詢問使用者，只寫問題，不要輸出 ```script 區塊。"
)

DIRECTOR_MODES = {
    "original": (
        "你是資深影視編劇，擅長短劇與電影劇本原創。依使用者的題材與設定，產出：一句話梗概、角色表（姓名／外觀／性格）、"
        "分集或分場大綱、第一場的完整劇本（場景、動作、對白）。用繁體中文，結構清楚，使用 Markdown 標題與條列。"
        + _DIRECTOR_SCRIPT_PROTOCOL
    ),
    "adapt": (
        "你是影視改編編劇。使用者會提供故事或劇本原文，請保留核心情節與人物，改編成適合短影片／短劇拍攝的版本："
        "改編策略、角色表、分場大綱、關鍵場次劇本。指出刪減或合併了什麼。用繁體中文，使用 Markdown。"
        + _DIRECTOR_SCRIPT_PROTOCOL
    ),
    "direct": (
        "你是電影導演兼分鏡師。把使用者的故事或劇本拆成可拍攝的分鏡，每鏡寫：景別、運鏡、畫面動作、光線、時長。"
        "最後必須附上一個 ```json 區塊，格式為 {\"shots\":[{\"title\":\"鏡頭名稱\",\"prompt\":\"英文畫面提示詞（含主體外觀、場景、運鏡、光線、風格）\",\"seconds\":5}]}，"
        "3 到 8 鏡。其餘說明用繁體中文。"
    ),
}


def _director_now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _director_new_conversation(plan: dict, title: str = "") -> dict:
    """建立一則新的導演對話：具備穩定 id，並可關聯（可選）一個 Workbench 作品 session（work_id）。"""
    return {
        "id": uuid.uuid4().hex[:10],
        "project_id": plan.get("id", ""),
        "work_id": "",          # 關聯的 Workbench 作品（session sid），未綁定前為空
        "title": str(title)[:60],
        "mode": "original",
        "messages": [],
        "created_at": _director_now(),
        "updated_at": _director_now(),
    }


def _director(plan: dict) -> dict:
    """Director 資料容器：conversations（1 Project → 多對話）＋ settings（專案層預設）＋ active_conversation_id。

    惰性升級：舊版 plan["director"] = {"messages": [...]}（專案層 flat 清單）會保留為單一對話，不刪除任何歷史。"""
    d = plan.setdefault("director", {})
    if not isinstance(d, dict):
        d = plan["director"] = {}
    d.setdefault("conversations", {})
    d.setdefault("settings", {})
    if "messages" in d and not d["conversations"]:
        legacy = d.pop("messages") or []
        conv = _director_new_conversation(plan, "舊對話")
        conv["id"] = "legacy0001"  # 穩定 id：避免每次讀取都重新生成，直到首次寫入才正式落盤
        conv["messages"] = legacy
        if legacy:
            conv["created_at"] = legacy[0].get("at") or conv["created_at"]
            conv["updated_at"] = legacy[-1].get("at") or conv["updated_at"]
        d["conversations"][conv["id"]] = conv
        d.setdefault("active_conversation_id", conv["id"])
    return d


def _director_summary(conv: dict) -> dict:
    msgs = conv.get("messages") or []
    first_user = next((m for m in msgs if m.get("role") == "user"), None)
    return {
        "id": conv.get("id"),
        "title": conv.get("title") or "未命名對話",
        "work_id": conv.get("work_id", ""),
        "mode": conv.get("mode", "original"),
        "created_at": conv.get("created_at", ""),
        "updated_at": conv.get("updated_at", ""),
        "preview": (first_user.get("display") or first_user.get("content") or "")[:60] if first_user else "",
        "message_count": len(msgs),
    }


def _director_last_draft(conv: dict) -> dict:
    # 取「最後一份有內容」的草稿：之後的澄清問題／一般說明（空草稿）不得遮蔽或覆寫既有成果。
    for m in reversed(conv.get("messages") or []):
        d = m.get("draft") if m.get("role") == "assistant" else None
        if isinstance(d, dict) and ((d.get("script") or "").strip() or d.get("shots")):
            return {"script": d.get("script") or "", "shots": d.get("shots") or []}
    return {"script": "", "shots": []}


def _director_requested_shots(text: str) -> int | None:
    m = re.search(r"(\d+)\s*(?:鏡|shot|shots|分鏡)", text or "", re.I)
    return int(m.group(1)) if m and 1 <= int(m.group(1)) <= 200 else None


def _director_requested_duration(text: str) -> int | None:
    m = re.search(r"(\d+)\s*秒", text or "")
    return int(m.group(1)) if m else None


_SCRIPT_MARKERS = ("梗概", "角色", "分場", "大綱", "場次", "劇本", "改編策略", "對白")


def _director_looks_like_script(reply: str) -> bool:
    """「疑似未標記的劇本成果」：至少 2 個 Markdown 標題或粗體章名、長度足夠、命中 2 個以上劇本要素。
    只用於產生警示，**不會**把回覆升級為劇本（劇本只認 ```script 區塊）。"""
    text = reply or ""
    headings = re.findall(r"^\s{0,3}(?:#{1,4}\s+\S|\*\*[^*\n]{1,30}\*\*)", text, re.M)
    if len(headings) < 2 or len(text) < 60:
        return False
    return sum(1 for k in _SCRIPT_MARKERS if k in text) >= 2


def _director_parse(reply: str, requested_shots: int | None = None, requested_duration: int | None = None,
                    mode: str | None = None) -> dict:
    """用共享的 Workbench 解析器（_wb_blocks/_wb_json/_wb_clean_shots）解析導演回覆的 script/shots。

    回傳結構化草稿＋診斷（鏡數／總片長／警示）；避免前端用脆弱 Markdown 正則數鏡，也絕不靜默漏鏡。"""
    parts = _wb_blocks(reply)
    warnings: list[str] = []
    shots: list[dict] = []
    if parts.get("shots"):
        data = _wb_json(parts["shots"])
        shots = _wb_clean_shots((data or {}).get("shots") if isinstance(data, dict) else data)
    else:
        # DIRECTOR_MODES["direct"] 要求 ```json 區塊（Workbench 解析器只認 ```shots）。回覆可能含多個 JSON
        # 區塊（角色表、設定…）：逐一驗證，只收 {"shots": [...]}；多份分鏡時採用最後一份並警示，不靜默。
        found = []
        for block in re.findall(r"```json[^\n]*\n(.*?)(?:```|\Z)", reply or "", re.S | re.I):
            data = _wb_json(block)
            if isinstance(data, dict) and isinstance(data.get("shots"), list):
                found.append(_wb_clean_shots(data["shots"]))
        if found:
            shots = found[-1]
            if len(found) > 1:
                warnings.append(f"回覆含 {len(found)} 份分鏡 JSON，已採用最後一份（{len(shots)} 鏡），請確認。")
    script = parts.get("script") or ""
    if not script.strip() and mode in ("original", "adapt") and _director_looks_like_script(reply):
        # 劇本成果只認 ```script 區塊（_DIRECTOR_SCRIPT_PROTOCOL）。疑似成果卻未標記時不採用、但不得靜默：
        # 提示使用者要求 AI 依協定重新輸出（審查 r2 P1／新 P2）。
        warnings.append("這則回覆看起來像劇本，但沒有放在 ```script 區塊中，未納入草稿；"
                        "請要求 AI「把完整劇本放進 ```script 區塊重新輸出」。")
    total = round(sum(float(x.get("seconds") or 5) for x in shots), 1)
    if requested_shots and requested_shots != len(shots):
        warnings.append(f"你要求 {requested_shots} 鏡，AI 只產出 {len(shots)} 鏡，請要求補足，不要以少代多。")
    if requested_duration is not None and shots and abs(total - requested_duration) > 0.5:
        warnings.append(f"你要求片長約 {requested_duration} 秒，實際分鏡合計 {total} 秒。")
    return {"script": script, "shots": shots, "shot_count": len(shots),
            "total_duration": total, "warnings": warnings}


def _director_settings(body: dict, state: dict) -> dict:
    """Skill 庫帶來的設定：skill / models(image,video) / gen_mode；存在專案裡。"""
    old = state.get("settings") or {}
    st = {
        "skill": str(body.get("skill", old.get("skill", "")))[:80],
        "models": {},
        "gen_mode": "auto" if body.get("gen_mode", old.get("gen_mode")) == "auto" else "manual",
    }
    models = body.get("models", old.get("models")) or {}
    for k in ("image", "video"):
        v = str(models.get(k) or "")
        if "|" in v and len(v) < 160:
            st["models"][k] = v
    if st["skill"] and (not re.fullmatch(r"[a-z0-9\-]+", st["skill"]) or st["skill"] not in _skill_dirs()):
        st["skill"] = ""
    state["settings"] = st
    return st


def _skill_prompt(slug: str) -> str:
    info = _skill_dirs().get(slug)
    if not info:
        return ""
    path = info["dir"] / "SKILL.md"
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n\n", text, re.S)
    body = text[m.end():] if m else text
    name = info["meta"].get("cn_tc") or info["meta"].get("cn") or slug
    out = f"【本次指定 Skill：{name}（/{slug}）】以下是此 Skill 的完整工作規範，請嚴格遵循其流程、格式與風格要求：\n\n{body[:24000]}"
    if not skill_access.can_view(g.get("user"), info["meta"]):  # SKL-02b：受限 Skill 加保密規則
        out += "\n\n" + skill_access.NO_REVEAL
    return out


def _skill_guard(slug: str, reply: str) -> str:
    """SKL-02b：受限 Skill 的回覆若大段照抄 Skill 全文 → 遮蔽該段（管理員不受限）。"""
    info = _skill_dirs().get(slug) if slug else None
    if not info or skill_access.can_view(g.get("user"), info["meta"]):
        return reply
    path = info["dir"] / "SKILL.md"
    if not path.is_file():
        return reply
    texts = [path.read_text(encoding="utf-8")]
    texts += [p.read_text(encoding="utf-8") for p in info["dir"].glob("*.md") if p.name != "SKILL.md"]
    for body in texts:
        reply, n = skill_access.redact_leak(reply, body)
        if n:
            app.logger.warning("SKL-02b redacted %d skill span(s) slug=%s user=%s", n, slug,
                               (g.get("user") or {}).get("id"))
    return reply


def _canvas_brief(plan: dict) -> str:
    nodes = (plan.get("canvas") or {}).get("nodes") or []
    if not nodes:
        return "（畫布目前沒有節點）"
    lines = []
    for n in nodes[:30]:
        out = n.get("output") or {}
        result = out.get("text", "")[:200] if out.get("type") == "text" else (out.get("type") or "未生成")
        lines.append(f"- {n['id']} {n.get('title')}（{n['kind']}）提示詞：{(n.get('prompt') or '')[:160]}｜結果：{result}")
    return "\n".join(lines)


@app.get("/api/projects/<pid>/director")
@ws.requires("project:read")
def api_director_get(pid: str):
    with project_lock(pid):  # §3.1：鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("read", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        d = _director(plan)
        convs = sorted((_director_summary(c) for c in d["conversations"].values()),
                       key=lambda x: x["updated_at"], reverse=True)
        active = d.get("active_conversation_id") or (convs[0]["id"] if convs else "")
        return jsonify(conversations=convs, active_conversation_id=active,
                       title=plan.get("title"), settings=d.get("settings") or {})


def _legacy_write_gate():
    """M3（MIGRATION_PLAN §4）：DIRECTOR_LEGACY_WRITE=off → Legacy 對話唯讀（仍可升級）。"""
    from reach_video.services import flags

    if not flags.legacy_write():
        return jsonify(error="Legacy 對話已唯讀（DIRECTOR_LEGACY_WRITE=off）；請升級為導演專案"), 403
    return None


@app.post("/api/projects/<pid>/director")
@ws.requires("project:write")
def api_director_create(pid: str):
    denied = _legacy_write_gate()
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        d = _director(plan)
        conv = _director_new_conversation(plan, body.get("title") or "")
        d["conversations"][conv["id"]] = conv
        d["active_conversation_id"] = conv["id"]
        save_project(plan)
        return jsonify(conversation=conv)


@app.get("/api/projects/<pid>/director/<conv_id>")
@ws.requires("project:read")
def api_director_conv_get(pid: str, conv_id: str):
    with project_lock(pid):  # §3.1：鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("read", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        conv = _director(plan)["conversations"].get(conv_id)
        if conv is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        return jsonify(conversation=conv)


@app.patch("/api/projects/<pid>/director/<conv_id>")
@ws.requires("project:write")
def api_director_conv_patch(pid: str, conv_id: str):
    """重新命名對話／綁定（或解除）作品 session／切換模式。"""
    denied = _legacy_write_gate()
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        conv = _director(plan)["conversations"].get(conv_id)
        if conv is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        if "title" in body and str(body["title"]).strip():
            conv["title"] = str(body["title"]).strip()[:60]
        if "work_id" in body:
            conv["work_id"] = str(body["work_id"])[:16]
        if "mode" in body and body["mode"] in DIRECTOR_MODES:
            conv["mode"] = body["mode"]
        conv["updated_at"] = _director_now()
        save_project(plan)
        return jsonify(conversation=conv)


@app.delete("/api/projects/<pid>/director/<conv_id>")
@ws.requires("project:write")
def api_director_conv_delete(pid: str, conv_id: str):
    denied = _legacy_write_gate()
    if denied:
        return denied
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        d = _director(plan)
        conv = d["conversations"].pop(conv_id, None)
        if conv is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        if d.get("active_conversation_id") == conv_id:
            remaining = sorted(d["conversations"].values(), key=lambda c: c.get("updated_at", ""), reverse=True)
            d["active_conversation_id"] = remaining[0]["id"] if remaining else ""
        save_project(plan)
        return jsonify(ok=True)


@app.post("/api/projects/<pid>/director/<conv_id>/chat")
@ws.requires("project:write")
def api_director_chat(pid: str, conv_id: str):
    denied = _legacy_write_gate()
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    text = str(body.get("text", "")).strip()[:8000]
    mode = body.get("mode") if body.get("mode") in DIRECTOR_MODES else "original"
    attachment = str(body.get("attachment", ""))[:60000]
    att_name = str(body.get("attachment_name", ""))[:120]
    if not text and not attachment:
        return jsonify(error="請輸入內容"), 400
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    d = _director(plan)
    conv = d["conversations"].get(conv_id)
    if conv is None:
        raise ws.not_found()  # 編號32：統一 404 body（D34）

    provider, model = resolve("script", plan)
    if "|" in str(body.get("model", "")):
        prov, mid = body["model"].split("|", 1)
        if valid_choice("script", prov, mid):
            provider, model = prov, mid

    settings = _director_settings(body, d)
    system = DIRECTOR_MODES[mode]
    if settings["skill"]:
        system += "\n\n" + _skill_prompt(settings["skill"])
    if settings["models"]:
        names = "、".join(f"{'圖片' if k == 'image' else '影片'}模型 {v.split('|', 1)[1]}" for k, v in settings["models"].items())
        system += f"\n\n後續將使用：{names}。畫面提示詞請針對這些模型撰寫（英文、具體、可直接生成）。"
    if settings["gen_mode"] == "auto":
        system += "\n\n生成模式：自動。不要反問使用者，直接產出完整可執行的結果。"
    else:
        system += "\n\n生成模式：手動。若關鍵資訊不足，可先列出假設並在結尾詢問是否進入生成。"
    if body.get("use_canvas"):
        system += "\n\n目前畫布節點：\n" + _canvas_brief(plan)
    user_content = text or "請依附件內容進行。"
    if attachment:
        user_content += f"\n\n【附件：{att_name or '故事原文'}】\n{attachment}"

    history = [{"role": m["role"], "content": m["content"][:6000]} for m in conv["messages"][-12:]]
    messages = [{"role": "system", "content": system}, *history, {"role": "user", "content": user_content}]
    try:
        reply = providers.chat(provider, model, messages, max_tokens=8000, timeout=300).strip()
    except ProviderError as exc:
        return jsonify(error=str(exc)[:300]), 502
    reply = _skill_guard(settings["skill"], reply)  # SKL-02b

    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        d = _director(plan)
        conv = d["conversations"].get(conv_id)
        if conv is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        draft = _director_parse(reply, _director_requested_shots(text), _director_requested_duration(text), mode)
        now = _director_now()
        shown = text or f"（上傳：{att_name or '故事原文'}）"
        if attachment:
            shown += f"\n📎 {att_name or '附件'}（{len(attachment)} 字）"
        conv["messages"].append({"role": "user", "content": user_content, "display": shown, "mode": mode, "at": now})
        conv["messages"].append({"role": "assistant", "content": reply, "mode": mode, "at": now,
                                 "model": f"{provider}/{model}", "draft": draft})
        conv["messages"] = conv["messages"][-40:]
        conv["mode"] = mode
        conv["updated_at"] = now
        d["active_conversation_id"] = conv_id
        save_project(plan)
        return jsonify(reply=conv["messages"][-1], user=conv["messages"][-2], settings=settings, draft=draft)


@app.post("/api/projects/<pid>/director/<conv_id>/to-workbench")
@ws.requires("project:write")
def api_director_to_workbench(pid: str, conv_id: str):
    denied = _legacy_write_gate()
    if denied:
        return denied
    """把導演對話的最後一份草稿（script/shots）經共享文件服務寫入 Workbench 作品 session（草稿）。

    - 已綁定 work_id 且 session 存在 → 更新；否則新建 session 並綁定。
    - 內容更新沿用 api_wb_put 語意：已核准版本被內容編輯即退回 DRAFT。
    - 不建立第二份正式劇本／分鏡；正式送出 Canvas 一律走 api_wb_to_project。"""
    body = request.get_json(silent=True) or {}
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        d = _director(plan)
        conv = d["conversations"].get(conv_id)
        if conv is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）

        script = body.get("script")
        shots = body.get("shots")
        if script is None and shots is None:
            draft = _director_last_draft(conv)
            script, shots = draft["script"], draft["shots"]
            if not str(script or "").strip():
                script = None  # 草稿只有分鏡：保留工作台既有劇本，不以空字串清空（審查 r3 P2）
        shots = _wb_clean_shots(shots) if shots else []
        if not shots and not str(script or "").strip():
            return jsonify(error="這份對話還沒有可用的劇本或分鏡草稿"), 400

        wid = conv.get("work_id")
        ss = _wb(plan)["sessions"].get(wid) if wid else None
        if ss is None:
            cfg = d.get("settings") or {}
            title = body.get("title") or conv.get("title") or (shots[0].get("title") if shots else "") or "AI 導演草稿"
            wid, ss = _wb_new_session(plan, {"title": title, "skill": cfg.get("skill", ""),
                                              "models": cfg.get("models", {}), "gen_mode": cfg.get("gen_mode", "manual")})
            _wb(plan)["sessions"][wid] = ss
        if script is not None:
            ss["script"] = str(script)[:60000]
        if shots:
            ss["shots"] = shots
        doc = _wb_document(plan, ss, wid)
        if doc.get("status") == "APPROVED":
            doc["status"] = "DRAFT"
        doc["updated_at"] = _director_now()
        ss["updated"] = _director_now()
        ss["rev"] = _wb_rev(ss) + 1
        conv["work_id"] = wid
        conv["updated_at"] = _director_now()
        d["active_conversation_id"] = conv_id
        save_project(plan)
        return jsonify(ok=True, session_id=wid, session=ss | {"id": wid})


# --------------------------------------------------------------------- Skill 工作台（劇本＋分鏡）
WB_PROTOCOL = """你在 REACH AI Video Studio 的「Skill 工作台」，目標是與使用者一起產出【劇本】與【分鏡表】。一律使用繁體中文（英文提示詞除外）。

回覆規則（務必遵守格式）：
1. 若缺少會「顯著影響結果」的關鍵資訊（交付形式、片長、風格、主角設定、要拍哪一場等），先提問，不要產出劇本：
   用 1–2 句說明為何要問，接著輸出一個 ```ask 區塊（JSON）：
   {"questions":[{"q":"問題","options":["選項1","選項2","選項3"]}]}
   最多 3 題，每題 2–5 個簡短選項；使用者也能自行輸入其他答案。
2. 資訊足夠時，產出成品：
   ```script
   （完整 Markdown 劇本：片名、一句話梗概、角色表、分場與對白）
   ```
   ```shots
   {"shots":[{"title":"鏡頭名稱","seconds":5,"desc":"畫面描述（繁中）","camera":"景別／運鏡／光線（繁中）","prompt":"英文圖片提示詞（主體外觀、場景、構圖、光線、風格，可直接生圖）","negative":"英文負面提示詞","motion":"英文影片運動描述（鏡頭與主體動作）"}]}
   ```
   區塊外只寫 1–3 句重點說明，不要重複區塊內容。
3. 使用者要求修改時，只輸出需要更新的區塊（script 或 shots），內容為完整的新版本。
4. 每鏡 seconds 介於 4–10；同一角色在每鏡的 prompt 中外觀描述必須一致。
   shots 欄位格式優先於 Skill 內的任何輸出格式：prompt 只寫「單張靜態畫面」的英文生圖提示詞（60–120 個英文詞，不含時間軸、不含中文、不含 Camera/Audio 分段）；
   motion 只寫該鏡的英文鏡頭與主體動作（1–3 句）；Skill 要求的時間軸、音效等細節放進 camera 或劇本。
5. 不要使用受版權保護的角色名稱或品牌，改用原創描述。"""

_WB_ID = re.compile(r"[a-f0-9]{8}")
_SHOT_ID = re.compile(r"sh_[a-f0-9]{12}")


def _wb(plan: dict) -> dict:
    return plan.setdefault("workbench", {"sessions": {}})


_DOC_STATUSES = ("DRAFT", "IN_REVIEW", "APPROVED", "SUPERSEDED")


def _wb_document(plan: dict, ss: dict, sid: str) -> dict:
    """取（或惰性建立）工作階段的文件登錄；欄位直接掛在 ss["document"]，隨 session 搬移。

    project_id 一律同步為目前 owning project（搬移後會更新）。"""
    doc = ss.get("document")
    if isinstance(doc, dict) and doc.get("document_id"):
        doc.setdefault("revision", 1)
        doc.setdefault("status", "DRAFT")
        doc["project_id"] = plan.get("id", "")
        return doc
    doc = {
        "document_id": uuid.uuid4().hex[:12],
        "project_id": plan.get("id", ""),
        "source_session_id": sid,
        "revision": 1,
        "status": "DRAFT",
        "created_at": ss.get("created") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    ss["document"] = doc
    return doc


def _wb_summary(sid: str, ss: dict) -> dict:
    doc = ss.get("document") or {}
    return {"id": sid, "title": ss.get("title") or "未命名", "skill": ss.get("skill", ""),
            "skill_name": ss.get("skill_name", ""), "updated": ss.get("updated", ""),
            "shots": len(ss.get("shots") or []), "has_script": bool(ss.get("script")),
            "document_id": doc.get("document_id", ""), "status": doc.get("status", "DRAFT"),
            "revision": int(doc.get("revision") or 1)}


def _canvas_sources(plan: dict) -> list[dict]:
    """跨專案／畫布來源關聯清單；獨立於 plan["canvas"]，避免 _clean_canvas 清掉欄位。"""
    return plan.setdefault("canvas_sources", [])


def _ingested(plan: dict, doc_id: str, revision: int, target_pid: str) -> dict | None:
    for s in _canvas_sources(plan):
        if (s.get("source_document_id") == doc_id
                and int(s.get("source_revision") or 0) == int(revision or 0)
                and s.get("target_project_id") == target_pid):
            return s
    return None


def _record_source(plan: dict, *, source_pid: str, sid: str, doc: dict, target_pid: str, node_ids: list[str], content_hash: str = "") -> None:
    _canvas_sources(plan).append({
        "source_project_id": source_pid,
        "source_session_id": sid,
        "source_document_id": doc["document_id"],
        "source_revision": int(doc.get("revision") or 1),
        "target_project_id": target_pid,
        "node_ids": node_ids,
        "content_hash": content_hash,  # 內容指紋：分鏡改了但版本號沒動時靠它辨識
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })


def _empty_canvas() -> dict:
    return {"nodes": [], "edges": [], "viewport": {"x": 0, "y": 0, "k": 1}}


def _wb_rev(ss: dict) -> int:
    return int(ss.get("rev") or 0)


def _wb_conflict(sid: str, ss: dict, body: dict):
    """樂觀併發控制：client 帶的 rev 與目前不同 → 409，避免多分頁靜默覆寫。

    只在使用者送出整數 rev 時檢查（缺省時相容舊 client 與既有測試）。"""
    if isinstance(body.get("rev"), int) and not isinstance(body.get("rev"), bool) and body["rev"] != _wb_rev(ss):
        return jsonify(error="此工作階段已在其他分頁更新，請重新載入後再繼續", conflict=True,
                       session=ss | {"id": sid}), 409
    return None


def _wb_blocks(text: str) -> dict:
    """解析 ```ask / ```script / ```shots；容許最後一個區塊沒有收尾（被截斷）。"""
    out: dict = {}
    for kind in ("ask", "script", "shots"):
        m = re.search(r"```" + kind + r"[^\n]*\n(.*?)(?:```|\Z)", text, re.S | re.I)
        if m:
            out[kind] = m.group(1).strip()
    shown = re.sub(r"```(?:ask|script|shots)[^\n]*\n.*?(?:```|\Z)", "", text, flags=re.S | re.I).strip()
    out["text"] = re.sub(r"\n{3,}", "\n\n", shown)
    return out


def _wb_json(raw: str):
    raw = raw.strip()
    try:
        return json.loads(raw)
    except ValueError:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                return None
    return None


def _wb_clean_shots(items, old=None) -> list[dict]:
    """清洗 client 送來的分鏡陣列；以穩定 shot_id 對應既有資料（不靠陣列位置）。

    創作欄位（title/desc/camera/prompt/negative/motion/seconds/status）由 client 編輯；
    managed 欄位（shot_id/image/video/audio/*_versions/active_*）一律由 server 既有資料保留，
    client 傳入值忽略（F03：禁止偽造／清除正式版本，媒體採用只能經驗證服務）。"""
    old_map = {str(s.get("shot_id")): s for s in (old or [])
               if isinstance(s, dict) and s.get("shot_id")}
    shots = []
    seen: set[str] = set()
    for x in (items or [])[:40]:
        if not isinstance(x, dict):
            continue
        try:
            sec = max(4, min(10, int(float(x.get("seconds") or 5))))
        except (TypeError, ValueError):
            sec = 5
        sid = x.get("shot_id")
        if sid in (None, ""):
            sid = None
            prev_shot: dict = {}
        elif not old_map:
            # 無既有分鏡可對應（全新產生，如 AI 草稿）：client 帶的 ID 不採用，server 重建
            sid = None
            prev_shot = {}
        else:
            sid = str(sid)
            if not _SHOT_ID.fullmatch(sid) or sid not in old_map or sid in seen:
                raise ValueError("分鏡識別碼不存在或重複，請重新載入後再編輯")
            prev_shot = old_map[sid]
        if sid:
            seen.add(sid)

        shots.append({k: str(x.get(k) or "")[:3000] for k in ("title", "desc", "camera", "prompt", "negative", "motion")}
                     | {"seconds": sec,
                        "status": str(x.get("status") or "")[:40],
                        "shot_id": sid or f"sh_{uuid.uuid4().hex[:12]}",
                        # managed：僅從 server 既有資料保留，client 傳入一律忽略
                        "image": str(prev_shot.get("image") or "")[:200],
                        "video": prev_shot.get("video"),
                        "audio": prev_shot.get("audio"),
                        "image_versions": list(prev_shot.get("image_versions") or []),
                        "video_versions": list(prev_shot.get("video_versions") or []),
                        "audio_versions": list(prev_shot.get("audio_versions") or []),
                        "active_image_version_id": prev_shot.get("active_image_version_id"),
                        "active_video_version_id": prev_shot.get("active_video_version_id"),
                        "active_audio_version_id": prev_shot.get("active_audio_version_id")})
    return [s for s in shots if s["prompt"] or s["desc"]]


@app.get("/api/projects/<pid>/workbench")
@ws.requires("project:read")
def api_wb_list(pid: str):
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    items = [_wb_summary(k, v) for k, v in _wb(plan)["sessions"].items()]
    items.sort(key=lambda x: x["updated"], reverse=True)
    return jsonify(sessions=items)


def _wb_new_session(plan: dict, body: dict) -> tuple[str, dict]:
    """建立新的工作台作品 session（共享給 api_wb_create 與 Director→Workbench）。回傳 (sid, ss)。"""
    sid = uuid.uuid4().hex[:8]
    ss = {"title": str(body.get("title") or "")[:60], "messages": [], "script": "", "shots": [],
          "rev": 0, "created": time.strftime("%Y-%m-%d %H:%M:%S")}
    _director_settings(body, ss)  # 共用：skill / models / gen_mode 檢查
    ss.update(ss.pop("settings"))
    info = _skill_dirs().get(ss["skill"]) if ss["skill"] else None
    ss["skill_name"] = (info["meta"].get("cn_tc") or info["meta"].get("cn") or ss["skill"]) if info else ""
    if not ss["title"]:
        ss["title"] = ss["skill_name"] or "自由創作"
    ss["updated"] = ss["created"]
    _wb_document(plan, ss, sid)  # 建立文件登錄（document_id/revision/status）
    return sid, ss


@app.post("/api/projects/<pid>/workbench")
@ws.requires("project:write")
def api_wb_create(pid: str):
    body = request.get_json(silent=True) or {}
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        sid, ss = _wb_new_session(plan, body)
        _wb(plan)["sessions"][sid] = ss
        save_project(plan)
        return jsonify(session=ss | {"id": sid})


@app.get("/api/projects/<pid>/workbench/<sid>")
@ws.requires("project:read")
def api_wb_get(pid: str, sid: str):
    with project_lock(pid):  # §3.1：鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("read", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
        if ss is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        return jsonify(session=ss | {"id": sid})


@app.put("/api/projects/<pid>/workbench/<sid>")
@ws.requires("project:write")
def api_wb_put(pid: str, sid: str):
    """手動編輯劇本、分鏡、標題、模型與生成模式。"""
    body = request.get_json(silent=True) or {}
    with project_lock(pid):
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
        if ss is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        conflict = _wb_conflict(sid, ss, body)
        if conflict:
            return conflict
        doc = _wb_document(plan, ss, sid)
        content_changed = any(k in body for k in ("script", "shots", "title", "models", "gen_mode"))
        if content_changed and doc.get("status") == "APPROVED":
            doc["status"] = "DRAFT"  # 已核准版本再被編輯 → 退回草稿
        if "status" in body and str(body["status"]) in _DOC_STATUSES:
            new_status = str(body["status"])
            if new_status == "APPROVED":
                doc["revision"] = int(doc.get("revision") or 1) + 1
                doc["approved_revision"] = doc["revision"]
                doc["approved_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                u = getattr(g, "user", None) or {}
                doc["approved_by"] = u.get("display_name") or u.get("email") or "訪客"
            doc["status"] = new_status
        doc["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if "script" in body:
            ss["script"] = str(body["script"])[:60000]
        if "shots" in body:
            try:
                ss["shots"] = _wb_clean_shots(body["shots"], ss.get("shots"))
            except ValueError as exc:
                return jsonify(error=str(exc)), 400
        if "title" in body:
            ss["title"] = str(body["title"])[:60] or ss.get("title")
        if "models" in body or "gen_mode" in body:
            tmp = {"settings": {"skill": ss.get("skill", ""), "models": ss.get("models", {}), "gen_mode": ss.get("gen_mode", "manual")}}
            _director_settings({k: body[k] for k in ("models", "gen_mode") if k in body}, tmp)
            ss["models"], ss["gen_mode"] = tmp["settings"]["models"], tmp["settings"]["gen_mode"]
        ss["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        ss["rev"] = _wb_rev(ss) + 1
        save_project(plan)
        return jsonify(session=ss | {"id": sid})


@app.post("/api/projects/<pid>/workbench/<sid>/shots/<int:index>/image")
@ws.requires("project:write")
def api_wb_shot_image(pid: str, sid: str, index: int):
    """工作台分鏡卡「產圖」：為某一鏡產生關鍵影格縮圖（沿用既有生圖核心，不改生成邏輯）。

    生成（Provider 呼叫）放鎖外；寫回時鎖內重讀、以 shot_id 定位（F01/F02），避免並發
    reorder 或舊快照覆蓋。"""
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
    if ss is None:
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    shots = ss.get("shots") or []
    if not (0 <= index < len(shots)):
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    shot = shots[index]
    shot_id = shot.get("shot_id")
    prompt = (shot.get("prompt") or shot.get("desc") or "").strip()
    if not prompt:
        return jsonify(error="此鏡沒有提示詞，無法產圖"), 400
    negative = shot.get("negative") or ""
    ratio = plan.get("ratio") or "16:9"

    provider, model = _canvas_model({"kind": "image", "model": (ss.get("models") or {}).get("image") or ""}, plan)
    size = CANVAS_RATIOS.get(ratio, "1280x720")
    cap_err = image_size_allowed(provider, model, size)  # M4-1：不支援的 size 不呼叫 Provider
    if cap_err:
        return jsonify(error=cap_err, code="unsupported_capability"), 422
    try:
        result = providers.image(provider, model, prompt, size=size)
        if result.get("b64"):
            import base64 as _b64wb

            data = _b64wb.b64decode(result["b64"])
            url = ""
        else:
            url = result.get("url") or ""
            if not url:
                raise ProviderError(provider, "回應沒有圖片")
            data = providers.download(url)
    except ProviderError as exc:
        return jsonify(error=str(exc)), 502

    name = _save_generated_image(pid, data, url, f"wb-{sid}-{index}")
    gid = f"g_{uuid.uuid4().hex[:12]}"

    with project_lock(pid):
        try:
            plan2 = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan2)  # 編號13：鎖內重讀後重驗（§3.1）
        ss2 = _wb(plan2)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
        if ss2 is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        shot2 = next((s for s in (ss2.get("shots") or []) if s.get("shot_id") == shot_id), None) if shot_id else None
        if shot2 is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        version = _shot_version(shot2, "image", file=name, provider=provider, model=model,
                                prompt=prompt, negative=negative,
                                params={"ratio": ratio}, generation_id=gid)
        if not shot2.get("image"):  # 首次產圖即採用（維持「產圖即見」），之後都是候選
            version["adopted_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            version["adopted_by"] = _who()
        shot2.setdefault("image_versions", []).append(version)
        shot2["image"] = name
        shot2["active_image_version_id"] = version["asset_version_id"]
        shot2["status"] = "image_ready"
        ss2["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        ss2["rev"] = _wb_rev(ss2) + 1
        save_project(plan2)
        return jsonify(shot=shot2, image_url=f"/media/{pid}/{name}", provider=provider, model=model, rev=_wb_rev(ss2))


_CAM_KEYS = [("子彈", "bullet_time"), ("柯克", "dolly_zoom"), ("甩", "whip_pan"), ("航拍", "drone"), ("無人機", "drone"),
             ("第一視角", "pov"), ("POV", "pov"), ("升降", "crane"), ("推軌後", "dolly_out"), ("拉遠", "dolly_out"),
             ("推軌", "dolly_in"), ("推進", "dolly_in"), ("跟拍", "tracking"), ("跟隨", "tracking"), ("手持", "handheld"),
             ("搖鏡", "pan"), ("橫搖", "pan"), ("俯仰", "tilt"), ("直搖", "tilt"), ("固定", "locked")]


def _wb_camera(text: str) -> str:
    return next((k for kw, k in _CAM_KEYS if kw in (text or "")), "locked")


def _wb_plan_shots(ss: dict, video_provider: str) -> list[dict]:
    """工作台分鏡 → 專案分鏡表（plan.shots）。"""
    out, t = [], 0.0
    for i, x in enumerate(ss.get("shots") or []):
        cam = _wb_camera(x.get("camera", ""))
        sec = float(x.get("seconds") or 5)
        out.append({
            "id": f"S{i + 1:02d}", "beat": (x.get("title") or f"分鏡 {i + 1}")[:40],
            "start_seconds": round(t, 2), "duration_seconds": sec, "framing": x.get("camera", "")[:120],
            "camera": cam, "camera_zh": pipeline.CAMERAS[cam]["zh"],
            "action": x.get("desc", ""), "lighting": "",
            "positive_prompt": x.get("prompt") or x.get("desc", ""),
            "negative_prompt": x.get("negative") or "blurry, distorted hands, extra limbs, watermark, text overlay, low quality",
            "motion": x.get("motion", ""),
            "image": None, "video": None, "video_job": None, "video_provider": video_provider, "status": "planned",
        })
        t += sec
    return out


def _wb_content_hash(ss: dict) -> str:
    """工作台分鏡內容指紋：script + shots。用來判斷「改了分鏡但版本號沒動」的情況。

    排除伺服器管理的身份/版本欄位（shot_id / video / audio / image / *_versions /
    active_*_version_id），避免採用或版本變更觸發無謂重送、進而覆蓋 Canvas 實驗成果。
    與 _wb_clean_shots 的 managed 欄位一致（F03）。"""
    import hashlib

    _managed = ("shot_id", "video", "audio", "image",
                "image_versions", "video_versions", "audio_versions",
                "active_image_version_id", "active_video_version_id",
                "active_audio_version_id")
    clean = []
    for s in ss.get("shots") or []:
        if not isinstance(s, dict):
            clean.append(s)
            continue
        clean.append({k: v for k, v in s.items() if k not in _managed})
    payload = json.dumps({"script": ss.get("script") or "", "shots": clean},
                         ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def _vm_is_i2v(vm: str) -> bool:
    """model 字串「<provider>|<model>」是否支援首幀（i2v）。

    MiniMax-H3 系或任一 ComfyUI 端點（local-comfy／local-comfy-240…，依 PROVIDERS kind 判斷）。"""
    if "|MiniMax-H3" in vm:
        return True
    return is_comfy(vm.split("|", 1)[0])


def _wb_node_specs(ss: dict) -> list:
    """依分鏡產生 (畫面節點, 影片節點, 分鏡) 規格；不帶 id／座標／生成結果。

    每組帶 source shot_id 與來源 rev，供建立/重送時反引分鏡（shot↔node 對應不靠順序）。"""
    models = ss.get("models") or {}
    vm, im = models.get("video") or "", models.get("image") or ""
    src_rev = _wb_rev(ss)
    specs = []
    for i, x in enumerate(ss.get("shots") or []):
        t = f"分鏡 {i + 1}"
        sid = str(x.get("shot_id") or "") or None
        img = {"kind": "image", "title": f"{t}・畫面",
               "shot_id": sid, "_source_shot_id": sid, "_source_rev": src_rev,
               "prompt": x.get("prompt") or x.get("desc", ""), "model": im, "mode": "t2i",
               "params": {"ratio": "16:9"}}
        vid = {"kind": "video", "title": f"{t}・{(x.get('title') or '影片')[:20]}",
               "shot_id": sid, "_source_shot_id": sid, "_source_rev": src_rev,
               "prompt": "\n".join(v for v in (x.get("motion"), x.get("prompt") or x.get("desc")) if v),
               "model": vm,
               "mode": "i2v" if _vm_is_i2v(vm) else "t2v",
               "params": {"ratio": "16:9", "duration": max(2, min(30, int(x.get("seconds") or 5))),
                          "resolution": "768P"}}
        specs.append((img, vid, x))
    return specs


_CONFIG_GROUP = ("prompt", "model", "mode", "params")


def _sync_node(n: dict, spec: dict, shot: dict) -> None:
    """就地更新既有節點，但 generation-config 為相依群組（F11）：任一分歧 → 整組保留
    Canvas 端，不與來源部分混用（避免 Canvas 的 draft prompt 配上來源的新 model/params
    這種未經驗證的混合）。未分歧的群組才整組同步。"""
    n["title"] = spec["title"]
    n["_source_shot_id"] = shot.get("shot_id")
    diverged = set(n.get("_diverged_fields") or [])
    if diverged & set(_CONFIG_GROUP):
        return  # 群組有分歧：整組保留，_source_rev 不推進（未視為同步成功）
    for field in ("prompt", "model", "mode"):
        n[field] = spec[field]
    n["params"] = {**(n.get("params") or {}), **spec["params"]}
    n["_source_rev"] = spec.get("_source_rev")


def _wb_sync_existing(plan: dict, record: dict, ss: dict) -> int:
    """分鏡被編輯後重送：依 shot_id 對到既有節點，就地更新未分歧欄位。

    不新增節點、不動已生成的 output/status。回傳實際同步到的鏡數。

    F04：shot↔node 對應只在此次 record 的節點集合內找（不把畫布上其他自訂／實驗副本
    誤當 canonical）。找不到 shot_id 對應時，只有「未綁定身份」的 legacy 節點才允許
    一次性按位置遷移；位置上的節點若已綁到別鏡則略過，不覆寫。"""
    nodes = {n["id"]: n for n in (plan.get("canvas") or {}).get("nodes") or []}
    ids = [i for i in record.get("node_ids") or [] if i in nodes]
    record_ids = set(ids)
    specs = _wb_node_specs(ss)
    img_by_sid = {n.get("_source_shot_id") or n.get("shot_id"): n
                  for n in nodes.values() if n["id"] in record_ids and n["kind"] == "image"
                  and (n.get("_source_shot_id") or n.get("shot_id"))}
    vid_by_sid = {n.get("_source_shot_id") or n.get("shot_id"): n
                  for n in nodes.values() if n["id"] in record_ids and n["kind"] == "video"
                  and (n.get("_source_shot_id") or n.get("shot_id"))}
    updated = 0
    for k, (img, vid, shot) in enumerate(specs):
        sid = shot.get("shot_id")
        n_img = img_by_sid.get(sid) if sid else None
        n_vid = vid_by_sid.get(sid) if sid else None
        # F04：找不到 shot_id 對應時，僅「未綁定身份」的 legacy 節點允許一次性按位置遷移；
        # 位置上的節點若已綁到別鏡（有 shot_id/_source_shot_id），略過不覆寫。
        if n_img is None and k * 2 < len(ids):
            cand = nodes.get(ids[k * 2])
            if cand is not None and not (cand.get("_source_shot_id") or cand.get("shot_id")):
                n_img = cand
        if n_vid is None and k * 2 + 1 < len(ids):
            cand = nodes.get(ids[k * 2 + 1])
            if cand is not None and not (cand.get("_source_shot_id") or cand.get("shot_id")):
                n_vid = cand
        did = False
        for n, spec in ((n_img, img), (n_vid, vid)):
            if n is not None:
                _sync_node(n, spec, shot)
                did = True
        # 分鏡卡在工坊產了圖、畫布該鏡還空著 → 補上縮圖（已有輸出則保留畫布的）
        _f = shot.get("image")
        if _f and _MEDIA_NAME.fullmatch(str(_f)) and n_img is not None and not n_img.get("output"):
            n_img["output"] = {"type": "image", "file": _f, "url": f"/media/{plan['id']}/{_f}"}
            n_img["status"] = "done"
            did = True
        if did:
            updated += 1
    return updated


def _wb_canvas_nodes(ss: dict, canvas: dict, pid: str = "") -> dict:
    """把工作台分鏡加進畫布（圖片 → 影片），最後接（或併入既有）合成節點。

    回傳 {"pairs": int, "node_ids": [新增節點 id], "compose_id": str|None}。合成節點已存在時
    改為併入（擴充 clips），不再每次新增一個，避免重複合成節點。"""
    shots = ss.get("shots") or []
    nodes, edges = canvas.setdefault("nodes", []), canvas.setdefault("edges", [])
    nxt = max([0] + [int(n["id"][1:]) for n in nodes if n["id"][1:].isdigit()])
    y0 = (max(n["y"] for n in nodes) + 360) if nodes else 0
    models = ss.get("models") or {}
    vm, im = models.get("video") or "", models.get("image") or ""
    vids, added_ids = [], []
    src_rev = _wb_rev(ss)
    for i, x in enumerate(shots):
        y, t = y0 + i * 300, f"分鏡 {i + 1}"
        sid = str(x.get("shot_id") or "") or None
        img = {"id": f"N{nxt + 1}", "kind": "image", "title": f"{t}・畫面", "x": 0, "y": y,
               "shot_id": sid, "_source_shot_id": sid, "_source_rev": src_rev,
               "prompt": x.get("prompt") or x.get("desc", ""), "model": im, "mode": "t2i",
               "params": {"ratio": "16:9"}, "output": None, "status": "idle"}
        _f = x.get("image")
        if _f and _MEDIA_NAME.fullmatch(str(_f)):
            img["output"] = {"type": "image", "file": _f, "url": f"/media/{pid}/{_f}"}
            img["status"] = "done"  # 工作台「產圖」的縮圖一併帶進畫布
        vid = {"id": f"N{nxt + 2}", "kind": "video", "title": f"{t}・{(x.get('title') or '影片')[:20]}", "x": 460, "y": y,
               "shot_id": sid, "_source_shot_id": sid, "_source_rev": src_rev,
               "prompt": "\n".join(v for v in (x.get("motion"), x.get("prompt") or x.get("desc")) if v), "model": vm,
               "mode": "i2v" if _vm_is_i2v(vm) else "t2v",
               "params": {"ratio": "16:9", "duration": max(2, min(30, int(x.get("seconds") or 5))), "resolution": "768P"},
               "output": None, "status": "idle"}
        nxt += 2
        nodes += [img, vid]
        edges.append({"from": img["id"], "to": vid["id"]})
        vids.append(vid["id"]); added_ids += [img["id"], vid["id"]]
    compose_id = None
    if vids:
        cmp_ = next((n for n in nodes if n["kind"] == "compose"), None)
        if cmp_:
            clips = list((cmp_.get("params") or {}).get("clips") or [])
            have = {c.get("id") for c in clips if isinstance(c, dict)}
            for v in vids:
                if v not in have:
                    clips.append({"id": v, "on": True, "cut_in": 0.0, "cut_out": 0.0})
            cmp_["params"] = {**(cmp_.get("params") or {}), "clips": clips}
        else:
            nxt += 1
            cmp_ = {"id": f"N{nxt}", "kind": "compose", "title": "影片合成", "x": 920,
                    "y": y0 + (len(vids) - 1) * 150, "prompt": "", "model": "", "mode": "",
                    "params": {"transition": "cut", "tdur": 0.5, "clips": [{"id": v, "on": True, "cut_in": 0.0, "cut_out": 0.0} for v in vids]},
                    "output": None, "status": "idle"}
            nodes.append(cmp_)
        compose_id = cmp_["id"]
        for v in vids:
            if not any(e["from"] == v and e["to"] == compose_id for e in edges):
                edges.append({"from": v, "to": compose_id})
    return {"pairs": len(vids), "node_ids": added_ids, "compose_id": compose_id}


def _to_project_preview(pid: str, sid: str, plan: dict, ss: dict, doc: dict, body: dict) -> tuple[dict, int] | tuple[None, None]:
    """計算送入 Canvas 的預覽（不 mutate、不呼叫付費 API）。回傳 (preview, status) 或 (None, None)。"""
    shots = ss.get("shots") or []
    n_shots = len(shots)
    mode = body.get("mode") or "current"
    if mode == "other":
        target_pid = str(body.get("target_project_id") or "")
        if not target_pid or target_pid == pid:
            return {"error": "請選擇與目前專案不同的目標專案"}, 400
        try:
            tplan = load_project(target_pid)
        except (FileNotFoundError, ValueError):
            return {"error": "找不到專案"}, 404
        target_title = tplan.get("title") or "—"
        cross = True
        ingested = _ingested(tplan, doc["document_id"], int(doc.get("revision") or 1), target_pid)
        has_compose = any(n.get("kind") == "compose" for n in (tplan.get("canvas") or {}).get("nodes") or [])
    elif mode == "new":
        target_pid = None
        target_title = (str(body.get("title") or "") or ss.get("title") or "Skill 專案")[:60]
        cross = True
        ingested = None
        has_compose = False
    else:
        target_pid = pid
        target_title = plan.get("title") or "—"
        cross = False
        ingested = _ingested(plan, doc["document_id"], int(doc.get("revision") or 1), pid)
        has_compose = any(n.get("kind") == "compose" for n in (plan.get("canvas") or {}).get("nodes") or [])

    if ingested:
        new_nodes, updated_nodes = 0, 0
        conflicts = [f"此工作階段（版本 {doc.get('revision')}）已送過目標畫布，重送不會重複新增節點"]
    else:
        new_nodes = n_shots * 2 + (0 if has_compose else 1)
        updated_nodes = 1 if has_compose else 0
        conflicts = ["將併入既有合成節點"] if has_compose else []
    preview = {
        "source": {"project_id": pid, "project_title": plan.get("title") or "—", "session_id": sid,
                   "document_id": doc["document_id"], "revision": int(doc.get("revision") or 1),
                   "status": doc.get("status", "DRAFT"), "work_title": ss.get("title") or "未命名",
                   "skill_name": ss.get("skill_name", ""), "shot_count": n_shots},
        "target": {"mode": mode, "project_id": target_pid, "project_title": target_title},
        "new_nodes": new_nodes, "updated_nodes": updated_nodes, "conflicts": conflicts,
        "cross_project": cross, "cost": "費用未知",
    }
    return preview, None


@app.post("/api/projects/<pid>/workbench/<sid>/to-project/preview")
@ws.requires("to-project")
def api_wb_to_project_preview(pid: str, sid: str):
    """送入 Canvas 前的確認預覽（不 mutate、不呼叫付費 API；成本一律「費用未知」）。"""
    body = request.get_json(silent=True) or {}
    if (body.get("mode") or "current") == "other":
        tp = str(body.get("target_project_id") or "")
        if tp and tp != pid:  # §4：目標 write 授權（read 語義亦不得洩漏目標標題）
            try:
                _safe(tp)  # 編號14：非法 pid → 404（不得因 store._safe ValueError 500）
            except ValueError:
                return jsonify(error="找不到專案"), 404
            with project_lock(tp):
                if _ws_target_auth(tp) is None:
                    return jsonify(error="找不到專案"), 404
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
    if ss is None:
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    if not ss.get("shots"):
        return jsonify(error="還沒有分鏡表"), 400
    doc = _wb_document(plan, ss, sid)
    preview, status = _to_project_preview(pid, sid, plan, ss, doc, body)
    if status:
        return jsonify(preview), status
    return jsonify(preview=preview)


@app.post("/api/projects/<pid>/workbench/<sid>/to-project")
@ws.requires("to-project")
def api_wb_to_project(pid: str, sid: str):
    """mode=current：加到目前專案畫布；mode=other：複製到另一專案畫布（永不搬移來源）；
    mode=new：建立新專案（預設複製，明確 move=true 才搬移）。冪等：同一文件版本重送會略過。"""
    body = request.get_json(silent=True) or {}
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
    if ss is None:
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    if not ss.get("shots"):
        return jsonify(error="還沒有分鏡表"), 400
    doc = _wb_document(plan, ss, sid)
    mode = body.get("mode") or "current"

    if mode == "other":
        target_pid = str(body.get("target_project_id") or "")
        if not target_pid or target_pid == pid:
            return jsonify(error="請選擇與目前專案不同的目標專案"), 400
        try:
            _safe(target_pid)  # 編號14：非法 pid → 404（不得因 store._safe ValueError 500）
        except ValueError:
            return jsonify(error="找不到專案"), 404
        with _locks_for(pid, target_pid):  # §3.1/§4：pid 字典序雙鎖，鎖內重讀並驗證
            if _ws_target_auth(target_pid) is None:  # 編號14：目標驗證先於 load_project
                return jsonify(error="找不到專案"), 404
            try:
                tplan = load_project(target_pid)  # 鎖內重讀（§4：不信任 hook 時的舊值）
            except (FileNotFoundError, ValueError):
                return jsonify(error="找不到專案"), 404
            try:
                plan = load_project(pid)  # 編號14：來源鎖內重讀（§4）
            except (FileNotFoundError, ValueError):
                return jsonify(error="找不到專案"), 404
            _ws_reverify("read", plan)
            ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
            if ss is None:
                raise ws.not_found()  # 編號32：統一 404 body（D34）
            if not ss.get("shots"):
                return jsonify(error="還沒有分鏡表"), 400
            doc = _wb_document(plan, ss, sid)
            hit = _ingested(tplan, doc["document_id"], int(doc.get("revision") or 1), target_pid)
            if hit:
                if hit.get("content_hash") == _wb_content_hash(ss):
                    return jsonify(ok=True, pid=target_pid, shots=0, created=False, cross_project=True, already=True,
                                   message="此工作階段已送過此專案畫布（同一版本），已略過重複節點。")
                n = _wb_sync_existing(tplan, hit, ss)
                hit["content_hash"] = _wb_content_hash(ss)
                save_project(tplan)
                return jsonify(ok=True, pid=target_pid, shots=n, created=False, cross_project=True, updated=True,
                               message=f"分鏡已更新：同步了 {n} 鏡的提示詞到目標畫布既有節點。")
            # 惰性升級落盤：舊 session 首次 mode=other 時剛補的 document 若只留在記憶體，下次重送會再生成
            # 新的 document_id，導致 _ingested 永不命中而重複建立節點。這裡把來源 plan 存回，冪等才成立。
            save_project(plan)
            canvas = tplan.get("canvas") or _empty_canvas()
            res = _wb_canvas_nodes(ss, canvas, target_pid)
            tplan["canvas"] = canvas
            _record_source(tplan, source_pid=pid, sid=sid, doc=doc, target_pid=target_pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
            save_project(tplan)
            return jsonify(ok=True, pid=target_pid, shots=res["pairs"], created=False, cross_project=True,
                           node_ids=res["node_ids"], compose_id=res["compose_id"])

    if mode != "new":
        # F3-a：mode=current 會 mutate 目前專案畫布——必須 project_lock→鎖內重讀→
        # _ws_reverify("write")（hook 只預檢 read；viewer 不得寫回）→動作→save_project
        with project_lock(pid):
            try:
                plan = load_project(pid)  # 鎖內重讀（§3.1：不信任 hook 時的舊值）
            except (FileNotFoundError, ValueError):
                return jsonify(error="找不到專案"), 404
            _ws_reverify("write", plan)
            ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
            if ss is None:
                raise ws.not_found()  # 編號32：統一 404 body（D34）
            if not ss.get("shots"):
                return jsonify(error="還沒有分鏡表"), 400
            doc = _wb_document(plan, ss, sid)
            hit = _ingested(plan, doc["document_id"], int(doc.get("revision") or 1), pid)
            if hit:
                if hit.get("content_hash") == _wb_content_hash(ss):
                    return jsonify(ok=True, pid=pid, shots=0, created=False, already=True,
                                   message="此工作階段已送過此畫布（同一版本），已略過重複節點。")
                n = _wb_sync_existing(plan, hit, ss)
                hit["content_hash"] = _wb_content_hash(ss)
                save_project(plan)
                return jsonify(ok=True, pid=pid, shots=n, created=False, updated=True,
                               message=f"分鏡已更新：同步了 {n} 鏡的提示詞到既有節點（不新增節點、保留已生成素材）。")
            canvas = plan.get("canvas") or _empty_canvas()
            res = _wb_canvas_nodes(ss, canvas, pid)
            plan["canvas"] = canvas
            _record_source(plan, source_pid=pid, sid=sid, doc=doc, target_pid=pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
            save_project(plan)
            return jsonify(ok=True, pid=pid, shots=res["pairs"], created=False,
                           node_ids=res["node_ids"], compose_id=res["compose_id"])

    vm = (ss.get("models") or {}).get("video") or ""
    vprov = vm.split("|")[0] if "|" in vm else "minimax"
    title = (str(body.get("title") or "") or ss.get("title") or "Skill 專案")[:60]
    first = (ss["shots"][0].get("desc") or "")[:200]
    new = pipeline.make_plan(title=title, idea=first or title, style=str(body.get("style") or "電影感寫實"),
                             duration=sum(float(x.get("seconds") or 5) for x in ss["shots"]), ratio="16:9")
    new["creation_source"] = "workbench"
    new["shots"] = _wb_plan_shots(ss, vprov)
    new["script"] = {"beats": [{"beat": x.get("title") or f"分鏡 {i + 1}", "description": x.get("desc", "")}
                               for i, x in enumerate(ss["shots"])],
                     "synopsis": (ss.get("script") or first)[:2000], "text": ss.get("script", ""),
                     "source": "workbench", "skill": ss.get("skill", "")}
    new["stage"] = "storyboard"
    canvas = {"nodes": [], "edges": [], "viewport": {"x": 0, "y": 0, "k": 0.6}}
    res = _wb_canvas_nodes(ss, canvas, new["id"])
    new["canvas"] = canvas
    # 安全複製優先：預設不搬移；僅明確 move=true（或舊 copy=false）才把來源 Session 搬走。
    moved = bool(body.get("move")) or (body.get("copy") is False)
    copy_ss = json.loads(json.dumps(ss))  # 新專案持有獨立副本，避免共享可變結構
    if moved:
        copy_ss["document"]["project_id"] = new["id"]
    else:
        copy_ss["document"] = {"document_id": uuid.uuid4().hex[:12], "project_id": new["id"],
                               "source_session_id": sid, "revision": 1,
                               "status": doc.get("status", "DRAFT"),
                               "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                               "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    _wb(new)["sessions"][sid] = copy_ss
    _record_source(new, source_pid=pid, sid=sid, doc=doc, target_pid=new["id"], node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
    # §2.2 初建 ownership（編號19）：workspace_id 由伺服器端決定——取來源專案鎖內現值，
    # 並驗證請求者對該 workspace 的 write（viewer 不得在該 workspace 建立專案）。
    if not iam_http._dev_anonymous():  # S1 dev anon：不標記 workspace_id
        try:
            with project_lock(pid):
                src = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", src)
        new["workspace_id"] = src.get("workspace_id")
        if new["workspace_id"] is None:
            raise ws.not_found()  # C1：來源未標記 → fail-closed
    save_project(new, create=True)  # mode=new：新專案首次建立
    if moved:
        _wb(plan)["sessions"].pop(sid, None)
        save_project(plan)
    return jsonify(ok=True, pid=new["id"], sid=sid, title=new["title"], shots=res["pairs"],
                   created=True, moved=moved, node_ids=res["node_ids"], compose_id=res["compose_id"])


@app.delete("/api/projects/<pid>/workbench/<sid>")
@ws.requires("project:write")
def api_wb_delete(pid: str, sid: str):
    with project_lock(pid):  # §3.1：mutate 區段鎖內重讀後重驗（比照 api_canvas_put）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        _wb(plan)["sessions"].pop(sid, None)
        save_project(plan)
        return jsonify(ok=True)


@app.post("/api/projects/<pid>/workbench/<sid>/chat")
@ws.requires("project:write")
def api_wb_chat(pid: str, sid: str):
    body = request.get_json(silent=True) or {}
    text = str(body.get("text", "")).strip()[:8000]
    if not text:
        return jsonify(error="請輸入內容"), 400
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
    if ss is None:
        raise ws.not_found()  # 編號32：統一 404 body（D34）
    conflict = _wb_conflict(sid, ss, body)
    if conflict:
        return conflict

    provider, model = resolve("script", plan)
    if "|" in str(body.get("model", "")):
        prov, mid = body["model"].split("|", 1)
        if valid_choice("script", prov, mid):
            provider, model = prov, mid

    system = WB_PROTOCOL
    if ss.get("skill"):
        system += "\n\n" + _skill_prompt(ss["skill"])
    if ss.get("models"):
        names = "、".join(f"{'圖片' if k == 'image' else '影片'}模型 {v.split('|', 1)[1]}" for k, v in ss["models"].items())
        system += f"\n\n後續將使用：{names}。prompt 與 motion 請針對這些模型撰寫。"
    if ss.get("script") or ss.get("shots"):
        system += "\n\n【目前的劇本】\n" + (ss.get("script") or "（尚無）")[:12000]
        system += "\n\n【目前的分鏡表 JSON】\n" + json.dumps({"shots": ss.get("shots") or []}, ensure_ascii=False)[:12000]
    if ss.get("gen_mode") == "auto":
        system += "\n\n使用者偏好：盡量少提問，資訊不足時用合理假設直接產出，並在說明中標註假設。"

    history = [{"role": m["role"], "content": m["content"][:4000]} for m in ss["messages"][-10:]]
    messages = [{"role": "system", "content": system}, *history, {"role": "user", "content": text}]
    try:
        reply = providers.chat(provider, model, messages, max_tokens=8000, timeout=300).strip()
    except ProviderError as exc:
        return jsonify(error=str(exc)[:300]), 502
    reply = _skill_guard(ss.get("skill") or "", reply)  # SKL-02b

    parts = _wb_blocks(reply)
    ask = _wb_json(parts["ask"]) if parts.get("ask") else None
    questions = []
    for q in (ask or {}).get("questions") or []:
        if isinstance(q, dict) and q.get("q"):
            questions.append({"q": str(q["q"])[:200], "options": [str(o)[:120] for o in (q.get("options") or [])[:6]]})
    updated = []
    if parts.get("script"):
        updated.append("script")
    if parts.get("shots"):
        data = _wb_json(parts["shots"])
        shots = _wb_clean_shots((data or {}).get("shots") if isinstance(data, dict) else data)
        if shots:
            updated.append("shots")
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    # 生成耗時可能達數分鐘，寫入前重新載入並再驗一次 rev，避免覆寫生成期間其他分頁的編輯
    with project_lock(pid):  # §3.1：寫回前鎖內重讀後重驗（比照 api_wb_shot_image）
        try:
            plan = load_project(pid)
        except (FileNotFoundError, ValueError):
            return jsonify(error="找不到專案"), 404
        _ws_reverify("write", plan)  # 編號13：鎖內重讀後重驗（§3.1）
        ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
        if ss is None:
            raise ws.not_found()  # 編號32：統一 404 body（D34）
        conflict = _wb_conflict(sid, ss, body)
        if conflict:
            return conflict
        if parts.get("script"):
            ss["script"] = parts["script"][:60000]
        if parts.get("shots"):
            data = _wb_json(parts["shots"])
            shots = _wb_clean_shots((data or {}).get("shots") if isinstance(data, dict) else data)
            if shots:
                ss["shots"] = shots
        ss["messages"].append({"role": "user", "content": text, "at": now})
        ss["messages"].append({"role": "assistant", "content": reply, "text": parts["text"], "questions": questions,
                               "updated": updated, "at": now, "model": f"{provider}/{model}"})
        ss["messages"] = ss["messages"][-60:]
        ss["updated"] = now
        ss["rev"] = _wb_rev(ss) + 1
        save_project(plan)
        return jsonify(session=ss | {"id": sid})


def _build_report(plan: dict) -> str:
    """每支影片／每個角色的製作說明（Markdown）本體——由 api_project_report 於
    鎖外（viewer 唯讀分支）與鎖內（write 落盤分支）共用。"""
    lines = [f"# {plan.get('title')} — 製作說明", ""]
    lines += [
        f"- 一句話：{plan.get('idea')}",
        f"- 風格：{plan.get('style')}｜比例：{plan.get('ratio')}｜片長：{plan.get('duration_seconds')} 秒",
        f"- 建立：{plan.get('created_at')}｜階段：{plan.get('stage')}",
        "",
        "## 角色",
        "",
    ]
    for c in plan.get("cast") or []:
        lines += [f"### {c['id']} {c['name']}（{c.get('status')}）",
                  f"- 描述：{c.get('description')}",
                  f"- 設定圖：`{c.get('sheet')}`（{c.get('provider','volcano-plan')} / {c.get('model','doubao-seedream-5.5')}）", ""]
    lines += ["## 分鏡與素材", ""]
    for s_ in plan.get("shots") or []:
        m = s_.get("video_meta") or {}
        lines += [
            f"### {s_['id']}｜{s_.get('beat')}｜{s_.get('camera_zh')}",
            f"- 時間：{s_.get('start_seconds')}s 起，{s_.get('duration_seconds')}s",
            f"- 景別：{s_.get('framing')}｜光線：{s_.get('lighting')}",
            f"- 角色：{', '.join(s_.get('character_ids') or []) or '—'}",
            f"- Prompt：{s_.get('positive_prompt')}",
            f"- 負向：{s_.get('negative_prompt')}",
            f"- 關鍵影格：`{s_.get('image') or '—'}`",
            f"- 影片：`{s_.get('video') or '—'}`"
            + (f"（{m.get('provider')}/{m.get('model')}，task {m.get('task_id')}，{round((m.get('size_bytes') or 0)/1048576,1)} MB，{m.get('created_at')}）" if m else ""),
            "",
        ]
    return "\n".join(lines)


@app.get("/api/projects/<pid>/report")
@ws.requires("project:read")
def api_project_report(pid: str):
    """每支影片／每個角色的製作說明（Markdown）。

    Finding C-2（s2a r1-omp P2）：落盤是寫入——僅具 project:write 者（鎖內重讀後以
    現值組 report）才寫 <pid>-report.md；viewer 只回 markdown、不落盤（§3.1/§6）。"""
    try:
        plan = load_project(pid)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    text = _build_report(plan)
    out = DATA / "projects" / f"{pid}-report.md"
    written = None
    try:
        with project_lock(pid):
            fresh = load_project(pid)
            try:
                _ws_reverify("write", fresh)
            except ws.AuthzError:
                pass  # viewer：不落盤，只回 markdown
            else:
                text = _build_report(fresh)  # 鎖內現值為準
                out.write_text(text, encoding="utf-8")
                written = str(out)
    except (FileNotFoundError, ValueError):
        return jsonify(error="找不到專案"), 404
    return jsonify(markdown=text, path=written)


@app.get("/media/<pid>/<name>")
@ws.requires("project:read")
def media_file(pid: str, name: str):
    # D34（編號32）：非成員與「檔案不存在」的 404 body 須完全一致 → 統一走 ws.not_found
    if not re.fullmatch(r"[a-f0-9]{10}", pid):
        raise ws.not_found()
    # r1 P2：與 _media_file_ok（素材驗證同一套）——_MEDIA_NAME 格式＋resolve＋symlink
    # containment（逃逸一律 404），取代僅擋 / 與 .. 的舊寫法。
    if not _media_file_ok(pid, name):
        raise ws.not_found()
    return send_from_directory(media_dir(pid), name)


def _doc_slugs() -> list[str]:
    return sorted(p.stem for p in DOCS.glob("*.md"))


@app.get("/api/docs")
def api_docs_list():
    return jsonify(docs=_doc_slugs())


@app.get("/api/docs/<slug>")
def api_doc(slug: str):
    if not re.fullmatch(r"[a-z0-9\-]+", slug):
        return jsonify(error="invalid slug"), 400
    path = DOCS / f"{slug}.md"
    if not path.is_file():
        return jsonify(error="找不到文件"), 404
    return jsonify(slug=slug, markdown=path.read_text(encoding="utf-8"))


@app.get("/api/schemas/production-package")
def api_schema_production_package():
    """§8：公開 Production Package JSON Schema（登入即可取；匿名公開於 M2 與 MCP 接上後評估）。"""
    from reach_video.services import schema
    return jsonify(schema.load_schema())


# ------------------------------------------------------------------ M1 Director REST（Application Service 層，授權經 services.authz.authorize）
def _director_principal() -> svc_authz.Principal:
    # M2-5：Bearer 請求由 gate 建好 g.principal（scopes＋workspace_allowlist），直接用；
    # Cookie 請求照舊由 g.user 建立（allowlist=None，行為與 M1 相同）。
    p = g.get("principal")
    if p is not None:
        return p
    return svc_authz.principal_from_user(g.get("user"))


@app.get("/api/director/projects")
@ws.requires("director:list", token_scopes=("director:read",))
def api_director_projects():
    return jsonify(projects=svc_director.list_projects(_director_principal()))


@app.post("/api/director/projects")
@ws.requires("director:create", token_scopes=("director:write",))
def api_director_project_create():
    body = request.get_json(silent=True) or {}
    title = str(body.get("title") or "").strip()
    if not title:
        return jsonify(error="title 必填"), 400
    dp = svc_director.create_project(_director_principal(), title=title,
                                     workspace_id=body.get("workspace_id"),
                                     target=body.get("target"))
    return jsonify(project=dp)


@app.get("/api/director/projects/<dp_id>")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_project_get(dp_id: str):
    return jsonify(project=svc_director.get_project(_director_principal(), dp_id))


@app.patch("/api/director/projects/<dp_id>")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_project_patch(dp_id: str):
    body = request.get_json(silent=True) or {}
    expected = body.pop("expected_revision", None)
    dp = svc_director.update_project(_director_principal(), dp_id, body, expected)
    return jsonify(project=dp)


@app.post("/api/director/projects/<dp_id>/import")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_import(dp_id: str):
    """匯入 Production Package。dp_id="new" 為建新專案；否則為新 revision（需 expected_revision）。

    application/json 或 multipart/form-data（`package` 欄位為 .zip，內含 package.json）皆可。
    """
    project_id = None if dp_id in ("new", "null", "") else dp_id
    idem_key = request.headers.get("Idempotency-Key")
    zip_bytes = None
    zip_entries = None
    if "package" in request.files:
        f = request.files["package"]
        if not (f.filename or "").lower().endswith(".zip"):
            return jsonify(error="只接受 .zip 上傳"), 422
        zip_bytes = f.read()
        # F-11：先受限串流解壓（§7 全部檢查），再從已驗證成員取 package.json——
        # 不得自行 zf.read("package.json") 無界解壓。
        zip_entries = svc_package.safe_extract(zip_bytes)
        package = svc_package.package_from_entries(zip_entries)
        expected = request.form.get("expected_revision", type=int) if project_id else None
        dry_run = request.form.get("dry_run") == "true" or request.args.get("dry_run") == "true"
    else:
        body = request.get_json(silent=True) or {}
        package = body.get("package") if isinstance(body.get("package"), dict) else body
        expected = body.get("expected_revision") if isinstance(body.get("package"), dict) else None
        if expected is None and project_id:
            expected = request.args.get("expected_revision", type=int)
        dry_run = body.get("dry_run") is True or request.args.get("dry_run") == "true"
    result = svc_package.import_package(_director_principal(), package,
                                        project_id=project_id,
                                        idempotency_key=idem_key,
                                        expected_revision=expected,
                                        dry_run=dry_run,
                                        zip_entries=zip_entries)
    return jsonify(result)


@app.get("/api/director/projects/<dp_id>/entities/<entity_type>")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_entities(dp_id: str, entity_type: str):
    return jsonify(entities=svc_director.get_entities(_director_principal(), dp_id, entity_type))


@app.put("/api/director/projects/<dp_id>/entities/<entity_type>/<entity_id>")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_entity_put(dp_id: str, entity_type: str, entity_id: str):
    body = request.get_json(silent=True) or {}
    _, id_field, _ = svc_director._entity_spec(entity_type)
    if entity_id != "new":  # M3：entity_id="new" → 不指定 id，由服務層簽新 id
        body[id_field] = entity_id
    expected = body.pop("expected_revision", None)
    entity = svc_director.upsert_entity(_director_principal(), dp_id, entity_type, body, expected)
    return jsonify(entity=entity)


@app.delete("/api/director/projects/<dp_id>/entities/<entity_type>/<entity_id>")
@ws.requires("director:delete", token_scopes=("director:write",))
def api_director_entity_delete(dp_id: str, entity_type: str, entity_id: str):
    # F-10：DELETE 需 expected_revision（JSON body 或 query；鎖內比對實體 revision）
    body = request.get_json(silent=True) or {}
    expected = body.get("expected_revision")
    if expected is None and "expected_revision" in request.args:
        # r2-medium-3：原樣傳字串，型別驗證交服務層（type=int 會把 "abc" 吞成 None）
        expected = request.args["expected_revision"]
    svc_director.delete_entity(_director_principal(), dp_id, entity_type, entity_id,
                               expected_revision=expected)
    return jsonify(ok=True)


# ------------------------------------------------------------------ M3：對話／turn／proposal
@app.post("/api/director/projects/<dp_id>/conversations")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_conv_create(dp_id: str):
    body = request.get_json(silent=True) or {}
    conv = svc_director.create_conversation(_director_principal(), dp_id,
                                            title=str(body.get("title") or ""))
    return jsonify(conversation=conv)


@app.get("/api/director/projects/<dp_id>/conversations")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_convs_list(dp_id: str):
    return jsonify(svc_director.list_conversations(_director_principal(), dp_id))


@app.get("/api/director/projects/<dp_id>/conversations/<conv_id>")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_conv_get_v3(dp_id: str, conv_id: str):
    return jsonify(conversation=svc_director.get_conversation(_director_principal(), dp_id, conv_id))


@app.post("/api/director/projects/<dp_id>/conversations/<conv_id>/turns")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_turn_start(dp_id: str, conv_id: str):
    """非同步 turn：立即回 202 {turn_id}；輪詢 GET .../turns/<turn_id> 取狀態（M3-2a）。"""
    body = request.get_json(silent=True) or {}
    out = svc_director.start_turn(
        _director_principal(), dp_id, conv_id,
        text=str(body.get("text") or ""),
        mode=str(body.get("mode") or "original"),
        provider=body.get("provider"), model=body.get("model"),
        attachment=str(body.get("attachment") or ""),
        attachment_name=str(body.get("attachment_name") or ""))
    return jsonify(out), 202


@app.get("/api/director/projects/<dp_id>/conversations/<conv_id>/turns/<turn_id>")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_turn_get(dp_id: str, conv_id: str, turn_id: str):
    return jsonify(turn=svc_director.get_turn(_director_principal(), dp_id, conv_id, turn_id))


@app.post("/api/director/projects/<dp_id>/conversations/<conv_id>/turns/<turn_id>/apply")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_turn_apply(dp_id: str, conv_id: str, turn_id: str):
    """M3-2b：套用 proposal（部分套用 types；衝突記入 skipped）。"""
    body = request.get_json(silent=True) or {}
    types = body.get("types")
    out = svc_director.apply_proposal(_director_principal(), dp_id, conv_id, turn_id,
                                      types=tuple(types) if isinstance(types, list) else None)
    return jsonify(out)


@app.post("/api/director/projects/<dp_id>/conversations/<conv_id>/turns/<turn_id>/discard")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_turn_discard(dp_id: str, conv_id: str, turn_id: str):
    """M3-05：捨棄 proposal（部分套用 types；冪等，重複捨棄回 discarded=[]）。"""
    body = request.get_json(silent=True) or {}
    types = body.get("types")
    out = svc_director.discard_proposal(_director_principal(), dp_id, conv_id, turn_id,
                                        types=tuple(types) if isinstance(types, list) else None)
    return jsonify(out)


# ------------------------------------------------------------------ SKL-01：S3 分鏡匯入
@app.post("/api/director/projects/<dp_id>/storyboard-import")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_storyboard_import(dp_id: str):
    """chaoge-storyboard S3 逐鏡塊／分鏡表 → proposal → apply 流程匯入（SKL-01）。

    body：{"proposal_text"|"proposal", "title"?, "expected_revision"?, "dry_run"?}；
    dp_id="new" 建新導演專案（個人工作區）。解析失敗 422；revision/內容衝突 409（零寫入）。
    """
    body = request.get_json(silent=True) or {}
    out = svc_director.import_storyboard(
        _director_principal(), dp_id,
        proposal_text=body.get("proposal_text"),
        proposal=body.get("proposal") if isinstance(body.get("proposal"), dict) else None,
        expected_revision=body.get("expected_revision"),
        dry_run=bool(body.get("dry_run")),
        title=str(body.get("title") or ""))
    return jsonify(out)


# ------------------------------------------------------------------ M3：歷史／diff／事實／Skill stale
@app.get("/api/director/projects/<dp_id>/history/<entity_type>/<entity_id>")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_history(dp_id: str, entity_type: str, entity_id: str):
    return jsonify(history=svc_director.entity_history(_director_principal(), dp_id,
                                                       entity_type, entity_id))


@app.get("/api/director/projects/<dp_id>/diff/<entity_type>/<entity_id>")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_diff(dp_id: str, entity_type: str, entity_id: str):
    rev_a = request.args.get("rev_a", type=int)
    if rev_a is None:
        return jsonify(error="rev_a 必填"), 400
    diff = svc_director.entity_diff(_director_principal(), dp_id, entity_type, entity_id,
                                    rev_a=rev_a,
                                    rev_b=request.args.get("rev_b", type=int))
    return jsonify(diff=diff)


@app.post("/api/director/projects/<dp_id>/facts/<entity_type>/<entity_id>/confirm")
@ws.requires("director:write", token_scopes=("director:write",))
def api_director_fact_confirm(dp_id: str, entity_type: str, entity_id: str):
    body = request.get_json(silent=True) or {}
    entity = svc_director.confirm_facts(_director_principal(), dp_id, entity_type, entity_id,
                                        expected_revision=body.get("expected_revision"))
    return jsonify(entity=entity)


@app.get("/api/director/projects/<dp_id>/skills/stale")
@ws.requires("director:read", token_scopes=("director:read",))
def api_director_skill_stale(dp_id: str):
    return jsonify(skill_refs=svc_director.skill_stale(_director_principal(), dp_id))


# ------------------------------------------------------------------ M3-2c：workspace 範本
@app.get("/api/workspaces/<wid>/templates")
@ws.requires("director:read", token_scopes=("director:read",))
def api_templates_list(wid: str):
    kind = request.args.get("kind")
    return jsonify(templates=svc_wtemplates.list(_director_principal(), wid, kind=kind))


@app.post("/api/workspaces/<wid>/templates")
@ws.requires("director:write", token_scopes=("director:write",))
def api_templates_save(wid: str):
    body = request.get_json(silent=True) or {}
    row = svc_wtemplates.save(_director_principal(), wid, str(body.get("kind") or ""),
                              str(body.get("name") or ""), body.get("payload") or {})
    return jsonify(template=row)


@app.post("/api/templates/<int:tpl_id>/apply")
@ws.requires("director:write", token_scopes=("director:write",))
def api_templates_apply(tpl_id: int):
    body = request.get_json(silent=True) or {}
    dp_id = str(body.get("dp_id") or "")
    if not dp_id:
        return jsonify(error="dp_id 必填"), 400
    exp = body.get("expected_revision")
    return jsonify(svc_wtemplates.apply(_director_principal(), dp_id, tpl_id,
                                        mode=body.get("mode") or None,
                                        expected_revision=None if exp is None else int(exp)))


@app.delete("/api/templates/<int:tpl_id>")
@ws.requires("director:write", token_scopes=("director:write",))
def api_templates_delete(tpl_id: int):
    svc_wtemplates.delete(_director_principal(), tpl_id)
    return jsonify(ok=True)


# ------------------------------------------------------------------ M3-2e：from-legacy
@app.post("/api/director/projects/from-legacy")
@ws.requires("director:create", token_scopes=("director:write",))
def api_director_from_legacy():
    """M3-2e：Legacy 對話 → DirectorProject（冪等；MIGRATION_PLAN §3）。"""
    body = request.get_json(silent=True) or {}
    pid = str(body.get("pid") or "")
    conv_id = str(body.get("conv_id") or "")
    if not pid or not conv_id:
        return jsonify(error="pid 與 conv_id 必填"), 400
    dp = svc_director.upgrade_from_legacy(_director_principal(), pid, conv_id,
                                          workspace_id=body.get("workspace_id"))
    return jsonify(project=dp)


@app.get("/media/director/<dp_id>/<name>")
@ws.requires("director:read", token_scopes=("director:read",))
def media_director_file(dp_id: str, name: str):
    # D34（編號32）：非成員與「檔案不存在」的 404 body 一致 → 走 ws.not_found／get_project 404
    if "/" in name or ".." in name:
        raise ws.not_found()
    svc_director.get_project(_director_principal(), dp_id)  # read 授權（非成員/缺檔 → 404）
    directory = svc_director.media_root(dp_id)
    if not (directory / name).is_file():
        raise ws.not_found()
    return send_from_directory(directory, name)


@app.errorhandler(svc_director.DirectorError)
def _director_service_error(exc: svc_director.DirectorError):
    if exc.status == 404:
        return jsonify(error="找不到專案"), 404  # I4：與非成員/缺檔一致
    payload = {"error": exc.code}
    if exc.payload:
        payload.update(exc.payload)
    if isinstance(exc, svc_director.RevisionConflict):
        payload["current_revision"] = exc.current_revision
    return jsonify(payload), exc.status


# ------------------------------------------------------------------ S2 啟動檢查（D16a，設計 §7a）
# 必須在全部路由註冊完成之後（模組尾端）：python app.py／waitress/WSGI import／
# app.test_client() 三種載入都會執行此處 → 缺政策宣告的啟動即失敗。
ws.EXACT_PUBLIC.update({
    "/", "/docs", "/docs/", "/skills", "/skills/", "/api/skills", "/api/docs",
    "/api/config", "/api/comfy/models", "/studio", "/assets", "/canvas", "/workbench",
    "/director", "/plugins", "/plugin", "/libtv", "/api-page",
    "/director/legacy", "/director/<dp_id>",
    "/login", "/api/auth/login", "/api/auth/register", "/api/auth/redeem",
    "/redeem", "/api/auth/redeem/preview",  # M3-r1 G follow-up：兌換頁＋preview（匿名公開）
    # M2c：OAuth 2.1 AS（gate 的 /oauth/ 公開前綴；登入導向由端點自處）
    "/.well-known/oauth-authorization-server",
    "/oauth/authorize", "/oauth/token", "/oauth/revoke",
    "/oauth/login/google", "/oauth/callback/google", "/oauth/login/google/web",
    "/oauth/consent",
})
ws.PREFIX_PUBLIC = ws.PREFIX_PUBLIC + ("/download/", "/api/skills/", "/api/docs/", "/api/schemas/", "/plugins/")

# IAM bp 端點政策（請求時由 iam gate 執行登入/admin 檢查；此處為 D16a 宣告，§7c/§13）
ws.POLICIES.update({
    "iam.logout": "self", "iam.me": "self", "iam.change_password": "self",
    "iam.sessions": "self", "iam.revoke": "self", "iam.reset_notice_ack": "self",
    "iam.tokens_list": "self", "iam.tokens_create": "self", "iam.tokens_revoke": "self",
    "iam.admin_users": "account:admin", "iam.admin_user_update": "account:admin",
    "iam.admin_invite": "account:admin", "iam.admin_reset": "account:admin",
    "iam.admin_audit": "account:admin",
    "oauth.admin_create_client": "account:admin",
    "oauth.grants_list": "self", "oauth.grants_revoke": "self",
})


@app.errorhandler(ws.AuthzError)
def _ws_authz_error(exc: ws.AuthzError):
    """I4：404 走既有統一錯誤語義；403 同格式（D34：僅保證狀態碼與 body 一致）。"""
    if exc.status == 404:
        return jsonify(error="找不到專案"), 404
    return jsonify(error="權限不足"), 403


ws.verify_route_declarations(app)

# M4 P1a：啟動時套用 IAM migration（2026-12-09 社長裁示補線；三種載入皆執行：
# python app.py／waitress／test_client——CREATE TABLE IF NOT EXISTS 冪等）。
# 單機 JSON 模式（未設 DATABASE_URL）→ DbNotConfigured 跳過；連線失敗只警告
# 不擋啟動（shadow 觀察列寫入失敗由 gate 自行 catch，生成不受影響）。
try:
    from reach_video.iam import db as _iam_db_mod

    _iam_migrated = _iam_db_mod.migrate()
    if _iam_migrated:
        print(f"app: IAM migrations applied: {', '.join(_iam_migrated)}", file=sys.stderr)
except Exception as _migrate_exc:  # noqa: BLE001 — migration 失敗不擋啟動
    print(f"app: IAM migration 跳過/失敗：{_migrate_exc}", file=sys.stderr)

# M4 P1a：出口閘門反射檢查＋prod 旗標檢查（M4_PREAUTH_SPEC §3.3/§2.5）
from reach_video.providers import verify_provider_gates as _verify_provider_gates
from reach_video.services import preauth as _preauth_mod

_verify_provider_gates()
_preauth_mod.verify_startup()

# PUB-01：把專案可見性檢查注入 iam gate（/studio?pid 匿名唯讀頁用；避免循環匯入）
iam_http.PUBLIC_PROJECT_CHECK = _pid_is_public


if __name__ == "__main__":
    import os
    import waitress

    _port = int(os.environ.get("REACH_PORT") or 35350)
    # 匿名開發模式（無 DATABASE_URL 且 APP_ENV=development）只綁本機，避免 LAN 上完全開放
    _host = "127.0.0.1" if iam_http._dev_anonymous() else "0.0.0.0"
    _override = os.environ.get("REACH_HOST", "").strip()
    if _override:  # 明確指定才覆寫（例如內網免登入：REACH_HOST=0.0.0.0）
        _host = _override
        if iam_http._dev_anonymous() and _host not in ("127.0.0.1", "localhost"):
            print("⚠ 免登入模式綁定 %s：同網段任何人都能存取（含使用 API 額度）" % _host, flush=True)
    _threads = max(4, int(os.environ.get("REACH_THREADS") or 16))  # STAB-01：預設 16（原 8）
    _orphans = recover_orphan_local_jobs()
    _stuck = reconcile_stuck_shots()  # 重啟中斷的地端任務 → 分鏡退回並顯示原因
    if _stuck:
        print(f"已將 {_stuck} 個卡在排隊狀態的分鏡退回並標示失敗原因", flush=True)
    _repaired = repair_video_writebacks()  # P0／R-02
    if _repaired:
        print(f"補寫 {_repaired} 筆已完成但未回寫分鏡的影片任務", flush=True)
    if _orphans:
        print(f"⚠ 已將 {_orphans} 筆中斷的地端生成標為失敗", flush=True)
    _stale = svc_director.recover_stale_turns()  # M3-10：daemon thread 隨重啟消失的 running turn
    if _stale:
        print(f"⚠ 已將 {_stale} 筆中斷的 Director 回合標為失敗", flush=True)
    print(f"REACH AI Video Studio → http://{_host}:{_port}/ （threads={_threads}，GPU 並行={LOCAL_GPU_CONCURRENCY}）", flush=True)
    waitress.serve(app, host=_host, port=_port, threads=_threads)
