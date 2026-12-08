"""M4 生成預授權閘門（M4_PREAUTH_SPEC.md §2–§3；P1a）。

兩層分工（規格 §3.4）：
- 請求層 `authorize_generation(...)`：入口預先取額度（決定要不要問人）→ 授權上下文綁 contextvar。
- 出口層 `preauth_gate(...)`：providers.py 每個出口第一行呼叫——沒有票不得出門。

P1a 範圍（社長 2026-12-09「繼續 M4 預授權 P1a」）：
- 資料模型 migration 013/014/015（allowances／plan_budgets／requests＋approval_grants）。
- 預設 GEN_PREAUTH_MODE=shadow：照常放行、只寫 generation_requests（觀察 7 天，裁決 Q4）。
- enforce 下無票即拒（ProviderError code='preauth_required'）；approve／UI 流程屬 P1b。
- PREAUTH_BYPASS=1 僅 REACH_ENV != prod，每次記錄（含 audit_logs，§2.5）。

注意：本模組不得 import providers（providers 會 import 本模組，循環）——
例外轉換（ProviderError 化）由 providers 的 gate 包裝完成。
"""
from __future__ import annotations

import contextvars
import json
import secrets
import sys
from dataclasses import dataclass, field
from typing import Any

from . import flags

# M4-1 之後 providers 才 import 本模組；avoid circular → flags/iam.db only。
try:
    from ..iam import db as _iam_db
except Exception:  # pragma: no cover - iam 未初始化時（單機 JSON 模式）閘門退化为 no-op 記錄
    _iam_db = None


class PreauthDenied(RuntimeError):
    """無票出門被擋。providers 出口會轉成 ProviderError（code 帶語義）。"""

    def __init__(self, message: str, *, code: str, http_status: int = 428):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


class QuotaExceeded(PreauthDenied):
    def __init__(self, message: str, *, provider: str):
        super().__init__(message, code="quota_exceeded", http_status=429)
        self.provider = provider


class ApprovalRequired(PreauthDenied):
    def __init__(self, message: str, *, provider: str, request_id: str, ui_url: str = ""):
        super().__init__(message, code="approval_required", http_status=428)
        self.provider = provider
        self.request_id = request_id
        self.ui_url = ui_url


@dataclass
class Grant:
    """一次生成呼叫的授權憑證（contextvar 綁定；worker 由 job 帶入）。"""

    request_db_id: int | None
    request_id: str
    kind: str
    provider: str
    model: str
    workspace_id: str | None = None
    user_id: int | None = None
    token_id: int | None = None
    allowance_id: int | None = None
    authorized_by: str | None = None
    estimate: dict = field(default_factory=dict)
    job_id: str | None = None


current_grant: contextvars.ContextVar["Grant | None"] = contextvars.ContextVar("reach_preauth_grant", default=None)

# P1b：票種相容（worker 同一張票涵蓋工作流內的附屬呼叫——
# 如地端影片 worker 的劇本轉譯 chat；chat 出口的 kind='text'）。
KIND_COMPAT: dict[str, frozenset[str]] = {
    "image": frozenset({"image"}),
    "video": frozenset({"video", "text"}),
    "audio": frozenset({"audio", "text"}),
    "text": frozenset({"text"}),
    "free": frozenset({"free"}),
}

# 入口自由類（不耗額度、不寫列）：輪詢／下載／健康檢查的入口授權
FREE_KINDS = frozenset({"free"})


def adopt_grant(grant: Grant | None) -> None:
    """P1b：背景 worker（threading.Thread 不繼承 contextvar）由 job／路由帶入授權票。"""
    current_grant.set(grant)


def _db_ready() -> bool:
    return _iam_db is not None and _iam_db.configured()


def _new_request_id() -> str:
    return "gr_" + secrets.token_hex(6)


def _estimate(kind: str, estimate: dict | None) -> dict:
    """裁決 Q1：jobs 計數；地端 video 另計 gpu_seconds（duration×1.0，事後回填）；cost 一律 0。"""
    est = {"jobs": 1, "gpu_seconds": 0}
    if estimate:
        est.update({k: v for k, v in estimate.items() if k in ("jobs", "gpu_seconds")})
    return est


