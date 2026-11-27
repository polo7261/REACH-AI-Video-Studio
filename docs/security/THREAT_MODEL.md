# IAM 威脅模型（Phase 1：本地帳密）

範圍：`reach_video/iam/` 與 `app.py` 的 gate 接線。Google OIDC、CLI token、PAT 屬後續 Phase，另行補充。

## 資產
- 使用者帳號與密碼雜湊（`password_credentials`）
- Session token、邀請／重設 token
- 供應商金鑰與路由設定（`.env`、`data/providers.json`），透過 `/api/providers*` 等路由可讀寫
- 專案與媒體資料（Phase 5 前無擁有者概念）
- 稽核紀錄

## 信任邊界
瀏覽器 ⇄（可能經反向代理）⇄ Flask/waitress ⇄ PostgreSQL。內網其他主機視為不可信；已登入的 member 對管理功能不可信。

## 威脅與對策（STRIDE）

| # | 威脅 | 對策 | 狀態 |
|---|---|---|---|
| S1 | 暴力猜密碼 | Argon2id；5 次失敗鎖 15 分鐘；每 IP 每分鐘 20 次 | 已實作 |
| S2 | 帳號列舉（訊息／時序） | 失敗訊息一律相同；帳號不存在也做一次雜湊驗證 | 已實作 |
| S3 | Session 竊取 | 256-bit 隨機 token、DB 只存 SHA-256；HttpOnly、SameSite=Lax、HTTPS 時 Secure；7 天到期 | 已實作 |
| S4 | Session 固定 | 每次登入產生新 token，不接受客戶端提供的值 | 已實作 |
| T1 | CSRF | 非 GET 要求 Origin 同源，或具 `X-Requested-With`；SameSite=Lax | 已實作 |
| T2 | 邀請／重設 token 重用或猜測 | 單次使用（`FOR UPDATE` + `used_at`）、有期限、雜湊儲存 | 已實作 |
| R1 | 抵賴 | 登入成敗、登出、角色變更、邀請、重設、改密碼皆寫稽核；不記密碼或 token | 已實作 |
| I1 | 供應商金鑰外洩 | 相關路由限 admin 以上；非管理員回應移除 `key_mask` | 已實作（見下方限制） |
| I2 | 錯誤訊息洩漏 | 認證錯誤統一訊息；5xx 不回傳內部細節 | 部分，待複審 |
| D1 | 惡意鎖死他人帳號 | 鎖定為帳號層級，攻擊者可刻意鎖定受害者 15 分鐘 | **接受的風險**；以 IP 限流緩解，管理員可重設 |
| D2 | 大量請求耗盡 Argon2 運算 | IP 限流；密碼長度上限 256 | 已實作（記憶體限流，單程序） |
| E1 | 權限提升 | Admin 只能管理 member；僅 Owner 可指派 Admin；Owner 不可停用／降級；admin-only 路徑於 gate 強制 | 已實作 |
| E2 | 未登入存取 | Default-deny gate；無 DB 時正式環境回 503；匿名僅限 `APP_ENV=development` 且無 DB | 已實作 |
| E3 | 首位管理員被搶註冊 | Bootstrap 僅限 CLI、無預設密碼、`LOCK TABLE` 保證僅一次；公開註冊預設關閉 | 已實作 |
| E4 | 開放註冊後外人消耗供應商額度／冒用他人 Email | 註冊後為 pending，人工核准才可登入；無 Email 驗證，核准者須自行確認身分；每 IP 5 次／分、待核准上限 200；重複 Email 回應一致且不覆蓋既有帳號 | 已實作（開放註冊時啟用） |

