# Remote MCP Server 與 IAM 整合方案（M0 草案）

- 狀態：M0 草案，待審查；**所有協定相容性在 M2 實測前一律標示「未驗證」**
- 相關：[`MCP_TOOL_CONTRACT.md`](MCP_TOOL_CONTRACT.md)、`docs/architecture/IAM_ARCHITECTURE.md`、`docs/design/s2-workspace-ownership.md`

---

## 1. 現況與必須先解決的問題

| 現況 | 問題 | 處置 |
|---|---|---|
| `reach_mcp.py`（stdio，手寫 JSON-RPC，`protocolVersion 2025-03-26`；邊界裁定見 `docs/design/mcp-local-boundary.md`） | 直連 `store`/`providers`；無身份、無工作區授權；`list_projects` 回全系統；生成不建 job、不扣額度、不稽核 | **M1-8 已實作**：多使用者模式（已設 `DATABASE_URL` 且 `APP_ENV≠development`）預設拒絕啟動，過渡期需 `.env` 明確設 `MCP_STDIO_DIRECT=1`；單機無 DB 模式不變。M2 完成後以 stdio→Remote 代理取代（§7），最終移除 |
| gate 只認 Session Cookie | MCP/CLI 無法以 Token 存取 | M2 新增 Bearer 驗證路徑 |
| `project_lock` 是程序內鎖 | 多程序同寫 JSON 無互斥 | M1 store 加 `fcntl.flock` 檔案鎖（與 threading 鎖疊加）；並決定部署拓撲（§2） |
| 業務邏輯在 `app.py` 路由函式內 | MCP 沒有可呼叫的 Application Service | M1 抽出 `reach_video/services/`，Web 路由與 MCP 工具共用 |

---

## 2. 部署拓撲（決策點，需審查拍板）

### 方案 A（建議）：單一 ASGI 程序，同時承載 Flask 與 MCP

```
uvicorn（1 worker）
└─ Starlette root
   ├─ /mcp        → 官方 MCP Python SDK（Streamable HTTP，stateless）
   ├─ /.well-known/oauth-protected-resource → 本服務
   └─ /           → a2wsgi.WSGIMiddleware(flask_app)
```

- 優點：**單一寫入程序**，沿用既有鎖語意；MCP 工具在同程序內呼叫 Application Service，不經過網路、不需轉傳 Token。
- 代價：執行環境由 waitress 換成 uvicorn；需回歸測試 Flask 在 WSGI 轉接下的串流（`send_file`、Range）。
- MCP 工具執行時以 `flask_app.app_context()` 建立上下文並設定 `g.user`（由 Token 解析），使 `workspace.authorize()`、`_ws_reverify()` 原樣運作。

### 方案 B（備選）：獨立 MCP Gateway 程序 → 呼叫 Flask REST

- MCP Gateway 不碰資料檔；以「內部服務憑證＋簽章的 on-behalf-of 使用者斷言」呼叫 Flask `/api/*`。
- 優點：不動既有 Web 執行環境；缺點：每個工具都要先有 REST 端點、多一跳延遲、要設計服務間信任。
- **禁止**把 MCP Access Token 原樣轉傳到其他服務（MCP 規範禁止 token passthrough）；Gateway 只能用自己的服務憑證。

**兩方案都需要 M1 的檔案鎖**（防止未來或誤用多 worker）。

---

## 3. 協定版本與 SDK

| 項目 | 決策 |
|---|---|
| 目標協定 | **2026-07-28**（stateless：無 initialize 握手、無 `Mcp-Session-Id`；Streamable HTTP POST 需帶 `MCP-Protocol-Version`、`Mcp-Method`、`Mcp-Name`） |
| 相容 | 同一端點兼容 **2025-11-25**（官方 Python SDK v2 可在同一端點回應兩個版本，M2 實測確認） |
| SDK | 官方 `mcp` Python SDK v2（Tier 1）；**鎖定確切版本**並在 `requirements.lock` 記錄；升級需跑相容測試 |
| Transport | 正式：Streamable HTTP `/mcp`；開發：stdio 代理（§7） |
| 不支援的版本 | 依規範回 400 + `UnsupportedProtocolVersionError` |
| 狀態保存 | 不靠協定 session；需要跨呼叫的狀態以工具回傳的顯式 handle（`project_id`、`import_id`、`job_id`）傳遞 |

