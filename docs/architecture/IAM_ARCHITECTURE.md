# IAM 架構（Phase 1：本地帳密）

## 模組
`reach_video/iam/`：`db.py`（連線、migration）、`service.py`（帳號/Session/邀請/稽核，無 HTTP）、`http.py`（gate、`/api/auth/*`、`/api/admin/*`）、`__main__.py`（`migrate`、`bootstrap-owner`）。
後續 Phase 的 `google_oidc`、`tokens`、`device_flow` 以同套件新增模組。

## 請求流程
所有請求先經 `gate()`（default-deny）：allowlist（`/login`、`/api/auth/login`、`/api/auth/redeem`、`/static/`）以外須有效 Session Cookie；非 GET 須通過 Origin／`X-Requested-With` 檢查；`ADMIN_ONLY` 路徑需 admin 以上。非管理員的回應會移除 `key_mask`。

## 資料表（migrations/001_init.sql、002_registration.sql）
users、password_credentials、sessions、invitations（invite／reset 共用）、audit_logs。

## RBAC（系統角色）
owner > admin > member；service 保留給 Phase 4。Admin 僅能管理 member；只有 Owner 可指派/邀請 Admin；Owner 不可被停用或降級。專案角色於 Phase 5。

## 安全設計
Argon2id；Session token 隨機 256 bit、DB 只存 SHA-256；Cookie HttpOnly + SameSite=Lax（HTTPS 時加 Secure）；5 次失敗鎖 15 分鐘、每 IP 每分鐘 20 次嘗試；失敗訊息一律相同且帳號不存在也做一次雜湊驗證；停用/改權限/改密碼立即撤銷 Session；稽核不記錄密碼或 token；Bootstrap 無預設密碼且僅在無 Owner 時可用。

## 已知限制（Phase 1）
- 嘗試次數限制為單程序記憶體（waitress 多程序需改 DB/Redis）。
- `/media`、MCP（`reach_mcp.py` 直連 store）尚未有專案級授權，Phase 5 處理。
- 尚無 Bearer／PAT（Phase 3–4）；CLI 目前無法對 Server 版驗證。
- 反向代理後 `remote_addr` 需正確設定（ProxyFix）才能讓 IP 限流/稽核有意義。

## 自助註冊（`REGISTRATION_ENABLED=true`）
`POST /api/auth/register`（公開）建立 `status=pending` 的 member，不發 Session；Owner/Admin 以 `PATCH /api/admin/users/<id>` 設 `status=active` 核准（或 `disabled` 拒絕）。無 Email 驗證，因此以人工核准作為身分確認。回應一律 202，Email 已存在時不洩漏；每 IP 每分鐘 5 次；待核准上限 200。pending 帳號密碼正確時登入回 403 並提示待核准，密碼錯誤仍回通用 401。
