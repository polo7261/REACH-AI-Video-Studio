# REVIEW｜feat/bgjobs-p0 合併前 auth 審查（claude，Claude App）

- 對象：`e71eed0`（wip(iam) 會員審核頁）、`79555b6` 中登入／認證相關的部分（網頁 Google 登入）
- 方式：逐段讀 diff；對照 `reach_video/iam/oauth.py` `link_identity`、`reach_video/iam/http.py` `_safe_next`、`reach_video/workspace.py` 權限表。未在本機重跑測試。
- 結論：**PASS，沒有必修項**，可以 fast-forward 進 main。下列 A1～A4 為建議，不阻擋合併。

## 已確認

- `/members` 頁面由 `@ws.requires("account:admin")` 把關（`account:admin` 已在 `workspace.py:124` 的權限表中）；頁面只是 template，資料走既有的 `/api/admin/users`、`/api/admin/invitations`，那些端點原本就有權限檢查。
- 網頁 Google 登入（`/oauth/login/google/web` → `/oauth/callback/google`，state 前綴 `web:`）：
  - state 與 nonce 綁定在短效的 httponly cookie（10 分鐘、`path=/oauth`、SameSite=Lax），以 `compare_digest` 比對雜湊。
  - id_token 用 JWKS 驗證 RS256 簽章、aud、iss、exp，必填欄位齊全，並比對 nonce。
  - 要求 `email_verified is True`。
  - `next` 經 `_safe_next` 白名單過濾，有 open redirect 測試（`test_open_redirect_blocked`）。
  - 成功時建立新 session（不沿用舊 cookie）；新申請一律建立 pending member，須經核准；待核准名單有上限 `MAX_PENDING`。
  - MCP 的 OAuth 流程仍受 `OAUTH_ENABLED` 管控（`test_mcp_flow_still_gated`）。
- `scripts/approve_users.py`：只能在主機上執行，走 `service.update_user`，稽核紀錄標示來源為 `cli`。

## 建議（不阻擋）

- **A1 特權帳號自動綁定**：網頁 Google 登入會用 email 自動綁定既有的 active 帳號（沿用 `link_identity` 的規則），**包括 Owner／Admin**。只要有人持有同 email 且已驗證的 Google 帳號，而該帳號還沒綁定任何身分，就能多一條登入 Owner 的路徑。建議 Owner／Admin 不要自動綁定，改成登入後在個人設定中主動綁定，或在綁定時寄通知信。
- **A2 開關**：網頁 Google 登入不受 `OAUTH_ENABLED` 控制，只要設定了 Google client 就會開啟。建議加一個獨立開關（例如 `GOOGLE_WEB_LOGIN_ENABLED`），讓客戶端部署可以關閉。
- **A3 帳號狀態可被推測**：回呼依結果帶回 `google_disabled`／`google_closed`／`auth=pending`，可以分辨帳號狀態。因為前提是必須持有該 email 的 Google 帳號，風險很低，先記錄。
- **A4 commit 名稱**：`e71eed0` 標示為 WIP、待拆分，內容也包含 studio 的 `image_busy` 改動（非 auth）。這個分支已經是正式服務在跑的程式，不建議改寫歷史；合併後由後續 commit 補說明即可。