**待 M2 實測（未驗證）**：Claude Code、Codex CLI、OMP 三個客戶端對 2026-07-28 / 2025-11-25 的實際支援與 OAuth 流程。

---

## 4. 身份與授權

### 4.1 角色分工

```mermaid
sequenceDiagram
  participant Agent as MCP Client（Claude Code 等）
  participant RS as REACH /mcp（Resource Server）
  participant AS as REACH OAuth AS（/oauth/*）
  participant G as Google OIDC（上游 IdP）
  Agent->>RS: POST /mcp（無 token）
  RS-->>Agent: 401 + WWW-Authenticate: resource_metadata=…
  Agent->>RS: GET /.well-known/oauth-protected-resource
  Agent->>AS: GET /.well-known/oauth-authorization-server
  Agent->>AS: /oauth/authorize（PKCE S256, resource=https://host/mcp, scope=…）
  AS->>G: 使用者登入（若選 Google）
  G-->>AS: id_token（只用來確認身份，對映 REACH user）
  AS-->>Agent: code（含 iss，RFC 9207）
  Agent->>AS: /oauth/token（code + verifier）
  AS-->>Agent: REACH access_token（aud=https://host/mcp）+ refresh_token
  Agent->>RS: POST /mcp（Bearer REACH token）
  RS->>RS: 驗 iss/aud/scope/exp/撤銷 → g.user → workspace.authorize
```

- **REACH 是自己的 Authorization Server**；Google 只是登入方式之一。Google token **永不**當成 REACH 或 Provider 的存取憑證，也不儲存 Google access token。
- Provider API Key 只存在 Server（`.env`／`data/providers.json`），任何工具都不回傳金鑰；沿用 `iam.http.redact` 對 `key_mask` 的遮蔽。

### 4.2 Token 設計

| 項目 | 決策 |
|---|---|
| 型態 | **不透明隨機 256-bit**；DB 只存 SHA-256（沿用 session 設計） |
| 表 | 新 migration `004_tokens.sql`：`access_tokens(id, token_hash, kind[oauth|pat], user_id, client_id, audience, scopes[], workspace_ids[], expires_at, revoked_at, created_at, last_used_at)`、`refresh_tokens`、`oauth_clients`、`oauth_codes` |
| 驗證 | 每請求查表：`token_hash` 命中、`audience == https://<host>/mcp`、`expires_at > now`、`revoked_at IS NULL`、使用者 `status=active`；issuer 以 AS metadata 固定值比對 |
| 有效期 | access 1h；refresh 30 天、輪替、偵測重用即整串撤銷 |
| 撤銷 | 使用者停用、改密碼、改權限 → 撤銷該使用者全部 token（沿用 session 撤銷時機）；UI 可逐一撤銷 |
| 開發模式 PAT | `reach token create --scope …`（CLI）或設定頁產生；`kind=pat`、預設 30 天、只顯示一次；**正式環境可由設定關閉 PAT** |
| Client 註冊 | 支援預先註冊 client 與 Client ID Metadata Document；動態註冊（DCR）預設關閉（M2 依客戶端實測再定） |
| 工作區限縮 | Token 可選擇只綁特定 workspace（`workspace_ids`）；未綁則等同使用者的工作區成員資格 |

### 4.3 Scopes

| Scope | 允許 |
|---|---|
| `project:read` | 列出/讀取有權限的一般專案（`GET /api/projects`）（社長裁定 r1-1） |
| `director:read` | 列出/讀取有權限的 DirectorProject、來源、劇本、分鏡、artifact |
| `director:write` | 建立專案、匯入、修改劇本/分鏡/角色/場景/風格、掛 Skill |
| `skill:read`、`model:read` | Skill 庫、Model Registry |
| `asset:read`、`asset:write` | 素材列表／上傳 |
| `generate:image`、`generate:video`、`generate:audio` | 送出生成 Job（另受額度與核准政策限制） |
| `canvas:read`、`canvas:write`、`canvas:execute` | Canvas Graph 讀寫與執行 |
| `timeline:write`、`export:write` | 時間軸與匯出 |
| `job:read`、`job:cancel` | Job 查詢與取消 |

`production_approve` **不對應任何 Agent scope**：計畫核准只能由使用者在 UI 完成（見工具契約）。

### 4.4 gate 改動（M2）