def _insert_request(cur, *, kind: str, provider: str, model: str, status: str,
                    grant_like: dict, error_code: str | None = None) -> int:
    cur.execute(
        """INSERT INTO generation_requests
           (request_id, principal, endpoint, user_id, token_id, workspace_id, project_id,
            director_project_id, job_id, kind, node_kind, provider, model, estimate,
            authorized_by, status, error_code, payload_sha256)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (grant_like.get("request_id"), grant_like.get("principal"), grant_like.get("endpoint"),
         grant_like.get("user_id"), grant_like.get("token_id"), grant_like.get("workspace_id"),
         grant_like.get("project_id"), grant_like.get("director_project_id"), grant_like.get("job_id"),
         kind, grant_like.get("node_kind"), provider, model,
         json.dumps(grant_like.get("estimate") or {}, ensure_ascii=False),
         grant_like.get("authorized_by"), status, error_code, grant_like.get("payload_sha256")),
    )
    return cur.fetchone()["id"]


def _record(*, kind: str, provider: str, model: str, status: str, error_code: str | None = None,
            grant_like: dict | None = None) -> int | None:
    """shadow／bypass 觀察記錄；DB 未設定（單機 JSON 模式）時 no-op。"""
    if not _db_ready():
        return None
    grant_like = dict(grant_like or {})
    grant_like.setdefault("request_id", _new_request_id())
    try:
        with _iam_db.tx() as cur:
            return _insert_request(cur, kind=kind, provider=provider, model=model,
                                   status=status, grant_like=grant_like, error_code=error_code)
    except Exception as exc:  # noqa: BLE001 — 觀察記錄失敗不得影響生成
        print(f"preauth: 記錄失敗（不影響生成）：{exc}", file=sys.stderr)
        return None


def authorize_generation(kind: str, provider: str, model: str, *, principal: str | None = None,
                         endpoint: str | None = None, user_id: int | None = None,
                         token_id: int | None = None, workspace_id: str | None = None,
                         project_id: str | None = None, director_project_id: str | None = None,
                         job_id: str | None = None, node_kind: str | None = None,
                         idempotency_key: str | None = None, payload_sha256: str | None = None,
                         estimate: dict | None = None) -> Grant | None:
    """入口預先取額度（規格 §3.4／§4）；回 Grant（mode off → None）。

    P1b 語意：
    - kind='free'（輪詢／下載）：不耗額度 → 發 free 票（不寫列）。
    - shadow：不擋；有 token+workspace 查得到 allowance → succeeded（would=allow）；
      查不到（含 cookie 無 token）→ rejected/quota_exceeded（would=deny，runbook §4 查詢命中）。
    - enforce：查 token allowance（SELECT FOR UPDATE）扣抵屬出口 finish_grant；
      無票／不足 → 單次核准流程（Q3）：payload_sha256 吻合的有效 approval_grants
      → approved（一次性消耗）；否則記 pending_approval → raise ApprovalRequired（428）。
      approval 建立走 approve_request()（僅 Cookie，app 層檢查）。
    - 無 DB＋enforce → QuotaExceeded（fail-closed 維持 P1a）。
    """
    mode = flags.gen_preauth_mode()
    est = _estimate(kind, estimate)
    like = {"request_id": _new_request_id(), "principal": principal, "endpoint": endpoint,
            "user_id": user_id, "token_id": token_id, "workspace_id": workspace_id,
            "project_id": project_id, "director_project_id": director_project_id,
            "job_id": job_id, "node_kind": node_kind, "estimate": est,
            "authorized_by": None, "payload_sha256": payload_sha256}
    if mode == "off":
        return None
    db_ready = _db_ready()
    allowance_id = None
    row_id = None
    if kind in FREE_KINDS:
        # 自由類：任何模式都放行；不寫列（輪詢不洗版，runbook §4）
        grant = Grant(request_db_id=None, request_id=like["request_id"], kind=kind,
                      provider=provider, model=model, workspace_id=workspace_id, user_id=user_id,
                      token_id=token_id, allowance_id=None, authorized_by="free_entry",
                      estimate=est, job_id=job_id)
        current_grant.set(grant)
        return grant
    if mode == "enforce":
        if not db_ready:
            raise QuotaExceeded("無法授權：DATABASE_URL 未設定（fail-closed）", provider=provider)
        with _iam_db.tx() as cur:
            row = None
            if token_id and workspace_id:
                cur.execute(
                    """SELECT id, limit_jobs, used_jobs, limit_gpu_seconds, used_gpu_seconds
                       FROM generation_allowances
                       WHERE token_id = %s AND workspace_id = %s AND kind = %s AND revoked_at IS NULL
                         AND (expires_at IS NULL OR expires_at > now())
                       ORDER BY id DESC LIMIT 1 FOR UPDATE""",
                    (token_id, workspace_id, kind))
                row = cur.fetchone()
            if row is not None:
                jobs_left = (row["limit_jobs"] or 0) - (row["used_jobs"] or 0)
                gpu_left = (row["limit_gpu_seconds"] or 0) - (row["used_gpu_seconds"] or 0)
                if jobs_left >= (est.get("jobs") or 0) and gpu_left >= (est.get("gpu_seconds") or 0):
                    allowance_id = row["id"]
                    like["authorized_by"] = f"token_allowance:{allowance_id}"
                    row_id = _insert_request(cur, kind=kind, provider=provider, model=model,
                                             status="approved", grant_like=like)
                    grant = _grant_from(like, row_id=row_id, kind=kind, provider=provider,
                                        model=model, allowance_id=allowance_id)
                    current_grant.set(grant)
                    return grant
            # 無可用額度／額度不足：Bearer（PAT）不得自行核准 → 429；
            # Cookie 使用者 → 單次核准流程（規格 §4，Q3；社長裁示「Bearer token 不得自行核准」）
            consumed = _consume_approval(cur, payload_sha256)
            if consumed is not None:
                approval_id, _gr_row = consumed
                like["authorized_by"] = f"approval:{approval_id}"
                cur.execute("UPDATE generation_requests SET status = 'approved', authorized_by = %s "
                            "WHERE id = %s", (like["authorized_by"], _gr_row))
                grant = _grant_from(like, row_id=_gr_row, kind=kind, provider=provider, model=model)
                current_grant.set(grant)
                return grant
            row_id = _insert_request(cur, kind=kind, provider=provider, model=model,
                                     status="pending_approval", grant_like=like)
    else:  # shadow：不擋，記錄「若 enforce 會怎樣」（§5.6 觀察期）
        if db_ready and token_id and workspace_id:
            with _iam_db.tx() as cur:
                cur.execute(
                    """SELECT id FROM generation_allowances
                       WHERE token_id = %s AND workspace_id = %s AND kind = %s AND revoked_at IS NULL
                         AND (expires_at IS NULL OR expires_at > now())
                       ORDER BY id DESC LIMIT 1""",
                    (token_id, workspace_id, kind))
                row = cur.fetchone()
                if row:
                    allowance_id = row["id"]
                    like["authorized_by"] = f"token_allowance:{allowance_id}"
        row_id = _record(kind=kind, provider=provider, model=model,
                         status="succeeded" if like["authorized_by"] else "rejected",
                         error_code=None if like["authorized_by"] else "quota_exceeded",
                         grant_like=like)
    grant = _grant_from(like, row_id=row_id, kind=kind, provider=provider, model=model,
                        allowance_id=allowance_id)
    current_grant.set(grant)
    if mode == "enforce":
        if token_id:  # Bearer：不得自行核准（社長裁示）→ 429 quota_exceeded
            raise QuotaExceeded(f"額度不足：{kind} 無可用 token allowance", provider=provider)
        ui_url = f"/projects/{project_id}?approval={like['request_id']}" if project_id else ""
        raise ApprovalRequired("此生成需核准（額度未頒發）——請於專案頁申請單次核准",
                               provider=provider, request_id=like["request_id"], ui_url=ui_url)
    return grant


def _grant_from(like: dict, *, row_id: int | None, kind: str, provider: str, model: str,
                allowance_id: int | None = None) -> Grant:
    return Grant(request_db_id=row_id, request_id=like["request_id"], kind=kind,
                 provider=provider, model=model, workspace_id=like.get("workspace_id"),
                 user_id=like.get("user_id"), token_id=like.get("token_id"),
                 allowance_id=allowance_id, authorized_by=like.get("authorized_by"),
                 estimate=like.get("estimate") or {}, job_id=like.get("job_id"))


def _consume_approval(cur, payload_sha256: str | None) -> tuple[str, int] | None:
    """規格 §5.2：payload_sha256 必須吻合、一次性、未過期 → 消耗並回 (approval_id, request_row)。"""
    if not payload_sha256:
        return None
    cur.execute(
        """SELECT ag.id, ag.approval_id FROM approval_grants ag
           WHERE ag.payload_sha256 = %s AND ag.used_at IS NULL AND ag.expires_at > now()
           ORDER BY ag.id DESC LIMIT 1 FOR UPDATE""",
        (payload_sha256,))
    row = cur.fetchone()
    if row is None:
        return None
    cur.execute("UPDATE approval_grants SET used_at = now() WHERE id = %s", (row["id"],))
    # 該 approval 對應的原始 pending request：核准憑證以其 payload 核發——原列標 approved
    cur.execute("""SELECT id FROM generation_requests
                   WHERE payload_sha256 = %s AND status = 'pending_approval'
                   ORDER BY id DESC LIMIT 1""", (payload_sha256,))
    orig = cur.fetchone()
    return row["approval_id"], (orig["id"] if orig else 0)


def approve_request(request_id: str, *, approver_user_id: int,
                    payload_sha256: str | None = None, project_id: str | None = None) -> dict:
    """單次核准（規格 §5.2 Q3）：建立 approval_grants（一次性、15 分鐘）。

    request_id 對應 generation_requests（pending_approval）；payload_sha256 缺省時
    取該請求列的值（重送同 body → 同 sha → consume）。Bearer 不得自行核准由 app 層檢查。
    project_id 必須相符（IDOR 防護：路由層已驗專案權限，service 層再驗請求歸屬）；
    不符視同不存在（LookupError → 404，不透露存在與否）。"""
    if not _db_ready():
        raise RuntimeError("preauth: approval 需要 IAM DB")
    token = "ag_" + secrets.token_hex(8)
    with _iam_db.tx() as cur:
        cur.execute("""SELECT id, payload_sha256, status FROM generation_requests
                       WHERE request_id = %s AND (%s::text IS NULL OR project_id = %s)
                       ORDER BY id DESC LIMIT 1""", (request_id, project_id, project_id))
        row = cur.fetchone()
        if row is None:
            raise LookupError("找不到該生成請求")
        if row["status"] not in ("pending_approval", "rejected", "expired"):
            raise ValueError(f"請求狀態為 {row['status']}，不可核准")
        sha = payload_sha256 or row["payload_sha256"]
        if not sha:
            raise ValueError("該請求沒有 payload 指紋，無法核發核准")
        cur.execute(
            """INSERT INTO approval_grants
               (approval_id, generation_request_id, approved_by, payload_sha256, expires_at)
               VALUES (%s, %s, %s, %s, now() + interval '15 minutes') RETURNING id, expires_at""",
            (token, row["id"], approver_user_id, sha))
        created = cur.fetchone()
        cur.execute("""UPDATE generation_requests SET status = 'pending_approval', updated_at = now()
                       WHERE id = %s AND status = 'rejected'""", (row["id"],))
    return {"approval_id": token, "request_id": request_id,
            "expires_at": created["expires_at"].isoformat()}


def reject_request(request_id: str, *, by_user_id: int, project_id: str | None = None) -> None:
    """拒絕：pending_approval → rejected（保留紀錄；既有 approval_grants 一併作廢）。

    project_id 必須相符（IDOR 防護，同 approve_request）。"""
    if not _db_ready():
        raise RuntimeError("preauth: reject 需要 IAM DB")
    with _iam_db.tx() as cur:
        cur.execute("""SELECT id FROM generation_requests WHERE request_id = %s
                       AND (%s::text IS NULL OR project_id = %s)
                       ORDER BY id DESC LIMIT 1""", (request_id, project_id, project_id))
        row = cur.fetchone()
        if row is None:
            raise LookupError("找不到該生成請求")
        cur.execute("""UPDATE generation_requests SET status = 'rejected', error_code = 'approval_rejected',
                       updated_at = now() WHERE id = %s AND status = 'pending_approval'""", (row["id"],))
        cur.execute("""UPDATE approval_grants SET used_at = now()
                       WHERE generation_request_id = %s AND used_at IS NULL""", (row["id"],))


def allowance_summary(*, user_id: int | None = None, workspace_id: str | None = None,
                      token_id: int | None = None) -> list[dict]:
    """P1b：額度查詢（composer「剩餘 N 次」資料來源＝後端，不得前端計算）。"""
    if not _db_ready():
        return []
    conds = ["a.revoked_at IS NULL", "(a.expires_at IS NULL OR a.expires_at > now())"]
    params: list = []
    if user_id is not None:
        conds.append("t.user_id = %s")
        params.append(user_id)
    if token_id is not None:
        conds.append("a.token_id = %s")
        params.append(token_id)
    if workspace_id is not None:
        conds.append("a.workspace_id = %s")
        params.append(workspace_id)
    with _iam_db.tx() as cur:
        cur.execute(
            f"""SELECT a.id, a.token_id, a.workspace_id, a.kind, a.limit_jobs, a.used_jobs,
                       a.limit_gpu_seconds, a.used_gpu_seconds, a.expires_at, a.created_by, a.created_at
                FROM generation_allowances a JOIN access_tokens t ON t.id = a.token_id
                WHERE {' AND '.join(conds)} ORDER BY a.id DESC""", tuple(params))
        return [dict(r) for r in cur.fetchall()]


def remaining_by_kind(*, user_id: int, workspace_id: str | None = None) -> dict[str, int | None]:
    """composer 資源預估資料源：該使用者（全部有效 allowance）每 kind 的剩餘 job 合計；
    無任何有效 allowance 的 kind → None（UI 顯示「需核准」）。"""
    rows = allowance_summary(user_id=user_id, workspace_id=workspace_id)
    out: dict[str, int | None] = {"image": None, "video": None, "audio": None, "text": None}
    for r in rows:
        k = r["kind"]
        left = max(0, (r["limit_jobs"] or 0) - (r["used_jobs"] or 0))
        out[k] = (out[k] or 0) + left if out[k] is not None else left
    return out


def finish_grant(grant: Grant | None, *, status: str, message: str | None = None,
                 gpu_seconds: int | None = None, job_id: str | None = None) -> None:
    """終態回填（succeeded／failed／cancelled…）；成功且帶 allowance 時扣抵（Q1：jobs＋gpu 秒回填）。"""
    if grant is None or not grant.request_db_id or not _db_ready():
        return
    try:
        with _iam_db.tx() as cur:
            cur.execute(
                """UPDATE generation_requests
                   SET status = %s, job_id = COALESCE(%s, job_id), updated_at = now()
                   WHERE id = %s""",
                (status, job_id, grant.request_db_id))
            if status == "succeeded" and grant.allowance_id:
                used = (grant.estimate or {}).get("jobs") or 1
                secs = gpu_seconds if gpu_seconds is not None else (grant.estimate or {}).get("gpu_seconds") or 0
                cur.execute(
                    """UPDATE generation_allowances
                       SET used_jobs = used_jobs + %s, used_gpu_seconds = used_gpu_seconds + %s
                       WHERE id = %s""",
                    (used, secs, grant.allowance_id))
    except Exception as exc:  # noqa: BLE001 — 終態回填失敗不影響已完成的生成
        print(f"preauth: 終態回填失敗：{exc}", file=sys.stderr)


def preauth_gate(kind: str, provider: str, model: str, *, node_kind: str | None = None) -> None:
    """出口閘門：providers 每個公開出口第一行呼叫（規格 §3.2）。

    - grant 在且 kind 相容 → 放行（'free' 出口：任何票皆可，poll/download 本身不耗費）。
    - 無票：off → 放行；shadow → 記錄後放行；bypass（非 prod）→ 記錄後放行；enforce → 拒。
    """
    mode = flags.gen_preauth_mode()
    if mode == "off":
        return
    grant = current_grant.get()
    if grant is not None and (kind == "free" or kind in KIND_COMPAT.get(grant.kind, frozenset({grant.kind}))):
        return
    if grant is not None and kind != "free" and kind not in KIND_COMPAT.get(grant.kind, frozenset({grant.kind})):
        # 票種不符視同無票（不得用 text 票出 video 門；video 票可過附屬 text/chat 門）
        grant = None
    if grant is None:
        if flags.preauth_bypass():
            _record(kind=kind, provider=provider, model=model, status="succeeded",
                    error_code="preauth_bypass",
                    grant_like={"authorized_by": "bypass", "node_kind": node_kind})
            print(f"preauth: BYPASS 放行 {kind}/{provider}/{model}", file=sys.stderr)
            return
        if mode == "shadow":
            if kind == "free":
                # 不耗額度的出口（poll/probe/download/health）不記錄——輪詢會洗版（觀察量控制）；
                # 耗額度 kind 由出口各自記錄，probe 內部 chat/image 出口再記
                return
            _record(kind=kind, provider=provider, model=model, status="succeeded",
                    error_code="preauth_shadow", grant_like={"node_kind": node_kind})
            return
        raise PreauthDenied("生成未經預授權（preauth gate：no grant）", code="preauth_required")


def verify_startup() -> None:
    """prod 啟動檢查（規格 §2.5，比照 D16a）：off／bypass 在 prod 即拒絕啟動。"""
    if flags.reach_env() != "prod":
        return
    if flags.gen_preauth_mode() == "off":
        raise RuntimeError("GEN_PREAUTH_MODE=off 不允許於 prod（M4_PREAUTH_SPEC §2.5）")
    import os
    raw = (os.environ.get("PREAUTH_BYPASS") or "").strip().lower()
    if raw in ("1", "true", "on", "yes"):
        raise RuntimeError("PREAUTH_BYPASS 不允許於 prod（M4_PREAUTH_SPEC §2.5）")