## 已知限制（未覆蓋）
1. 限流狀態在單一程序記憶體；多程序／多機需改 DB 或 Redis。
2. 反向代理後 `request.remote_addr` 為代理 IP，需設定 ProxyFix 且只信任已知代理；否則 IP 限流與稽核失真。不信任客戶端自帶的 `X-Forwarded-For`。
3. `/media/*` 對所有登入者可讀，無專案級授權（Phase 5）。
4. `reach_mcp.py` 直連 store，繞過 HTTP gate（尚待決定停用或改走 REST）。
5. `key_mask` 以回應路徑前綴（`/api/config`、`/api/providers`）過濾；若其他路由回傳 provider 設定需另行檢查。
6. 供應商 probe 路由（SSRF 風險）僅限 admin，但未加目標位址白名單。
7. 無 MFA；無 Bearer／PAT（Phase 3–4）。
9. 註冊無 Email 驗證，且可被灌滿 200 筆待核准名額而擋住真人申請（DoS，核准者可停用後釋出名額）；Phase 6 管理中心加批次清理。
8. 明文 HTTP 部署時 Cookie 無 Secure，內網部署建議置於 HTTPS 反向代理之後。

## 驗證
對應測試見 `docs/testing/AUTH_ACCEPTANCE_TESTS.md`；資安複審結果與處置見下節。

## 資安複審結果與處置（2026-11-28，security-reviewer 唯讀複審）
未發現認證繞過、SQL injection、token 重用或 CSRF 缺口。已修正：

| 發現 | 嚴重度 | 處置 |
|---|---|---|
| `next` 以 Tab 繞過導致 open redirect | 中 | `_safe_next` 改為白名單 regex，拒絕控制字元／空白／`//` |
| 鎖定可被用來 DoS 他人（含 Owner） | 中-高 | 風險接受（見 D1），新增 `python -m reach_video.iam unlock --email X [--reset-password]` 主機端救援；IP 限流維持 |
| reset token 在目標被提權後仍可用 | 低-中 | `update_user` 變更角色／停用時撤銷該使用者未使用的 reset token |
| `change_password` 無失敗計數／限流 | 低-中 | 失敗計入鎖定計數（先提交再回報）、加每使用者限流 |
| Cookie Secure 依賴設定 | 低-中 | 正式環境預設 Secure；內網純 HTTP 須明確設 `COOKIE_SECURE=false` |
| 匿名開發模式綁 0.0.0.0 | 推測 | 該模式只綁 127.0.0.1 |
| 缺安全標頭 | 推測 | 加 `X-Frame-Options: DENY`、`nosniff`，認證頁 `no-store` |
| 欄位型別錯誤 500、email 競態 500、Unicode lower 不一致 | 低 | body 僅保留字串；唯一／CHECK 違規轉 409；Email 限 ASCII |
| 未知帳號的輸入被寫入稽核 | 低 | 不再記錄未知帳號的輸入 |
| `_attempts` 無清理 | 低 | 超過 10000 筆時清除過期項 |

## Codex 第二意見（2026-11-28，唯讀、僅讀 service.py／http.py）
| 發現 | 嚴重度 | 處置 |
|---|---|---|
| `create_reset` 未鎖使用者資料列，與提權並行可在撤銷後才寫入 token | 高 | `create_reset`、`redeem`（reset）改 `SELECT … FOR UPDATE`，與 `update_user` 序列化 |
| 密碼更新後其他未使用 reset token 仍有效 | 中 | `_set_password` 同交易將該使用者其餘 reset token 標記已使用；新增回歸測試 |

Codex 未涵蓋 DB 層、路由初始化、全域錯誤處理與 Argon2 參數（未讀）。

**接受／延後**
- `/static/downloads/*`（Blender 插件與安裝腳本）維持公開，供 `curl` 安裝；內容不含秘密，且同檔案本已公開於 GitHub Release。
- `/api/config` 對非 admin 仍回傳 `base_url`／`note`／`extra`；若自訂供應商網址內嵌憑證（`user:pass@`、`?key=`）會對所有 member 可見。Phase 6 管理中心處理（只回 host）。
- Phase 1 無專案級授權：任何 member 可讀寫所有專案與 `/media/*`（Phase 5）。
- 稽核表無上限，可被登入失敗灌大（受 IP 限流約束）；Phase 6 加保留期限。