- `Authorization: Bearer` 存在 → 走 Token 驗證；**同時帶 Cookie 時以 Bearer 為準且不讀 Cookie**。
- Bearer 請求不需 CSRF 檢查（非瀏覽器憑證），但 `/mcp` 一律驗 `Origin`（MCP 規範要求防 DNS rebinding）：無 Origin 允許（非瀏覽器客戶端），有 Origin 則必須在白名單。
- Bearer 只能存取 `/mcp` 與明確標記 `token_ok` 的 `/api/*`（CLI 需要的端點）；頁面路由一律不接受 Bearer。
- D16a 擴充：每條路由除政策類別外宣告 `token_scopes`；缺宣告者 Bearer 一律 403。

---

## 5. 呼叫鏈與防繞過

```
MCP tool handler
  → token → g.principal = {user_id, token_id, scopes, workspace_allowlist|None}
  → require_scope(...)
  → services.director.*（Application Service；與 Web 路由共用）
       → authz.authorize(principal, action, workspace_id)   # 唯一授權入口（見 §5.1）
       → store（鎖 + 檔案鎖 + rev 檢查）
       → jobs.submit(...)（額度、核准政策）
  → audit(ToolCall)
```

### 5.1 授權交集（審查 P1-1）

`workspace.authorize()` 只看使用者成員資格；Token 若限縮工作區，必須另外落實。M2 新增唯一入口：

```
authz.authorize(principal, action, workspace_id):
    if principal.workspace_allowlist is not None and workspace_id not in principal.workspace_allowlist:
        raise not_found()                          # 與非成員同語意（I4）
    workspace.authorize(action, workspace_id, principal.user_id)   # 即時成員與角色
```

- 有效權限 = **Token allowlist ∩ 即時成員資格 ∩ 角色動作**；任一不成立即拒絕。
- 清單型 API（`director_list_projects`、`asset_list`、`job_status` 查詢）也必須以同一交集過濾，不得先取再濾。
- Cookie 請求的 principal 沒有 allowlist（`None`），行為與現況相同。
- 所有 service 只能呼叫 `authz.authorize`；以測試掃描 `services/` 禁止直接呼叫 `workspace.authorize`。
- 驗收：使用者同屬 A/B、Token 只允許 A → 對 B 的讀、寫、列表、生成全部 404。

- MCP 層**不得**import `store`、`providers` 或讀 `data/`；以 import-linter（或測試）強制：`reach_video/mcp/*` 只能依賴 `reach_video/services/*`。
- 錯誤一律轉成工具錯誤契約（`MCP_TOOL_CONTRACT.md` §4），不得洩漏路徑、金鑰或其他使用者資料。

---

## 6. 稽核與可觀測性

| 事件 | 寫入 |
|---|---|
| 每次工具呼叫 | `ToolCall`（見 `DIRECTOR_PROJECT_ISOLATION.md`）＋ `audit_logs(action="mcp.tool_call", state=pending→done/failed)` |
| Token 發放/撤銷 | `audit_logs(action="token.issue|revoke")`，不記 token 值 |
| 授權失敗 | `audit_logs(action="mcp.denied")`，含 scope/工具名，不含參數內容 |

保留期間與匯出依既有 audit 政策；參數只存 hash 與大小，不存全文（來源文件可能是機密會議紀錄）。

---

## 7. 開發環境

- `reach mcp stdio`：本機 stdio → 轉呼叫 `http://127.0.0.1:<port>/mcp`，使用 `REACH_TOKEN`（PAT）。取代 `reach_mcp.py` 的直連模式，讓本機 Agent 也走同一套授權。
- 測試一律 `REACH_DATA_DIR` 指向隔離目錄、獨立 port，**不得指向 35350 正式服務**（沿用 `tests/e2e.isolation-guard.js` 的守門方式）。

---

## 8. 驗收（M2）

- [ ] 無 token → 401 + `resource_metadata`；過期/撤銷/錯 audience → 401
- [ ] scope 不足 → 403；非工作區成員 → 404（與 Web 一致）
- [ ] Token 限縮 workspace A 時，對同一使用者的 workspace B 全部 404（含列表）
- [ ] `director_list_projects` 只回本人有權限的 Director 專案（不含 Workbench/Canvas 專案）
- [ ] 相同 `Idempotency-Key` 重送匯入不產生重複專案
- [ ] MCP 套件無法 import `store`/`providers`（靜態檢查通過）
- [ ] Claude Code 以 OAuth 連線成功並完成一次匯入（**實測紀錄**；未實測則標「未驗證」）
- [ ] `reach_mcp.py` 在 `APP_ENV=production` 下拒絕啟動
