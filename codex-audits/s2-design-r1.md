---
audit: s2-design-r1（S2 設計審 第 1 輪；統一編號）
date: 2026-11-30
reviewer: codex（gpt-6.1-sol, effort high, read-only sandbox）
sent_by: 前 OMP（S2 原負責 agent）；社長 2026-11-30 指示併入統一編號
source: /tmp/s2_design_focus.md（送審焦點）+ /tmp/codex_s2_design1.log（raw log）
verdict: 退回
---

## 送審焦點（/tmp/s2_design_focus.md）

```
# S2 設計審（plan review；非程式碼 diff 審）

請審查設計文件 docs/design/s2-workspace-ownership.md（讀檔；另讀 reach_video/iam/http.py、reach_video/store.py、reach_video/config.py、app.py 對照可行性）。上游決議：D12 作品嚴格隔離、D13 admin 預設看不到他人作品＋稽核唯讀（預設關、系統設定開、逐次 log）、D14 擁有者是 workspace（personal 自動建立不可刪）、D15 團隊工作區本輪做、D16 防呆三件套（@requires 預設拒絕＋啟動檢查／check_workspace_consistency.py 單一事實來源／test_authz_matrix.py 自動矩陣）。

審查焦點：
1. 決議覆蓋：D12–D16 是否全部落實、有無偷工（尤其 D13 的「預設看不到」與 D16b 的「workspace_id 只存專案檔」）。
2. 資料模型：003 SQL、jobs 帶 workspace_id+created_by、voice_clones 索引的選擇是否合理；與現有 store.py 專案檔/鎖/原子寫的整合。
3. 授權語義：404/403 分界、防洩漏（body 與時間差）、列表過濾、被移出成員即時生效、最後一位 owner 保護、移轉授權（來源 owner＋目標 editor）。
4. D16 可行性：@requires 啟動掃 url_map、一致性腳本、矩陣測試（Flask test_client＋url_map 生成）——機制是否真能在新路由漏宣告時失敗。
5. 威脅模型 T1–T8 是否有漏（尤其邀請 token 重放、稽核唯讀繞道）。
6. Migration：dry-run/backup/rollback 是否安全；既有專案歸第一個 owner/admin 的 personal 是否有歧義（多 admin 時）。
7. 分段 S2a/b/c 的切分是否可在「僅 personal」狀態下先完整隔離。

輸出：逐項 findings（severity＋文件段落引用）；若可進入實作，最後一行 `VERDICT: 放行`，否則 `VERDICT: 退回`。
```

## Raw log（/tmp/codex_s2_design1.log）

```
OpenAI Codex v0.169.0
--------
workdir: /Users/sky/REACH-AI-Video-Studio
model: gpt-6.1-sol
provider: openai
approval: never
sandbox: read-only
reasoning effort: high
reasoning summaries: none
session id: 01a228a8-0075-7580-811f-27d7c3bfa1bb
--------
user
# S2 設計審（plan review；非程式碼 diff 審）

請審查設計文件 docs/design/s2-workspace-ownership.md（讀檔；另讀 reach_video/iam/http.py、reach_video/store.py、reach_video/config.py、app.py 對照可行性）。上游決議：D12 作品嚴格隔離、D13 admin 預設看不到他人作品＋稽核唯讀（預設關、系統設定開、逐次 log）、D14 擁有者是 workspace（personal 自動建立不可刪）、D15 團隊工作區本輪做、D16 防呆三件套（@requires 預設拒絕＋啟動檢查／check_workspace_consistency.py 單一事實來源／test_authz_matrix.py 自動矩陣）。

審查焦點：
1. 決議覆蓋：D12–D16 是否全部落實、有無偷工（尤其 D13 的「預設看不到」與 D16b 的「workspace_id 只存專案檔」）。
2. 資料模型：003 SQL、jobs 帶 workspace_id+created_by、voice_clones 索引的選擇是否合理；與現有 store.py 專案檔/鎖/原子寫的整合。
3. 授權語義：404/403 分界、防洩漏（body 與時間差）、列表過濾、被移出成員即時生效、最後一位 owner 保護、移轉授權（來源 owner＋目標 editor）。
4. D16 可行性：@requires 啟動掃 url_map、一致性腳本、矩陣測試（Flask test_client＋url_map 生成）——機制是否真能在新路由漏宣告時失敗。
5. 威脅模型 T1–T8 是否有漏（尤其邀請 token 重放、稽核唯讀繞道）。
6. Migration：dry-run/backup/rollback 是否安全；既有專案歸第一個 owner/admin 的 personal 是否有歧義（多 admin 時）。
7. 分段 S2a/b/c 的切分是否可在「僅 personal」狀態下先完整隔離。

輸出：逐項 findings（severity＋文件段落引用）；若可進入實作，最後一行 `VERDICT: 放行`，否則 `VERDICT: 退回`。
warning: Combined user instructions use 59203 bytes, above the 32768-byte `project_doc_max_bytes` setting. The total includes global and thread instructions. The limit applies only to project files.
warning: Combined user instructions use 59203 bytes, above the 32768-byte `project_doc_max_bytes` setting. The total includes global and thread instructions. The limit applies only to project files.
exec
/bin/zsh -lc "pwd; git status --short; cat /Users/sky/.codex/skills/code-review/SKILL.md; printf '\\n--- instruction files ---\\n'; find .. -name AGENTS.md -o -name AGENTS.override.md" in /Users/sky/REACH-AI-Video-Studio
exec
/bin/zsh -lc "printf '--- root instructions ---\\n'; for p in /AGENTS.override.md /AGENTS.md /Users/AGENTS.override.md /Users/AGENTS.md /Users/sky/AGENTS.override.md /Users/sky/AGENTS.md AGENTS.override.md AGENTS.md; do if test -f \""'$p"; then echo "--- $p"; cat "$p"; fi; done; printf '"'\\n--- scoped ---\\n'; find docs reach_video -name AGENTS.md -o -name AGENTS.override.md; printf '\\n--- plan ---\\n'; nl -ba docs/design/s2-workspace-ownership.md" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 113ms:
--- root instructions ---

--- scoped ---

--- plan ---
     1	# S2 設計：工作區擁有權（個人隔離 + 團隊工作區）
     2	
     3	日期：2026-11-30 ｜ 狀態：**設計送審（Codex:plan）** ｜ 上游決議：D12–D16
     4	前置：commit D `5a3af51`（S1.1）、commit E `736a6e9`（REACH_DATA_DIR）已提交；S1 gate／CSRF／RBAC 不降級。
     5	
     6	## 0. 決議對照
     7	
     8	| 決議 | 本設計落點 |
     9	|---|---|
    10	| D12 作品嚴格隔離 | `authorize()` 逐請求查 PG；非成員一律 404（§3） |
    11	| D13 admin 預設看不到他人作品 | admin 無 bypass；稽核唯讀開關關閉時 admin 也 404（§6） |
    12	| D14 擁有者是 workspace | personal workspace 自動建立、不可刪、不可加成員（§2、§9） |
    13	| D15 團隊工作區本輪做 | S2b：team + 成員角色 + 邀請 + 移轉 + audit log |
    14	| D16a 預設拒絕 | `@requires()` 裝飾器＋啟動時掃 `app.url_map` 驗證（§7） |
    15	| D16b 單一事實來源 | 成員/角色只在 PG；workspace_id 只在專案檔；`scripts/check_workspace_consistency.py`（§7） |
    16	| D16c 自動矩陣測試 | `tests/test_authz_matrix.py` 從 `app.url_map`×角色生成（§7） |
    17	
    18	## 1. 範圍與不變式
    19	
    20	- 儲存路徑**先不搬**：專案檔仍在 `DATA/projects/<pid>.json`、媒體在 `DATA/media/<pid>/`（commit E 後 DATA 由 `REACH_DATA_DIR` 決定）。
    21	- 不變式（全程遵守）：
    22	  - I1 `workspace_members` 與角色**只存 PostgreSQL**；`workspace_id` **只存專案檔**（`plan["workspace_id"]`）與衍生檔（jobs）。
    23	  - I2 所有入口統一經 `authorize()`；路由**不得**自行判斷成員資格。
    24	  - I3 每請求即時查 PG，**不快取**成員關係（被移出→下一 request 404）。
    25	  - I4 沒有權限與資源不存在一律 **404**（同 body、同格式）；是成員但角色不足 **403**。
    26	  - I5 admin 沒有 bypass `authorize()` 的路徑（唯一例外：§6 稽核唯讀，有開關＋逐次 log）。
    27	  - I6 系統層（模型設定、Provider 金鑰、GPU、Skill 庫）不歸 workspace。
    28	
    29	## 2. 資料模型
    30	
    31	### 2.1 PostgreSQL（`reach_video/iam/migrations/003_workspaces.sql`）
    32	
    33	```sql
    34	CREATE TABLE IF NOT EXISTS workspaces (
    35	  id          TEXT PRIMARY KEY,          -- 'w_<hex10>'
    36	  type        TEXT NOT NULL CHECK (type IN ('personal','team')),
    37	  name        TEXT NOT NULL,
    38	  created_by  TEXT NOT NULL REFERENCES users(id),
    39	  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    40	  archived_at TIMESTAMPTZ
    41	);
    42	CREATE TABLE IF NOT EXISTS workspace_members (
    43	  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    44	  user_id      TEXT NOT NULL REFERENCES users(id)      ON DELETE CASCADE,
    45	  role         TEXT NOT NULL CHECK (role IN ('owner','editor','viewer')),
    46	  added_by     TEXT REFERENCES users(id),
    47	  added_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    48	  PRIMARY KEY (workspace_id, user_id)
    49	);
    50	CREATE TABLE IF NOT EXISTS workspace_invitations (
    51	  id          TEXT PRIMARY KEY,
    52	  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    53	  email       TEXT NOT NULL,             -- 邀請對象（接受時綁定該 email 的帳號）
    54	  role        TEXT NOT NULL CHECK (role IN ('editor','viewer')),
    55	  token_hash  TEXT NOT NULL UNIQUE,      -- sha256(token)；token 本身只出現一次
    56	  expires_at  TIMESTAMPTZ NOT NULL,
    57	  accepted_at TIMESTAMPTZ,
    58	  invited_by  TEXT NOT NULL REFERENCES users(id)
    59	);
    60	CREATE TABLE IF NOT EXISTS audit_log (
    61	  id            BIGSERIAL PRIMARY KEY,
    62	  at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    63	  actor_id      TEXT,
    64	  action        TEXT NOT NULL,           -- 'audit_read' | 'project_move' | 'denied'
    65	  resource_type TEXT NOT NULL,
    66	  resource_id   TEXT NOT NULL,
    67	  meta          JSONB NOT NULL DEFAULT '{}'
    68	);
    69	CREATE INDEX IF NOT EXISTS idx_wm_user   ON workspace_members(user_id);
    70	CREATE INDEX IF NOT EXISTS idx_inv_email ON workspace_invitations(email);
    71	```
    72	
    73	- 個人 workspace 不用 invitations（不可加成員）→ role 檢查僅 `owner`。
    74	- team 邀請角色僅 editor/viewer（owner 只能是建立者；owner 轉讓本輪不做）。
    75	
    76	### 2.2 專案檔（`store.py`）
    77	
    78	- `plan["workspace_id"]`：**workspace_id 的唯一事實來源**（D16b）。缺欄＝未遷移（migration 補）。
    79	- canvas、workbench sessions、director 對話、生成歷史、cloned voices 綁定、assets：**都存在專案檔或專案 media 目錄內** → 授權**繼承**專案的 workspace_id，不另存欄位（盤點結論，§13 附錄）。
    80	
    81	### 2.3 獨立衍生檔
    82	
    83	- **jobs**（`DATA/jobs/<jid>.json`）：新 job 寫入時帶 `workspace_id` 與 `created_by`（從專案檔複製）；舊 job 無此欄 → 授權回退查 `project_id` 的專案檔（兩者都查不到 → 404）。
    84	- **cloned voices 索引**（`DATA/voice_clones.json`）：`{voice_id: {workspace_id, created_by, created_at}}`。clone 成功時寫入；`/api/voices` 的 `cloned` 清單過濾為「本人所屬 workspace 的音色」。選索引理由：音色與專案是多對多（一個音色可被多專案 roles 引用），存專案內無法表達唯一擁有者。
    85	
    86	## 3. 授權實作（`reach_video/workspace.py`）
    87	
    88	```python
    89	ROLE_ACTIONS = {
    90	    "viewer": {"read"},
    91	    "editor": {"read", "write"},
    92	    "owner":  {"read", "write", "delete", "manage"},
    93	}
    94	
    95	def authorize(user, resource: Resource, action: str) -> None:
    96	    """resource 提供 workspace_id；查 PG workspace_members 即時判斷。"""
    97	    if user is None:                       # gate 保證已登入；此為 fail-closed 防禦
    98	        raise NotFound()
    99	    membership = db.query(
   100	        "SELECT role FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
   101	        (resource.workspace_id, user["id"]))
   102	    if not membership:
   103	        raise NotFound()                   # I4：非成員＝不存在（同 body/格式）
   104	    if action not in ROLE_ACTIONS[membership[0]["role"]]:
   105	        raise Forbidden()                  # I4：成員但角色不足
   106	```
   107	
   108	- `Resource` 型別：`project(pid)`（讀專案檔取 workspace_id；檔案不存在 → 404）、`job(jid)`（檔案帶 workspace_id，否則回退 `project(job["project_id"])`）、`personal()`（本人 personal workspace）、`workspace(wid)`。
   109	- 404 防洩漏：`NotFound` 由統一 handler 輸出與「資源不存在」完全相同的 JSON／頁面；兩分支（檔案不存在／非成員）執行相同的 PG 查詢數（非成員分支**仍先載入資源**再查成員），時間差侷限於檔案 IO（揭露為既有限制）。
   110	- 列表（`/api/projects`、`/api/assets`、`/api/jobs` 相關）：先取使用者全部 workspace 集合（一次 PG 查詢），再過濾 `plan["workspace_id"] ∈ 集合`；支援 `?workspace_id=` 篩選（僅接受自己所屬的 wid，否則 404）。
   111	
   112	## 4. 權限矩陣（team workspace，實作即 `ROLE_ACTIONS`）
   113	
   114	| 動作 | action | owner | editor | viewer |
   115	|---|---|---|---|---|
   116	| 看專案、媒體、產出 | `read` | ✓ | ✓ | ✓ |
   117	| 建立、修改、生成、取消**自己發起**的 Job | `write` | ✓ | ✓ | ✗ |
   118	| 刪除專案 | `delete` | ✓ | ✗ | ✗ |
   119	| 邀請、移除成員、改角色 | `manage` | ✓ | ✗ | ✗ |
   120	| 改名、封存 workspace | `manage` | ✓ | ✗ | ✗ |
   121	
   122	補充規則：
   123	- **write 的「自己發起」**：生成／取消 Job 時檢查 `job["created_by"] == user["id"]`；editor 取消他人 job → 403（owner 同理，無特權）。
   124	- **最後一位 owner**：`DELETE /api/workspaces/<wid>/members/<uid>` 與改角色 API 在動作前 `SELECT count(*) FROM workspace_members WHERE workspace_id=%s AND role='owner'`；=1 且目標是該 owner → 403。最後一位 owner 也**不能退出**（主動退出的 API 若非本輪範圍則由同一保護覆蓋）。
   125	- **個人 → 團隊移轉**：使用者對來源（personal）是 owner（必然）＋對目標 team 是 editor 以上即可，與「來源 owner＋目標 editor 以上」規則一致。
   126	
   127	## 5. 專案移轉
   128	
   129	`POST /api/projects/<pid>/move` body `{target_workspace_id}`（**預設移動，不複製**）：
   130	1. `authorize(user, project(pid), "delete")`（來源須 owner）。
   131	2. 查使用者對 `target_workspace_id` 的成員角色 ∈ {owner, editor}，否則 **404**（不洩漏目標 workspace 存在）。
   132	3. `project_lock(pid)` 內改寫 `plan["workspace_id"]`（原子寫）；**不搬** `media/` 與既有 jobs 檔（jobs 逐筆 lazy：讀取時以專案現值為準修正授權，`workspace_id` 欄在 job 下次寫回時更新）。
   133	4. 寫 `audit_log`（actor、action='project_move'、from/to、pid）。
   134	
   135	## 6. 系統層與 D13 稽核唯讀
   136	
   137	- 系統層路由維持 `ADMIN_ONLY`（providers、routing、config/local、config/test）＋新增同級：`/api/comfy/workflows`（import）與 `/api/projects/<pid>/models` 改為「專案 `write` ＋ 系統模型清單讀取不受限」。
   138	- **稽核唯讀開關**：`system_settings` 以 PG 單列表 (`settings(key TEXT PRIMARY KEY, value JSONB)`) 存 `audit_readonly_enabled`（預設 **false**）。僅 `/api/admin/settings`（admin）可改。
   139	  - 關閉（預設）：admin 存取他人 workspace 資源 → 與非成員相同 **404**。
   140	  - 開啟：admin 對 `read` 類動作放行，但**每次調閱**寫 `audit_log(actor, action='audit_read', resource, meta)`；**寫入一律拒**（403＋`denied` log）。
   141	  - 實作：`authorize()` 收到 admin 且非成員時查開關——關閉走 404；開啟則放行 read 並 log。這是 I5 的唯一例外。
   142	
   143	## 7. D16：防呆三件套
   144	
   145	### a) `@requires(action, resource_kind)` 預設拒絕
   146	- 裝飾器註冊 `(rule, method) → (action, resource_kind)` 到模組級 `REQUIREMENTS`。
   147	- **啟動檢查**（`init_app` 後、`app.run` 前）：比對 `app.url_map` 全部規則與 `REQUIREMENTS`＋`PUBLIC_ROUTES` 白名單常數（集中於 `reach_video/iam/http.py`，現 `PUBLIC_PATHS`/`PUBLIC_PREFIXES` 併入並擴充）——**缺宣告的路由直接 raise**（測試環境則讓測試失敗）。
   148	- 頁面路由（`/`、`/docs`、`/plugins*` 等）與資源無關 → `@requires("page", None)` 或列入白名單；`PRIVATE_PAGES` 維持登入門檻（不做 workspace 判斷）。
   149	
   150	### b) `scripts/check_workspace_consistency.py`（只讀）
   151	- 檢查：①孤兒專案——專案檔缺 `workspace_id` 欄；②無效 `workspace_id`——不存在於 PG `workspaces`；③PG workspace 無任何 owner（personal 除外——personal 建立時必帶 owner，同樣檢查）；④`workspace_members` 引用不存在的 user（FK 應擋，仍列出）。
   152	- 輸出逐筆清單＋總結；**任一發現 → 結束碼 1**；無發現 → 0。CI／部署前檢查用。
   153	
   154	### c) `tests/test_authz_matrix.py` 自動矩陣
   155	- 從 `app.url_map` 列出所有路由；對每條非白名單路由：
   156	  1. 查 `REQUIREMENTS` 有宣告 → 缺 → **fail**（新路由沒宣告就失敗）。
   157	  2. 依 `resource_kind` 取代表資源（T1 團隊＋A/B/C/D 四帳號＋D 個人專案的固定 fixture），對 D（非成員）、C（viewer）、B（editor）、A（owner）以 Flask `test_client` 打一發，期望碼依矩陣計算：D→404、viewer 寫→403、editor 寫→200/合法、editor 刪→403、owner→200。
   158	  3. 無測試資料的路由（resource_kind 無 fixture）→ **fail**（新路由沒對應測試資料就失敗）。
   159	- 環境：隔離 PG（reach_iam_test）＋`REACH_DATA_DIR` 指向暫存資料夾；不啟真 server、不碰 35350。
   160	
   161	## 8. UI（最小可用，S2c）
   162	
   163	- 頂部 workspace 切換器（shell.js）：「個人」＋「我加入的團隊」下拉；選擇存 localStorage（`reach.lastWorkspace`），下次進站預選（個人為 fallback）。
   164	- 建立團隊、成員管理頁（邀請 email＋選角色＋移除＋改角色）、接受邀請頁（`/invite/<token>`：顯示 workspace/角色、登入後接受）。
   165	- 專案卡片顯示所屬 workspace 名稱；專案選單加「移到…」（列出自己是 editor 以上的團隊 workspace）。
   166	- 繁中 i18n、暗色主題；沿用既有 shell.js／app.css 風格，不改動 workbench.js／workbench.html 既有行為。
   167	
   168	## 9. Migration（`scripts/migrate_workspace_ownership.py`）
   169	
   170	1. `--dry-run`：列出將建的 workspace、將改的專案檔（pid → workspace_id）、jobs 補欄數量；**不改任何資料**。
   171	2. 實跑：先備份 `data/` → `data.bak-<ts>/`（整目錄）；PG 003 建表（冪等 IF NOT EXISTS）；為**每個既有使用者**建 personal workspace（type='personal'，name=顯示名，owner=本人，**不可刪除/加成員**——API 層擋，非 DB 約束）；**既有專案與資源**（含 jobs 逐檔、voice_clones）歸到**第一個 owner／admin 帳號**的 personal workspace；專案檔原子寫入補 `workspace_id`。
   172	3. `--rollback`：從 `data.bak-<ts>/` 還原專案檔（PG 表 DROP——003 為新增表，刪除無損既有資料）。
   173	4. 執行驗證僅在測試 DB（reach_iam_test）＋`REACH_DATA_DIR` 暫存資料夾；正式 data/ 不碰。
   174	5. 完成後跑 `check_workspace_consistency.py` 應為 0。
   175	
   176	## 10. 威脅模型
   177	
   178	| # | 威脅 | 對策 | 殘餘風險 |
   179	|---|---|---|---|
   180	| T1 | 越權讀（非成員讀專案／媒體） | 404 語義（I4）；`/media/<pid>/*` 接 authorize(`read`)；404 body 統一 | 檔案 IO 時間差可探測存在性（揭露） |
   181	| T2 | 越權寫（viewer 寫專案） | `write` action 檢查 → 403 | — |
   182	| T3 | 列表洩漏 | 列表過濾 `workspace_id ∈ 本人集合`；`?workspace_id=` 只收自己所屬 | 專案數量不回露（僅回本人可見集合） |
   183	| T4 | Job 越權（查進度／取消／取結果） | job 帶 `workspace_id`＋`created_by`；取消限本人發起；查／取結果過 `read`；D 查 T1 job → 404、C 取消 → 403 | 舊 job 無欄 → 回退 project_id 查專案（同樣過 authorize） |
   184	| T5 | 移轉越權 | 來源 owner（`delete`）＋目標 editor 以上；目標非成員 404；逐次 audit log | — |
   185	| T6 | 被移除成員殘留權限 | I3 每請求查 PG；無快取；worker 內長任務**不**重查（任務已受理，結果寫回專案目錄）——文件化為設計選擇 | 進行中任務的結果仍會寫入（受理時合法） |
   186	| T7 | 邀請 token 重放 | token_hash 唯一；接受時 `UPDATE ... SET accepted_at=now() WHERE id=%s AND accepted_at IS NULL AND expires_at>now()`，0 列更新 → 404（token 無效／過期／已用同訊息）；token 只顯示一次 | email 收件箱安全不在系統範圍 |
   187	| T8 | admin 越權 | 無 bypass；稽核唯讀預設關；開啟後唯讀＋逐次 log（§6） | 開關本身僅 admin 可改（單人系統信任邊界） |
   188	
   189	## 11. 測試計畫
   190	
   191	- **隔離矩陣**（D16c + 任務書）：A/B/C/D 四帳號、T1 團隊（A=owner、B=editor、C=viewer）、D 非成員；盤點表（附錄）每條專案層路由：D→404、C 寫→403、B 寫→✓、B 刪→403、A→✓。
   192	- **個人隔離**：A personal 對 B、C、D 全 404；`/api/projects` 互不可見；`/api/voices` 的 cloned 互不可見（用 voice_clones 索引過濾）。
   193	- **成員生命週期**：B 被移出後**下一個 request** 404；最後一位 owner 移除／降級 → 403；邀請過期、重放 → 404。
   194	- **Job**：D 查不到也取消不了 T1 的 job；C 取消 → 403；B 取消自己的 → ✓、取消 A 的 → 403。
   195	- **稽核唯讀**：關閉時 admin 對他人資源 404；開啟時可讀＋audit log 有紀錄＋寫入 403。
   196	- **Migration**：dry-run 前後專案檔 hash 不變；實跑後所有舊專案原擁有者可開啟；rollback 後專案檔與備份一致；`check_workspace_consistency.py` 結束碼符合。
   197	- **回歸**：IAM 與全庫 unittest 數字 ≥ commit E 基準（IAM 56、全庫 181）；E2E 僅對隔離 server（`REACH_DATA_DIR` 暫存、port ≠ 35350）。
   198	
   199	## 12. 分段實作與驗收
   200	
   201	| 段 | 內容 | 驗收 |
   202	|---|---|---|
   203	| S2a | 003 SQL＋migration 腳本＋personal workspace（註冊/登入時自動建立）＋`workspace.py` authorize＋**全部路由接上**（僅 personal 也要完整隔離）＋D16 a/b/c＋job/voice_clones 欄位 | 矩陣測試全綠；A/B personal 互不可見；migration dry-run/rollback 通過；回歸數字不減 |
   204	| S2b | team workspace＋成員角色＋邀請＋專案移轉＋audit log＋D13 稽核唯讀 | 矩陣（team 視角）全綠；最後 owner 保護；重放/過期拒；移轉有 log |
   205	| S2c | UI：切換器、建立團隊、成員管理、邀請接受、移轉「移到…」 | 手動驗收＋既有測試不減；i18n/暗色完整 |
   206	
   207	每段各自送 Codex 程式碼複審（最多 2 輪），放行才 commit；**全程不 push**。
   208	
   209	## 13. 附錄：盤點表（78 路由，commit E 後 `app.url_map`）
   210	
   211	現制授權三類：**public**（gate 白名單）、**admin**（ADMIN_ONLY）、**login**（登入即可，無資源級檢查——`/media/` 僅登入門檻）。S2 action 對照 §4。
   212	
   213	### 13.1 公開／白名單（S2 不變）
   214	| 路由 | 資源 | 現制 | S2 |
   215	|---|---|---|---|
   216	| GET / 、/docs(/)、/plugins*×4、/plugin、/libtv、/api-page、/download/*×2 | 靜態/文件 | public | 白名單（頁面） |
   217	| POST /api/auth/login、/register、/redeem | auth | public | 白名單 |
   218	| GET /api/config | 系統設定（遮蔽） | public | 白名單 |
   219	| GET /api/skills、/api/skills/<slug>[…cover] ×4 | Skill 庫（讀） | public | 白名單（系統層，僅讀；管理不開放） |
   220	| GET /api/docs、/api/docs/<slug> | 文件 | public | 白名單 |
   221	
   222	### 13.2 系統層（admin，不歸 workspace）
   223	| 路由 | 資源 | 現制 | S2 |
   224	|---|---|---|---|
   225	| POST /api/providers、DELETE /api/providers/<pid> | Provider 金鑰 | admin | `system:admin`（維持） |
   226	| GET /api/routing、PUT /api/routing | 模型路由 | admin（PUT 亦 admin） | `system:admin` |
   227	| GET /api/config/local、POST /api/config/test | 本機設定／測試 | admin | `system:admin` |
   228	| GET /api/comfy/models | 本機 ComfyUI 模型 | public | 白名單（唯讀系統清單） |
   229	| POST /api/comfy/workflows | workflow 匯入 | login | `system:admin`（寫入系統層） |
   230	
   231	### 13.3 個人資源（workspace 化）
   232	| 路由 | 資源 | 現制 | S2 |
   233	|---|---|---|---|
   234	| GET /api/voices | 系統音色＋cloned | public＋登入剝除 | 白名單（builtin）；cloned 過濾「本人所屬 workspace」（§2.3 索引） |
   235	| POST /api/voices/clone | clone 音色 | login | `voice:clone` → 個人 workspace 記錄（索引） |
   236	| GET /api/assets | 全系統素材彙整 | login | `read` 過濾：僅本人所屬 workspace 專案的 media |
   237	| 頁面 /studio /assets /canvas /workbench /director | 頁面殼 | login | 維持登入（資料在 API 層隔離） |
   238	
   239	### 13.4 專案層（`authorize(pid, action)`；resource_kind='project'）
   240	| 路由 | action | 現制 |
   241	|---|---|---|
   242	| GET /api/projects | `list`（本人 workspace 集合過濾） | login |
   243	| POST /api/projects | `create`（→ 個人 workspace；或 body 指定自己是 editor 的 team） | login |
   244	| GET /api/projects/<pid>、/report | `read` | login |
   245	| DELETE /api/projects/<pid>（如存在） | `delete` | login |
   246	| PUT /api/projects/<pid>/script | `write` | login |
   247	| POST …/script/expand | `write`（生成） | login |
   248	| POST …/characters、…/characters/<cid>/approve、…/regenerate | `write` | login |
   249	| POST …/shots/<sid>/image、…/video（生成） | `write`＋job 記 `created_by` | login |
   250	| GET /api/jobs/<jid> | `read`（job） | login |
   251	| POST …/tts、…/narration | `write` | login |
   252	| PUT/GET …/uploads、GET /api/projects/<pid>/uploads | `write`/`read` | login |
   253	| GET/PUT …/canvas | `read`/`write` | login |
   254	| POST …/canvas/run | `write`（生成） | login |
   255	| POST …/canvas/<nid>/adopt、/bind | `write` | login |
   256	| POST …/canvas/<nid>/audio-plan | `write` | login |
   257	| GET/POST …/director、GET/DELETE …/director/<conv_id>、POST …/director/<conv_id>/chat、…/to-workbench | `read`/`write`（對話存專案檔，繼承） | login |
   258	| GET/POST …/workbench、GET/PUT/DELETE …/workbench/<sid>、…/shots/<i>/image、…/chat | `read`/`write`（session 存專案檔） | login |
   259	| POST …/workbench/<sid>/to-project(/preview) | `write`（新專案→個人 workspace；跨專案複製目標須 `write`） | login |
   260	| GET …/models（專案模型選擇） | `read`＋系統清單 | login |
   261	| GET /media/<pid>/<name> | `read`（依專案 workspace） | login-only（僅登入門檻） |
   262	| POST /api/projects/<pid>/move（新增，S2b） | 來源 `delete`＋目標 editor 以上＋audit | — |
   263	
   264	> 未來新增路由：忘記 `@requires` → 啟動即錯（D16a）；無矩陣測試資料 → 測試失敗（D16c）。

exec
/bin/zsh -lc "printf '\\n--- iam/http.py ---\\n'; nl -ba reach_video/iam/http.py; printf '\\n--- store.py ---\\n'; nl -ba reach_video/store.py; printf '\\n--- config.py ---\\n'; nl -ba reach_video/config.py; printf '\\n--- app structure ---\\n'; rg -n '"'^(@app'"\\.|def |if __name__|app =|.*init_app|.*store\\.|.*project_lock|.*save_project|.*voice|.*job)' app.py" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 244ms:

--- iam/http.py ---
     1	"""IAM 的 HTTP 層：Default-deny gate、登入/登出/個人 API、管理 API。"""
     2	from __future__ import annotations
     3	
     4	import json
     5	import os
     6	import re
     7	import time
     8	from collections import defaultdict, deque
     9	from urllib.parse import quote, urlsplit
    10	
    11	from flask import Blueprint, Flask, g, jsonify, redirect, render_template, request
    12	
    13	from . import db, service
    14	from .service import IamError
    15	
    16	COOKIE = "reach_session"
    17	# 匿名可存取的「公開」端點（Public Allowlist）：登入／註冊／兌換，以及服務行銷／文件／設定頁需要的唯讀資料。
    18	# 其餘 /api/* 一律 default-deny（需登入）。
    19	PUBLIC_PATHS = {
    20	    "/login",
    21	    "/favicon.ico",
    22	    "/api/auth/login",
    23	    "/api/auth/register",
    24	    "/api/auth/redeem",
    25	    "/api/config",           # 公開設定（key_mask 由 redact 移除）
    26	    "/api/voices",           # 公開聲音目錄
    27	    "/api/comfy/models",     # 本機 ComfyUI 模型清單
    28	    "/api/skills",
    29	    "/api/docs",
    30	}
    31	PUBLIC_PREFIXES = ("/static/", "/api/skills/", "/api/docs/")
    32	# 僅 admin 以上：供應商金鑰與路由設定
    33	ADMIN_ONLY = ("/api/providers", "/api/routing", "/api/config/local", "/api/config/test")
    34	ADMIN_ONLY_METHODS = {"/api/routing": {"PUT"}}
    35	SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
    36	# 需登入的應用頁面（匿名 → 302 /login）。其餘頁面（首頁／文件／插件／下載）公開。
    37	PRIVATE_PAGES = ("/studio", "/assets", "/canvas", "/workbench", "/director")
    38	# 需登入的資源前綴：專案素材媒體檔依 THREAT_MODEL 僅登入者可讀（專案級授權於 S2 再補）。
    39	LOGIN_PREFIXES = ("/media/",)
    40	LOGIN_WINDOW, LOGIN_MAX = 60.0, 20  # 每 IP 每分鐘最多 20 次登入／兌換嘗試
    41	REGISTER_MAX = 5  # 每 IP 每分鐘最多 5 次註冊
    42	
    43	bp = Blueprint("iam", __name__)
    44	_attempts: dict[str, deque] = defaultdict(deque)
    45	
    46	
    47	def _dev_anonymous() -> bool:
    48	    return not db.configured() and os.environ.get("APP_ENV", "production") == "development"
    49	
    50	
    51	def _ip() -> str:
    52	    return request.remote_addr or ""
    53	
    54	
    55	def _is_admin(user: dict | None) -> bool:
    56	    return bool(user) and service.ROLE_RANK.get(user["system_role"], 0) >= service.ROLE_RANK["admin"]
    57	
    58	
    59	def _admin_only(path: str, method: str) -> bool:
    60	    for prefix in ADMIN_ONLY:
    61	        if path == prefix or path.startswith(prefix + "/"):
    62	            allowed = ADMIN_ONLY_METHODS.get(prefix)
    63	            return allowed is None or method in allowed
    64	    return False
    65	
    66	
    67	def _rate_limited(key: str, limit: int = LOGIN_MAX) -> bool:
    68	    now = time.monotonic()
    69	    if len(_attempts) > 10000:  # 避免大量來源位址緩慢吃記憶體
    70	        for k in [k for k, v in _attempts.items() if not v or now - v[-1] > LOGIN_WINDOW]:
    71	            del _attempts[k]
    72	    q = _attempts[key]
    73	    while q and now - q[0] > LOGIN_WINDOW:
    74	        q.popleft()
    75	    if len(q) >= limit:
    76	        return True
    77	    q.append(now)
    78	    return False
    79	
    80	
    81	def _csrf_ok() -> bool:
    82	    origin = request.headers.get("Origin")
    83	    if origin:
    84	        return urlsplit(origin).netloc == request.host
    85	    return bool(request.headers.get("X-Requested-With"))
    86	
    87	
    88	_SAFE_NEXT = re.compile(r"/(?!/)[^\\\x00-\x20\x7f]*")  # 拒絕控制字元／空白（瀏覽器會剝除 Tab 而變成 //host）
    89	
    90	
    91	def _safe_next(raw: str) -> str:
    92	    return raw if _SAFE_NEXT.fullmatch(raw) else "/"
    93	
    94	
    95	def _deny(status: int, message: str):
    96	    if request.path.startswith("/api/"):
    97	        return jsonify({"error": message}), status
    98	    if status == 401:
    99	        # next 必須做 query encoding：來源路徑含 query（?pid=…&tab=…）時未編碼會被瀏覽器截斷成只剩第一個參數。
   100	        # 目標以「原始編碼形式」重組：request.path 是 WSGI 解碼後的路徑，須重新編碼，否則路徑中的 %23、%3F
   101	        # 會在往返後變成 fragment／query 分隔符（Codex S1 複審 r2 finding 4）；query_string 本身即原始位元組，直接保留。
   102	        # 不可用 rstrip("?")：query 值本身可能以「?」結尾（/studio?idea=why?）會被誤刪，改以 query_string 有無判斷。
   103	        # quote 後由 login_page 的 request.args 自動解碼一次得到原始編碼形式，再過 _safe_next，open redirect 防護不放寬。
   104	        # 已知限制：WSGI PATH_INFO 已解碼，路徑中編碼的「/」（%2F）無法與真實斜線區分，往返後會成為路徑分段。
   105	        path = quote(request.path, safe="/")
   106	        target = path + "?" + request.query_string.decode("latin-1") if request.query_string else path
   107	        return redirect("/login?next=" + quote(_safe_next(target), safe="/"))
   108	    return message, status
   109	
   110	
   111	def _secure_cookie() -> bool:
   112	    if request.is_secure or os.environ.get("PUBLIC_BASE_URL", "").startswith("https://"):
   113	        return True
   114	    return os.environ.get("APP_ENV", "production") != "development" and os.environ.get("COOKIE_SECURE", "true").lower() != "false"
   115	
   116	
   117	def _private_page(path: str) -> bool:
   118	    return any(path == p or path.startswith(p + "/") for p in PRIVATE_PAGES)
   119	
   120	
   121	def gate():
   122	    """Default-deny gate：所有 /api/* 預設要求登入，只有 Public Allowlist 例外。
   123	
   124	    非 API 頁面：首頁／文件／插件／下載公開可瀏覽；studio/assets/canvas/workbench/director
   125	    等應用頁面需登入（匿名 → 302 /login）。"""
   126	    g.user = None
   127	    g.session_id = None
   128	    path = request.path
   129	    if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
   130	        # 公開端點仍解析有效 Session（僅在 DB 已設定時），讓 redact() 能對 owner/admin 保留 key_mask；
   131	        # DB 未設定或解析失敗時一律按匿名處理（fail-closed：遮蔽，公開頁不得 500）。
   132	        if db.configured():
   133	            try:
   134	                g.user = service.session_user(request.cookies.get(COOKIE, ""))
   135	            except Exception:
   136	                g.user = None
   137	        return None
   138	    if _dev_anonymous():
   139	        return None
   140	    if not db.configured():
   141	        return _deny(503, "尚未設定 DATABASE_URL，IAM 未啟用；正式環境不允許匿名存取")
   142	    user = service.session_user(request.cookies.get(COOKIE, ""))
   143	    g.user = user
   144	    g.session_id = user["session_id"] if user else None
   145	    if request.method not in SAFE_METHODS and not _csrf_ok():
   146	        return _deny(403, "CSRF 檢查失敗")
   147	    if _admin_only(path, request.method):
   148	        if not _is_admin(user):
   149	            return _deny(403, "權限不足：需要管理員")
   150	        return None
   151	    if not user:
   152	        if path.startswith("/api/"):
   153	            return _deny(401, "請先登入")
   154	        if path.startswith(LOGIN_PREFIXES) or _private_page(path):
   155	            return _deny(401, "請先登入")
   156	    return None
   157	
   158	
   159	def _strip_key_mask(value):
   160	    if isinstance(value, dict):
   161	        return {k: _strip_key_mask(v) for k, v in value.items() if k != "key_mask"}
   162	    if isinstance(value, list):
   163	        return [_strip_key_mask(v) for v in value]
   164	    return value
   165	
   166	
   167	def redact(resp):
   168	    """非管理員看不到金鑰片段（key_mask）。"""
   169	    if (
   170	        not _is_admin(getattr(g, "user", None))
   171	        and not _dev_anonymous()
   172	        and request.path.startswith(("/api/config", "/api/providers"))
   173	        and resp.mimetype == "application/json"
   174	        and resp.status_code == 200
   175	    ):
   176	        resp.set_data(json.dumps(_strip_key_mask(resp.get_json()), ensure_ascii=False))
   177	    return resp
   178	
   179	
   180	def harden(resp):
   181	    """防 clickjacking；認證相關回應不得被快取。"""
   182	    resp.headers.setdefault("X-Frame-Options", "DENY")
   183	    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
   184	    if request.path == "/login" or request.path.startswith("/api/auth/"):
   185	        resp.headers["Cache-Control"] = "no-store"
   186	    return resp
   187	
   188	
   189	@bp.errorhandler(IamError)
   190	def _iam_error(exc: IamError):
   191	    return jsonify({"error": exc.message}), exc.status
   192	
   193	
   194	def _body() -> dict:
   195	    """只保留字串欄位，型別錯誤的值一律視為空字串（避免下游 500）。"""
   196	    data = request.get_json(silent=True)
   197	    if not isinstance(data, dict):
   198	        return {}
   199	    return {k: (v if isinstance(v, str) else "") for k, v in data.items()}
   200	
   201	
   202	@bp.get("/login")
   203	def login_page():
   204	    """未登入 → 顯示首頁（內含登入彈窗）；已登入 → 回 next。"""
   205	    user = getattr(g, "user", None)
   206	    if user is None and db.configured():
   207	        try:
   208	            user = service.session_user(request.cookies.get(COOKIE, ""))
   209	        except Exception:
   210	            user = None  # DB 異常時按未登入處理；公開頁不得因殘留 cookie 而 500
   211	    if user:
   212	        return redirect(_safe_next(request.args.get("next", "/")))
   213	    return render_template("home.html")
   214	
   215	
   216	@bp.post("/api/auth/login")
   217	def login():
   218	    if _rate_limited("login:" + _ip()):
   219	        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
   220	    if not _csrf_ok():
   221	        return jsonify({"error": "CSRF 檢查失敗"}), 403
   222	    body = _body()
   223	    token, user = service.login(body.get("email", ""), body.get("password", ""), _ip(), request.headers.get("User-Agent", ""))
   224	    resp = jsonify({"user": user})
   225	    resp.set_cookie(COOKIE, token, max_age=service.SESSION_DAYS * 86400, httponly=True, samesite="Lax", secure=_secure_cookie(), path="/")
   226	    return resp
   227	
   228	
   229	@bp.post("/api/auth/register")
   230	def register():
   231	    if _rate_limited("register:" + _ip(), REGISTER_MAX):
   232	        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
   233	    if not _csrf_ok():
   234	        return jsonify({"error": "CSRF 檢查失敗"}), 403
   235	    b = _body()
   236	    service.register(b.get("email", ""), b.get("password", ""), b.get("display_name", ""), _ip())
   237	    return jsonify({"ok": True, "message": "已送出申請，管理員核准後即可登入"}), 202
   238	
   239	
   240	@bp.post("/api/auth/logout")
   241	def logout():
   242	    service.logout(request.cookies.get(COOKIE, ""), g.user, _ip())
   243	    resp = jsonify({"ok": True})
   244	    resp.delete_cookie(COOKIE, path="/")
   245	    return resp
   246	
   247	
   248	@bp.get("/api/auth/me")
   249	def me():
   250	    return jsonify({"user": service.public_user(g.user) if g.user else None, "anonymous_dev": _dev_anonymous()})
   251	
   252	
   253	@bp.post("/api/auth/password")
   254	def change_password():
   255	    if not g.user:
   256	        return jsonify({"error": "請先登入"}), 401
   257	    if _rate_limited(f"pw:{g.user['id']}"):
   258	        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
   259	    body = _body()
   260	    service.change_password(g.user, body.get("current", ""), body.get("new", ""), g.session_id, _ip())
   261	    return jsonify({"ok": True})
   262	
   263	
   264	@bp.get("/api/auth/sessions")
   265	def sessions():
   266	    if not g.user:
   267	        return jsonify({"error": "請先登入"}), 401
   268	    rows = service.list_sessions(g.user["id"])
   269	    return jsonify({"sessions": [{**r, "current": r["id"] == g.session_id} for r in rows]})
   270	
   271	
   272	@bp.delete("/api/auth/sessions/<int:sid>")
   273	def revoke(sid: int):
   274	    if not g.user:
   275	        return jsonify({"error": "請先登入"}), 401
   276	    return jsonify({"ok": service.revoke_session(g.user["id"], sid)})
   277	
   278	
   279	@bp.post("/api/auth/redeem")
   280	def redeem():
   281	    if _rate_limited("redeem:" + _ip()):
   282	        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
   283	    if not _csrf_ok():
   284	        return jsonify({"error": "CSRF 檢查失敗"}), 403
   285	    body = _body()
   286	    user = service.redeem(body.get("token", ""), body.get("password", ""), body.get("display_name", ""), _ip())
   287	    return jsonify({"user": user})
   288	
   289	
   290	# ---- 管理 API（admin 以上）
   291	def _need_admin():
   292	    return None if _is_admin(g.user) else (jsonify({"error": "權限不足：需要管理員"}), 403)
   293	
   294	
   295	@bp.get("/api/admin/users")
   296	def admin_users():
   297	    return _need_admin() or jsonify({"users": service.list_users()})
   298	
   299	
   300	@bp.patch("/api/admin/users/<int:uid>")
   301	def admin_user_update(uid: int):
   302	    denied = _need_admin()
   303	    if denied:
   304	        return denied
   305	    b = _body()
   306	    return jsonify({"user": service.update_user(g.user, uid, b.get("status"), b.get("role"), b.get("display_name"), _ip())})
   307	
   308	
   309	@bp.post("/api/admin/invitations")
   310	def admin_invite():
   311	    denied = _need_admin()
   312	    if denied:
   313	        return denied
   314	    b = _body()
   315	    return jsonify(service.create_invitation(g.user, b.get("email", ""), b.get("role", "member"), _ip())), 201
   316	
   317	
   318	@bp.post("/api/admin/users/<int:uid>/reset")
   319	def admin_reset(uid: int):
   320	    return _need_admin() or (jsonify(service.create_reset(g.user, uid, _ip())), 201)
   321	
   322	
   323	@bp.get("/api/admin/audit")
   324	def admin_audit():
   325	    return _need_admin() or jsonify({"logs": service.list_audit(request.args.get("limit", 100, type=int))})
   326	
   327	
   328	def init_app(app: Flask) -> None:
   329	    app.register_blueprint(bp)
   330	    app.before_request(gate)
   331	    app.after_request(redact)
   332	    app.after_request(harden)

--- store.py ---
     1	"""JSON 檔案儲存（專案、任務）。原子寫入，不覆寫他人專案目錄。"""
     2	
     3	from __future__ import annotations
     4	
     5	import contextlib
     6	import json
     7	import os
     8	import re
     9	import threading
    10	import uuid
    11	from datetime import datetime, timezone
    12	from pathlib import Path
    13	from typing import Any, Iterator
    14	
    15	from .config import JOBS, MEDIA, PROJECTS
    16	
    17	
    18	def _safe(pid: str) -> str:
    19	    if not re.fullmatch(r"[a-f0-9]{10}", pid or ""):
    20	        raise ValueError("invalid project id")
    21	    return pid
    22	
    23	
    24	def _atomic_write(path: Path, obj: Any) -> None:
    25	    tmp = path.with_suffix(path.suffix + ".tmp")
    26	    tmp.parent.mkdir(parents=True, exist_ok=True)
    27	    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    28	    os.replace(tmp, path)
    29	
    30	
    31	# per-project 寫入鎖：讓「rev 檢查 → mutate → save」落在同一原子操作範圍。
    32	# 用 RLock（可重入），load_project 的惰性遷移與 caller 的顯式持鎖可安全疊加。
    33	_LOCKS: dict[str, threading.RLock] = {}
    34	_LOCKS_GUARD = threading.Lock()
    35	
    36	
    37	@contextlib.contextmanager
    38	def project_lock(pid: str) -> Iterator[None]:
    39	    pid = _safe(pid)
    40	    with _LOCKS_GUARD:
    41	        lock = _LOCKS.setdefault(pid, threading.RLock())
    42	    with lock:
    43	        yield
    44	
    45	
    46	def _legacy_version(shot: dict, kind: str, file: str) -> dict:
    47	    """既有素材的穩定 legacy 版本紀錄：identity 確定性、metadata 留空不捏造 generation。"""
    48	    return {
    49	        "asset_version_id": f"av_legacy_{shot.get('shot_id', '')}",
    50	        "generation_id": "",  # 未知，不捏造
    51	        "asset_type": kind,
    52	        "shot_id": shot.get("shot_id"),
    53	        "file": file,
    54	        "source_node_id": None,
    55	        "source_job_id": None,
    56	        "source_asset_version_ids": [],
    57	        "provider": "",
    58	        "model": "",
    59	        "prompt": "",
    60	        "negative": "",
    61	        "params": {},
    62	        "created_at": "",
    63	        "adopted_at": None,
    64	        "adopted_by": None,
    65	    }
    66	
    67	
    68	def _migrate_plan(plan: dict) -> bool:
    69	    """加法式惰性升級：只補「缺的欄位」，不搬動/不刪任何既有資料。回傳是否變更。
    70	
    71	    本階段（B1＋C1a）針對工作台分鏡補 shot_id / video / audio / *_versions、
    72	    active_*_version_id（F09：active 唯一指標，保留 file 為相容 alias），以及既有 active
    73	    素材的 legacy 版本（F13：可穩定回復，不捏造 generation metadata）。"""
    74	    changed = False
    75	    if not isinstance(plan.get("rev"), int) or isinstance(plan.get("rev"), bool):
    76	        plan["rev"] = 0
    77	        changed = True
    78	    sessions = ((plan.get("workbench") or {}).get("sessions")) or {}
    79	    for ss in sessions.values():
    80	        if not isinstance(ss, dict):
    81	            continue
    82	        for shot in (ss.get("shots") or []):
    83	            if not isinstance(shot, dict):
    84	                continue
    85	            if not shot.get("shot_id"):
    86	                shot["shot_id"] = f"sh_{uuid.uuid4().hex[:12]}"
    87	                changed = True
    88	            for kind in ("image", "video", "audio"):
    89	                versions_key = f"{kind}_versions"
    90	                active_key = f"active_{kind}_version_id"
    91	                if kind in ("video", "audio") and kind not in shot:
    92	                    shot[kind] = None
    93	                    changed = True
    94	                if versions_key not in shot:
    95	                    shot[versions_key] = []
    96	                    changed = True
    97	                if not shot.get(active_key):
    98	                    file = shot.get(kind)
    99	                    if isinstance(file, str) and file and not shot.get(versions_key):
   100	                        # 既有 active 素材沒有版本紀錄 → 建立穩定 legacy 版本
   101	                        shot[versions_key] = [_legacy_version(shot, kind, file)]
   102	                        shot[active_key] = shot[versions_key][0]["asset_version_id"]
   103	                        changed = True
   104	                    elif shot.get(versions_key):
   105	                        # 有版本但沒 active 指標 → 由 file 對應；多筆同檔取最後（最新）
   106	                        matches = [v for v in shot[versions_key]
   107	                                   if isinstance(v, dict) and v.get("file") == file]
   108	                        if matches:
   109	                            shot[active_key] = matches[-1].get("asset_version_id")
   110	                            changed = True
   111	    return changed
   112	
   113	
   114	def save_project(plan: dict) -> dict:
   115	    pid = _safe(plan["id"])
   116	    plan["rev"] = int(plan.get("rev") or 0) + 1
   117	    _atomic_write(PROJECTS / f"{pid}.json", plan)
   118	    return plan
   119	
   120	
   121	def load_project(pid: str) -> dict:
   122	    path = PROJECTS / f"{_safe(pid)}.json"
   123	    if not path.is_file():
   124	        raise FileNotFoundError(pid)
   125	    plan = json.loads(path.read_text(encoding="utf-8"))
   126	    if _migrate_plan(plan):
   127	        # 需要遷移：在寫入鎖內重新讀取再遷移，避免並發遷移互相覆寫、shot_id 漂移。
   128	        with project_lock(plan.get("id") or pid):
   129	            fresh = json.loads(path.read_text(encoding="utf-8"))
   130	            if _migrate_plan(fresh):
   131	                _atomic_write(path, fresh)
   132	            return fresh
   133	    return plan
   134	
   135	
   136	def list_projects() -> list[dict]:
   137	    out = []
   138	    paths = sorted(PROJECTS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
   139	    for path in paths:
   140	        try:
   141	            plan = json.loads(path.read_text(encoding="utf-8"))
   142	        except (OSError, ValueError):
   143	            continue
   144	        shots = plan.get("shots") or []
   145	        cover = next((s["image"] for s in shots if s.get("image")), None) \
   146	            or next((c["sheet"] for c in plan.get("cast") or [] if c.get("sheet")), None)
   147	        out.append(
   148	            {
   149	                "id": plan.get("id"),
   150	                "title": plan.get("title"),
   151	                "style": plan.get("style"),
   152	                "ratio": plan.get("ratio"),
   153	                "duration_seconds": plan.get("duration_seconds"),
   154	                "created_at": plan.get("created_at"),
   155	                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
   156	                "shots": len(shots),
   157	                "wb": len(((plan.get("workbench") or {}).get("sessions")) or {}),
   158	                "images": sum(1 for s in shots if s.get("image")),
   159	                "videos": sum(1 for s in shots if s.get("video")),
   160	                "cover": cover,
   161	                "cover_video": next((s["video"] for s in shots if s.get("video")), None),
   162	            }
   163	        )
   164	    return out
   165	
   166	
   167	def media_dir(pid: str) -> Path:
   168	    d = MEDIA / _safe(pid)
   169	    d.mkdir(parents=True, exist_ok=True)
   170	    return d
   171	
   172	
   173	def save_job(job: dict) -> dict:
   174	    _atomic_write(JOBS / f"{job['id']}.json", job)
   175	    return job
   176	
   177	
   178	def load_job(jid: str) -> dict:
   179	    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
   180	        raise ValueError("invalid job id")
   181	    path = JOBS / f"{jid}.json"
   182	    if not path.is_file():
   183	        raise FileNotFoundError(jid)
   184	    return json.loads(path.read_text(encoding="utf-8"))
   185	
   186	
   187	def list_jobs() -> list[dict]:
   188	    out = []
   189	    for path in sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
   190	        try:
   191	            out.append(json.loads(path.read_text(encoding="utf-8")))
   192	        except (OSError, ValueError):
   193	            continue
   194	    return out

--- config.py ---
     1	"""設定與 Provider 註冊表（金鑰只從 .env 讀，對外一律遮蔽）。"""
     2	
     3	from __future__ import annotations
     4	
     5	import json
     6	import os
     7	import time
     8	from pathlib import Path
     9	
    10	ROOT = Path(__file__).resolve().parents[1]
    11	ENV_PATH = ROOT / ".env"
    12	DATA = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()  # E2E 隔離 server 以 REACH_DATA_DIR 指定獨立 data 目錄
    13	PROJECTS = DATA / "projects"
    14	JOBS = DATA / "jobs"
    15	MEDIA = DATA / "media"
    16	for p in (DATA, PROJECTS, JOBS, MEDIA):
    17	    p.mkdir(parents=True, exist_ok=True)
    18	
    19	
    20	def load_env() -> None:
    21	    if ENV_PATH.is_file():
    22	        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
    23	            line = line.strip()
    24	            if not line or line.startswith("#") or "=" not in line:
    25	                continue
    26	            k, v = line.split("=", 1)
    27	            os.environ.setdefault(k.strip(), v.strip())
    28	
    29	
    30	load_env()
    31	
    32	
    33	def env(key: str, default: str = "") -> str:
    34	    return os.environ.get(key, default).strip()
    35	
    36	
    37	def mask(secret: str, tail: int = 6) -> str:
    38	    if not secret:
    39	        return "(未設定)"
    40	    if len(secret) <= tail + 8:
    41	        return "•" * max(0, len(secret) - 4) + secret[-4:]
    42	    return f"{secret[:6]}…{secret[-tail:]}"
    43	
    44	
    45	# 實測結果（2026-11-21）標記在每個模型的 status：
    46	#   ok        = 真實呼叫成功
    47	#   quota     = 認證/路由正常，但方案用量上限
    48	#   untested  = 尚未打通（需 endpoint id 或正確路由）
    49	PROVIDERS: dict[str, dict] = {
    50	    "aliyun": {
    51	        "scope": "cloud",
    52	        "name": "阿里雲 MaaS（token-plan 閘道）",
    53	        "base_url": env("ALIYUN_BASE_URL", "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"),
    54	        "base_env": "ALIYUN_BASE_URL",
    55	        "extra": {"anthropic": env("ALIYUN_ANTHROPIC_URL")},
    56	        "kind": "openai-compatible",
    57	        "key_env": "ALIYUN_API_KEY",
    58	        "models": [
    59	            {"id": "qwen3.7-plus", "kind": "text", "status": "ok", "note": "實測回覆正常"},
    60	            {"id": "glm-5.2", "kind": "text", "status": "ok", "note": "實測回覆 READY"},
    61	            {"id": "qwen3.6-flash", "kind": "text", "status": "ok", "note": "快速寫稿"},
    62	            {"id": "qwen3.8-max", "kind": "text", "status": "untested", "note": "未實測"},
    63	            {"id": "wan2.7-image", "kind": "image", "status": "untested", "note": "閘道 /images/generations 回 url error，路由待確認"},
    64	            {"id": "wan3.0-video", "kind": "video", "status": "untested", "note": "閘道 video 路由待確認"},
    65	            {"id": "qwen-audio-3.0-tts-plus", "kind": "tts", "status": "untested", "note": "TTS 路由待確認"},
    66	            {"id": "qwen-image-3.0-pro", "kind": "image", "status": "untested", "note": "未實測"},
    67	        ],
    68	    },
    69	    "minimax": {
    70	        "scope": "cloud",
    71	        "name": "MiniMax（中國站）",
    72	        "base_url": env("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1"),
    73	        "base_env": "MINIMAX_BASE_URL",
    74	        "kind": "minimax",
    75	        "key_env": "MINIMAX_API_KEY",
    76	        "models": [
    77	            {"id": "MiniMax-M2.5", "kind": "text", "status": "ok", "note": "實測 status_code=0"},
    78	            {"id": "image-01", "kind": "image", "status": "ok", "note": "實測 200，回 data[].url"},
    79	            {"id": "image-01-live", "kind": "image", "status": "ok"},
    80	            {"id": "speech-2.5-hd-preview", "kind": "tts", "status": "ok", "note": "實測回傳 27KB mp3"},
    81	            {"id": "MiniMax-H3", "kind": "video", "status": "ok", "note": "v2 介面；5s 768P 約 91 秒、含音軌、支援首尾影格"},
    82	            {"id": "MiniMax-H3-Highspeed", "kind": "video", "status": "untested"},
    83	            {"id": "MiniMax-Hailuo-02", "kind": "video", "status": "ok", "note": "v1 介面；6/10 秒，無音軌"},
    84	            {"id": "music-1.5", "kind": "music", "status": "untested"},
    85	        ],
    86	    },
    87	    "local-wan": {
    88	        "scope": "local",
    89	        "name": "地端 Wan2.2（192.168.0.219）",
    90	        "base_url": env("REACH_WAN_BASE", "http://192.168.0.219:35331"),
    91	        "base_env": "REACH_WAN_BASE",
    92	        "kind": "local-wan",
    93	        "key_env": "REACH_WAN_KEY",
    94	        "catalog_note": "Wan2.2 TI2V-5B / 24fps / 20 steps / lazy load；同步生成（5s 約 2–4 分鐘）。需 GPU 空閒。",
    95	        "models": [
    96	            {"id": "wan2.2-ti2v-5b", "kind": "video", "status": "untested", "note": "服務未啟動；需先釋放 GPU（Strata 佔 16.3 GB）"},
    97	        ],
    98	    },
    99	    "local-ltx": {
   100	        "scope": "local",
   101	        "name": "地端 LTXV 2B（192.168.0.219）",
   102	        "base_url": env("REACH_LTX_BASE", "http://192.168.0.219:35332"),
   103	        "base_env": "REACH_LTX_BASE",
   104	        "kind": "local-ltx",
   105	        "key_env": "REACH_LTX_KEY",
   106	        "catalog_note": "LTXV 2B（diffusers）/ 24fps / 704x400 / lazy load；3 秒約 1–3 分鐘。需 GPU 空閒。",
   107	        "models": [
   108	            {"id": "ltxv-2b-0.9.x", "kind": "video", "status": "untested", "note": "服務部署中；參數量約為 Wan2.2 5B 的 2/5"},
   109	        ],
   110	    },
   111	    "local-bluemagpie": {
   112	        "scope": "local",
   113	        "name": "地端 BlueMagpie TTS（192.168.0.219）",
   114	        "base_url": env("REACH_BM_BASE", "http://192.168.0.219:35333"),
   115	        "base_env": "REACH_BM_BASE",
   116	        "kind": "local-bluemagpie",
   117	        "key_env": "REACH_BM_KEY",
   118	        "catalog_note": "OpenFormosa 台灣華語 TTS / 48kHz / 語者 hung_yi_lee・female_voice；一句幾秒（GPU）。需 GPU 空閒。",
   119	        "models": [
   120	            {"id": "bluemagpie-48k", "kind": "tts", "status": "untested", "note": "台灣華語＋中英混合；免逐字稿聲音複製架構中"},
   121	        ],
   122	    },
   123	    "local-comfy": {
   124	        "scope": "local",
   125	        "name": "ComfyUI（Colab 隧道／地端）",
   126	        "base_url": env("COMFYUI_BASE_URL", "http://192.168.0.240:8188"),
   127	        "base_env": "COMFYUI_BASE_URL",
   128	        "kind": "comfyui",
   129	        "key_env": "COMFYUI_API_KEY",
   130	        "key_optional": True,
   131	        "catalog_note": "RTX PRO 6000 96GB；模型＝workflows/comfyui/*.json（用 scripts/comfy_import.py 匯入）。",
   132	        "models": [],
   133	    },
   134	    "libtv": {
   135	        "scope": "cloud",
   136	        "name": "LibTV（哩布哩布雲端）",
   137	        "base_url": env("LIBTV_MCP_URL", "https://mcp.liblib.tv/mcp"),
   138	        "base_env": "LIBTV_MCP_URL",
   139	        "kind": "libtv",
   140	        "key_env": "LIBTV_ACCESS_TOKEN",
   141	        "catalog_note": "走 MCP streamable HTTP（OAuth 取 token）；Seedream 5.0 Pro 生圖、Seedance 2.5 生片（會員模型）。後端串接：架構中。",
   142	        "models": [
   143	            {"id": "seedream-5.0-pro", "kind": "image", "status": "untested", "note": "經 MCP generate_image；工具名稱以 live schema 為準"},
   144	            {"id": "star-video2.5", "kind": "video", "status": "quota", "note": "實測 COMMERCIAL_BLOCKED: member_only_model（需會員）"},
   145	        ],
   146	    },
   147	    "volcano-plan": {
   148	        "scope": "cloud",
   149	        "name": "火山方舟 Agent Plan",
   150	        "base_url": env("VOLC_PLAN_BASE_URL", "https://ark.cn-beijing.volces.com/api/plan/v3"),
   151	        "base_env": "VOLC_PLAN_BASE_URL",
   152	        "kind": "ark-plan",
   153	        "key_env": "VOLC_PLAN_API_KEY",
   154	        "catalog_note": "專屬 base（/api/plan/v3）與專屬 key；影片模型僅 Large/Max 套餐可用。",
   155	        "models": [
   156	            {"id": "doubao-seedream-5.5", "kind": "image", "status": "ok", "note": "實測 200，回圖片 URL"},
   157	            {"id": "doubao-seedream-5-0-pro", "kind": "image", "status": "untested"},
   158	            {"id": "doubao-seedream-5.0-flash", "kind": "image", "status": "untested"},
   159	            {"id": "doubao-seedance-2.5", "kind": "video", "status": "quota", "note": "UnsupportedModel：影片需 Large(¥500/月)/Max 套餐"},
   160	            {"id": "doubao-seedance-2.5-flash", "kind": "video", "status": "quota", "note": "同上"},
   161	            {"id": "doubao-seedance-2.0", "kind": "video", "status": "quota", "note": "同上"},
   162	            {"id": "doubao-seed-2.1-pro", "kind": "text", "status": "ok", "note": "實測 200（plan 端點，帳號 ark-6332…）；一般 ark 同名需開通"},
   163	        ],
   164	    },
   165	    "volcano": {
   166	        "scope": "cloud",
   167	        "name": "火山方舟 Ark",
   168	        "base_url": env("VOLC_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
   169	        "base_env": "VOLC_BASE_URL",
   170	        "kind": "ark",
   171	        "key_env": "VOLC_API_KEY",
   172	        "catalog_note": "/api/v3/models 回傳 55 個可存取模型；未開通者呼叫回 ModelNotOpen。",
   173	        "models": [
   174	            {"id": "doubao-seedream-5-5-261028", "kind": "image", "status": "ok", "note": "實測 200，回 1024x1024 PNG（1.6 MB）"},
   175	            {"id": "doubao-seedream-5-0-flash-260915", "kind": "image", "status": "untested"},
   176	            {"id": "doubao-seedream-5-0-pro-260628", "kind": "image", "status": "untested"},
   177	            {"id": "doubao-seedream-4-5-251128", "kind": "image", "status": "untested"},
   178	            {"id": "doubao-seedance-2-5-flash-261115", "kind": "video", "status": "quota", "note": "ModelNotOpen：需在方舟控制台開通"},
   179	            {"id": "doubao-seedance-2-5-260628", "kind": "video", "status": "quota", "note": "ModelNotOpen：需開通"},
   180	            {"id": "doubao-seedance-2-0-mini-260615", "kind": "video", "status": "quota", "note": "ModelNotOpen：需開通"},
   181	            {"id": "doubao-seed-2-1-pro-260915", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通"},
   182	            {"id": "deepseek-v4-pro-ga-260813", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通"},
   183	            {"id": "glm-5-3-flash-260828", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通"},
   184	        ],
   185	    },
   186	}
   187	
   188	# ---- 自訂 Provider（使用者安裝時自行填網址＋金鑰；存 data/providers.json）----
   189	
   190	CUSTOM_PATH = DATA / "providers.json"
   191	
   192	
   193	def _load_custom() -> list[dict]:
   194	    if not CUSTOM_PATH.is_file():
   195	        return []
   196	    try:
   197	        items = json.loads(CUSTOM_PATH.read_text(encoding="utf-8"))
   198	        return items if isinstance(items, list) else []
   199	    except (OSError, ValueError):
   200	        return []
   201	
   202	
   203	def _save_custom(items: list[dict]) -> None:
   204	    CUSTOM_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
   205	
   206	
   207	def register_custom(it: dict) -> str:
   208	    """把自訂 entry 併入 PROVIDERS（就地更新，import 時與新增時共用）。"""
   209	    pid = f"custom-{it['id']}"
   210	    PROVIDERS[pid] = {
   211	        "scope": it.get("scope", "cloud"),
   212	        "name": it.get("name", f"自訂 {it['id']}"),
   213	        "base_url": it.get("base_url", ""),
   214	        "kind": "openai-compatible",
   215	        "key_env": f"REACH_CUSTOM_{it['id'].upper().replace('-', '_')}_KEY",
   216	        "custom": True,
   217	        "note": it.get("note", ""),
   218	        "models": it.get("models", []),
   219	    }
   220	    return pid
   221	
   222	
   223	for _it in _load_custom():
   224	    register_custom(_it)
   225	
   226	
   227	def add_custom_entry(name: str, base_url: str, scope: str, models: list[dict], cid: str = "", note: str = "") -> str:
   228	    """新增自訂 Provider（網址存 json，金鑰另由 set_provider_config 寫 .env）。"""
   229	    import uuid as _uuid
   230	
   231	    cid = cid or _uuid.uuid4().hex[:8]
   232	    _save_custom([*[_x for _x in _load_custom() if _x["id"] != cid],
   233	                  {"id": cid, "name": name, "base_url": base_url, "scope": scope, "note": note, "models": models}])
   234	    return register_custom({"id": cid, "name": name, "base_url": base_url, "scope": scope, "note": note, "models": models})
   235	
   236	
   237	def delete_custom_entry(provider_id: str) -> None:
   238	    """刪除自訂 Provider；routing.json 指向它的步驟會由 load_routing 自動回落預設。"""
   239	    if not provider_id.startswith("custom-") or provider_id not in PROVIDERS:
   240	        raise ValueError("只能刪除自訂 Provider")
   241	    PROVIDERS.pop(provider_id, None)
   242	    _save_custom([x for x in _load_custom() if f"custom-{x['id']}" != provider_id])
   243	
   244	DEFAULT_TEXT = {"provider": "aliyun", "model": "qwen3.7-plus"}
   245	DEFAULT_IMAGE = {"provider": "volcano-plan", "model": "doubao-seedream-5.5"}
   246	DEFAULT_VIDEO = {"provider": "minimax", "model": env("MINIMAX_VIDEO_MODEL") or "MiniMax-H3"}
   247	DEFAULT_TTS = {"provider": "minimax", "model": "speech-2.5-hd-preview", "voice": "male-qn-qingse"}
   248	
   249	# 製作流程步驟 → 需要的模型類型與預設模型
   250	STEPS: list[dict] = [
   251	    {"id": "script", "label": "劇本／分鏡", "kind": "text", "default": DEFAULT_TEXT},
   252	    {"id": "character", "label": "角色設定圖", "kind": "image", "default": DEFAULT_IMAGE},
   253	    {"id": "keyframe", "label": "分鏡關鍵影格", "kind": "image",
   254	     "default": {"provider": "volcano", "model": "doubao-seedream-5-5-261028"}},
   255	    {"id": "video", "label": "影片生成", "kind": "video", "default": DEFAULT_VIDEO},
   256	    {"id": "tts", "label": "旁白配音", "kind": "tts", "default": DEFAULT_TTS},
   257	]
   258	STEP_MAP = {s["id"]: s for s in STEPS}
   259	ROUTING_PATH = DATA / "routing.json"
   260	HIDDEN_PATH = DATA / "hidden_providers.json"
   261	
   262	
   263	def _load_hidden() -> list[str]:
   264	    """被使用者刪除的內建 Provider id 清單（啟動時從 PROVIDERS 移除）。"""
   265	    if not HIDDEN_PATH.is_file():
   266	        return []
   267	    try:
   268	        items = json.loads(HIDDEN_PATH.read_text(encoding="utf-8"))
   269	        return [x for x in items if isinstance(x, str)] if isinstance(items, list) else []
   270	    except (OSError, ValueError):
   271	        return []
   272	
   273	
   274	def _save_hidden(items: list[str]) -> None:
   275	    HIDDEN_PATH.write_text(json.dumps(sorted(set(items))), encoding="utf-8")
   276	
   277	
   278	def delete_provider(provider_id: str) -> None:
   279	    """刪除供應商：自訂→移除 entry；內建→記入 hidden 清單（啟動時跳過）。
   280	    routing 指向它的步驟由 load_routing 自動回落（預設被刪則改用第一個可用廠商）。"""
   281	    if provider_id not in PROVIDERS:
   282	        raise ValueError("Provider 不存在")
   283	    if provider_id.startswith("custom-"):
   284	        delete_custom_entry(provider_id)
   285	        return
   286	    PROVIDERS.pop(provider_id, None)
   287	    _save_hidden([*_load_hidden(), provider_id])
   288	
   289	
   290	for _pid in _load_hidden():
   291	    PROVIDERS.pop(_pid, None)
   292	
   293	
   294	# ---- 生成結果回寫模型狀態（data/model_status.json；重啟後由 apply_status 還原）----
   295	
   296	STATUS_PATH = DATA / "model_status.json"
   297	
   298	
   299	def _load_status() -> dict:
   300	    if not STATUS_PATH.is_file():
   301	        return {}
   302	    try:
   303	        d = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
   304	        return d if isinstance(d, dict) else {}
   305	    except (OSError, ValueError):
   306	        return {}
   307	
   308	
   309	def _save_status(d: dict) -> None:
   310	    STATUS_PATH.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
   311	
   312	
   313	def mark_model(provider_id: str, model_id: str, status: str, note: str = "") -> None:
   314	    """實際生成後回寫模型狀態（ok＝實測成功；quota＝額度上限）。"""
   315	    if provider_id in PROVIDERS and model_id:
   316	        for m in PROVIDERS[provider_id]["models"]:
   317	            if m.get("id") == model_id:
   318	                m["status"] = status
   319	                m["note"] = note or ("實際生成成功" if status == "ok" else m.get("note", ""))
   320	                break
   321	    d = _load_status()
   322	    rec: dict = {"status": status}
   323	    if note:
   324	        rec["note"] = note
   325	    d[f"{provider_id}/{model_id}"] = rec
   326	    _save_status(d)
   327	
   328	
   329	def apply_status() -> None:
   330	    """啟動時把持久化的生成實測結果套回 PROVIDERS。"""
   331	    d = _load_status()
   332	    for pid, pp in PROVIDERS.items():
   333	        for m in pp["models"]:
   334	            rec = d.get(f"{pid}/{m['id']}")
   335	            if rec and rec.get("status") in ("ok", "quota"):
   336	                m["status"] = rec["status"]
   337	                if rec.get("note"):
   338	                    m["note"] = rec["note"]
   339	
   340	
   341	apply_status()
   342	
   343	
   344	def refresh_comfy() -> None:
   345	    """ComfyUI 的「模型」= 內建預設（240 檔案齊全才出現）＋ workflows/comfyui/*.json。"""
   346	    from . import comfyui
   347	
   348	    PROVIDERS["local-comfy"]["models"] = comfyui.models_for_config()
   349	
   350	
   351	def find_model(provider_id: str, model_id: str) -> dict | None:
   352	    if provider_id == "local-comfy":
   353	        refresh_comfy()
   354	    p = PROVIDERS.get(provider_id)
   355	    if not p:
   356	        return None
   357	    return next((m for m in p["models"] if m["id"] == model_id), None)
   358	
   359	
   360	def valid_choice(step: str, provider_id: str, model_id: str) -> bool:
   361	    s = STEP_MAP.get(step)
   362	    m = find_model(provider_id, model_id)
   363	    return bool(s and m and m["kind"] == s["kind"] and m.get("status") != "license")
   364	
   365	
   366	def load_routing() -> dict:
   367	    """全域：每個步驟目前使用的 provider/model（存在 data/routing.json）。"""
   368	    saved: dict = {}
   369	    if ROUTING_PATH.is_file():
   370	        try:
   371	            saved = json.loads(ROUTING_PATH.read_text(encoding="utf-8"))
   372	        except (OSError, ValueError):
   373	            saved = {}
   374	    out = {}
   375	    for s in STEPS:
   376	        c = saved.get(s["id"]) or {}
   377	        if valid_choice(s["id"], c.get("provider", ""), c.get("model", "")):
   378	            out[s["id"]] = {"provider": c["provider"], "model": c["model"]}
   379	            continue
   380	        d = s["default"]
   381	        if d["provider"] in PROVIDERS and valid_choice(s["id"], d["provider"], d["model"]):
   382	            out[s["id"]] = {"provider": d["provider"], "model": d["model"]}
   383	            continue
   384	        # 預設供應商被刪除：改用第一個有此步驟類型模型的廠商
   385	        fb = next((pid for pid, pp in PROVIDERS.items()
   386	                   if any(m["kind"] == s["kind"] and m.get("status") != "license" for m in pp["models"])), "")
   387	        fm = next((m["id"] for m in PROVIDERS[fb]["models"] if m["kind"] == s["kind"]), "") if fb else ""
   388	        out[s["id"]] = {"provider": fb, "model": fm}
   389	    return out
   390	
   391	
   392	def save_routing(step: str, provider_id: str, model_id: str) -> dict:
   393	    if not valid_choice(step, provider_id, model_id):
   394	        raise ValueError("模型類型與步驟不符或不可用")
   395	    routing = load_routing()
   396	    routing[step] = {"provider": provider_id, "model": model_id}
   397	    ROUTING_PATH.write_text(json.dumps(routing, ensure_ascii=False, indent=2), encoding="utf-8")
   398	    return routing
   399	
   400	
   401	def resolve(step: str, plan: dict | None = None, body: dict | None = None) -> tuple[str, str]:
   402	    """優先序：請求參數 > 專案設定 > 全域設定 > 內建預設。"""
   403	    body = body or {}
   404	    if body.get("provider") and body.get("model"):
   405	        return body["provider"], body["model"]
   406	    override = ((plan or {}).get("models") or {}).get(step) or {}
   407	    if valid_choice(step, override.get("provider", ""), override.get("model", "")):
   408	        return override["provider"], override["model"]
   409	    r = load_routing()[step]
   410	    return r["provider"], r["model"]
   411	
   412	
   413	def _write_env(key: str, value: str) -> None:
   414	    """單一鍵寫回本機 .env（存在覆寫，不存在附加）。"""
   415	    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.is_file() else []
   416	    for i, line in enumerate(lines):
   417	        if line.split("=", 1)[0].strip() == key:
   418	            lines[i] = f"{key}={value}"
   419	            break
   420	    else:
   421	        lines.append(f"{key}={value}")
   422	    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
   423	
   424	
   425	def set_provider_config(provider_id: str, base_url: str = "", api_key: str = "") -> dict:
   426	    """Provider 網址與金鑰寫回本機 .env（雲端、地端皆可），並即時生效。
   427	
   428	    base_url 留空＝不更換網址；api_key 留空＝不更換金鑰。
   429	    """
   430	    import re as _re
   431	
   432	    p = PROVIDERS.get(provider_id) or {}
   433	    base_key = p.get("base_env")
   434	    key_key = p.get("key_env")
   435	    if not base_key and not key_key:
   436	        raise ValueError("此 Provider 不可修改")
   437	    out = {}
   438	    if p.get("custom") and base_url.strip():
   439	        # 自訂 Provider 網址存在 providers.json（金鑰仍在 .env）
   440	        cid = provider_id[len("custom-"):]
   441	        items = _load_custom()
   442	        for x in items:
   443	            if x["id"] == cid:
   444	                x["base_url"] = base_url.strip().rstrip("/")
   445	                p["base_url"] = x["base_url"]
   446	                out["base_url"] = x["base_url"]
   447	                break
   448	        _save_custom(items)
   449	    if base_key and base_url.strip():
   450	        url = base_url.strip().rstrip("/")
   451	        if not _re.match(r"^https?://[\w.\-]+(:\d{1,5})?(/[\w./\-]*)?$", url):
   452	            raise ValueError("網址格式錯誤，例：http://192.168.0.240:8188")
   453	        _write_env(base_key, url)
   454	        os.environ[base_key] = url
   455	        p["base_url"] = url
   456	        out["base_url"] = url
   457	    if key_key and api_key.strip():
   458	        key = api_key.strip()
   459	        _write_env(key_key, key)
   460	        os.environ[key_key] = key
   461	        out["key_mask"] = mask(key)
   462	    return out
   463	
   464	
   465	def key_for(provider_id: str) -> str:
   466	    return env(PROVIDERS[provider_id]["key_env"])
   467	
   468	
   469	def public_config() -> dict:
   470	    refresh_comfy()
   471	    out = []
   472	    for pid, p in PROVIDERS.items():
   473	        key = key_for(pid)
   474	        out.append(
   475	            {
   476	                "id": pid,
   477	                "name": p["name"],
   478	                "base_url": p["base_url"],
   479	                "editable": bool(p.get("base_env")) or bool(p.get("custom")),
   480	                "custom": bool(p.get("custom")),
   481	                "key_editable": bool(p.get("key_env")),
   482	                "extra": p.get("extra", {}),
   483	                "kind": p["kind"],
   484	                "scope": p.get("scope", "cloud"),
   485	                "note": p.get("note", ""),
   486	                "key_state": "configured" if key else ("optional" if p.get("key_optional") else "missing"),
   487	                "key_mask": mask(key),
   488	                "models": p["models"],
   489	            }
   490	        )
   491	    return {
   492	        "providers": out,
   493	        "defaults": {"text": DEFAULT_TEXT, "image": DEFAULT_IMAGE, "video": DEFAULT_VIDEO, "tts": DEFAULT_TTS},
   494	        "steps": [{k: s[k] for k in ("id", "label", "kind")} for s in STEPS],
   495	        "routing": load_routing(),
   496	        "verified_at": "2026-11-21",
   497	        "checked_seconds_ago": 0,
   498	        "server_time": time.strftime("%Y-%m-%d %H:%M:%S"),
   499	    }

--- app structure ---
23:from reach_video import pipeline, providers, voices
27:    list_jobs,
29:    load_job,
32:    project_lock,
33:    save_job,
34:    save_project,
41:app = Flask(__name__)
47:iam_http.init_app(app)  # Default-deny gate：未登入一律拒絕（allowlist 除外）
50:@app.context_processor
51:def _asset_helper():
68:@app.get("/download/blender")
69:def download_blender():
79:@app.get("/download/skill/<slug>")
80:def download_skill(slug: str):
98:@app.get("/")
99:def page_home():
103:@app.get("/studio")
104:def page_studio():
108:@app.get("/assets")
109:def page_assets():
113:@app.get("/canvas")
114:def page_canvas():
118:@app.get("/workbench")
119:def page_workbench():
123:@app.get("/director")
124:def page_director():
128:@app.get("/plugins")
129:def page_plugins():
133:@app.get("/plugins/blender")
134:def page_plugins_blender():
138:@app.get("/plugins/each-cli")
139:def page_plugins_each_cli():
144:@app.get("/plugin")
145:def page_plugin():
155:@app.get("/libtv")
156:def page_libtv():
160:@app.get("/api-page")
161:def page_api():
165:@app.get("/docs/")
166:@app.get("/docs")
167:def page_docs():
171:@app.get("/skills/")
172:@app.get("/skills")
173:def page_skills():
177:def _skill_dirs() -> dict[str, dict]:
196:@app.get("/api/skills")
197:def api_skills_list():
244:@app.get("/api/skills/<slug>")
245:def api_skill_detail(slug: str):
265:@app.get("/api/skills/<slug>/<name>")
266:def api_skill_extra(slug: str, name: str):
289:@app.get("/api/skills/<slug>/cover")
290:def api_skill_cover(slug: str):
302:@app.get("/api/config")
303:def api_config():
307:@app.post("/api/providers")
308:def api_providers_add():
320:@app.delete("/api/providers/<pid>")
321:def api_providers_delete(pid: str):
332:@app.get("/api/routing")
333:def api_routing_get():
337:@app.put("/api/routing")
338:def api_routing_put():
347:@app.put("/api/projects/<pid>/models")
348:def api_project_models(pid: str):
363:    save_project(plan)
367:@app.put("/api/config/local")
368:def api_config_local():
382:@app.get("/api/comfy/models")
383:def api_comfy_models():
390:@app.post("/api/comfy/workflows")
391:def api_comfy_import():
414:# --------------------------------------------------------------------- voices
415:@app.get("/api/voices")
416:def api_voices():
417:    data = voices.catalog(refresh=request.args.get("refresh") == "1")
423:    resp = jsonify(**data, emotions=voices.EMOTIONS)
431:@app.post("/api/voices/clone")
432:def api_voice_clone():
440:        res = voices.clone(data, f.filename or "voice.mp3", str(request.form.get("voice_id") or "").strip(),
442:    except voices.VoiceError as exc:
447:@app.get("/api/projects/<pid>/voices")
448:def api_project_voices(pid: str):
453:    return jsonify(roles=voices.roles(plan))
456:@app.put("/api/projects/<pid>/voices")
457:def api_project_voices_put(pid: str):
463:    roles = [r for r in (voices.clean_role(x) for x in (body.get("roles") or [])[:30] if isinstance(x, dict)) if r]
468:    plan["voices"] = {"roles": uniq}
469:    save_project(plan)
473:@app.post("/api/projects/<pid>/voices/preview")
474:def api_project_voice_preview(pid: str):
480:    role = voices.clean_role(body.get("role") or {}) or voices.clean_role({"id": "narrator"})
492:{"roles":[{"id":"英文小寫id","name":"中文角色名","desc":"年齡性別個性","voice_id":"從音色清單挑","speed":1.0,"emotion":"","reason":"為何選這個音色"}],
496:2. voice_id 只能從【音色清單】中挑；標記「鎖定」的角色維持原音色不要改。
502:@app.post("/api/projects/<pid>/canvas/<nid>/audio-plan")
503:def api_audio_plan(pid: str, nid: str):
525:    cat = voices.catalog()
528:    current = voices.roles(plan)
531:            f"【鎖定角色】{json.dumps([{k: r[k] for k in ('id', 'name', 'voice_id')} for r in locked], ensure_ascii=False)}\n\n"
543:        r = voices.clean_role(x if isinstance(x, dict) else {})
549:        if r["voice_id"] not in valid_ids and cat["source"] == "api":
550:            r["voice_id"] = (old or {}).get("voice_id") or voices.DEFAULT_ROLE["voice_id"]
553:        roles["narrator"] = voices.roles({})[0]
554:    plan["voices"] = {"roles": list(roles.values())}
566:    save_project(plan)
567:    return jsonify(roles=plan["voices"]["roles"], node=node)
570:@app.post("/api/config/test")
571:def api_config_test():
580:@app.get("/api/projects")
581:def api_projects():
582:    return jsonify(projects=list_projects(), jobs=list_jobs())
585:@app.post("/api/projects")
586:def api_project_create():
614:    save_project(plan)
618:@app.get("/api/projects/<pid>")
619:def api_project_get(pid: str):
627:@app.patch("/api/projects/<pid>/shots/<sid>")
628:def api_shot_update(pid: str, sid: str):
652:    save_project(plan)
656:def _save_generated_image(pid: str, data: bytes, url: str, prefix: str) -> str:
662:def _image_bytes(provider: str, model: str, prompt: str) -> tuple[bytes, str]:
674:@app.post("/api/projects/<pid>/characters")
675:def api_character_add(pid: str):
703:    save_project(plan)
707:@app.post("/api/projects/<pid>/characters/<cid>/approve")
708:def api_character_approve(pid: str, cid: str):
716:            save_project(plan)
721:@app.post("/api/projects/<pid>/characters/<cid>/regenerate")
722:def api_character_regenerate(pid: str, cid: str):
742:    save_project(plan)
746:@app.post("/api/projects/<pid>/script/expand")
747:def api_script_expand(pid: str):
796:            "image": None, "video": None, "video_job": None, "video_provider": resolve("video", plan)[0],
802:    save_project(plan)
806:@app.post("/api/projects/<pid>/script")
807:def api_project_script(pid: str):
848:                    "video_job": None,
853:        save_project(plan)
860:def _ext_from_bytes(data: bytes, url: str = "") -> str:
871:@app.post("/api/projects/<pid>/shots/<sid>/image")
872:def api_shot_image(pid: str, sid: str):
952:    save_project(plan)
956:def _local_wan_worker(job: dict, plan_id: str, sid: str, prompt: str, duration: int, ratio: str, provider: str, steps: int | None = None) -> None:
957:    """地端服務是同步端點（數分鐘），用背景執行緒跑並更新 job/shot。"""
979:        job.update(state="succeeded", video=name, video_url=f"/media/{plan_id}/{name}", meta=result.get("meta"))
985:            save_project(plan)
986:    except Exception as exc:  # noqa: BLE001 — 任何失敗都要落成 job.error
987:        job.update(state="error", message=str(exc)[:300])
988:    save_job(job)
991:@app.post("/api/projects/<pid>/shots/<sid>/video")
992:def api_shot_video(pid: str, sid: str):
1019:        job = {
1033:        save_job(job)
1034:        shot["video_job"] = job["id"]
1036:        save_project(plan)
1039:            args=(job, pid, sid, prompt, duration, plan.get("ratio", "16:9"), provider, steps),
1042:        return jsonify(job=job)
1077:    job = {
1090:    save_job(job)
1091:    shot["video_job"] = job["id"]
1093:    save_project(plan)
1094:    return jsonify(job=job)
1097:@app.get("/api/jobs/<jid>")
1098:def api_job_status(jid: str):
1100:        job = load_job(jid)
1103:    if job.get("provider") in ("local-wan", "local-ltx"):
1104:        # 背景執行緒直接更新 job 檔；不需要向 Provider 輪詢
1105:        return jsonify(job=job)
1107:        state = providers.video_poll(job["provider"], job["task_id"], job.get("model"))
1109:        job["state"] = "error"
1110:        job["message"] = str(exc)[:300]
1111:        save_job(job)
1112:        if job.get("node_id"):
1113:            _canvas_job_finish(job)
1114:        return jsonify(job=job)
1119:            job.update(state="error", message="模型回報成功但沒有 URL")
1120:            save_job(job)
1121:            if job.get("node_id"):
1122:                _canvas_job_finish(job)
1123:            return jsonify(job=job)
1127:            job.update(state="error", message=str(exc)[:300])
1128:            save_job(job)
1129:            if job.get("node_id"):
1130:                _canvas_job_finish(job)
1131:            return jsonify(job=job)
1133:        name = f"{job['shot_id']}-{uuid.uuid4().hex[:6]}{vext}"
1134:        (media_dir(job["project_id"]) / name).write_bytes(data)
1135:        job.update(state="succeeded", video=name, video_url=f"/media/{job['project_id']}/{name}")
1137:            plan = load_project(job["project_id"])
1138:            shot = next((s for s in plan["shots"] if s["id"] == job["shot_id"]), None)
1143:                    "provider": job["provider"],
1144:                    "model": job.get("model"),
1145:                    "task_id": job.get("task_id"),
1146:                    "requested_seconds": job.get("duration"),
1153:                    "size_bytes": (media_dir(job["project_id"]) / name).stat().st_size,
1155:                save_project(plan)
1159:        job["state"] = state["state"]
1161:            job["message"] = str(state["message"])[:300]
1162:    save_job(job)
1163:    if job.get("node_id"):
1164:        _canvas_job_finish(job)
1165:    return jsonify(job=job)
1168:@app.post("/api/projects/<pid>/tts")
1169:def api_project_tts(pid: str):
1171:    voice = body.get("voice", "male-qn-qingse")
1182:        audio = providers.tts(provider, model, text[:2000], voice)
1188:    save_project(plan)
1192:@app.post("/api/projects/<pid>/narration")
1193:def api_project_narration(pid: str):
1200:    save_project(plan)
1208:@app.post("/api/projects/<pid>/uploads")
1209:def api_upload(pid: str):
1231:@app.get("/api/projects/<pid>/uploads")
1232:def api_uploads_list(pid: str):
1248:@app.get("/api/assets")
1249:def api_assets():
1280:def _clean_params(kind: str, params: dict) -> dict:
1281:    out = {k: params[k] for k in ("ratio", "duration", "resolution", "voice") if k in params}
1312:def _ffbin(name: str) -> str | None:
1324:def _ffprobe(path: Path) -> tuple[float, bool, tuple[int, int]]:
1339:def _compose_clips(canvas: dict, node: dict) -> list[dict]:
1357:def _compose_run(pid: str, canvas: dict, node: dict) -> dict:
1416:        cast = voices.role_map(load_project(pid))
1422:                role = cast.get(ln["role"]) or cast.get("narrator") or voices.clean_role({"id": "narrator"})
1450:def _tts_cached(pid: str, provider: str, model: str, text: str, role: dict) -> str:
1454:    key = json.dumps([provider, model, text, role.get("voice_id"), role.get("speed"), role.get("pitch"),
1459:        path.write_bytes(providers.tts(provider, model, text, role.get("voice_id") or "male-qn-qingse",
1465:def _default_canvas() -> dict:
1473:def _clean_canvas(raw: dict, old: dict) -> dict:
1474:    """只接受版面與設定；生成結果（output/status/job）以伺服器既有資料為準。"""
1493:            "message": prev.get("message"), "job_id": prev.get("job_id"),
1513:@app.get("/api/projects/<pid>/canvas")
1514:def api_canvas_get(pid: str):
1522:def _canvas_text_context(plan: dict) -> str:
1548:@app.put("/api/projects/<pid>/canvas")
1549:def api_canvas_put(pid: str):
1551:    with project_lock(pid):
1560:        save_project(plan)
1564:def _canvas_upstream(canvas: dict, nid: str) -> tuple[list[str], list[str]]:
1579:def _canvas_model(node: dict, plan: dict) -> tuple[str, str]:
1588:def _who() -> str:
1593:def _shot_version(shot: dict, kind: str, *, file: str, provider: str = "", model: str = "",
1596:                  source_job_id: str | None = None, source_asset_version_ids: list[str] | None = None) -> dict:
1605:        "source_job_id": source_job_id,
1618:def _find_shot(plan: dict, shot_id: str) -> dict | None:
1626:def _find_version(shot: dict, kind: str, *, generation_id: str = "", asset_version_id: str = "") -> dict | None:
1635:def _media_file_ok(pid: str, file: str) -> bool:
1651:def _media_scope_ok(pid: str, node: dict) -> bool:
1665:def _active_version(shot: dict, kind: str) -> dict | None:
1684:def _shot_image_version_ids(shot: dict) -> list[str]:
1690:def _canvas_image_source_ids(canvas: dict, nid: str, limit: int | None = None) -> list[str]:
1709:def _canvas_video_sources(canvas: dict, nid: str, mode: str = "t2v") -> list[str]:
1719:def _video_source_updated(shot: dict, video_version: dict) -> bool:
1738:def _track_diverged(old: dict, canvas: dict) -> None:
1752:def _data_uri(path: Path) -> str:
1760:@app.post("/api/projects/<pid>/canvas/run")
1761:def api_canvas_run(pid: str):
1762:    """執行單一節點：文字／圖片／配音同步完成；影片建立任務後用 /api/jobs/<id> 輪詢。
1764:    Provider 呼叫在鎖外執行；任何寫回（F01）都在 project_lock 內重讀節點後才 save，
1779:        with project_lock(pid):
1788:            save_project(p)
1797:        _p, n = commit(lambda n: n.update(output=out, status="done", message=None, job_id=None,
1815:               "source_job_id": None}
1817:        _p, n = commit(lambda n: n.update(output=output, status="done", message=None, job_id=None,
1853:            voice = params.get("voice") or "male-qn-qingse"
1854:            audio = providers.tts(provider, model, prompt[:2000], voice)
1858:                        params={"voice": voice})
1893:           "source_job_id": None}  # 先建 job 再回填 id（下方）
1894:    job = {"id": uuid.uuid4().hex[:12], "kind": "video", "provider": provider, "model": model,
1898:    gen["source_job_id"] = job["id"]
1899:    job["generation"] = gen
1900:    save_job(job)
1901:    _p, n = commit(lambda n: n.update(status="running", message=None, job_id=job["id"],
1903:    return jsonify(node=n, job=job)
1906:def _canvas_job_finish(job: dict) -> None:
1909:    stale-job 守衛（F06）：鎖內重讀，僅當節點目前的 job_id 與 generation_id 仍對應本 job 時才
1910:    寫回；舊 job 的 completion 只記入 job 檔，不覆蓋新成果。"""
1911:    pid = job["project_id"]
1912:    with project_lock(pid):
1917:        node = next((n for n in (plan.get("canvas") or {}).get("nodes") or [] if n["id"] == job.get("node_id")), None)
1920:        if node.get("job_id") != job.get("id"):
1921:            return  # 已非目前 job（新 job 已接手）→ 不寫回
1922:        if job.get("generation_id") and (node.get("ran") or {}).get("generation_id") != job["generation_id"]:
1924:        if job.get("state") == "succeeded":
1925:            gid = job.get("generation_id") or f"g_{uuid.uuid4().hex[:12]}"
1926:            node.update(status="done", message=None, job_id=None,
1927:                        output={"type": "video", "file": job["video"], "url": job["video_url"],
1929:                                "source_asset_version_ids": list(job.get("source_asset_version_ids") or []),
1930:                                "generation": job.get("generation")},
1931:                        ran={"provider": job.get("provider"), "model": job.get("model"),
1933:        elif job.get("state") in ("error", "failed"):
1934:            node.update(status="error", message=job.get("message"))
1937:        save_project(plan)
1940:def _activate_version(shot: dict, kind: str, version: dict) -> None:
1952:@app.post("/api/projects/<pid>/canvas/<nid>/adopt")
1953:def api_canvas_adopt(pid: str, nid: str):
1964:    with project_lock(pid):
1990:            save_project(plan)
2019:                source_node_id=nid, source_job_id=gen.get("source_job_id"),
2023:        save_project(plan)
2027:@app.post("/api/projects/<pid>/canvas/<nid>/bind")
2028:def api_canvas_bind(pid: str, nid: str):
2034:    with project_lock(pid):
2045:        save_project(plan)
2067:def _director_now() -> str:
2071:def _director_new_conversation(plan: dict, title: str = "") -> dict:
2085:def _director(plan: dict) -> dict:
2107:def _director_summary(conv: dict) -> dict:
2122:def _director_last_draft(conv: dict) -> dict:
2129:def _director_requested_shots(text: str) -> int | None:
2134:def _director_requested_duration(text: str) -> int | None:
2139:def _director_parse(reply: str, requested_shots: int | None = None, requested_duration: int | None = None) -> dict:
2159:def _director_settings(body: dict, state: dict) -> dict:
2178:def _skill_prompt(slug: str) -> str:
2192:def _canvas_brief(plan: dict) -> str:
2204:@app.get("/api/projects/<pid>/director")
2205:def api_director_get(pid: str):
2218:@app.post("/api/projects/<pid>/director")
2219:def api_director_create(pid: str):
2229:    save_project(plan)
2233:@app.get("/api/projects/<pid>/director/<conv_id>")
2234:def api_director_conv_get(pid: str, conv_id: str):
2245:@app.patch("/api/projects/<pid>/director/<conv_id>")
2246:def api_director_conv_patch(pid: str, conv_id: str):
2263:    save_project(plan)
2267:@app.delete("/api/projects/<pid>/director/<conv_id>")
2268:def api_director_conv_delete(pid: str, conv_id: str):
2280:    save_project(plan)
2284:@app.post("/api/projects/<pid>/director/<conv_id>/chat")
2285:def api_director_chat(pid: str, conv_id: str):
2344:    save_project(plan)
2348:@app.post("/api/projects/<pid>/director/<conv_id>/to-workbench")
2349:def api_director_to_workbench(pid: str, conv_id: str):
2395:    save_project(plan)
2425:def _wb(plan: dict) -> dict:
2432:def _wb_document(plan: dict, ss: dict, sid: str) -> dict:
2455:def _wb_summary(sid: str, ss: dict) -> dict:
2464:def _canvas_sources(plan: dict) -> list[dict]:
2469:def _ingested(plan: dict, doc_id: str, revision: int, target_pid: str) -> dict | None:
2478:def _record_source(plan: dict, *, source_pid: str, sid: str, doc: dict, target_pid: str, node_ids: list[str], content_hash: str = "") -> None:
2491:def _empty_canvas() -> dict:
2495:def _wb_rev(ss: dict) -> int:
2499:def _wb_conflict(sid: str, ss: dict, body: dict):
2509:def _wb_blocks(text: str) -> dict:
2521:def _wb_json(raw: str):
2535:def _wb_clean_shots(items, old=None) -> list[dict]:
2585:@app.get("/api/projects/<pid>/workbench")
2586:def api_wb_list(pid: str):
2596:def _wb_new_session(plan: dict, body: dict) -> tuple[str, dict]:
2612:@app.post("/api/projects/<pid>/workbench")
2613:def api_wb_create(pid: str):
2621:    save_project(plan)
2625:@app.get("/api/projects/<pid>/workbench/<sid>")
2626:def api_wb_get(pid: str, sid: str):
2637:@app.put("/api/projects/<pid>/workbench/<sid>")
2638:def api_wb_put(pid: str, sid: str):
2641:    with project_lock(pid):
2681:        save_project(plan)
2685:@app.post("/api/projects/<pid>/workbench/<sid>/shots/<int:index>/image")
2686:def api_wb_shot_image(pid: str, sid: str, index: int):
2729:    with project_lock(pid):
2752:        save_project(plan2)
2762:def _wb_camera(text: str) -> str:
2766:def _wb_plan_shots(ss: dict, video_provider: str) -> list[dict]:
2780:            "image": None, "video": None, "video_job": None, "video_provider": video_provider, "status": "planned",
2786:def _wb_content_hash(ss: dict) -> str:
2809:def _wb_node_specs(ss: dict) -> list:
2838:def _sync_node(n: dict, spec: dict, shot: dict) -> None:
2853:def _wb_sync_existing(plan: dict, record: dict, ss: dict) -> int:
2902:def _wb_canvas_nodes(ss: dict, canvas: dict, pid: str = "") -> dict:
2960:def _to_project_preview(pid: str, sid: str, plan: dict, ss: dict, doc: dict, body: dict) -> tuple[dict, int] | tuple[None, None]:
3009:@app.post("/api/projects/<pid>/workbench/<sid>/to-project/preview")
3010:def api_wb_to_project_preview(pid: str, sid: str):
3029:@app.post("/api/projects/<pid>/workbench/<sid>/to-project")
3030:def api_wb_to_project(pid: str, sid: str):
3061:            save_project(tplan)
3066:        save_project(plan)
3071:        save_project(tplan)
3083:            save_project(plan)
3090:        save_project(plan)
3122:    save_project(new)
3125:        save_project(plan)
3130:@app.delete("/api/projects/<pid>/workbench/<sid>")
3131:def api_wb_delete(pid: str, sid: str):
3137:    save_project(plan)
3141:@app.post("/api/projects/<pid>/workbench/<sid>/chat")
3142:def api_wb_chat(pid: str, sid: str):
3222:    save_project(plan)
3226:@app.get("/api/projects/<pid>/report")
3227:def api_project_report(pid: str):
3267:@app.get("/media/<pid>/<name>")
3268:def media_file(pid: str, name: str):
3277:def _doc_slugs() -> list[str]:
3281:@app.get("/api/docs")
3282:def api_docs_list():
3286:@app.get("/api/docs/<slug>")
3287:def api_doc(slug: str):
3296:if __name__ == "__main__":

exec
/bin/zsh -lc "printf '\\n--- store remainder ---\\n'; nl -ba reach_video/store.py | sed -n '105,360p'; printf '\\n--- config ---\\n'; nl -ba reach_video/config.py | sed -n '1,210p'; printf '\\n--- app endpoints ---\\n'; rg -n '"'^(@app'"\\.|def |if __name__|app =|.*init_app)' app.py; printf '\\n--- IAM schema ---\\n'; cat reach_video/iam/migrations/*.sql; printf '\\n--- deployment entry points ---\\n'; rg -n 'gunicorn|app:app|app.run|init_app|import app|audit_log|CREATE TABLE.*settings' --glob '*.py' --glob '*.sh' --glob '*Docker*' --glob '*toml' --glob '*.sql' --glob '*.yaml' --glob '*.yml' . | head -160" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 287ms:

--- store remainder ---
   105	                        # 有版本但沒 active 指標 → 由 file 對應；多筆同檔取最後（最新）
   106	                        matches = [v for v in shot[versions_key]
   107	                                   if isinstance(v, dict) and v.get("file") == file]
   108	                        if matches:
   109	                            shot[active_key] = matches[-1].get("asset_version_id")
   110	                            changed = True
   111	    return changed
   112	
   113	
   114	def save_project(plan: dict) -> dict:
   115	    pid = _safe(plan["id"])
   116	    plan["rev"] = int(plan.get("rev") or 0) + 1
   117	    _atomic_write(PROJECTS / f"{pid}.json", plan)
   118	    return plan
   119	
   120	
   121	def load_project(pid: str) -> dict:
   122	    path = PROJECTS / f"{_safe(pid)}.json"
   123	    if not path.is_file():
   124	        raise FileNotFoundError(pid)
   125	    plan = json.loads(path.read_text(encoding="utf-8"))
   126	    if _migrate_plan(plan):
   127	        # 需要遷移：在寫入鎖內重新讀取再遷移，避免並發遷移互相覆寫、shot_id 漂移。
   128	        with project_lock(plan.get("id") or pid):
   129	            fresh = json.loads(path.read_text(encoding="utf-8"))
   130	            if _migrate_plan(fresh):
   131	                _atomic_write(path, fresh)
   132	            return fresh
   133	    return plan
   134	
   135	
   136	def list_projects() -> list[dict]:
   137	    out = []
   138	    paths = sorted(PROJECTS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
   139	    for path in paths:
   140	        try:
   141	            plan = json.loads(path.read_text(encoding="utf-8"))
   142	        except (OSError, ValueError):
   143	            continue
   144	        shots = plan.get("shots") or []
   145	        cover = next((s["image"] for s in shots if s.get("image")), None) \
   146	            or next((c["sheet"] for c in plan.get("cast") or [] if c.get("sheet")), None)
   147	        out.append(
   148	            {
   149	                "id": plan.get("id"),
   150	                "title": plan.get("title"),
   151	                "style": plan.get("style"),
   152	                "ratio": plan.get("ratio"),
   153	                "duration_seconds": plan.get("duration_seconds"),
   154	                "created_at": plan.get("created_at"),
   155	                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
   156	                "shots": len(shots),
   157	                "wb": len(((plan.get("workbench") or {}).get("sessions")) or {}),
   158	                "images": sum(1 for s in shots if s.get("image")),
   159	                "videos": sum(1 for s in shots if s.get("video")),
   160	                "cover": cover,
   161	                "cover_video": next((s["video"] for s in shots if s.get("video")), None),
   162	            }
   163	        )
   164	    return out
   165	
   166	
   167	def media_dir(pid: str) -> Path:
   168	    d = MEDIA / _safe(pid)
   169	    d.mkdir(parents=True, exist_ok=True)
   170	    return d
   171	
   172	
   173	def save_job(job: dict) -> dict:
   174	    _atomic_write(JOBS / f"{job['id']}.json", job)
   175	    return job
   176	
   177	
   178	def load_job(jid: str) -> dict:
   179	    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
   180	        raise ValueError("invalid job id")
   181	    path = JOBS / f"{jid}.json"
   182	    if not path.is_file():
   183	        raise FileNotFoundError(jid)
   184	    return json.loads(path.read_text(encoding="utf-8"))
   185	
   186	
   187	def list_jobs() -> list[dict]:
   188	    out = []
   189	    for path in sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
   190	        try:
   191	            out.append(json.loads(path.read_text(encoding="utf-8")))
   192	        except (OSError, ValueError):
   193	            continue
   194	    return out

--- config ---
     1	"""設定與 Provider 註冊表（金鑰只從 .env 讀，對外一律遮蔽）。"""
     2	
     3	from __future__ import annotations
     4	
     5	import json
     6	import os
     7	import time
     8	from pathlib import Path
     9	
    10	ROOT = Path(__file__).resolve().parents[1]
    11	ENV_PATH = ROOT / ".env"
    12	DATA = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()  # E2E 隔離 server 以 REACH_DATA_DIR 指定獨立 data 目錄
    13	PROJECTS = DATA / "projects"
    14	JOBS = DATA / "jobs"
    15	MEDIA = DATA / "media"
    16	for p in (DATA, PROJECTS, JOBS, MEDIA):
    17	    p.mkdir(parents=True, exist_ok=True)
    18	
    19	
    20	def load_env() -> None:
    21	    if ENV_PATH.is_file():
    22	        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
    23	            line = line.strip()
    24	            if not line or line.startswith("#") or "=" not in line:
    25	                continue
    26	            k, v = line.split("=", 1)
    27	            os.environ.setdefault(k.strip(), v.strip())
    28	
    29	
    30	load_env()
    31	
    32	
    33	def env(key: str, default: str = "") -> str:
    34	    return os.environ.get(key, default).strip()
    35	
    36	
    37	def mask(secret: str, tail: int = 6) -> str:
    38	    if not secret:
    39	        return "(未設定)"
    40	    if len(secret) <= tail + 8:
    41	        return "•" * max(0, len(secret) - 4) + secret[-4:]
    42	    return f"{secret[:6]}…{secret[-tail:]}"
    43	
    44	
    45	# 實測結果（2026-11-21）標記在每個模型的 status：
    46	#   ok        = 真實呼叫成功
    47	#   quota     = 認證/路由正常，但方案用量上限
    48	#   untested  = 尚未打通（需 endpoint id 或正確路由）
    49	PROVIDERS: dict[str, dict] = {
    50	    "aliyun": {
    51	        "scope": "cloud",
    52	        "name": "阿里雲 MaaS（token-plan 閘道）",
    53	        "base_url": env("ALIYUN_BASE_URL", "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"),
    54	        "base_env": "ALIYUN_BASE_URL",
    55	        "extra": {"anthropic": env("ALIYUN_ANTHROPIC_URL")},
    56	        "kind": "openai-compatible",
    57	        "key_env": "ALIYUN_API_KEY",
    58	        "models": [
    59	            {"id": "qwen3.7-plus", "kind": "text", "status": "ok", "note": "實測回覆正常"},
    60	            {"id": "glm-5.2", "kind": "text", "status": "ok", "note": "實測回覆 READY"},
    61	            {"id": "qwen3.6-flash", "kind": "text", "status": "ok", "note": "快速寫稿"},
    62	            {"id": "qwen3.8-max", "kind": "text", "status": "untested", "note": "未實測"},
    63	            {"id": "wan2.7-image", "kind": "image", "status": "untested", "note": "閘道 /images/generations 回 url error，路由待確認"},
    64	            {"id": "wan3.0-video", "kind": "video", "status": "untested", "note": "閘道 video 路由待確認"},
    65	            {"id": "qwen-audio-3.0-tts-plus", "kind": "tts", "status": "untested", "note": "TTS 路由待確認"},
    66	            {"id": "qwen-image-3.0-pro", "kind": "image", "status": "untested", "note": "未實測"},
    67	        ],
    68	    },
    69	    "minimax": {
    70	        "scope": "cloud",
    71	        "name": "MiniMax（中國站）",
    72	        "base_url": env("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1"),
    73	        "base_env": "MINIMAX_BASE_URL",
    74	        "kind": "minimax",
    75	        "key_env": "MINIMAX_API_KEY",
    76	        "models": [
    77	            {"id": "MiniMax-M2.5", "kind": "text", "status": "ok", "note": "實測 status_code=0"},
    78	            {"id": "image-01", "kind": "image", "status": "ok", "note": "實測 200，回 data[].url"},
    79	            {"id": "image-01-live", "kind": "image", "status": "ok"},
    80	            {"id": "speech-2.5-hd-preview", "kind": "tts", "status": "ok", "note": "實測回傳 27KB mp3"},
    81	            {"id": "MiniMax-H3", "kind": "video", "status": "ok", "note": "v2 介面；5s 768P 約 91 秒、含音軌、支援首尾影格"},
    82	            {"id": "MiniMax-H3-Highspeed", "kind": "video", "status": "untested"},
    83	            {"id": "MiniMax-Hailuo-02", "kind": "video", "status": "ok", "note": "v1 介面；6/10 秒，無音軌"},
    84	            {"id": "music-1.5", "kind": "music", "status": "untested"},
    85	        ],
    86	    },
    87	    "local-wan": {
    88	        "scope": "local",
    89	        "name": "地端 Wan2.2（192.168.0.219）",
    90	        "base_url": env("REACH_WAN_BASE", "http://192.168.0.219:35331"),
    91	        "base_env": "REACH_WAN_BASE",
    92	        "kind": "local-wan",
    93	        "key_env": "REACH_WAN_KEY",
    94	        "catalog_note": "Wan2.2 TI2V-5B / 24fps / 20 steps / lazy load；同步生成（5s 約 2–4 分鐘）。需 GPU 空閒。",
    95	        "models": [
    96	            {"id": "wan2.2-ti2v-5b", "kind": "video", "status": "untested", "note": "服務未啟動；需先釋放 GPU（Strata 佔 16.3 GB）"},
    97	        ],
    98	    },
    99	    "local-ltx": {
   100	        "scope": "local",
   101	        "name": "地端 LTXV 2B（192.168.0.219）",
   102	        "base_url": env("REACH_LTX_BASE", "http://192.168.0.219:35332"),
   103	        "base_env": "REACH_LTX_BASE",
   104	        "kind": "local-ltx",
   105	        "key_env": "REACH_LTX_KEY",
   106	        "catalog_note": "LTXV 2B（diffusers）/ 24fps / 704x400 / lazy load；3 秒約 1–3 分鐘。需 GPU 空閒。",
   107	        "models": [
   108	            {"id": "ltxv-2b-0.9.x", "kind": "video", "status": "untested", "note": "服務部署中；參數量約為 Wan2.2 5B 的 2/5"},
   109	        ],
   110	    },
   111	    "local-bluemagpie": {
   112	        "scope": "local",
   113	        "name": "地端 BlueMagpie TTS（192.168.0.219）",
   114	        "base_url": env("REACH_BM_BASE", "http://192.168.0.219:35333"),
   115	        "base_env": "REACH_BM_BASE",
   116	        "kind": "local-bluemagpie",
   117	        "key_env": "REACH_BM_KEY",
   118	        "catalog_note": "OpenFormosa 台灣華語 TTS / 48kHz / 語者 hung_yi_lee・female_voice；一句幾秒（GPU）。需 GPU 空閒。",
   119	        "models": [
   120	            {"id": "bluemagpie-48k", "kind": "tts", "status": "untested", "note": "台灣華語＋中英混合；免逐字稿聲音複製架構中"},
   121	        ],
   122	    },
   123	    "local-comfy": {
   124	        "scope": "local",
   125	        "name": "ComfyUI（Colab 隧道／地端）",
   126	        "base_url": env("COMFYUI_BASE_URL", "http://192.168.0.240:8188"),
   127	        "base_env": "COMFYUI_BASE_URL",
   128	        "kind": "comfyui",
   129	        "key_env": "COMFYUI_API_KEY",
   130	        "key_optional": True,
   131	        "catalog_note": "RTX PRO 6000 96GB；模型＝workflows/comfyui/*.json（用 scripts/comfy_import.py 匯入）。",
   132	        "models": [],
   133	    },
   134	    "libtv": {
   135	        "scope": "cloud",
   136	        "name": "LibTV（哩布哩布雲端）",
   137	        "base_url": env("LIBTV_MCP_URL", "https://mcp.liblib.tv/mcp"),
   138	        "base_env": "LIBTV_MCP_URL",
   139	        "kind": "libtv",
   140	        "key_env": "LIBTV_ACCESS_TOKEN",
   141	        "catalog_note": "走 MCP streamable HTTP（OAuth 取 token）；Seedream 5.0 Pro 生圖、Seedance 2.5 生片（會員模型）。後端串接：架構中。",
   142	        "models": [
   143	            {"id": "seedream-5.0-pro", "kind": "image", "status": "untested", "note": "經 MCP generate_image；工具名稱以 live schema 為準"},
   144	            {"id": "star-video2.5", "kind": "video", "status": "quota", "note": "實測 COMMERCIAL_BLOCKED: member_only_model（需會員）"},
   145	        ],
   146	    },
   147	    "volcano-plan": {
   148	        "scope": "cloud",
   149	        "name": "火山方舟 Agent Plan",
   150	        "base_url": env("VOLC_PLAN_BASE_URL", "https://ark.cn-beijing.volces.com/api/plan/v3"),
   151	        "base_env": "VOLC_PLAN_BASE_URL",
   152	        "kind": "ark-plan",
   153	        "key_env": "VOLC_PLAN_API_KEY",
   154	        "catalog_note": "專屬 base（/api/plan/v3）與專屬 key；影片模型僅 Large/Max 套餐可用。",
   155	        "models": [
   156	            {"id": "doubao-seedream-5.5", "kind": "image", "status": "ok", "note": "實測 200，回圖片 URL"},
   157	            {"id": "doubao-seedream-5-0-pro", "kind": "image", "status": "untested"},
   158	            {"id": "doubao-seedream-5.0-flash", "kind": "image", "status": "untested"},
   159	            {"id": "doubao-seedance-2.5", "kind": "video", "status": "quota", "note": "UnsupportedModel：影片需 Large(¥500/月)/Max 套餐"},
   160	            {"id": "doubao-seedance-2.5-flash", "kind": "video", "status": "quota", "note": "同上"},
   161	            {"id": "doubao-seedance-2.0", "kind": "video", "status": "quota", "note": "同上"},
   162	            {"id": "doubao-seed-2.1-pro", "kind": "text", "status": "ok", "note": "實測 200（plan 端點，帳號 ark-6332…）；一般 ark 同名需開通"},
   163	        ],
   164	    },
   165	    "volcano": {
   166	        "scope": "cloud",
   167	        "name": "火山方舟 Ark",
   168	        "base_url": env("VOLC_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
   169	        "base_env": "VOLC_BASE_URL",
   170	        "kind": "ark",
   171	        "key_env": "VOLC_API_KEY",
   172	        "catalog_note": "/api/v3/models 回傳 55 個可存取模型；未開通者呼叫回 ModelNotOpen。",
   173	        "models": [
   174	            {"id": "doubao-seedream-5-5-261028", "kind": "image", "status": "ok", "note": "實測 200，回 1024x1024 PNG（1.6 MB）"},
   175	            {"id": "doubao-seedream-5-0-flash-260915", "kind": "image", "status": "untested"},
   176	            {"id": "doubao-seedream-5-0-pro-260628", "kind": "image", "status": "untested"},
   177	            {"id": "doubao-seedream-4-5-251128", "kind": "image", "status": "untested"},
   178	            {"id": "doubao-seedance-2-5-flash-261115", "kind": "video", "status": "quota", "note": "ModelNotOpen：需在方舟控制台開通"},
   179	            {"id": "doubao-seedance-2-5-260628", "kind": "video", "status": "quota", "note": "ModelNotOpen：需開通"},
   180	            {"id": "doubao-seedance-2-0-mini-260615", "kind": "video", "status": "quota", "note": "ModelNotOpen：需開通"},
   181	            {"id": "doubao-seed-2-1-pro-260915", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通"},
   182	            {"id": "deepseek-v4-pro-ga-260813", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通"},
   183	            {"id": "glm-5-3-flash-260828", "kind": "text", "status": "quota", "note": "ModelNotOpen：需開通"},
   184	        ],
   185	    },
   186	}
   187	
   188	# ---- 自訂 Provider（使用者安裝時自行填網址＋金鑰；存 data/providers.json）----
   189	
   190	CUSTOM_PATH = DATA / "providers.json"
   191	
   192	
   193	def _load_custom() -> list[dict]:
   194	    if not CUSTOM_PATH.is_file():
   195	        return []
   196	    try:
   197	        items = json.loads(CUSTOM_PATH.read_text(encoding="utf-8"))
   198	        return items if isinstance(items, list) else []
   199	    except (OSError, ValueError):
   200	        return []
   201	
   202	
   203	def _save_custom(items: list[dict]) -> None:
   204	    CUSTOM_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
   205	
   206	
   207	def register_custom(it: dict) -> str:
   208	    """把自訂 entry 併入 PROVIDERS（就地更新，import 時與新增時共用）。"""
   209	    pid = f"custom-{it['id']}"
   210	    PROVIDERS[pid] = {

--- app endpoints ---
41:app = Flask(__name__)
47:iam_http.init_app(app)  # Default-deny gate：未登入一律拒絕（allowlist 除外）
50:@app.context_processor
51:def _asset_helper():
68:@app.get("/download/blender")
69:def download_blender():
79:@app.get("/download/skill/<slug>")
80:def download_skill(slug: str):
98:@app.get("/")
99:def page_home():
103:@app.get("/studio")
104:def page_studio():
108:@app.get("/assets")
109:def page_assets():
113:@app.get("/canvas")
114:def page_canvas():
118:@app.get("/workbench")
119:def page_workbench():
123:@app.get("/director")
124:def page_director():
128:@app.get("/plugins")
129:def page_plugins():
133:@app.get("/plugins/blender")
134:def page_plugins_blender():
138:@app.get("/plugins/each-cli")
139:def page_plugins_each_cli():
144:@app.get("/plugin")
145:def page_plugin():
155:@app.get("/libtv")
156:def page_libtv():
160:@app.get("/api-page")
161:def page_api():
165:@app.get("/docs/")
166:@app.get("/docs")
167:def page_docs():
171:@app.get("/skills/")
172:@app.get("/skills")
173:def page_skills():
177:def _skill_dirs() -> dict[str, dict]:
196:@app.get("/api/skills")
197:def api_skills_list():
244:@app.get("/api/skills/<slug>")
245:def api_skill_detail(slug: str):
265:@app.get("/api/skills/<slug>/<name>")
266:def api_skill_extra(slug: str, name: str):
289:@app.get("/api/skills/<slug>/cover")
290:def api_skill_cover(slug: str):
302:@app.get("/api/config")
303:def api_config():
307:@app.post("/api/providers")
308:def api_providers_add():
320:@app.delete("/api/providers/<pid>")
321:def api_providers_delete(pid: str):
332:@app.get("/api/routing")
333:def api_routing_get():
337:@app.put("/api/routing")
338:def api_routing_put():
347:@app.put("/api/projects/<pid>/models")
348:def api_project_models(pid: str):
367:@app.put("/api/config/local")
368:def api_config_local():
382:@app.get("/api/comfy/models")
383:def api_comfy_models():
390:@app.post("/api/comfy/workflows")
391:def api_comfy_import():
415:@app.get("/api/voices")
416:def api_voices():
431:@app.post("/api/voices/clone")
432:def api_voice_clone():
447:@app.get("/api/projects/<pid>/voices")
448:def api_project_voices(pid: str):
456:@app.put("/api/projects/<pid>/voices")
457:def api_project_voices_put(pid: str):
473:@app.post("/api/projects/<pid>/voices/preview")
474:def api_project_voice_preview(pid: str):
502:@app.post("/api/projects/<pid>/canvas/<nid>/audio-plan")
503:def api_audio_plan(pid: str, nid: str):
570:@app.post("/api/config/test")
571:def api_config_test():
580:@app.get("/api/projects")
581:def api_projects():
585:@app.post("/api/projects")
586:def api_project_create():
618:@app.get("/api/projects/<pid>")
619:def api_project_get(pid: str):
627:@app.patch("/api/projects/<pid>/shots/<sid>")
628:def api_shot_update(pid: str, sid: str):
656:def _save_generated_image(pid: str, data: bytes, url: str, prefix: str) -> str:
662:def _image_bytes(provider: str, model: str, prompt: str) -> tuple[bytes, str]:
674:@app.post("/api/projects/<pid>/characters")
675:def api_character_add(pid: str):
707:@app.post("/api/projects/<pid>/characters/<cid>/approve")
708:def api_character_approve(pid: str, cid: str):
721:@app.post("/api/projects/<pid>/characters/<cid>/regenerate")
722:def api_character_regenerate(pid: str, cid: str):
746:@app.post("/api/projects/<pid>/script/expand")
747:def api_script_expand(pid: str):
806:@app.post("/api/projects/<pid>/script")
807:def api_project_script(pid: str):
860:def _ext_from_bytes(data: bytes, url: str = "") -> str:
871:@app.post("/api/projects/<pid>/shots/<sid>/image")
872:def api_shot_image(pid: str, sid: str):
956:def _local_wan_worker(job: dict, plan_id: str, sid: str, prompt: str, duration: int, ratio: str, provider: str, steps: int | None = None) -> None:
991:@app.post("/api/projects/<pid>/shots/<sid>/video")
992:def api_shot_video(pid: str, sid: str):
1097:@app.get("/api/jobs/<jid>")
1098:def api_job_status(jid: str):
1168:@app.post("/api/projects/<pid>/tts")
1169:def api_project_tts(pid: str):
1192:@app.post("/api/projects/<pid>/narration")
1193:def api_project_narration(pid: str):
1208:@app.post("/api/projects/<pid>/uploads")
1209:def api_upload(pid: str):
1231:@app.get("/api/projects/<pid>/uploads")
1232:def api_uploads_list(pid: str):
1248:@app.get("/api/assets")
1249:def api_assets():
1280:def _clean_params(kind: str, params: dict) -> dict:
1312:def _ffbin(name: str) -> str | None:
1324:def _ffprobe(path: Path) -> tuple[float, bool, tuple[int, int]]:
1339:def _compose_clips(canvas: dict, node: dict) -> list[dict]:
1357:def _compose_run(pid: str, canvas: dict, node: dict) -> dict:
1450:def _tts_cached(pid: str, provider: str, model: str, text: str, role: dict) -> str:
1465:def _default_canvas() -> dict:
1473:def _clean_canvas(raw: dict, old: dict) -> dict:
1513:@app.get("/api/projects/<pid>/canvas")
1514:def api_canvas_get(pid: str):
1522:def _canvas_text_context(plan: dict) -> str:
1548:@app.put("/api/projects/<pid>/canvas")
1549:def api_canvas_put(pid: str):
1564:def _canvas_upstream(canvas: dict, nid: str) -> tuple[list[str], list[str]]:
1579:def _canvas_model(node: dict, plan: dict) -> tuple[str, str]:
1588:def _who() -> str:
1593:def _shot_version(shot: dict, kind: str, *, file: str, provider: str = "", model: str = "",
1618:def _find_shot(plan: dict, shot_id: str) -> dict | None:
1626:def _find_version(shot: dict, kind: str, *, generation_id: str = "", asset_version_id: str = "") -> dict | None:
1635:def _media_file_ok(pid: str, file: str) -> bool:
1651:def _media_scope_ok(pid: str, node: dict) -> bool:
1665:def _active_version(shot: dict, kind: str) -> dict | None:
1684:def _shot_image_version_ids(shot: dict) -> list[str]:
1690:def _canvas_image_source_ids(canvas: dict, nid: str, limit: int | None = None) -> list[str]:
1709:def _canvas_video_sources(canvas: dict, nid: str, mode: str = "t2v") -> list[str]:
1719:def _video_source_updated(shot: dict, video_version: dict) -> bool:
1738:def _track_diverged(old: dict, canvas: dict) -> None:
1752:def _data_uri(path: Path) -> str:
1760:@app.post("/api/projects/<pid>/canvas/run")
1761:def api_canvas_run(pid: str):
1906:def _canvas_job_finish(job: dict) -> None:
1940:def _activate_version(shot: dict, kind: str, version: dict) -> None:
1952:@app.post("/api/projects/<pid>/canvas/<nid>/adopt")
1953:def api_canvas_adopt(pid: str, nid: str):
2027:@app.post("/api/projects/<pid>/canvas/<nid>/bind")
2028:def api_canvas_bind(pid: str, nid: str):
2067:def _director_now() -> str:
2071:def _director_new_conversation(plan: dict, title: str = "") -> dict:
2085:def _director(plan: dict) -> dict:
2107:def _director_summary(conv: dict) -> dict:
2122:def _director_last_draft(conv: dict) -> dict:
2129:def _director_requested_shots(text: str) -> int | None:
2134:def _director_requested_duration(text: str) -> int | None:
2139:def _director_parse(reply: str, requested_shots: int | None = None, requested_duration: int | None = None) -> dict:
2159:def _director_settings(body: dict, state: dict) -> dict:
2178:def _skill_prompt(slug: str) -> str:
2192:def _canvas_brief(plan: dict) -> str:
2204:@app.get("/api/projects/<pid>/director")
2205:def api_director_get(pid: str):
2218:@app.post("/api/projects/<pid>/director")
2219:def api_director_create(pid: str):
2233:@app.get("/api/projects/<pid>/director/<conv_id>")
2234:def api_director_conv_get(pid: str, conv_id: str):
2245:@app.patch("/api/projects/<pid>/director/<conv_id>")
2246:def api_director_conv_patch(pid: str, conv_id: str):
2267:@app.delete("/api/projects/<pid>/director/<conv_id>")
2268:def api_director_conv_delete(pid: str, conv_id: str):
2284:@app.post("/api/projects/<pid>/director/<conv_id>/chat")
2285:def api_director_chat(pid: str, conv_id: str):
2348:@app.post("/api/projects/<pid>/director/<conv_id>/to-workbench")
2349:def api_director_to_workbench(pid: str, conv_id: str):
2425:def _wb(plan: dict) -> dict:
2432:def _wb_document(plan: dict, ss: dict, sid: str) -> dict:
2455:def _wb_summary(sid: str, ss: dict) -> dict:
2464:def _canvas_sources(plan: dict) -> list[dict]:
2469:def _ingested(plan: dict, doc_id: str, revision: int, target_pid: str) -> dict | None:
2478:def _record_source(plan: dict, *, source_pid: str, sid: str, doc: dict, target_pid: str, node_ids: list[str], content_hash: str = "") -> None:
2491:def _empty_canvas() -> dict:
2495:def _wb_rev(ss: dict) -> int:
2499:def _wb_conflict(sid: str, ss: dict, body: dict):
2509:def _wb_blocks(text: str) -> dict:
2521:def _wb_json(raw: str):
2535:def _wb_clean_shots(items, old=None) -> list[dict]:
2585:@app.get("/api/projects/<pid>/workbench")
2586:def api_wb_list(pid: str):
2596:def _wb_new_session(plan: dict, body: dict) -> tuple[str, dict]:
2612:@app.post("/api/projects/<pid>/workbench")
2613:def api_wb_create(pid: str):
2625:@app.get("/api/projects/<pid>/workbench/<sid>")
2626:def api_wb_get(pid: str, sid: str):
2637:@app.put("/api/projects/<pid>/workbench/<sid>")
2638:def api_wb_put(pid: str, sid: str):
2685:@app.post("/api/projects/<pid>/workbench/<sid>/shots/<int:index>/image")
2686:def api_wb_shot_image(pid: str, sid: str, index: int):
2762:def _wb_camera(text: str) -> str:
2766:def _wb_plan_shots(ss: dict, video_provider: str) -> list[dict]:
2786:def _wb_content_hash(ss: dict) -> str:
2809:def _wb_node_specs(ss: dict) -> list:
2838:def _sync_node(n: dict, spec: dict, shot: dict) -> None:
2853:def _wb_sync_existing(plan: dict, record: dict, ss: dict) -> int:
2902:def _wb_canvas_nodes(ss: dict, canvas: dict, pid: str = "") -> dict:
2960:def _to_project_preview(pid: str, sid: str, plan: dict, ss: dict, doc: dict, body: dict) -> tuple[dict, int] | tuple[None, None]:
3009:@app.post("/api/projects/<pid>/workbench/<sid>/to-project/preview")
3010:def api_wb_to_project_preview(pid: str, sid: str):
3029:@app.post("/api/projects/<pid>/workbench/<sid>/to-project")
3030:def api_wb_to_project(pid: str, sid: str):
3130:@app.delete("/api/projects/<pid>/workbench/<sid>")
3131:def api_wb_delete(pid: str, sid: str):
3141:@app.post("/api/projects/<pid>/workbench/<sid>/chat")
3142:def api_wb_chat(pid: str, sid: str):
3226:@app.get("/api/projects/<pid>/report")
3227:def api_project_report(pid: str):
3267:@app.get("/media/<pid>/<name>")
3268:def media_file(pid: str, name: str):
3277:def _doc_slugs() -> list[str]:
3281:@app.get("/api/docs")
3282:def api_docs_list():
3286:@app.get("/api/docs/<slug>")
3287:def api_doc(slug: str):
3296:if __name__ == "__main__":

--- IAM schema ---
-- IAM Phase 1：本地帳號、Session、邀請/重設、稽核。
CREATE TABLE users (
    id            BIGSERIAL PRIMARY KEY,
    email         TEXT NOT NULL,
    display_name  TEXT NOT NULL DEFAULT '',
    system_role   TEXT NOT NULL DEFAULT 'member'
                  CHECK (system_role IN ('owner', 'admin', 'member', 'service')),
    status        TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT users_email_lower CHECK (email = lower(email))
);
CREATE UNIQUE INDEX users_email_key ON users (email);

CREATE TABLE password_credentials (
    user_id       BIGINT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    password_hash TEXT NOT NULL,
    failed_count  INTEGER NOT NULL DEFAULT 0,
    locked_until  TIMESTAMPTZ,
    changed_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    id          BIGSERIAL PRIMARY KEY,
    token_hash  TEXT NOT NULL UNIQUE,
    user_id     BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    user_agent  TEXT NOT NULL DEFAULT '',
    ip          TEXT NOT NULL DEFAULT ''
);
CREATE INDEX sessions_user_idx ON sessions (user_id);

-- 邀請（新帳號）與密碼重設（既有帳號）共用：一次性、有期限、只存 hash
CREATE TABLE invitations (
    id          BIGSERIAL PRIMARY KEY,
    purpose     TEXT NOT NULL CHECK (purpose IN ('invite', 'reset')),
    token_hash  TEXT NOT NULL UNIQUE,
    email       TEXT NOT NULL,
    system_role TEXT NOT NULL DEFAULT 'member' CHECK (system_role IN ('admin', 'member')),
    user_id     BIGINT REFERENCES users (id) ON DELETE CASCADE,
    created_by  BIGINT REFERENCES users (id) ON DELETE SET NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_logs (
    id         BIGSERIAL PRIMARY KEY,
    at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id   BIGINT REFERENCES users (id) ON DELETE SET NULL,
    action     TEXT NOT NULL,
    target     TEXT NOT NULL DEFAULT '',
    ip         TEXT NOT NULL DEFAULT '',
    detail     JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX audit_logs_at_idx ON audit_logs (at DESC);
-- 自助註冊：新帳號為 pending，須由 Owner/Admin 核准後才能登入。
ALTER TABLE users DROP CONSTRAINT users_status_check;
ALTER TABLE users ADD CONSTRAINT users_status_check CHECK (status IN ('active', 'disabled', 'pending'));

--- deployment entry points ---
./app.py:47:iam_http.init_app(app)  # Default-deny gate：未登入一律拒絕（allowlist 除外）
./deploy/server_bluemagpie.py:108:    app.run(host="0.0.0.0", port=PORT, threaded=False)
./tests/test_adopt.py:29:        import app as appmod
./tests/test_canvas_run.py:17:        import app as appmod
./reach_video/iam/http.py:328:def init_app(app: Flask) -> None:
./tests/test_wb_resync.py:21:        import app as appmod
./tests/test_wb_resync.py:230:        import app as appmod
./tests/test_wb_resync.py:326:        import app as appmod
./reach_video/iam/migrations/001_init.sql:47:CREATE TABLE audit_logs (
./reach_video/iam/migrations/001_init.sql:56:CREATE INDEX audit_logs_at_idx ON audit_logs (at DESC);
./tests/test_iam.py:20:        import app as appmod
./tests/test_iam.py:32:            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
./tests/test_iam.py:81:        import app as appmod
./tests/test_iam.py:155:        import app as appmod
./tests/test_iam.py:500:        import app as appmod
./reach_video/iam/service.py:62:        "INSERT INTO audit_logs (actor_id, action, target, ip, detail) VALUES (%s, %s, %s, %s, %s)",
./reach_video/iam/service.py:359:        cur.execute("SELECT id, at, actor_id, action, target, ip, detail FROM audit_logs ORDER BY id DESC LIMIT %s", (max(1, min(limit, 500)),))
./tests/test_workbench.py:20:        import app as appmod
./tests/test_router_contract.py:34:        import app as appmod
./tests/test_director.py:17:        import app as appmod

exec
/bin/zsh -lc "printf '\\n--- app init/models/voices ---\\n'; nl -ba app.py | sed -n '1,65p;332,505p'; printf '\\n--- create/read/generation ---\\n'; nl -ba app.py | sed -n '580,655p;870,957p;991,1167p'; printf '\\n--- assets ---\\n'; nl -ba app.py | sed -n '1200,1280p'; printf '\\n--- canvas/media scopes ---\\n'; nl -ba app.py | sed -n '1339,1453p;1510,1523p;1630,1666p;1760,1820p'; printf '\\n--- director reads ---\\n'; nl -ba app.py | sed -n '2065,2110p;2204,2247p'; printf '\\n--- app tail ---\\n'; nl -ba app.py | tail -45" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 303ms:

--- app init/models/voices ---
     1	"""REACH AI Video Studio — 本機影片工作室（Flask）。
     2	
     3	啟動：.venv/bin/python app.py（預設 127.0.0.1:35350）
     4	不影響既有 REACH-AI-Image（35320）與其他服務。
     5	"""
     6	
     7	from __future__ import annotations
     8	
     9	import io
    10	import json
    11	import re
    12	import shutil
    13	import subprocess
    14	import sys
    15	import threading
    16	import time
    17	import uuid
    18	import zipfile
    19	from pathlib import Path
    20	
    21	from flask import Flask, abort, g, jsonify, redirect, render_template, request, send_file, send_from_directory
    22	
    23	from reach_video import pipeline, providers, voices
    24	from reach_video.config import DATA, PROJECTS, load_routing, public_config, resolve, save_routing, valid_choice
    25	from reach_video.providers import ProviderError
    26	from reach_video.store import (
    27	    list_jobs,
    28	    list_projects,
    29	    load_job,
    30	    load_project,
    31	    media_dir,
    32	    project_lock,
    33	    save_job,
    34	    save_project,
    35	)
    36	
    37	ROOT = Path(__file__).resolve().parent
    38	DOCS = ROOT / "docs"
    39	SKILLS = ROOT / "skill"
    40	
    41	app = Flask(__name__)
    42	app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024  # 512 MB（影片上傳）
    43	app.config["TEMPLATES_AUTO_RELOAD"] = True  # 改模板不必重啟
    44	
    45	from reach_video.iam import http as iam_http  # noqa: E402
    46	
    47	iam_http.init_app(app)  # Default-deny gate：未登入一律拒絕（allowlist 除外）
    48	
    49	
    50	@app.context_processor
    51	def _asset_helper():
    52	    """/static 檔案加上修改時間當版本號，避免瀏覽器快取舊檔。"""
    53	    def asset(name: str) -> str:
    54	        f = ROOT / "static" / name
    55	        v = int(f.stat().st_mtime) if f.is_file() else 0
    56	        return f"/static/{name}?v={v}"
    57	    return {"asset": asset, "PLUGIN_DL": PLUGIN_DL}
    58	
    59	
    60	# Blender 插件 zip 的下載直鏈（GitHub Release 資產；attachment header 直接觸發下載）
    61	# 注意：repo 目前是 private——匿名訪客需 repo 公開（或協作者已登入 GitHub）才下載得到。
    62	PLUGIN_DL = {
    63	    "macos": "https://github.com/polo7261/REACH-AI-Video-Studio/releases/download/plugins-v0.1.26/blender-macos.zip",
    64	    "windows": "https://github.com/polo7261/REACH-AI-Video-Studio/releases/download/plugins-v0.1.26/blender-windows-x64.zip",
    65	}
   332	@app.get("/api/routing")
   333	def api_routing_get():
   334	    return jsonify(routing=load_routing())
   335	
   336	
   337	@app.put("/api/routing")
   338	def api_routing_put():
   339	    body = request.get_json(silent=True) or {}
   340	    try:
   341	        routing = save_routing(str(body.get("step", "")), str(body.get("provider", "")), str(body.get("model", "")))
   342	    except ValueError as exc:
   343	        return jsonify(error=str(exc)), 400
   344	    return jsonify(routing=routing)
   345	
   346	
   347	@app.put("/api/projects/<pid>/models")
   348	def api_project_models(pid: str):
   349	    """專案層級模型覆寫；provider/model 留空 = 沿用全域設定。"""
   350	    body = request.get_json(silent=True) or {}
   351	    step = str(body.get("step", ""))
   352	    try:
   353	        plan = load_project(pid)
   354	    except (FileNotFoundError, ValueError):
   355	        return jsonify(error="找不到專案"), 404
   356	    models = plan.setdefault("models", {})
   357	    if not body.get("provider") and not body.get("model"):
   358	        models.pop(step, None)
   359	    elif valid_choice(step, str(body.get("provider")), str(body.get("model"))):
   360	        models[step] = {"provider": body["provider"], "model": body["model"]}
   361	    else:
   362	        return jsonify(error="模型類型與步驟不符或不可用"), 400
   363	    save_project(plan)
   364	    return jsonify(models=models)
   365	
   366	
   367	@app.put("/api/config/local")
   368	def api_config_local():
   369	    """Provider 網址／金鑰：存本機 .env（雲端、地端皆可），即時生效。"""
   370	    from reach_video.config import set_provider_config
   371	
   372	    body = request.get_json(silent=True) or {}
   373	    try:
   374	        out = set_provider_config(str(body.get("provider", "")),
   375	                                  str(body.get("base_url", "")),
   376	                                  str(body.get("api_key", "")))
   377	    except ValueError as exc:
   378	        return jsonify(error=str(exc)), 400
   379	    return jsonify(ok=True, **out)
   380	
   381	
   382	@app.get("/api/comfy/models")
   383	def api_comfy_models():
   384	    try:
   385	        return jsonify(ok=True, models=providers.comfyui.installed())
   386	    except providers.comfyui.ComfyError as exc:
   387	        return jsonify(ok=False, error=str(exc)[:200]), 502
   388	
   389	
   390	@app.post("/api/comfy/workflows")
   391	def api_comfy_import():
   392	    """上傳 ComfyUI「Export (API)」JSON → workflows/comfyui/<id>.json。"""
   393	    import importlib.util
   394	
   395	    f = request.files.get("file")
   396	    wid = re.sub(r"[^\w.\-]", "-", (request.form.get("id") or "").strip())[:60]
   397	    kind = request.form.get("kind", "image")
   398	    if not f or not wid or kind not in ("image", "video"):
   399	        return jsonify(error="需要 file、id、kind(image|video)"), 400
   400	    try:
   401	        graph = json.loads(f.read().decode("utf-8"))
   402	        spec_mod = importlib.util.spec_from_file_location("comfy_import", Path(__file__).parent / "scripts" / "comfy_import.py")
   403	        mod = importlib.util.module_from_spec(spec_mod)
   404	        spec_mod.loader.exec_module(mod)
   405	        spec, log = mod.build_spec(graph, wid, kind, request.form.get("note", ""))
   406	    except (ValueError, UnicodeDecodeError) as exc:
   407	        return jsonify(error=str(exc)[:300]), 400
   408	    out = Path(__file__).parent / "workflows" / "comfyui" / f"{wid}.json"
   409	    out.parent.mkdir(parents=True, exist_ok=True)
   410	    out.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
   411	    return jsonify(ok=True, id=wid, log=log)
   412	
   413	
   414	# --------------------------------------------------------------------- voices
   415	@app.get("/api/voices")
   416	def api_voices():
   417	    data = voices.catalog(refresh=request.args.get("refresh") == "1")
   418	    # 公開端點不洩漏私人克隆音色：僅「已登入者」可見 cloned。fail-closed——DB 未設定或登入態無法驗證時一律剝除。
   419	    # 登入態沿用 gate 已解析的 g.user（gate 內已 try-catch），不得在此二次查詢：
   420	    # PG 暫時不可用時二次查詢會拋例外使公開端點 500（Codex R2 複審 blocker B4）。
   421	    if not getattr(g, "user", None):
   422	        data = {**data, "cloned": []}
   423	    resp = jsonify(**data, emotions=voices.EMOTIONS)
   424	    # 快取隔離：登入者回應含 cloned，若上游代理/CDN 依 URL 快取 GET，匿名請求可能直接命中該回應而繞過剝除。
   425	    # no-store 禁止共用快取；Vary: Cookie 讓快取層依身分分桶。
   426	    resp.headers["Cache-Control"] = "private, no-store"
   427	    resp.headers["Vary"] = "Cookie"
   428	    return resp
   429	
   430	
   431	@app.post("/api/voices/clone")
   432	def api_voice_clone():
   433	    f = request.files.get("file")
   434	    if not f:
   435	        return jsonify(error="請選擇音檔（10 秒～5 分鐘，mp3/m4a/wav）"), 400
   436	    data = f.read()
   437	    if len(data) > 20 * 1024 * 1024:
   438	        return jsonify(error="音檔超過 20MB"), 400
   439	    try:
   440	        res = voices.clone(data, f.filename or "voice.mp3", str(request.form.get("voice_id") or "").strip(),
   441	                           str(request.form.get("preview_text") or ""))
   442	    except voices.VoiceError as exc:
   443	        return jsonify(error=str(exc)), 400
   444	    return jsonify(ok=True, **res)
   445	
   446	
   447	@app.get("/api/projects/<pid>/voices")
   448	def api_project_voices(pid: str):
   449	    try:
   450	        plan = load_project(pid)
   451	    except (FileNotFoundError, ValueError):
   452	        return jsonify(error="找不到專案"), 404
   453	    return jsonify(roles=voices.roles(plan))
   454	
   455	
   456	@app.put("/api/projects/<pid>/voices")
   457	def api_project_voices_put(pid: str):
   458	    body = request.get_json(silent=True) or {}
   459	    try:
   460	        plan = load_project(pid)
   461	    except (FileNotFoundError, ValueError):
   462	        return jsonify(error="找不到專案"), 404
   463	    roles = [r for r in (voices.clean_role(x) for x in (body.get("roles") or [])[:30] if isinstance(x, dict)) if r]
   464	    seen, uniq = set(), []
   465	    for r in roles:
   466	        if r["id"] not in seen:
   467	            seen.add(r["id"]); uniq.append(r)
   468	    plan["voices"] = {"roles": uniq}
   469	    save_project(plan)
   470	    return jsonify(roles=uniq)
   471	
   472	
   473	@app.post("/api/projects/<pid>/voices/preview")
   474	def api_project_voice_preview(pid: str):
   475	    body = request.get_json(silent=True) or {}
   476	    try:
   477	        plan = load_project(pid)
   478	    except (FileNotFoundError, ValueError):
   479	        return jsonify(error="找不到專案"), 404
   480	    role = voices.clean_role(body.get("role") or {}) or voices.clean_role({"id": "narrator"})
   481	    text = str(body.get("text") or "").strip()[:200] or f"你好，我是{role['name']}。這是我在這部片裡的聲音。"
   482	    prov, model = resolve("tts", plan)
   483	    try:
   484	        name = _tts_cached(pid, prov, model, text, role)
   485	    except ProviderError as exc:
   486	        return jsonify(error=str(exc)[:300]), 502
   487	    return jsonify(url=f"/media/{pid}/{name}")
   488	
   489	
   490	AUDIO_PLAN_PROMPT = """你是影片的聲音導演。依劇本與每段畫面，決定「角色聲音表」與「每段台詞／口白」。
   491	只輸出 JSON（不要其他文字）：
   492	{"roles":[{"id":"英文小寫id","name":"中文角色名","desc":"年齡性別個性","voice_id":"從音色清單挑","speed":1.0,"emotion":"","reason":"為何選這個音色"}],
   493	 "clips":[{"node_id":"N3","orig":"keep|duck|mute","lines":[{"role":"角色id","text":"台詞"}]}]}
   494	規則：
   495	1. 一定要有 id 為 narrator 的旁白角色；主角、配角各一個 id。同一角色整部片只用一個音色，音色需符合年齡、性別、個性。
   496	2. voice_id 只能從【音色清單】中挑；標記「鎖定」的角色維持原音色不要改。
   497	3. 台詞要符合劇本與該段畫面，中文約每秒 4 字，總長不可超過該段秒數減 0.5 秒；不需要台詞的段落 lines 給空陣列。
   498	4. 有台詞或口白的段落 orig 用 duck（原聲壓低）；畫面原聲是重點（環境音、音樂）時用 keep；原聲雜亂時用 mute。
   499	5. emotion 只能是：""、neutral、happy、sad、angry、fearful、disgusted、surprised。"""
   500	
   501	
   502	@app.post("/api/projects/<pid>/canvas/<nid>/audio-plan")
   503	def api_audio_plan(pid: str, nid: str):
   504	    """AI 依劇本＋場景：配角色音色、寫每段台詞／口白，寫回專案聲音表與合成節點。"""
   505	    try:

--- create/read/generation ---
   580	@app.get("/api/projects")
   581	def api_projects():
   582	    return jsonify(projects=list_projects(), jobs=list_jobs())
   583	
   584	
   585	@app.post("/api/projects")
   586	def api_project_create():
   587	    # 登入後原地重送的身分比對（D23，關閉 Codex S1.1 r7 finding 的跨分頁登入競態）：
   588	    # 重送請求帶 X-Expected-User；與目前 session 使用者不符（含空值／非數字）→ 409、
   589	    # 不建立任何東西。沒帶 header → 行為不變。CSRF 維持 _csrf_ok（X-Requested-With），
   590	    # 本 header 不放寬任何檢查、不新增儲存。
   591	    expected = request.headers.get("X-Expected-User")
   592	    if expected is not None:
   593	        current_uid = str(g.user["id"]) if g.user and g.user.get("id") is not None else None
   594	        if current_uid is None or expected != current_uid:
   595	            return jsonify(error="identity_changed"), 409
   596	    body = request.get_json(silent=True) or {}
   597	    idea = str(body.get("idea", "")).strip()
   598	    if not idea:
   599	        return jsonify(error="請輸入一句話故事"), 400
   600	    try:
   601	        duration = float(body.get("duration", 24) or 24)
   602	    except (TypeError, ValueError):
   603	        return jsonify(error="duration 必須是數字"), 400
   604	    duration = max(6.0, min(180.0, duration))
   605	    plan = pipeline.make_plan(
   606	        title=str(body.get("title", "")).strip() or idea[:16],
   607	        idea=idea,
   608	        style=str(body.get("style", "電影感寫實")).strip() or "電影感寫實",
   609	        duration=duration,
   610	        ratio=str(body.get("ratio", "16:9")),
   611	        character=str(body.get("character", "")).strip(),
   612	        location=str(body.get("location", "")).strip(),
   613	    )
   614	    save_project(plan)
   615	    return jsonify(plan=plan)
   616	
   617	
   618	@app.get("/api/projects/<pid>")
   619	def api_project_get(pid: str):
   620	    try:
   621	        plan = load_project(pid)
   622	    except (FileNotFoundError, ValueError):
   623	        return jsonify(error="找不到專案"), 404
   624	    return jsonify(plan=plan, timeline=pipeline.timeline(plan))
   625	
   626	
   627	@app.patch("/api/projects/<pid>/shots/<sid>")
   628	def api_shot_update(pid: str, sid: str):
   629	    body = request.get_json(silent=True) or {}
   630	    try:
   631	        plan = load_project(pid)
   632	    except (FileNotFoundError, ValueError):
   633	        return jsonify(error="找不到專案"), 404
   634	    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
   635	    if not shot:
   636	        return jsonify(error="找不到鏡頭"), 404
   637	    if "positive_prompt" in body:
   638	        shot["positive_prompt"] = str(body["positive_prompt"]).strip()[:2000]
   639	    if "video_provider" in body:
   640	        allowed = {"volcano", "volcano-plan", "minimax", "local-wan", "local-ltx", "local-comfy"}
   641	        if body["video_provider"] not in allowed:
   642	            return jsonify(error="unsupported video_provider"), 400
   643	        shot["video_provider"] = body["video_provider"]
   644	    if "camera" in body and body["camera"] in pipeline.CAMERAS:
   645	        shot["camera"] = body["camera"]
   646	        shot["camera_zh"] = pipeline.CAMERAS[body["camera"]]["zh"]
   647	    if "duration_seconds" in body:
   648	        try:
   649	            shot["duration_seconds"] = max(1.0, min(30.0, float(body["duration_seconds"])))
   650	        except (TypeError, ValueError):
   651	            pass
   652	    save_project(plan)
   653	    return jsonify(shot=shot)
   654	
   655	
   870	
   871	@app.post("/api/projects/<pid>/shots/<sid>/image")
   872	def api_shot_image(pid: str, sid: str):
   873	    body = request.get_json(silent=True) or {}
   874	    try:
   875	        plan = load_project(pid)
   876	    except (FileNotFoundError, ValueError):
   877	        return jsonify(error="找不到專案"), 404
   878	    provider, model = resolve("keyframe", plan, body)
   879	    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
   880	    if not shot:
   881	        return jsonify(error="找不到鏡頭"), 404
   882	
   883	    prompt = pipeline.compile_prompt(shot, plan)
   884	    size = {"16:9": "1280x720", "9:16": "720x1280", "1:1": "1024x1024", "4:3": "1024x768"}.get(
   885	        plan.get("ratio", "16:9"), "1024x1024")
   886	
   887	    # 角色一致性：把設定圖當參考圖送進模型
   888	    import base64 as _b64i
   889	
   890	    def _sheet_uri(name: str) -> str | None:
   891	        pth = media_dir(pid) / name
   892	        if not pth.is_file():
   893	            return None
   894	        ext = pth.suffix.lower().lstrip(".") or "png"
   895	        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
   896	        return f"data:image/{mime};base64,{_b64i.b64encode(pth.read_bytes()).decode()}"
   897	
   898	    cast_by_id = {c["id"]: c for c in (plan.get("cast") or [])}
   899	    refs: list[str] = []
   900	    for cid in shot.get("character_ids") or []:
   901	        ch = cast_by_id.get(cid)
   902	        if ch and ch.get("sheet"):
   903	            uri = _sheet_uri(ch["sheet"])
   904	            if uri:
   905	                refs.append(uri)
   906	    if not refs:
   907	        for ch in plan.get("cast") or []:
   908	            if ch.get("status") == "approved" and ch.get("sheet"):
   909	                uri = _sheet_uri(ch["sheet"])
   910	                if uri:
   911	                    refs.append(uri)
   912	            if len(refs) >= 2:
   913	                break
   914	
   915	    if body.get("chain"):
   916	        shots_all = plan.get("shots") or []
   917	        idx = next((i for i, x in enumerate(shots_all) if x["id"] == sid), None)
   918	        if idx:
   919	            prev = shots_all[idx - 1]
   920	            prev_video = prev.get("video")
   921	            if prev_video:
   922	                vpath = media_dir(pid) / prev_video
   923	                if vpath.is_file() and _ffbin("ffmpeg"):  # 沒裝 ffmpeg 就略過接續首幀
   924	                    chain_path = media_dir(pid) / f"chain-{sid}.jpg"
   925	                    subprocess.run(
   926	                        [_ffbin("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-sseof", "-0.15",
   927	                         "-i", str(vpath), "-frames:v", "1", "-q:v", "2", str(chain_path)],
   928	                        check=False,
   929	                    )
   930	                    if chain_path.is_file():
   931	                        refs.insert(0, f"data:image/jpeg;base64,{_b64i.b64encode(chain_path.read_bytes()).decode()}")
   932	
   933	    try:
   934	        result = providers.image(provider, model, prompt, size=size, references=refs or None)
   935	        if result.get("b64"):
   936	            import base64
   937	
   938	            data = base64.b64decode(result["b64"])
   939	            url = ""
   940	        else:
   941	            url = result.get("url") or ""
   942	            if not url:
   943	                raise ProviderError(provider, "回應沒有圖片 URL")
   944	            data = providers.download(url)
   945	    except ProviderError as exc:
   946	        return jsonify(error=str(exc)), 502
   947	
   948	    name = f"{sid}-{uuid.uuid4().hex[:6]}{_ext_from_bytes(data, url)}"
   949	    (media_dir(pid) / name).write_bytes(data)
   950	    shot["image"] = name
   951	    shot["status"] = "image_ready"
   952	    save_project(plan)
   953	    return jsonify(shot=shot, image_url=f"/media/{pid}/{name}", provider=provider, model=model)
   954	
   955	
   956	def _local_wan_worker(job: dict, plan_id: str, sid: str, prompt: str, duration: int, ratio: str, provider: str, steps: int | None = None) -> None:
   957	    """地端服務是同步端點（數分鐘），用背景執行緒跑並更新 job/shot。"""
   991	@app.post("/api/projects/<pid>/shots/<sid>/video")
   992	def api_shot_video(pid: str, sid: str):
   993	    body = request.get_json(silent=True) or {}
   994	    provider = body.get("provider")
   995	    try:
   996	        plan = load_project(pid)
   997	    except (FileNotFoundError, ValueError):
   998	        return jsonify(error="找不到專案"), 404
   999	    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
  1000	    if not shot:
  1001	        return jsonify(error="找不到鏡頭"), 404
  1002	
  1003	    route_provider, route_model = resolve("video", plan)
  1004	    provider = provider or shot.get("video_provider") or route_provider
  1005	    model = body.get("model") or (route_model if provider == route_provider else None) or {
  1006	        "volcano": "doubao-seedance-2-5-flash-261115",
  1007	        "volcano-plan": "doubao-seedance-2.5",
  1008	        "minimax": "MiniMax-H3",
  1009	        "local-wan": "wan2.2-ti2v-5b",
  1010	        "local-ltx": "ltxv-2b-0.9.x",
  1011	        "local-comfy": providers.comfyui.default("video") or "",
  1012	    }.get(provider, "doubao-seedance-2-5-flash-261115")
  1013	    prompt = pipeline.compile_prompt(shot, plan)
  1014	    duration = int(body.get("duration") or min(30, max(3, round(shot["duration_seconds"]))))
  1015	    duration = max(1, min(30, duration))
  1016	    steps = body.get("steps")
  1017	
  1018	    if provider in ("local-wan", "local-ltx"):
  1019	        job = {
  1020	            "id": uuid.uuid4().hex[:12],
  1021	            "kind": "video",
  1022	            "provider": provider,
  1023	            "model": "ltxv-2b-0.9.x" if provider == "local-ltx" else "wan2.2-ti2v-5b",
  1024	            "project_id": pid,
  1025	            "shot_id": sid,
  1026	            "task_id": f"local-{uuid.uuid4().hex[:8]}",
  1027	            "state": "running",
  1028	            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  1029	            "duration": duration,
  1030	            "source_asset_version_ids": _shot_image_version_ids(shot),
  1031	            "note": "地端同步生成，5s 約 2–4 分鐘",
  1032	        }
  1033	        save_job(job)
  1034	        shot["video_job"] = job["id"]
  1035	        shot["status"] = "video_queued"
  1036	        save_project(plan)
  1037	        threading.Thread(
  1038	            target=_local_wan_worker,
  1039	            args=(job, pid, sid, prompt, duration, plan.get("ratio", "16:9"), provider, steps),
  1040	            daemon=True,
  1041	        ).start()
  1042	        return jsonify(job=job)
  1043	
  1044	    # 各家的參數規格不同
  1045	    resolution = body.get("resolution", "720p")
  1046	    first_frame_uri = None
  1047	    if provider == "minimax":
  1048	        if str(model).startswith("MiniMax-H3"):
  1049	            duration = max(4, min(15, duration))
  1050	            resolution = body.get("resolution") or "768P"
  1051	            # I2V 一致性：若該鏡已有關鍵影格，預設當首幀
  1052	            if body.get("use_first_frame", True) and shot.get("image"):
  1053	                import base64 as _b64
  1054	
  1055	                img_path = media_dir(pid) / shot["image"]
  1056	                if img_path.is_file():
  1057	                    ext = img_path.suffix.lower().lstrip(".") or "png"
  1058	                    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
  1059	                    first_frame_uri = f"data:image/{mime};base64,{_b64.b64encode(img_path.read_bytes()).decode()}"
  1060	        else:
  1061	            duration = 10 if duration > 6 else 6
  1062	            resolution = body.get("resolution") or "768P"
  1063	    elif provider == "local-comfy" and body.get("use_first_frame", True) and shot.get("image"):
  1064	        img_path = media_dir(pid) / shot["image"]
  1065	        if img_path.is_file():
  1066	            first_frame_uri = _data_uri(img_path)  # workflow 沒有 {{image}} 時會自動忽略
  1067	
  1068	    try:
  1069	        created = providers.video_create(
  1070	            provider, model, prompt, duration=duration,
  1071	            resolution=resolution, ratio=plan.get("ratio", "16:9"),
  1072	            first_frame_data_uri=first_frame_uri,
  1073	        )
  1074	    except ProviderError as exc:
  1075	        return jsonify(error=str(exc)), 502
  1076	
  1077	    job = {
  1078	        "id": uuid.uuid4().hex[:12],
  1079	        "kind": "video",
  1080	        "provider": provider,
  1081	        "model": model,
  1082	        "project_id": pid,
  1083	        "shot_id": sid,
  1084	        "task_id": created["task_id"],
  1085	        "state": "queued",
  1086	        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  1087	        "duration": duration,
  1088	        "source_asset_version_ids": _shot_image_version_ids(shot),
  1089	    }
  1090	    save_job(job)
  1091	    shot["video_job"] = job["id"]
  1092	    shot["status"] = "video_queued"
  1093	    save_project(plan)
  1094	    return jsonify(job=job)
  1095	
  1096	
  1097	@app.get("/api/jobs/<jid>")
  1098	def api_job_status(jid: str):
  1099	    try:
  1100	        job = load_job(jid)
  1101	    except (FileNotFoundError, ValueError):
  1102	        return jsonify(error="找不到任務"), 404
  1103	    if job.get("provider") in ("local-wan", "local-ltx"):
  1104	        # 背景執行緒直接更新 job 檔；不需要向 Provider 輪詢
  1105	        return jsonify(job=job)
  1106	    try:
  1107	        state = providers.video_poll(job["provider"], job["task_id"], job.get("model"))
  1108	    except ProviderError as exc:
  1109	        job["state"] = "error"
  1110	        job["message"] = str(exc)[:300]
  1111	        save_job(job)
  1112	        if job.get("node_id"):
  1113	            _canvas_job_finish(job)
  1114	        return jsonify(job=job)
  1115	
  1116	    if state["state"] == "succeeded":
  1117	        url = state.get("url")
  1118	        if not url:
  1119	            job.update(state="error", message="模型回報成功但沒有 URL")
  1120	            save_job(job)
  1121	            if job.get("node_id"):
  1122	                _canvas_job_finish(job)
  1123	            return jsonify(job=job)
  1124	        try:
  1125	            data = providers.download(url, timeout=300)
  1126	        except ProviderError as exc:
  1127	            job.update(state="error", message=str(exc)[:300])
  1128	            save_job(job)
  1129	            if job.get("node_id"):
  1130	                _canvas_job_finish(job)
  1131	            return jsonify(job=job)
  1132	        vext = ".webm" if ".webm" in (url or "").lower() else ".mp4"
  1133	        name = f"{job['shot_id']}-{uuid.uuid4().hex[:6]}{vext}"
  1134	        (media_dir(job["project_id"]) / name).write_bytes(data)
  1135	        job.update(state="succeeded", video=name, video_url=f"/media/{job['project_id']}/{name}")
  1136	        try:
  1137	            plan = load_project(job["project_id"])
  1138	            shot = next((s for s in plan["shots"] if s["id"] == job["shot_id"]), None)
  1139	            if shot:
  1140	                shot["video"] = name
  1141	                shot["status"] = "video_ready"
  1142	                shot["video_meta"] = {
  1143	                    "provider": job["provider"],
  1144	                    "model": job.get("model"),
  1145	                    "task_id": job.get("task_id"),
  1146	                    "requested_seconds": job.get("duration"),
  1147	                    "prompt": shot.get("positive_prompt"),
  1148	                    "camera": shot.get("camera"),
  1149	                    "camera_zh": shot.get("camera_zh"),
  1150	                    "character_ids": shot.get("character_ids") or [],
  1151	                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  1152	                    "file": name,
  1153	                    "size_bytes": (media_dir(job["project_id"]) / name).stat().st_size,
  1154	                }
  1155	                save_project(plan)
  1156	        except (FileNotFoundError, ValueError):
  1157	            pass
  1158	    else:
  1159	        job["state"] = state["state"]
  1160	        if state.get("message"):
  1161	            job["message"] = str(state["message"])[:300]
  1162	    save_job(job)
  1163	    if job.get("node_id"):
  1164	        _canvas_job_finish(job)
  1165	    return jsonify(job=job)
  1166	
  1167	

--- assets ---
  1200	    save_project(plan)
  1201	    return jsonify(ok=True, narration=plan["narration"])
  1202	
  1203	
  1204	# --------------------------------------------------------------------- media/docs
  1205	ALLOWED_UPLOAD_EXT = {".mp4", ".mov", ".webm", ".png", ".jpg", ".jpeg", ".webp", ".mp3", ".wav", ".m4a"}
  1206	
  1207	
  1208	@app.post("/api/projects/<pid>/uploads")
  1209	def api_upload(pid: str):
  1210	    """上傳素材（影片/圖片/音訊）到專案的 media 目錄，回傳可直接播放的 URL。"""
  1211	    try:
  1212	        load_project(pid)  # 確認專案存在
  1213	    except (FileNotFoundError, ValueError):
  1214	        return jsonify(error="找不到專案"), 404
  1215	    files = request.files.getlist("files") or ([request.files["file"]] if "file" in request.files else [])
  1216	    if not files:
  1217	        return jsonify(error="沒有檔案"), 400
  1218	    saved = []
  1219	    dest_dir = media_dir(pid)
  1220	    for f in files:
  1221	        ext = Path(f.filename or "").suffix.lower()
  1222	        if ext not in ALLOWED_UPLOAD_EXT:
  1223	            return jsonify(error=f"不支援的格式：{ext or '(無副檔名)'}"), 400
  1224	        name = f"upload-{uuid.uuid4().hex[:8]}{ext}"
  1225	        f.save(dest_dir / name)
  1226	        saved.append({"name": name, "url": f"/media/{pid}/{name}",
  1227	                      "size": (dest_dir / name).stat().st_size})
  1228	    return jsonify(uploads=saved)
  1229	
  1230	
  1231	@app.get("/api/projects/<pid>/uploads")
  1232	def api_uploads_list(pid: str):
  1233	    try:
  1234	        load_project(pid)
  1235	    except (FileNotFoundError, ValueError):
  1236	        return jsonify(error="找不到專案"), 404
  1237	    d = media_dir(pid)
  1238	    items = sorted(({"name": p.name, "url": f"/media/{pid}/{p.name}", "size": p.stat().st_size}
  1239	                    for p in d.glob("upload-*")), key=lambda x: x["name"], reverse=True)
  1240	    return jsonify(uploads=items)
  1241	
  1242	
  1243	ASSET_TYPES = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
  1244	               ".mp4": "video", ".mov": "video", ".webm": "video",
  1245	               ".mp3": "audio", ".wav": "audio", ".m4a": "audio"}
  1246	
  1247	
  1248	@app.get("/api/assets")
  1249	def api_assets():
  1250	    """素材庫：彙整所有專案 media 目錄下的圖片／影片／音訊（新到舊）。"""
  1251	    items = []
  1252	    for proj in list_projects():
  1253	        d = media_dir(proj["id"])
  1254	        for f in d.iterdir():
  1255	            kind = ASSET_TYPES.get(f.suffix.lower())
  1256	            if not kind or not f.is_file():
  1257	                continue
  1258	            st = f.stat()
  1259	            items.append({"name": f.name, "type": kind, "size": st.st_size, "mtime": st.st_mtime,
  1260	                          "url": f"/media/{proj['id']}/{f.name}",
  1261	                          "project_id": proj["id"], "project_title": proj.get("title") or proj["id"]})
  1262	    items.sort(key=lambda x: x["mtime"], reverse=True)
  1263	    return jsonify(assets=items[:500])
  1264	
  1265	
  1266	# --------------------------------------------------------------------- canvas（節點工作流）
  1267	CANVAS_KINDS = {"text": "script", "image": "keyframe", "video": "video", "audio": "tts", "compose": ""}
  1268	COMPOSE_TRANSITIONS = {"cut", "fade", "fadeblack", "dissolve"}
  1269	CANVAS_RATIOS = {"16:9": "1280x720", "9:16": "720x1280", "1:1": "1024x1024", "4:3": "1024x768",
  1270	                 "3:4": "768x1024", "21:9": "1512x648"}
  1271	_NODE_ID = re.compile(r"N\d{1,5}")
  1272	_MEDIA_NAME = re.compile(r"[A-Za-z0-9._-]{1,80}")
  1273	_KIND_EXTS = {
  1274	    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif"},
  1275	    "video": {".mp4", ".webm", ".mov", ".m4v"},
  1276	    "audio": {".mp3", ".wav", ".m4a", ".ogg"},
  1277	}
  1278	
  1279	
  1280	def _clean_params(kind: str, params: dict) -> dict:

--- canvas/media scopes ---
  1339	def _compose_clips(canvas: dict, node: dict) -> list[dict]:
  1340	    """上游影片節點，依面板排序；沒排過的依「分鏡 N」號碼、再依位置。"""
  1341	    by_id = {n["id"]: n for n in canvas.get("nodes") or []}
  1342	    ups = [by_id[e["from"]] for e in canvas.get("edges") or [] if e["to"] == node["id"] and e["from"] in by_id]
  1343	    ups = [n for n in ups if n["kind"] == "video" and (n.get("output") or {}).get("type") == "video"]
  1344	    def natural(n):
  1345	        m = re.search(r"分鏡\s*(\d+)", n.get("title") or "")
  1346	        return (int(m.group(1)) if m else 9999, n.get("y", 0), n.get("x", 0))
  1347	    saved = {c["id"]: (i, c) for i, c in enumerate((node.get("params") or {}).get("clips") or [])}
  1348	    ups.sort(key=lambda n: (saved[n["id"]][0] if n["id"] in saved else 10_000, natural(n)))
  1349	    out = []
  1350	    for n in ups:
  1351	        c = saved.get(n["id"], (0, {}))[1]
  1352	        out.append({"node": n, "on": c.get("on", True), "cut_in": c.get("cut_in", 0.0), "cut_out": c.get("cut_out", 0.0),
  1353	                    "orig": c.get("orig", "keep"), "lines": c.get("lines") or []})
  1354	    return out
  1355	
  1356	
  1357	def _compose_run(pid: str, canvas: dict, node: dict) -> dict:
  1358	    import subprocess as _sp
  1359	
  1360	    ffmpeg = _ffbin("ffmpeg")
  1361	    if not ffmpeg or not _ffbin("ffprobe"):
  1362	        raise RuntimeError("伺服器找不到 ffmpeg／ffprobe（brew install ffmpeg）")
  1363	    clips = [c for c in _compose_clips(canvas, node) if c["on"]]
  1364	    if not clips:
  1365	        raise RuntimeError("請把已生成完成的影片節點連到這個合成節點")
  1366	    params = node.get("params") or {}
  1367	    trans, tdur = params.get("transition", "cut"), float(params.get("tdur") or 0.5)
  1368	    mdir = media_dir(pid)
  1369	    items = []
  1370	    for c in clips:
  1371	        f = (c["node"]["output"] or {}).get("file") or ""
  1372	        path = mdir / f
  1373	        if not _MEDIA_NAME.fullmatch(f) or not path.is_file():
  1374	            raise RuntimeError(f"{c['node'].get('title')} 的影片檔不存在")
  1375	        dur, has_a, size = _ffprobe(path)
  1376	        a = min(c["cut_in"], max(0.0, dur - 0.5))
  1377	        b = max(a + 0.5, dur - c["cut_out"])
  1378	        items.append({"path": path, "a": a, "b": b, "d": b - a, "audio": has_a, "size": size,
  1379	                      "vol": {"keep": 1.0, "duck": 0.25, "mute": 0.0}.get(c.get("orig"), 1.0), "lines": c.get("lines") or []})
  1380	    W, H = items[0]["size"]
  1381	    W, H = W - W % 2, H - H % 2
  1382	    if trans != "cut" and len(items) > 1:
  1383	        tdur = min(tdur, min(it["d"] for it in items) / 2)
  1384	    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
  1385	    for it in items:
  1386	        args += ["-i", str(it["path"])]
  1387	    for it in items:  # 沒音軌的片段補靜音
  1388	        if not it["audio"]:
  1389	            args += ["-f", "lavfi", "-t", f"{it['d']:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
  1390	    fc, silent_idx = [], len(items)
  1391	    for i, it in enumerate(items):
  1392	        fc.append(f"[{i}:v]trim=start={it['a']:.3f}:end={it['b']:.3f},setpts=PTS-STARTPTS,"
  1393	                  f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
  1394	                  f"setsar=1,fps=24,format=yuv420p[v{i}]")
  1395	        if it["audio"]:
  1396	            fc.append(f"[{i}:a]atrim=start={it['a']:.3f}:end={it['b']:.3f},asetpts=PTS-STARTPTS,"
  1397	                      f"aresample=44100,aformat=channel_layouts=stereo,volume={it['vol']:.2f}[a{i}]")
  1398	        else:
  1399	            fc.append(f"[{silent_idx}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}]")
  1400	            silent_idx += 1
  1401	    n = len(items)
  1402	    if trans == "cut" or n == 1:
  1403	        fc.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vo][ao]")
  1404	    else:
  1405	        xf = {"fade": "fade", "fadeblack": "fadeblack", "dissolve": "dissolve"}[trans]
  1406	        prev_v, prev_a, offset = "v0", "a0", 0.0
  1407	        for i in range(1, n):
  1408	            offset += items[i - 1]["d"] - tdur
  1409	            ov, oa = ("vo", "ao") if i == n - 1 else (f"vx{i}", f"ax{i}")
  1410	            fc.append(f"[{prev_v}][v{i}]xfade=transition={xf}:duration={tdur:.3f}:offset={offset:.3f}[{ov}]")
  1411	            fc.append(f"[{prev_a}][a{i}]acrossfade=d={tdur:.3f}[{oa}]")
  1412	            prev_v, prev_a = ov, oa
  1413	    # 台詞／口白：依角色聲音表 TTS，對齊每段在成片中的起點
  1414	    dialog = []
  1415	    if any(it["lines"] for it in items):
  1416	        cast = voices.role_map(load_project(pid))
  1417	        tprov, tmodel = resolve("tts", load_project(pid))
  1418	        start = 0.0
  1419	        for i, it in enumerate(items):
  1420	            t = start + 0.3
  1421	            for ln in it["lines"]:
  1422	                role = cast.get(ln["role"]) or cast.get("narrator") or voices.clean_role({"id": "narrator"})
  1423	                f = _tts_cached(pid, tprov, tmodel, ln["text"], role)
  1424	                d, _, _ = _ffprobe(mdir / f)
  1425	                dialog.append((mdir / f, t))
  1426	                t += d + 0.25
  1427	            start += it["d"] - (tdur if trans != "cut" and n > 1 else 0)
  1428	    base_idx = len(items) + sum(1 for it in items if not it["audio"])
  1429	    for k, (path, t) in enumerate(dialog):
  1430	        args += ["-i", str(path)]
  1431	        ms = int(t * 1000)
  1432	        fc.append(f"[{base_idx + k}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[d{k}]")
  1433	    out_a = "ao"
  1434	    if dialog:
  1435	        fc.append("[ao]" + "".join(f"[d{k}]" for k in range(len(dialog)))
  1436	                  + f"amix=inputs={len(dialog) + 1}:duration=first:dropout_transition=0:normalize=0[am]")
  1437	        out_a = "am"
  1438	    name = f"compose-{node['id']}-{uuid.uuid4().hex[:6]}.mp4"
  1439	    args += ["-filter_complex", ";".join(fc), "-map", "[vo]", "-map", f"[{out_a}]",
  1440	             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
  1441	             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(mdir / name)]
  1442	    r = _sp.run(args, capture_output=True, text=True, timeout=900)
  1443	    if r.returncode != 0:
  1444	        raise RuntimeError("ffmpeg 合成失敗：" + (r.stderr or "")[-240:])
  1445	    total, _, _ = _ffprobe(mdir / name)
  1446	    return {"type": "video", "file": name, "url": f"/media/{pid}/{name}",
  1447	            "duration": round(total, 2), "clips": len(items), "transition": trans, "lines": len(dialog)}
  1448	
  1449	
  1450	def _tts_cached(pid: str, provider: str, model: str, text: str, role: dict) -> str:
  1451	    """同一音色＋文字只合成一次（存在專案 media）。"""
  1452	    import hashlib
  1453	
  1510	    return {"nodes": nodes, "edges": edges, "viewport": viewport}
  1511	
  1512	
  1513	@app.get("/api/projects/<pid>/canvas")
  1514	def api_canvas_get(pid: str):
  1515	    try:
  1516	        plan = load_project(pid)
  1517	    except (FileNotFoundError, ValueError):
  1518	        return jsonify(error="找不到專案"), 404
  1519	    return jsonify(canvas=plan.get("canvas") or _default_canvas(), title=plan.get("title"))
  1520	
  1521	
  1522	def _canvas_text_context(plan: dict) -> str:
  1523	    """畫布文字節點沒有上游時的專案脈絡：作品腳本＋現有分鏡。
  1630	        if asset_version_id and v.get("asset_version_id") == asset_version_id:
  1631	            return v
  1632	    return None
  1633	
  1634	
  1635	def _media_file_ok(pid: str, file: str) -> bool:
  1636	    """驗證單一素材檔名合法、存在於本專案媒體根內且為一般檔案（含 symlink 逃逸防護）。"""
  1637	    file = str(file or "")
  1638	    if not _MEDIA_NAME.fullmatch(file) or file in (".", "..") or "/" in file or "\\" in file:
  1639	        return False
  1640	    try:
  1641	        path = (media_dir(pid) / file).resolve()
  1642	    except (OSError, ValueError):
  1643	        return False
  1644	    try:
  1645	        path.relative_to(media_dir(pid).resolve())
  1646	    except ValueError:
  1647	        return False  # symlink 指向媒體根外
  1648	    return path.is_file()
  1649	
  1650	
  1651	def _media_scope_ok(pid: str, node: dict) -> bool:
  1652	    """F07：驗證輸出素材確實存在於本專案媒體根內、為一般檔案（含 symlink 逃逸防護）。"""
  1653	    out = node.get("output") or {}
  1654	    file = str(out.get("file") or "")
  1655	    if not _media_file_ok(pid, file):
  1656	        return False
  1657	    url = str(out.get("url") or "")
  1658	    if url:
  1659	        m = re.search(r"/media/([a-f0-9]{10})/", url)
  1660	        if m and m.group(1) != pid:
  1661	            return False
  1662	    return True
  1663	
  1664	
  1665	def _active_version(shot: dict, kind: str) -> dict | None:
  1666	    """正式（active）版本的 version 紀錄：優先 active_*_version_id（F09 唯一指標），
  1760	@app.post("/api/projects/<pid>/canvas/run")
  1761	def api_canvas_run(pid: str):
  1762	    """執行單一節點：文字／圖片／配音同步完成；影片建立任務後用 /api/jobs/<id> 輪詢。
  1763	
  1764	    Provider 呼叫在鎖外執行；任何寫回（F01）都在 project_lock 內重讀節點後才 save，
  1765	    避免以請求開始時的舊快照覆蓋並發提交。"""
  1766	    body = request.get_json(silent=True) or {}
  1767	    nid = str(body.get("node_id", ""))
  1768	    try:
  1769	        plan = load_project(pid)
  1770	    except (FileNotFoundError, ValueError):
  1771	        return jsonify(error="找不到專案"), 404
  1772	    canvas = plan.get("canvas") or {}
  1773	    node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid), None)
  1774	    if not node:
  1775	        return jsonify(error="找不到節點（請先儲存畫布）"), 404
  1776	
  1777	    def commit(mutate):
  1778	        """F01：鎖內重讀並寫回節點。回傳 (plan, node)；節點消失回傳 (plan, None)。"""
  1779	        with project_lock(pid):
  1780	            try:
  1781	                p = load_project(pid)
  1782	            except (FileNotFoundError, ValueError):
  1783	                return None, None
  1784	            n = next((n for n in (p.get("canvas") or {}).get("nodes") or [] if n["id"] == nid), None)
  1785	            if n is None:
  1786	                return p, None
  1787	            mutate(n)
  1788	            save_project(p)
  1789	            return p, n
  1790	
  1791	    if node["kind"] == "compose":
  1792	        try:
  1793	            out = _compose_run(pid, canvas, node)
  1794	        except (RuntimeError, OSError, ValueError) as exc:
  1795	            _p, n = commit(lambda n: n.update(status="error", message=str(exc)[:300]))
  1796	            return jsonify(error=str(exc)[:300], node=n), 400
  1797	        _p, n = commit(lambda n: n.update(output=out, status="done", message=None, job_id=None,
  1798	                                          ran={"provider": "ffmpeg", "model": out["transition"],
  1799	                                               "at": time.strftime("%Y-%m-%d %H:%M:%S")}))
  1800	        return jsonify(node=n)
  1801	
  1802	    texts, images = _canvas_upstream(canvas, nid)
  1803	    prompt = "\n".join([*texts, node.get("prompt", "")]).strip()
  1804	    if not prompt and node["kind"] != "video":
  1805	        return jsonify(error="請輸入提示詞，或連接上游文字節點"), 400
  1806	    provider, model = _canvas_model(node, plan)
  1807	    params = node.get("params") or {}
  1808	    ratio = params.get("ratio") if params.get("ratio") in CANVAS_RATIOS else "16:9"
  1809	
  1810	    def done(output: dict, *, negative: str = "", src_ids: list[str] | None = None,
  1811	             params: dict | None = None):
  1812	        gid = f"g_{uuid.uuid4().hex[:12]}"
  1813	        gen = {"provider": provider, "model": model, "prompt": prompt, "negative": negative,
  1814	               "params": params or {}, "source_asset_version_ids": list(src_ids or []),
  1815	               "source_job_id": None}
  1816	        output = {**output, "generation_id": gid, "generation": gen}
  1817	        _p, n = commit(lambda n: n.update(output=output, status="done", message=None, job_id=None,
  1818	                                          ran={"provider": provider, "model": model, "generation_id": gid,
  1819	                                               "at": time.strftime("%Y-%m-%d %H:%M:%S")}))
  1820	        return jsonify(node=n)

--- director reads ---
  2065	
  2066	
  2067	def _director_now() -> str:
  2068	    return time.strftime("%Y-%m-%d %H:%M:%S")
  2069	
  2070	
  2071	def _director_new_conversation(plan: dict, title: str = "") -> dict:
  2072	    """建立一則新的導演對話：具備穩定 id，並可關聯（可選）一個 Workbench 作品 session（work_id）。"""
  2073	    return {
  2074	        "id": uuid.uuid4().hex[:10],
  2075	        "project_id": plan.get("id", ""),
  2076	        "work_id": "",          # 關聯的 Workbench 作品（session sid），未綁定前為空
  2077	        "title": str(title)[:60],
  2078	        "mode": "original",
  2079	        "messages": [],
  2080	        "created_at": _director_now(),
  2081	        "updated_at": _director_now(),
  2082	    }
  2083	
  2084	
  2085	def _director(plan: dict) -> dict:
  2086	    """Director 資料容器：conversations（1 Project → 多對話）＋ settings（專案層預設）＋ active_conversation_id。
  2087	
  2088	    惰性升級：舊版 plan["director"] = {"messages": [...]}（專案層 flat 清單）會保留為單一對話，不刪除任何歷史。"""
  2089	    d = plan.setdefault("director", {})
  2090	    if not isinstance(d, dict):
  2091	        d = plan["director"] = {}
  2092	    d.setdefault("conversations", {})
  2093	    d.setdefault("settings", {})
  2094	    if "messages" in d and not d["conversations"]:
  2095	        legacy = d.pop("messages") or []
  2096	        conv = _director_new_conversation(plan, "舊對話")
  2097	        conv["id"] = "legacy0001"  # 穩定 id：避免每次讀取都重新生成，直到首次寫入才正式落盤
  2098	        conv["messages"] = legacy
  2099	        if legacy:
  2100	            conv["created_at"] = legacy[0].get("at") or conv["created_at"]
  2101	            conv["updated_at"] = legacy[-1].get("at") or conv["updated_at"]
  2102	        d["conversations"][conv["id"]] = conv
  2103	        d.setdefault("active_conversation_id", conv["id"])
  2104	    return d
  2105	
  2106	
  2107	def _director_summary(conv: dict) -> dict:
  2108	    msgs = conv.get("messages") or []
  2109	    first_user = next((m for m in msgs if m.get("role") == "user"), None)
  2110	    return {
  2204	@app.get("/api/projects/<pid>/director")
  2205	def api_director_get(pid: str):
  2206	    try:
  2207	        plan = load_project(pid)
  2208	    except (FileNotFoundError, ValueError):
  2209	        return jsonify(error="找不到專案"), 404
  2210	    d = _director(plan)
  2211	    convs = sorted((_director_summary(c) for c in d["conversations"].values()),
  2212	                   key=lambda x: x["updated_at"], reverse=True)
  2213	    active = d.get("active_conversation_id") or (convs[0]["id"] if convs else "")
  2214	    return jsonify(conversations=convs, active_conversation_id=active,
  2215	                   title=plan.get("title"), settings=d.get("settings") or {})
  2216	
  2217	
  2218	@app.post("/api/projects/<pid>/director")
  2219	def api_director_create(pid: str):
  2220	    body = request.get_json(silent=True) or {}
  2221	    try:
  2222	        plan = load_project(pid)
  2223	    except (FileNotFoundError, ValueError):
  2224	        return jsonify(error="找不到專案"), 404
  2225	    d = _director(plan)
  2226	    conv = _director_new_conversation(plan, body.get("title") or "")
  2227	    d["conversations"][conv["id"]] = conv
  2228	    d["active_conversation_id"] = conv["id"]
  2229	    save_project(plan)
  2230	    return jsonify(conversation=conv)
  2231	
  2232	
  2233	@app.get("/api/projects/<pid>/director/<conv_id>")
  2234	def api_director_conv_get(pid: str, conv_id: str):
  2235	    try:
  2236	        plan = load_project(pid)
  2237	    except (FileNotFoundError, ValueError):
  2238	        return jsonify(error="找不到專案"), 404
  2239	    conv = _director(plan)["conversations"].get(conv_id)
  2240	    if conv is None:
  2241	        return jsonify(error="找不到對話"), 404
  2242	    return jsonify(conversation=conv)
  2243	
  2244	
  2245	@app.patch("/api/projects/<pid>/director/<conv_id>")
  2246	def api_director_conv_patch(pid: str, conv_id: str):
  2247	    """重新命名對話／綁定（或解除）作品 session／切換模式。"""

--- app tail ---
  3260	        ]
  3261	    text = "\n".join(lines)
  3262	    out = DATA / "projects" / f"{pid}-report.md"
  3263	    out.write_text(text, encoding="utf-8")
  3264	    return jsonify(markdown=text, path=str(out))
  3265	
  3266	
  3267	@app.get("/media/<pid>/<name>")
  3268	def media_file(pid: str, name: str):
  3269	    if not re.fullmatch(r"[a-f0-9]{10}", pid) or "/" in name or ".." in name:
  3270	        abort(404)
  3271	    directory = DATA / "media" / pid
  3272	    if not directory.is_dir():
  3273	        abort(404)
  3274	    return send_from_directory(directory, name)
  3275	
  3276	
  3277	def _doc_slugs() -> list[str]:
  3278	    return sorted(p.stem for p in DOCS.glob("*.md"))
  3279	
  3280	
  3281	@app.get("/api/docs")
  3282	def api_docs_list():
  3283	    return jsonify(docs=_doc_slugs())
  3284	
  3285	
  3286	@app.get("/api/docs/<slug>")
  3287	def api_doc(slug: str):
  3288	    if not re.fullmatch(r"[a-z0-9\-]+", slug):
  3289	        return jsonify(error="invalid slug"), 400
  3290	    path = DOCS / f"{slug}.md"
  3291	    if not path.is_file():
  3292	        return jsonify(error="找不到文件"), 404
  3293	    return jsonify(slug=slug, markdown=path.read_text(encoding="utf-8"))
  3294	
  3295	
  3296	if __name__ == "__main__":
  3297	    import os
  3298	    import waitress
  3299	
  3300	    _port = int(os.environ.get("REACH_PORT") or 35350)
  3301	    # 匿名開發模式（無 DATABASE_URL 且 APP_ENV=development）只綁本機，避免 LAN 上完全開放
  3302	    _host = "127.0.0.1" if iam_http._dev_anonymous() else "0.0.0.0"
  3303	    print(f"REACH AI Video Studio → http://{_host}:{_port}/", flush=True)
  3304	    waitress.serve(app, host=_host, port=_port, threads=8)

exec
/bin/zsh -lc "nl -ba app.py | sed -n '991,1167p;1248,1279p;1450,1466p;2960,3140p'; printf '\\n--- voices module ---\\n'; nl -ba reach_video/voices.py | sed -n '1,340p'; printf '\\n--- IAM db/service ---\\n'; nl -ba reach_video/iam/db.py; nl -ba reach_video/iam/service.py | sed -n '1,135p;190,300p'" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 203ms:
   991	@app.post("/api/projects/<pid>/shots/<sid>/video")
   992	def api_shot_video(pid: str, sid: str):
   993	    body = request.get_json(silent=True) or {}
   994	    provider = body.get("provider")
   995	    try:
   996	        plan = load_project(pid)
   997	    except (FileNotFoundError, ValueError):
   998	        return jsonify(error="找不到專案"), 404
   999	    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
  1000	    if not shot:
  1001	        return jsonify(error="找不到鏡頭"), 404
  1002	
  1003	    route_provider, route_model = resolve("video", plan)
  1004	    provider = provider or shot.get("video_provider") or route_provider
  1005	    model = body.get("model") or (route_model if provider == route_provider else None) or {
  1006	        "volcano": "doubao-seedance-2-5-flash-261115",
  1007	        "volcano-plan": "doubao-seedance-2.5",
  1008	        "minimax": "MiniMax-H3",
  1009	        "local-wan": "wan2.2-ti2v-5b",
  1010	        "local-ltx": "ltxv-2b-0.9.x",
  1011	        "local-comfy": providers.comfyui.default("video") or "",
  1012	    }.get(provider, "doubao-seedance-2-5-flash-261115")
  1013	    prompt = pipeline.compile_prompt(shot, plan)
  1014	    duration = int(body.get("duration") or min(30, max(3, round(shot["duration_seconds"]))))
  1015	    duration = max(1, min(30, duration))
  1016	    steps = body.get("steps")
  1017	
  1018	    if provider in ("local-wan", "local-ltx"):
  1019	        job = {
  1020	            "id": uuid.uuid4().hex[:12],
  1021	            "kind": "video",
  1022	            "provider": provider,
  1023	            "model": "ltxv-2b-0.9.x" if provider == "local-ltx" else "wan2.2-ti2v-5b",
  1024	            "project_id": pid,
  1025	            "shot_id": sid,
  1026	            "task_id": f"local-{uuid.uuid4().hex[:8]}",
  1027	            "state": "running",
  1028	            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  1029	            "duration": duration,
  1030	            "source_asset_version_ids": _shot_image_version_ids(shot),
  1031	            "note": "地端同步生成，5s 約 2–4 分鐘",
  1032	        }
  1033	        save_job(job)
  1034	        shot["video_job"] = job["id"]
  1035	        shot["status"] = "video_queued"
  1036	        save_project(plan)
  1037	        threading.Thread(
  1038	            target=_local_wan_worker,
  1039	            args=(job, pid, sid, prompt, duration, plan.get("ratio", "16:9"), provider, steps),
  1040	            daemon=True,
  1041	        ).start()
  1042	        return jsonify(job=job)
  1043	
  1044	    # 各家的參數規格不同
  1045	    resolution = body.get("resolution", "720p")
  1046	    first_frame_uri = None
  1047	    if provider == "minimax":
  1048	        if str(model).startswith("MiniMax-H3"):
  1049	            duration = max(4, min(15, duration))
  1050	            resolution = body.get("resolution") or "768P"
  1051	            # I2V 一致性：若該鏡已有關鍵影格，預設當首幀
  1052	            if body.get("use_first_frame", True) and shot.get("image"):
  1053	                import base64 as _b64
  1054	
  1055	                img_path = media_dir(pid) / shot["image"]
  1056	                if img_path.is_file():
  1057	                    ext = img_path.suffix.lower().lstrip(".") or "png"
  1058	                    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
  1059	                    first_frame_uri = f"data:image/{mime};base64,{_b64.b64encode(img_path.read_bytes()).decode()}"
  1060	        else:
  1061	            duration = 10 if duration > 6 else 6
  1062	            resolution = body.get("resolution") or "768P"
  1063	    elif provider == "local-comfy" and body.get("use_first_frame", True) and shot.get("image"):
  1064	        img_path = media_dir(pid) / shot["image"]
  1065	        if img_path.is_file():
  1066	            first_frame_uri = _data_uri(img_path)  # workflow 沒有 {{image}} 時會自動忽略
  1067	
  1068	    try:
  1069	        created = providers.video_create(
  1070	            provider, model, prompt, duration=duration,
  1071	            resolution=resolution, ratio=plan.get("ratio", "16:9"),
  1072	            first_frame_data_uri=first_frame_uri,
  1073	        )
  1074	    except ProviderError as exc:
  1075	        return jsonify(error=str(exc)), 502
  1076	
  1077	    job = {
  1078	        "id": uuid.uuid4().hex[:12],
  1079	        "kind": "video",
  1080	        "provider": provider,
  1081	        "model": model,
  1082	        "project_id": pid,
  1083	        "shot_id": sid,
  1084	        "task_id": created["task_id"],
  1085	        "state": "queued",
  1086	        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  1087	        "duration": duration,
  1088	        "source_asset_version_ids": _shot_image_version_ids(shot),
  1089	    }
  1090	    save_job(job)
  1091	    shot["video_job"] = job["id"]
  1092	    shot["status"] = "video_queued"
  1093	    save_project(plan)
  1094	    return jsonify(job=job)
  1095	
  1096	
  1097	@app.get("/api/jobs/<jid>")
  1098	def api_job_status(jid: str):
  1099	    try:
  1100	        job = load_job(jid)
  1101	    except (FileNotFoundError, ValueError):
  1102	        return jsonify(error="找不到任務"), 404
  1103	    if job.get("provider") in ("local-wan", "local-ltx"):
  1104	        # 背景執行緒直接更新 job 檔；不需要向 Provider 輪詢
  1105	        return jsonify(job=job)
  1106	    try:
  1107	        state = providers.video_poll(job["provider"], job["task_id"], job.get("model"))
  1108	    except ProviderError as exc:
  1109	        job["state"] = "error"
  1110	        job["message"] = str(exc)[:300]
  1111	        save_job(job)
  1112	        if job.get("node_id"):
  1113	            _canvas_job_finish(job)
  1114	        return jsonify(job=job)
  1115	
  1116	    if state["state"] == "succeeded":
  1117	        url = state.get("url")
  1118	        if not url:
  1119	            job.update(state="error", message="模型回報成功但沒有 URL")
  1120	            save_job(job)
  1121	            if job.get("node_id"):
  1122	                _canvas_job_finish(job)
  1123	            return jsonify(job=job)
  1124	        try:
  1125	            data = providers.download(url, timeout=300)
  1126	        except ProviderError as exc:
  1127	            job.update(state="error", message=str(exc)[:300])
  1128	            save_job(job)
  1129	            if job.get("node_id"):
  1130	                _canvas_job_finish(job)
  1131	            return jsonify(job=job)
  1132	        vext = ".webm" if ".webm" in (url or "").lower() else ".mp4"
  1133	        name = f"{job['shot_id']}-{uuid.uuid4().hex[:6]}{vext}"
  1134	        (media_dir(job["project_id"]) / name).write_bytes(data)
  1135	        job.update(state="succeeded", video=name, video_url=f"/media/{job['project_id']}/{name}")
  1136	        try:
  1137	            plan = load_project(job["project_id"])
  1138	            shot = next((s for s in plan["shots"] if s["id"] == job["shot_id"]), None)
  1139	            if shot:
  1140	                shot["video"] = name
  1141	                shot["status"] = "video_ready"
  1142	                shot["video_meta"] = {
  1143	                    "provider": job["provider"],
  1144	                    "model": job.get("model"),
  1145	                    "task_id": job.get("task_id"),
  1146	                    "requested_seconds": job.get("duration"),
  1147	                    "prompt": shot.get("positive_prompt"),
  1148	                    "camera": shot.get("camera"),
  1149	                    "camera_zh": shot.get("camera_zh"),
  1150	                    "character_ids": shot.get("character_ids") or [],
  1151	                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  1152	                    "file": name,
  1153	                    "size_bytes": (media_dir(job["project_id"]) / name).stat().st_size,
  1154	                }
  1155	                save_project(plan)
  1156	        except (FileNotFoundError, ValueError):
  1157	            pass
  1158	    else:
  1159	        job["state"] = state["state"]
  1160	        if state.get("message"):
  1161	            job["message"] = str(state["message"])[:300]
  1162	    save_job(job)
  1163	    if job.get("node_id"):
  1164	        _canvas_job_finish(job)
  1165	    return jsonify(job=job)
  1166	
  1167	
  1248	@app.get("/api/assets")
  1249	def api_assets():
  1250	    """素材庫：彙整所有專案 media 目錄下的圖片／影片／音訊（新到舊）。"""
  1251	    items = []
  1252	    for proj in list_projects():
  1253	        d = media_dir(proj["id"])
  1254	        for f in d.iterdir():
  1255	            kind = ASSET_TYPES.get(f.suffix.lower())
  1256	            if not kind or not f.is_file():
  1257	                continue
  1258	            st = f.stat()
  1259	            items.append({"name": f.name, "type": kind, "size": st.st_size, "mtime": st.st_mtime,
  1260	                          "url": f"/media/{proj['id']}/{f.name}",
  1261	                          "project_id": proj["id"], "project_title": proj.get("title") or proj["id"]})
  1262	    items.sort(key=lambda x: x["mtime"], reverse=True)
  1263	    return jsonify(assets=items[:500])
  1264	
  1265	
  1266	# --------------------------------------------------------------------- canvas（節點工作流）
  1267	CANVAS_KINDS = {"text": "script", "image": "keyframe", "video": "video", "audio": "tts", "compose": ""}
  1268	COMPOSE_TRANSITIONS = {"cut", "fade", "fadeblack", "dissolve"}
  1269	CANVAS_RATIOS = {"16:9": "1280x720", "9:16": "720x1280", "1:1": "1024x1024", "4:3": "1024x768",
  1270	                 "3:4": "768x1024", "21:9": "1512x648"}
  1271	_NODE_ID = re.compile(r"N\d{1,5}")
  1272	_MEDIA_NAME = re.compile(r"[A-Za-z0-9._-]{1,80}")
  1273	_KIND_EXTS = {
  1274	    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif"},
  1275	    "video": {".mp4", ".webm", ".mov", ".m4v"},
  1276	    "audio": {".mp3", ".wav", ".m4a", ".ogg"},
  1277	}
  1278	
  1279	
  1450	def _tts_cached(pid: str, provider: str, model: str, text: str, role: dict) -> str:
  1451	    """同一音色＋文字只合成一次（存在專案 media）。"""
  1452	    import hashlib
  1453	
  1454	    key = json.dumps([provider, model, text, role.get("voice_id"), role.get("speed"), role.get("pitch"),
  1455	                      role.get("vol"), role.get("emotion")], ensure_ascii=False)
  1456	    name = f"tts-{hashlib.sha1(key.encode()).hexdigest()[:12]}.mp3"
  1457	    path = media_dir(pid) / name
  1458	    if not path.is_file():
  1459	        path.write_bytes(providers.tts(provider, model, text, role.get("voice_id") or "male-qn-qingse",
  1460	                                       role.get("speed", 1.0), role.get("pitch", 0), role.get("vol", 1.0),
  1461	                                       role.get("emotion", "")))
  1462	    return name
  1463	
  1464	
  1465	def _default_canvas() -> dict:
  1466	    return {"nodes": [{"id": "N1", "kind": "video", "title": "影片節點 1", "x": 0, "y": 0,
  2960	def _to_project_preview(pid: str, sid: str, plan: dict, ss: dict, doc: dict, body: dict) -> tuple[dict, int] | tuple[None, None]:
  2961	    """計算送入 Canvas 的預覽（不 mutate、不呼叫付費 API）。回傳 (preview, status) 或 (None, None)。"""
  2962	    shots = ss.get("shots") or []
  2963	    n_shots = len(shots)
  2964	    mode = body.get("mode") or "current"
  2965	    if mode == "other":
  2966	        target_pid = str(body.get("target_project_id") or "")
  2967	        if not target_pid or target_pid == pid:
  2968	            return {"error": "請選擇與目前專案不同的目標專案"}, 400
  2969	        try:
  2970	            tplan = load_project(target_pid)
  2971	        except (FileNotFoundError, ValueError):
  2972	            return {"error": "找不到目標專案"}, 404
  2973	        target_title = tplan.get("title") or "—"
  2974	        cross = True
  2975	        ingested = _ingested(tplan, doc["document_id"], int(doc.get("revision") or 1), target_pid)
  2976	        has_compose = any(n.get("kind") == "compose" for n in (tplan.get("canvas") or {}).get("nodes") or [])
  2977	    elif mode == "new":
  2978	        target_pid = None
  2979	        target_title = (str(body.get("title") or "") or ss.get("title") or "Skill 專案")[:60]
  2980	        cross = True
  2981	        ingested = None
  2982	        has_compose = False
  2983	    else:
  2984	        target_pid = pid
  2985	        target_title = plan.get("title") or "—"
  2986	        cross = False
  2987	        ingested = _ingested(plan, doc["document_id"], int(doc.get("revision") or 1), pid)
  2988	        has_compose = any(n.get("kind") == "compose" for n in (plan.get("canvas") or {}).get("nodes") or [])
  2989	
  2990	    if ingested:
  2991	        new_nodes, updated_nodes = 0, 0
  2992	        conflicts = [f"此工作階段（版本 {doc.get('revision')}）已送過目標畫布，重送不會重複新增節點"]
  2993	    else:
  2994	        new_nodes = n_shots * 2 + (0 if has_compose else 1)
  2995	        updated_nodes = 1 if has_compose else 0
  2996	        conflicts = ["將併入既有合成節點"] if has_compose else []
  2997	    preview = {
  2998	        "source": {"project_id": pid, "project_title": plan.get("title") or "—", "session_id": sid,
  2999	                   "document_id": doc["document_id"], "revision": int(doc.get("revision") or 1),
  3000	                   "status": doc.get("status", "DRAFT"), "work_title": ss.get("title") or "未命名",
  3001	                   "skill_name": ss.get("skill_name", ""), "shot_count": n_shots},
  3002	        "target": {"mode": mode, "project_id": target_pid, "project_title": target_title},
  3003	        "new_nodes": new_nodes, "updated_nodes": updated_nodes, "conflicts": conflicts,
  3004	        "cross_project": cross, "cost": "費用未知",
  3005	    }
  3006	    return preview, None
  3007	
  3008	
  3009	@app.post("/api/projects/<pid>/workbench/<sid>/to-project/preview")
  3010	def api_wb_to_project_preview(pid: str, sid: str):
  3011	    """送入 Canvas 前的確認預覽（不 mutate、不呼叫付費 API；成本一律「費用未知」）。"""
  3012	    body = request.get_json(silent=True) or {}
  3013	    try:
  3014	        plan = load_project(pid)
  3015	    except (FileNotFoundError, ValueError):
  3016	        return jsonify(error="找不到專案"), 404
  3017	    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
  3018	    if ss is None:
  3019	        return jsonify(error="找不到工作階段"), 404
  3020	    if not ss.get("shots"):
  3021	        return jsonify(error="還沒有分鏡表"), 400
  3022	    doc = _wb_document(plan, ss, sid)
  3023	    preview, status = _to_project_preview(pid, sid, plan, ss, doc, body)
  3024	    if status:
  3025	        return jsonify(preview), status
  3026	    return jsonify(preview=preview)
  3027	
  3028	
  3029	@app.post("/api/projects/<pid>/workbench/<sid>/to-project")
  3030	def api_wb_to_project(pid: str, sid: str):
  3031	    """mode=current：加到目前專案畫布；mode=other：複製到另一專案畫布（永不搬移來源）；
  3032	    mode=new：建立新專案（預設複製，明確 move=true 才搬移）。冪等：同一文件版本重送會略過。"""
  3033	    body = request.get_json(silent=True) or {}
  3034	    try:
  3035	        plan = load_project(pid)
  3036	    except (FileNotFoundError, ValueError):
  3037	        return jsonify(error="找不到專案"), 404
  3038	    ss = _wb(plan)["sessions"].get(sid) if _WB_ID.fullmatch(sid) else None
  3039	    if ss is None:
  3040	        return jsonify(error="找不到工作階段"), 404
  3041	    if not ss.get("shots"):
  3042	        return jsonify(error="還沒有分鏡表"), 400
  3043	    doc = _wb_document(plan, ss, sid)
  3044	    mode = body.get("mode") or "current"
  3045	
  3046	    if mode == "other":
  3047	        target_pid = str(body.get("target_project_id") or "")
  3048	        if not target_pid or target_pid == pid:
  3049	            return jsonify(error="請選擇與目前專案不同的目標專案"), 400
  3050	        try:
  3051	            tplan = load_project(target_pid)
  3052	        except (FileNotFoundError, ValueError):
  3053	            return jsonify(error="找不到目標專案"), 404
  3054	        hit = _ingested(tplan, doc["document_id"], int(doc.get("revision") or 1), target_pid)
  3055	        if hit:
  3056	            if hit.get("content_hash") == _wb_content_hash(ss):
  3057	                return jsonify(ok=True, pid=target_pid, shots=0, created=False, cross_project=True, already=True,
  3058	                               message="此工作階段已送過此專案畫布（同一版本），已略過重複節點。")
  3059	            n = _wb_sync_existing(tplan, hit, ss)
  3060	            hit["content_hash"] = _wb_content_hash(ss)
  3061	            save_project(tplan)
  3062	            return jsonify(ok=True, pid=target_pid, shots=n, created=False, cross_project=True, updated=True,
  3063	                           message=f"分鏡已更新：同步了 {n} 鏡的提示詞到目標畫布既有節點。")
  3064	        # 惰性升級落盤：舊 session 首次 mode=other 時剛補的 document 若只留在記憶體，下次重送會再生成
  3065	        # 新的 document_id，導致 _ingested 永不命中而重複建立節點。這裡把來源 plan 存回，冪等才成立。
  3066	        save_project(plan)
  3067	        canvas = tplan.get("canvas") or _empty_canvas()
  3068	        res = _wb_canvas_nodes(ss, canvas, target_pid)
  3069	        tplan["canvas"] = canvas
  3070	        _record_source(tplan, source_pid=pid, sid=sid, doc=doc, target_pid=target_pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
  3071	        save_project(tplan)
  3072	        return jsonify(ok=True, pid=target_pid, shots=res["pairs"], created=False, cross_project=True,
  3073	                       node_ids=res["node_ids"], compose_id=res["compose_id"])
  3074	
  3075	    if mode != "new":
  3076	        hit = _ingested(plan, doc["document_id"], int(doc.get("revision") or 1), pid)
  3077	        if hit:
  3078	            if hit.get("content_hash") == _wb_content_hash(ss):
  3079	                return jsonify(ok=True, pid=pid, shots=0, created=False, already=True,
  3080	                               message="此工作階段已送過此畫布（同一版本），已略過重複節點。")
  3081	            n = _wb_sync_existing(plan, hit, ss)
  3082	            hit["content_hash"] = _wb_content_hash(ss)
  3083	            save_project(plan)
  3084	            return jsonify(ok=True, pid=pid, shots=n, created=False, updated=True,
  3085	                           message=f"分鏡已更新：同步了 {n} 鏡的提示詞到既有節點（不新增節點、保留已生成素材）。")
  3086	        canvas = plan.get("canvas") or _empty_canvas()
  3087	        res = _wb_canvas_nodes(ss, canvas, pid)
  3088	        plan["canvas"] = canvas
  3089	        _record_source(plan, source_pid=pid, sid=sid, doc=doc, target_pid=pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
  3090	        save_project(plan)
  3091	        return jsonify(ok=True, pid=pid, shots=res["pairs"], created=False,
  3092	                       node_ids=res["node_ids"], compose_id=res["compose_id"])
  3093	
  3094	    vm = (ss.get("models") or {}).get("video") or ""
  3095	    vprov = vm.split("|")[0] if "|" in vm else "minimax"
  3096	    title = (str(body.get("title") or "") or ss.get("title") or "Skill 專案")[:60]
  3097	    first = (ss["shots"][0].get("desc") or "")[:200]
  3098	    new = pipeline.make_plan(title=title, idea=first or title, style=str(body.get("style") or "電影感寫實"),
  3099	                             duration=sum(float(x.get("seconds") or 5) for x in ss["shots"]), ratio="16:9")
  3100	    new["shots"] = _wb_plan_shots(ss, vprov)
  3101	    new["script"] = {"beats": [{"beat": x.get("title") or f"分鏡 {i + 1}", "description": x.get("desc", "")}
  3102	                               for i, x in enumerate(ss["shots"])],
  3103	                     "synopsis": (ss.get("script") or first)[:2000], "text": ss.get("script", ""),
  3104	                     "source": "workbench", "skill": ss.get("skill", "")}
  3105	    new["stage"] = "storyboard"
  3106	    canvas = {"nodes": [], "edges": [], "viewport": {"x": 0, "y": 0, "k": 0.6}}
  3107	    res = _wb_canvas_nodes(ss, canvas, new["id"])
  3108	    new["canvas"] = canvas
  3109	    # 安全複製優先：預設不搬移；僅明確 move=true（或舊 copy=false）才把來源 Session 搬走。
  3110	    moved = bool(body.get("move")) or (body.get("copy") is False)
  3111	    copy_ss = json.loads(json.dumps(ss))  # 新專案持有獨立副本，避免共享可變結構
  3112	    if moved:
  3113	        copy_ss["document"]["project_id"] = new["id"]
  3114	    else:
  3115	        copy_ss["document"] = {"document_id": uuid.uuid4().hex[:12], "project_id": new["id"],
  3116	                               "source_session_id": sid, "revision": 1,
  3117	                               "status": doc.get("status", "DRAFT"),
  3118	                               "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  3119	                               "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
  3120	    _wb(new)["sessions"][sid] = copy_ss
  3121	    _record_source(new, source_pid=pid, sid=sid, doc=doc, target_pid=new["id"], node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
  3122	    save_project(new)
  3123	    if moved:
  3124	        _wb(plan)["sessions"].pop(sid, None)
  3125	        save_project(plan)
  3126	    return jsonify(ok=True, pid=new["id"], sid=sid, title=new["title"], shots=res["pairs"],
  3127	                   created=True, moved=moved, node_ids=res["node_ids"], compose_id=res["compose_id"])
  3128	
  3129	
  3130	@app.delete("/api/projects/<pid>/workbench/<sid>")
  3131	def api_wb_delete(pid: str, sid: str):
  3132	    try:
  3133	        plan = load_project(pid)
  3134	    except (FileNotFoundError, ValueError):
  3135	        return jsonify(error="找不到專案"), 404
  3136	    _wb(plan)["sessions"].pop(sid, None)
  3137	    save_project(plan)
  3138	    return jsonify(ok=True)
  3139	
  3140	

--- voices module ---
     1	"""聲音：MiniMax 內建音色目錄、聲音克隆、專案角色聲音表。"""
     2	
     3	from __future__ import annotations
     4	
     5	import re
     6	import time
     7	
     8	import requests
     9	
    10	from .config import PROVIDERS, key_for
    11	
    12	# 取不到 /get_voice 時的備用清單（MiniMax 常用系統音色）
    13	FALLBACK = [
    14	    ("male-qn-qingse", "青澀青年"), ("male-qn-jingying", "精英青年"), ("male-qn-badao", "霸道青年"),
    15	    ("male-qn-daxuesheng", "青年大學生"), ("female-shaonv", "少女"), ("female-yujie", "御姐"),
    16	    ("female-chengshu", "成熟女性"), ("female-tianmei", "甜美女性"), ("presenter_male", "男性主持人"),
    17	    ("presenter_female", "女性主持人"), ("audiobook_male_1", "男性有聲書 1"), ("audiobook_male_2", "男性有聲書 2"),
    18	    ("audiobook_female_1", "女性有聲書 1"), ("audiobook_female_2", "女性有聲書 2"),
    19	    ("clever_boy", "聰明男童"), ("cute_boy", "可愛男童"), ("lovely_girl", "萌萌女童"), ("cartoon_pig", "卡通豬小琪"),
    20	]
    21	EMOTIONS = ["", "neutral", "happy", "sad", "angry", "fearful", "disgusted", "surprised"]
    22	_CACHE: dict = {"at": 0.0, "data": None}
    23	VOICE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{7,255}$")
    24	
    25	
    26	class VoiceError(RuntimeError):
    27	    pass
    28	
    29	
    30	def _base() -> str:
    31	    return PROVIDERS["minimax"]["base_url"].rstrip("/")
    32	
    33	
    34	def _auth() -> dict:
    35	    key = key_for("minimax")
    36	    if not key:
    37	        raise VoiceError("MiniMax API key 未設定")
    38	    return {"Authorization": f"Bearer {key}"}
    39	
    40	
    41	def _ok(body: dict) -> dict:
    42	    base = body.get("base_resp") or {}
    43	    if base.get("status_code") not in (0, None):
    44	        raise VoiceError(f"{base.get('status_msg') or '失敗'}（{base.get('status_code')}）")
    45	    return body
    46	
    47	
    48	def catalog(refresh: bool = False) -> dict:
    49	    """{builtin:[{id,name,desc}], cloned:[{id,name,desc}], source:'api'|'fallback'}"""
    50	    if not refresh and _CACHE["data"] and time.time() - _CACHE["at"] < 3600:
    51	        return _CACHE["data"]
    52	    data = {"builtin": [{"id": i, "name": n, "desc": ""} for i, n in FALLBACK], "cloned": [], "source": "fallback"}
    53	    try:
    54	        r = requests.post(_base() + "/get_voice", headers=_auth() | {"Content-Type": "application/json"},
    55	                          json={"voice_type": "all"}, timeout=20)
    56	        body = _ok(r.json())
    57	        sys_v = body.get("system_voice") or []
    58	        if sys_v:
    59	            data["builtin"] = [{"id": v.get("voice_id"), "name": v.get("voice_name") or v.get("voice_id"),
    60	                                "desc": "、".join(v.get("description") or []) if isinstance(v.get("description"), list)
    61	                                else str(v.get("description") or "")} for v in sys_v if v.get("voice_id")]
    62	        data["cloned"] = [{"id": v.get("voice_id"), "name": v.get("voice_id"),
    63	                           "desc": "、".join(v.get("description") or []) if isinstance(v.get("description"), list)
    64	                           else str(v.get("description") or "")}
    65	                          for v in (body.get("voice_cloning") or []) + (body.get("voice_generation") or []) if v.get("voice_id")]
    66	        data["source"] = "api"
    67	    except (requests.RequestException, ValueError, VoiceError) as exc:
    68	        data["error"] = str(exc)[:200]
    69	    _CACHE.update(at=time.time(), data=data)
    70	    return data
    71	
    72	
    73	def clone(data: bytes, filename: str, voice_id: str, preview_text: str = "", model: str = "speech-2.5-hd-preview") -> dict:
    74	    """上傳音檔 → 建立克隆音色。MiniMax：音檔 10 秒～5 分鐘、mp3/m4a/wav；首次使用該音色時計費。"""
    75	    if not VOICE_ID.fullmatch(voice_id or ""):
    76	        raise VoiceError("音色 ID 需英文字母開頭、至少 8 碼，只能含英數、- 或 _")
    77	    try:
    78	        up = requests.post(_base() + "/files/upload", headers=_auth(), data={"purpose": "voice_clone"},
    79	                           files={"file": (filename, data)}, timeout=120)
    80	        body = _ok(up.json())
    81	        fid = (body.get("file") or {}).get("file_id")
    82	        if not fid:
    83	            raise VoiceError(f"上傳失敗：{str(body)[:160]}")
    84	        payload = {"file_id": fid, "voice_id": voice_id, "need_noise_reduction": True, "need_volume_normalization": True}
    85	        if preview_text:
    86	            payload |= {"text": preview_text[:300], "model": model}
    87	        r = requests.post(_base() + "/voice_clone", headers=_auth() | {"Content-Type": "application/json"},
    88	                          json=payload, timeout=180)
    89	        res = _ok(r.json())
    90	    except requests.RequestException as exc:
    91	        raise VoiceError(f"連線失敗：{exc.__class__.__name__}") from exc
    92	    except ValueError as exc:
    93	        raise VoiceError("回應不是 JSON") from exc
    94	    _CACHE["at"] = 0  # 讓目錄重新整理
    95	    return {"voice_id": voice_id, "demo_audio": res.get("demo_audio") or "", "input_sensitive": res.get("input_sensitive")}
    96	
    97	
    98	# ---------------------------------------------------------------- 專案角色聲音表
    99	DEFAULT_ROLE = {"voice_id": "male-qn-qingse", "speed": 1.0, "pitch": 0, "vol": 1.0, "emotion": "", "locked": False}
   100	
   101	
   102	def clean_role(r: dict) -> dict | None:
   103	    rid = re.sub(r"[^\w-]", "", str(r.get("id") or ""))[:40]
   104	    if not rid:
   105	        return None
   106	
   107	    def num(k, lo, hi, d):
   108	        try:
   109	            return max(lo, min(hi, float(r.get(k, d))))
   110	        except (TypeError, ValueError):
   111	            return d
   112	    vid = str(r.get("voice_id") or DEFAULT_ROLE["voice_id"])[:120]
   113	    return {"id": rid, "name": str(r.get("name") or rid)[:40], "desc": str(r.get("desc") or "")[:200],
   114	            "voice_id": vid, "speed": num("speed", 0.5, 2.0, 1.0), "pitch": int(num("pitch", -12, 12, 0)),
   115	            "vol": num("vol", 0.1, 3.0, 1.0),
   116	            "emotion": r.get("emotion") if r.get("emotion") in EMOTIONS else "",
   117	            "locked": bool(r.get("locked")), "reason": str(r.get("reason") or "")[:200]}
   118	
   119	
   120	def roles(plan: dict) -> list[dict]:
   121	    cast = (plan.get("voices") or {}).get("roles")
   122	    if cast:
   123	        return cast
   124	    return [clean_role({"id": "narrator", "name": "旁白", "desc": "畫外音／口白", "voice_id": "presenter_male"})]
   125	
   126	
   127	def role_map(plan: dict) -> dict:
   128	    return {r["id"]: r for r in roles(plan)}

--- IAM db/service ---
     1	"""PostgreSQL 連線與 migration（每次呼叫短連線；單機規模足夠，無連線池相依）。"""
     2	from __future__ import annotations
     3	
     4	import os
     5	from contextlib import contextmanager
     6	from pathlib import Path
     7	
     8	import psycopg
     9	from psycopg.rows import dict_row
    10	
    11	MIGRATIONS = Path(__file__).parent / "migrations"
    12	
    13	
    14	class DbNotConfigured(RuntimeError):
    15	    pass
    16	
    17	
    18	def url() -> str:
    19	    value = os.environ.get("DATABASE_URL", "").strip()
    20	    if not value:
    21	        raise DbNotConfigured("DATABASE_URL 未設定")
    22	    return value
    23	
    24	
    25	def configured() -> bool:
    26	    return bool(os.environ.get("DATABASE_URL", "").strip())
    27	
    28	
    29	@contextmanager
    30	def tx():
    31	    """交易：正常結束 commit，例外 rollback。"""
    32	    with psycopg.connect(url(), row_factory=dict_row) as conn:
    33	        with conn.cursor() as cur:
    34	            yield cur
    35	
    36	
    37	def migrate() -> list[str]:
    38	    """依檔名順序套用尚未執行的 migration，回傳本次套用清單。"""
    39	    applied: list[str] = []
    40	    with psycopg.connect(url(), row_factory=dict_row) as conn:
    41	        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
    42	        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
    43	        for path in sorted(MIGRATIONS.glob("*.sql")):
    44	            if path.name in done:
    45	                continue
    46	            conn.execute(path.read_text(encoding="utf-8"))
    47	            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
    48	            applied.append(path.name)
    49	    return applied
     1	"""IAM 核心：本地帳號、Session、邀請/重設、稽核。不含 HTTP，方便單元測試。"""
     2	from __future__ import annotations
     3	
     4	import hashlib
     5	import hmac
     6	import json
     7	import os
     8	import re
     9	import secrets
    10	from datetime import datetime, timedelta, timezone
    11	
    12	from argon2 import PasswordHasher
    13	from psycopg.errors import CheckViolation, UniqueViolation
    14	from argon2.exceptions import InvalidHashError, VerifyMismatchError
    15	
    16	from . import db
    17	
    18	MIN_PASSWORD = 12
    19	MAX_PASSWORD = 256
    20	MAX_FAILED = 5
    21	LOCK_MINUTES = 15
    22	SESSION_DAYS = 7
    23	INVITE_DAYS = 7
    24	MAX_PENDING = 200  # 待核准帳號上限，避免註冊被灌爆
    25	EMAIL_RE = re.compile(r"[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,63}")
    26	ROLE_RANK = {"member": 1, "service": 1, "admin": 2, "owner": 3}
    27	
    28	_hasher = PasswordHasher()  # argon2id 預設參數
    29	_DUMMY_HASH = _hasher.hash("reach-dummy-password")  # 帳號不存在時仍做一次驗證，避免以耗時探測帳號
    30	
    31	
    32	class IamError(Exception):
    33	    def __init__(self, message: str, status: int = 400):
    34	        super().__init__(message)
    35	        self.message, self.status = message, status
    36	
    37	
    38	def _now() -> datetime:
    39	    return datetime.now(timezone.utc)
    40	
    41	
    42	def digest(token: str) -> str:
    43	    return hashlib.sha256(token.encode()).hexdigest()
    44	
    45	
    46	def normalize_email(raw: str) -> str:
    47	    email = (raw or "").strip().lower()
    48	    if not email.isascii() or not EMAIL_RE.fullmatch(email):
    49	        raise IamError("Email 格式不正確")
    50	    return email
    51	
    52	
    53	def check_password_policy(password: str) -> None:
    54	    if not isinstance(password, str) or len(password) < MIN_PASSWORD:
    55	        raise IamError(f"密碼至少 {MIN_PASSWORD} 個字元")
    56	    if len(password) > MAX_PASSWORD:
    57	        raise IamError(f"密碼不可超過 {MAX_PASSWORD} 個字元")
    58	
    59	
    60	def audit(cur, action: str, actor_id: int | None = None, target: str = "", ip: str = "", detail: dict | None = None) -> None:
    61	    cur.execute(
    62	        "INSERT INTO audit_logs (actor_id, action, target, ip, detail) VALUES (%s, %s, %s, %s, %s)",
    63	        (actor_id, action, target, ip, json.dumps(detail or {}, ensure_ascii=False)),
    64	    )
    65	
    66	
    67	def public_user(row: dict) -> dict:
    68	    return {k: row[k] for k in ("id", "email", "display_name", "system_role", "status")}
    69	
    70	
    71	# ------------------------------------------------------------------ users
    72	def _create_user(cur, email: str, password: str, role: str, display_name: str) -> dict:
    73	    check_password_policy(password)
    74	    cur.execute("SELECT 1 FROM users WHERE email = %s", (email,))
    75	    if cur.fetchone():
    76	        raise IamError("此 Email 已被使用", 409)
    77	    try:
    78	        cur.execute(
    79	            "INSERT INTO users (email, display_name, system_role) VALUES (%s, %s, %s) RETURNING *",
    80	            (email, display_name.strip()[:60], role),
    81	        )
    82	    except (UniqueViolation, CheckViolation):
    83	        raise IamError("此 Email 已被使用或格式不支援", 409) from None
    84	    user = cur.fetchone()
    85	    cur.execute("INSERT INTO password_credentials (user_id, password_hash) VALUES (%s, %s)", (user["id"], _hasher.hash(password)))
    86	    return user
    87	
    88	
    89	def registration_enabled() -> bool:
    90	    return os.environ.get("REGISTRATION_ENABLED", "false").strip().lower() == "true"
    91	
    92	
    93	def register(email: str, password: str, display_name: str = "", ip: str = "") -> None:
    94	    """自助註冊：建立 pending 的 member，須經 Owner/Admin 核准。Email 已存在時不洩漏，行為與成功一致。"""
    95	    if not registration_enabled():
    96	        raise IamError("目前未開放註冊", 403)
    97	    email = normalize_email(email)
    98	    check_password_policy(password)
    99	    password_hash = _hasher.hash(password)  # 無論帳號是否存在都雜湊一次，避免時序差異
   100	    with db.tx() as cur:
   101	        cur.execute("SELECT count(*) AS n FROM users WHERE status = 'pending'")
   102	        if cur.fetchone()["n"] >= MAX_PENDING:
   103	            raise IamError("待核准申請已達上限，請聯絡管理員", 503)
   104	        cur.execute(
   105	            "INSERT INTO users (email, display_name, system_role, status) VALUES (%s, %s, 'member', 'pending') "
   106	            "ON CONFLICT (email) DO NOTHING RETURNING id",
   107	            (email, display_name.strip()[:60]),
   108	        )
   109	        row = cur.fetchone()
   110	        if not row:
   111	            audit(cur, "register_dup", None, email, ip)
   112	            return
   113	        cur.execute("INSERT INTO password_credentials (user_id, password_hash) VALUES (%s, %s)", (row["id"], password_hash))
   114	        audit(cur, "register", row["id"], email, ip)
   115	
   116	
   117	def bootstrap_owner(email: str, password: str, display_name: str = "", ip: str = "") -> dict:
   118	    """一次性：僅在系統沒有任何 owner 時可建立第一位 Owner；無預設密碼。"""
   119	    email = normalize_email(email)
   120	    with db.tx() as cur:
   121	        cur.execute("LOCK TABLE users IN EXCLUSIVE MODE")
   122	        cur.execute("SELECT 1 FROM users WHERE system_role = 'owner'")
   123	        if cur.fetchone():
   124	            raise IamError("已存在 Owner，Bootstrap 已不可用", 409)
   125	        user = _create_user(cur, email, password, "owner", display_name)
   126	        audit(cur, "bootstrap_owner", user["id"], email, ip)
   127	        return public_user(user)
   128	
   129	
   130	def get_user(user_id: int) -> dict | None:
   131	    with db.tx() as cur:
   132	        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
   133	        return cur.fetchone()
   134	
   135	
   190	        )
   191	        row = cur.fetchone()
   192	        if not row:
   193	            _verify(_DUMMY_HASH, password)
   194	            audit(cur, "login_fail", None, "", ip, {"reason": "unknown"})  # 不記錄未知帳號輸入（常是誤填的密碼）
   195	        else:
   196	            locked = bool(row["locked_until"] and row["locked_until"] > _now())
   197	            ok = _verify(row["password_hash"], password)
   198	            if locked or row["status"] != "active" or not ok:
   199	                if not ok and not locked:
   200	                    _record_failure(cur, row)
   201	                pending = ok and not locked and row["status"] == "pending"  # 密碼正確才告知待核准
   202	                reason = "locked" if locked else row["status"] if row["status"] != "active" else "bad_password"
   203	                audit(cur, "login_fail", row["id"], email, ip, {"reason": reason})
   204	            else:
   205	                cur.execute("UPDATE password_credentials SET failed_count = 0, locked_until = NULL WHERE user_id = %s", (row["id"],))
   206	                session_token = _new_session(cur, row["id"], ip, user_agent)
   207	                audit(cur, "login_ok", row["id"], email, ip)
   208	                user = public_user(row)
   209	    if not user:  # 失敗紀錄須先提交，再回報錯誤（避免 rollback 吞掉計數與稽核）
   210	        raise IamError("帳號待管理員核准後才能登入", 403) if pending else generic
   211	    return session_token, user
   212	
   213	
   214	def _verify(hashed: str, password: str) -> bool:
   215	    try:
   216	        return _hasher.verify(hashed, password)
   217	    except (VerifyMismatchError, InvalidHashError):
   218	        return False
   219	
   220	
   221	def _record_failure(cur, row: dict) -> None:
   222	    failed = row["failed_count"] + 1
   223	    locked_until = _now() + timedelta(minutes=LOCK_MINUTES) if failed >= MAX_FAILED else None
   224	    cur.execute(
   225	        "UPDATE password_credentials SET failed_count = %s, locked_until = %s WHERE user_id = %s",
   226	        (0 if locked_until else failed, locked_until, row["id"]),
   227	    )
   228	
   229	
   230	def _new_session(cur, user_id: int, ip: str, user_agent: str) -> str:
   231	    token = secrets.token_urlsafe(32)
   232	    cur.execute(
   233	        "INSERT INTO sessions (token_hash, user_id, expires_at, user_agent, ip) VALUES (%s, %s, %s, %s, %s)",
   234	        (digest(token), user_id, _now() + timedelta(days=SESSION_DAYS), user_agent[:200], ip),
   235	    )
   236	    return token
   237	
   238	
   239	def session_user(token: str) -> dict | None:
   240	    """以 Session token 取得有效且啟用中的使用者；過期／停用回 None。"""
   241	    if not token:
   242	        return None
   243	    with db.tx() as cur:
   244	        cur.execute(
   245	            "SELECT u.*, s.id AS session_id FROM sessions s JOIN users u ON u.id = s.user_id "
   246	            "WHERE s.token_hash = %s AND s.expires_at > now() AND u.status = 'active'",
   247	            (digest(token),),
   248	        )
   249	        return cur.fetchone()
   250	
   251	
   252	def logout(token: str, user: dict | None, ip: str = "") -> None:
   253	    with db.tx() as cur:
   254	        cur.execute("DELETE FROM sessions WHERE token_hash = %s", (digest(token),))
   255	        if user:
   256	            audit(cur, "logout", user["id"], user["email"], ip)
   257	
   258	
   259	def list_sessions(user_id: int) -> list[dict]:
   260	    with db.tx() as cur:
   261	        cur.execute("SELECT id, created_at, expires_at, user_agent, ip FROM sessions WHERE user_id = %s ORDER BY id", (user_id,))
   262	        return cur.fetchall()
   263	
   264	
   265	def revoke_session(user_id: int, session_id: int) -> bool:
   266	    with db.tx() as cur:
   267	        cur.execute("DELETE FROM sessions WHERE id = %s AND user_id = %s", (session_id, user_id))
   268	        return cur.rowcount > 0
   269	
   270	
   271	def change_password(user: dict, current: str, new: str, keep_session_id: int | None, ip: str = "") -> None:
   272	    check_password_policy(new)
   273	    with db.tx() as cur:
   274	        cur.execute("SELECT password_hash, failed_count, locked_until FROM password_credentials WHERE user_id = %s FOR UPDATE", (user["id"],))
   275	        row = cur.fetchone()
   276	        locked = bool(row and row["locked_until"] and row["locked_until"] > _now())
   277	        ok = bool(row) and not locked and isinstance(current, str) and _verify(row["password_hash"], current)
   278	        if ok:
   279	            _set_password(cur, user["id"], new, keep_session_id)
   280	            audit(cur, "password_change", user["id"], user["email"], ip)
   281	        elif row and not locked:
   282	            _record_failure(cur, {**row, "id": user["id"]})
   283	            audit(cur, "password_change_fail", user["id"], user["email"], ip)
   284	    if not ok:  # 失敗計數須先提交再回報
   285	        raise IamError("目前密碼不正確", 403)
   286	
   287	
   288	def _set_password(cur, user_id: int, new: str, keep_session_id: int | None) -> None:
   289	    cur.execute(
   290	        "UPDATE password_credentials SET password_hash = %s, failed_count = 0, locked_until = NULL, changed_at = now() WHERE user_id = %s",
   291	        (_hasher.hash(new), user_id),
   292	    )
   293	    cur.execute("DELETE FROM sessions WHERE user_id = %s AND id IS DISTINCT FROM %s", (user_id, keep_session_id))
   294	    # 密碼已更新：其餘未使用的 reset token 一併失效，避免舊 token 再次接管帳號
   295	    cur.execute("UPDATE invitations SET used_at = now() WHERE user_id = %s AND purpose = 'reset' AND used_at IS NULL", (user_id,))
   296	
   297	
   298	# ------------------------------------------------------------------ invitations / reset
   299	def create_invitation(actor: dict, email: str, role: str, ip: str = "") -> dict:
   300	    email = normalize_email(email)

exec
/bin/zsh -lc "printf '\\n--- IAM reset/redeem ---\\n'; nl -ba reach_video/iam/service.py | sed -n '135,180p;298,365p'; printf '\\n--- project conversion final ---\\n'; nl -ba app.py | sed -n '3094,3139p'; printf '\\n--- IAM tests fixture ---\\n'; nl -ba tests/test_iam.py | sed -n '1,112p'; printf '\\n--- applicable config guidance ---\\n'; test -f /Users/sky/.codex/config.toml && rg -n 'project_doc|fallback' /Users/sky/.codex/config.toml; printf '\\n--- possible scoped instruction directories ---\\n'; for d in docs docs/design reach_video reach_video/iam; do ls -A \""'$d" | grep -E '"'"'^(AGENTS|CLAUDE|GEMINI)'"' || true; done; printf '\\n--- environment tools ---\\n'; command -v python3; command -v psql; command -v omx" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 423ms:

--- IAM reset/redeem ---
   135	
   136	def list_users() -> list[dict]:
   137	    with db.tx() as cur:
   138	        cur.execute("SELECT * FROM users ORDER BY id")
   139	        return [public_user(r) for r in cur.fetchall()]
   140	
   141	
   142	def update_user(actor: dict, user_id: int, status: str | None, role: str | None, display_name: str | None, ip: str = "") -> dict:
   143	    """Admin 只能管理 member；Owner 才能指派 admin。最後一位 Owner 不可被停用或降級。"""
   144	    status, role = status or None, role or None
   145	    display_name = display_name if display_name else None
   146	    if status not in (None, "active", "disabled") or role not in (None, "admin", "member"):
   147	        raise IamError("status 或 role 值不正確")
   148	    with db.tx() as cur:
   149	        cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user_id,))
   150	        target = cur.fetchone()
   151	        if not target:
   152	            raise IamError("找不到使用者", 404)
   153	        if target["system_role"] == "owner" and (status == "disabled" or role):
   154	            raise IamError("不可停用或降級 Owner", 403)
   155	        if ROLE_RANK[target["system_role"]] >= ROLE_RANK[actor["system_role"]] and target["id"] != actor["id"]:
   156	            raise IamError("權限不足：不可管理同級或更高角色", 403)
   157	        if role == "admin" and actor["system_role"] != "owner":
   158	            raise IamError("只有 Owner 可指派 Admin", 403)
   159	        if user_id == actor["id"] and status == "disabled":
   160	            raise IamError("不可停用自己", 400)
   161	        cur.execute(
   162	            "UPDATE users SET status = COALESCE(%s, status), system_role = COALESCE(%s, system_role), "
   163	            "display_name = COALESCE(%s, display_name) WHERE id = %s RETURNING *",
   164	            (status, role, display_name.strip()[:60] if display_name is not None else None, user_id),
   165	        )
   166	        updated = cur.fetchone()
   167	        if status == "disabled" or role:  # 停用或權限變更：立即撤銷既有 Session
   168	            cur.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
   169	            cur.execute("DELETE FROM invitations WHERE user_id = %s AND purpose = 'reset' AND used_at IS NULL", (user_id,))
   170	        audit(cur, "user_update", actor["id"], str(user_id), ip, {"status": status, "role": role})
   171	        return public_user(updated)
   172	
   173	
   174	# ------------------------------------------------------------------ login / session
   175	def login(email: str, password: str, ip: str = "", user_agent: str = "") -> tuple[str, dict]:
   176	    """成功回傳 (session_token, user)。所有失敗一律同一訊息，避免洩漏帳號是否存在。"""
   177	    generic = IamError("帳號或密碼錯誤，或帳號已被鎖定／停用", 401)
   178	    try:
   179	        email = normalize_email(email)
   180	    except IamError:
   298	# ------------------------------------------------------------------ invitations / reset
   299	def create_invitation(actor: dict, email: str, role: str, ip: str = "") -> dict:
   300	    email = normalize_email(email)
   301	    if role not in ("admin", "member"):
   302	        raise IamError("role 需為 admin 或 member")
   303	    if role == "admin" and actor["system_role"] != "owner":
   304	        raise IamError("只有 Owner 可邀請 Admin", 403)
   305	    with db.tx() as cur:
   306	        cur.execute("SELECT 1 FROM users WHERE email = %s", (email,))
   307	        if cur.fetchone():
   308	            raise IamError("此 Email 已有帳號", 409)
   309	        token = secrets.token_urlsafe(32)
   310	        cur.execute(
   311	            "INSERT INTO invitations (purpose, token_hash, email, system_role, created_by, expires_at) VALUES ('invite', %s, %s, %s, %s, %s)",
   312	            (digest(token), email, role, actor["id"], _now() + timedelta(days=INVITE_DAYS)),
   313	        )
   314	        audit(cur, "invite_create", actor["id"], email, ip, {"role": role})
   315	    return {"email": email, "token": token, "expires_in_days": INVITE_DAYS}
   316	
   317	
   318	def create_reset(actor: dict, user_id: int, ip: str = "") -> dict:
   319	    with db.tx() as cur:
   320	        cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user_id,))
   321	        target = cur.fetchone()
   322	        if not target:
   323	            raise IamError("找不到使用者", 404)
   324	        if ROLE_RANK[target["system_role"]] >= ROLE_RANK[actor["system_role"]] and target["id"] != actor["id"]:
   325	            raise IamError("權限不足：不可重設同級或更高角色", 403)
   326	        token = secrets.token_urlsafe(32)
   327	        cur.execute(
   328	            "INSERT INTO invitations (purpose, token_hash, email, user_id, created_by, expires_at) VALUES ('reset', %s, %s, %s, %s, %s)",
   329	            (digest(token), target["email"], user_id, actor["id"], _now() + timedelta(hours=1)),
   330	        )
   331	        audit(cur, "reset_create", actor["id"], target["email"], ip)
   332	    return {"email": target["email"], "token": token, "expires_in_minutes": 60}
   333	
   334	
   335	def redeem(token: str, password: str, display_name: str = "", ip: str = "") -> dict:
   336	    """invite → 建立帳號；reset → 設定新密碼。Token 單次使用且有期限。"""
   337	    bad = IamError("連結無效或已過期", 400)
   338	    if not isinstance(token, str) or not token:
   339	        raise bad
   340	    with db.tx() as cur:
   341	        cur.execute("SELECT * FROM invitations WHERE token_hash = %s FOR UPDATE", (digest(token),))
   342	        inv = cur.fetchone()
   343	        if not inv or inv["used_at"] or inv["expires_at"] <= _now():
   344	            raise bad
   345	        if inv["purpose"] == "invite":
   346	            user = _create_user(cur, inv["email"], password, inv["system_role"], display_name)
   347	        else:
   348	            check_password_policy(password)
   349	            cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (inv["user_id"],))
   350	            user = cur.fetchone()
   351	            _set_password(cur, user["id"], password, None)
   352	        cur.execute("UPDATE invitations SET used_at = now() WHERE id = %s", (inv["id"],))
   353	        audit(cur, f"{inv['purpose']}_redeem", user["id"], user["email"], ip)
   354	        return public_user(user)
   355	
   356	
   357	def list_audit(limit: int = 100) -> list[dict]:
   358	    with db.tx() as cur:
   359	        cur.execute("SELECT id, at, actor_id, action, target, ip, detail FROM audit_logs ORDER BY id DESC LIMIT %s", (max(1, min(limit, 500)),))
   360	        return cur.fetchall()
   361	
   362	
   363	def constant_eq(a: str, b: str) -> bool:
   364	    return hmac.compare_digest(a.encode(), b.encode())
   365	

--- project conversion final ---
  3094	    vm = (ss.get("models") or {}).get("video") or ""
  3095	    vprov = vm.split("|")[0] if "|" in vm else "minimax"
  3096	    title = (str(body.get("title") or "") or ss.get("title") or "Skill 專案")[:60]
  3097	    first = (ss["shots"][0].get("desc") or "")[:200]
  3098	    new = pipeline.make_plan(title=title, idea=first or title, style=str(body.get("style") or "電影感寫實"),
  3099	                             duration=sum(float(x.get("seconds") or 5) for x in ss["shots"]), ratio="16:9")
  3100	    new["shots"] = _wb_plan_shots(ss, vprov)
  3101	    new["script"] = {"beats": [{"beat": x.get("title") or f"分鏡 {i + 1}", "description": x.get("desc", "")}
  3102	                               for i, x in enumerate(ss["shots"])],
  3103	                     "synopsis": (ss.get("script") or first)[:2000], "text": ss.get("script", ""),
  3104	                     "source": "workbench", "skill": ss.get("skill", "")}
  3105	    new["stage"] = "storyboard"
  3106	    canvas = {"nodes": [], "edges": [], "viewport": {"x": 0, "y": 0, "k": 0.6}}
  3107	    res = _wb_canvas_nodes(ss, canvas, new["id"])
  3108	    new["canvas"] = canvas
  3109	    # 安全複製優先：預設不搬移；僅明確 move=true（或舊 copy=false）才把來源 Session 搬走。
  3110	    moved = bool(body.get("move")) or (body.get("copy") is False)
  3111	    copy_ss = json.loads(json.dumps(ss))  # 新專案持有獨立副本，避免共享可變結構
  3112	    if moved:
  3113	        copy_ss["document"]["project_id"] = new["id"]
  3114	    else:
  3115	        copy_ss["document"] = {"document_id": uuid.uuid4().hex[:12], "project_id": new["id"],
  3116	                               "source_session_id": sid, "revision": 1,
  3117	                               "status": doc.get("status", "DRAFT"),
  3118	                               "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  3119	                               "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
  3120	    _wb(new)["sessions"][sid] = copy_ss
  3121	    _record_source(new, source_pid=pid, sid=sid, doc=doc, target_pid=new["id"], node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
  3122	    save_project(new)
  3123	    if moved:
  3124	        _wb(plan)["sessions"].pop(sid, None)
  3125	        save_project(plan)
  3126	    return jsonify(ok=True, pid=new["id"], sid=sid, title=new["title"], shots=res["pairs"],
  3127	                   created=True, moved=moved, node_ids=res["node_ids"], compose_id=res["compose_id"])
  3128	
  3129	
  3130	@app.delete("/api/projects/<pid>/workbench/<sid>")
  3131	def api_wb_delete(pid: str, sid: str):
  3132	    try:
  3133	        plan = load_project(pid)
  3134	    except (FileNotFoundError, ValueError):
  3135	        return jsonify(error="找不到專案"), 404
  3136	    _wb(plan)["sessions"].pop(sid, None)
  3137	    save_project(plan)
  3138	    return jsonify(ok=True)
  3139	

--- IAM tests fixture ---
     1	"""IAM Phase 1 測試：需要 Postgres（TEST_DATABASE_URL，預設指向 Docker 的 reach_iam_test）。"""
     2	import os
     3	import tempfile
     4	import unittest
     5	from pathlib import Path
     6	from unittest import mock
     7	
     8	TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
     9	H = {"X-Requested-With": "fetch"}
    10	PW = "correct-horse-battery"
    11	
    12	
    13	@unittest.skipUnless(TEST_URL, "TEST_DATABASE_URL 未設定")
    14	class IamTest(unittest.TestCase):
    15	    @classmethod
    16	    def setUpClass(cls):
    17	        cls.env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_URL, "APP_ENV": "production"})
    18	        cls.env.start()
    19	        from reach_video.iam import db, http
    20	        import app as appmod
    21	
    22	        cls.db, cls.http, cls.service = db, http, __import__("reach_video.iam.service", fromlist=["x"])
    23	        db.migrate()
    24	        cls.client_factory = appmod.app.test_client
    25	
    26	    @classmethod
    27	    def tearDownClass(cls):
    28	        cls.env.stop()
    29	
    30	    def setUp(self):
    31	        with self.db.tx() as cur:
    32	            cur.execute("TRUNCATE users, invitations, audit_logs RESTART IDENTITY CASCADE")
    33	        self.http._attempts.clear()
    34	        self.c = self.client_factory()
    35	        self.owner = self.service.bootstrap_owner("Boss@Example.com", PW)
    36	
    37	    def login(self, client, email="boss@example.com", pw=PW):
    38	        return client.post("/api/auth/login", json={"email": email, "password": pw}, headers=H)
    39	
    40	    def member(self, email="m@example.com"):
    41	        inv = self.service.create_invitation(self.owner | {"system_role": "owner"}, email, "member")
    42	        self.service.redeem(inv["token"], PW, "M")
    43	        c = self.client_factory()
    44	        self.assertEqual(self.login(c, email).status_code, 200)
    45	        return c
    46	
    47	    # --- gate
    48	    def test_anonymous_api_and_page_denied(self):
    49	        self.assertEqual(self.c.get("/api/projects").status_code, 401)
    50	        r = self.c.get("/studio")
    51	        self.assertEqual(r.status_code, 302)
    52	        self.assertIn("/login", r.headers["Location"])
    53	        self.assertEqual(self.c.get("/login").status_code, 200)
    54	
    55	    def test_no_database_in_production_is_503_not_open(self):
    56	        with mock.patch.dict(os.environ, {"DATABASE_URL": ""}):
    57	            self.assertEqual(self.client_factory().get("/api/projects").status_code, 503)
    58	
    59	    def test_dev_anonymous_only_without_db(self):
    60	        with mock.patch.dict(os.environ, {"DATABASE_URL": "", "APP_ENV": "development"}):
    61	            self.assertNotEqual(self.client_factory().get("/api/config").status_code, 503)
    62	
    63	    def test_adopt_bind_require_login(self):
    64	        """F08：Adopt／Bind 需登入身份（專案 ACL 未完成不能免除登入）。"""
    65	        adopt = "/api/projects/aaaaaaaaaa/canvas/N1/adopt"
    66	        bind = "/api/projects/aaaaaaaaaa/canvas/N1/bind"
    67	        # 匿名：gate 直接 401，不進 handler
    68	        for path in (adopt, bind):
    69	            r = self.c.post(path, json={}, headers=H)
    70	            self.assertEqual(r.status_code, 401, path)
    71	        # 登入後：已過 gate（不再 401；此處因專案不存在回 404）
    72	        self.login(self.c)
    73	        for path in (adopt, bind):
    74	            self.assertNotEqual(self.c.post(path, json={}, headers=H).status_code, 401, path)
    75	
    76	    def test_media_requires_login(self):
    77	        """S1-01／S1-F4：/media/* 僅登入者可讀；登入後必須真的進 handler 取到檔案。
    78	
    79	        舊斷言用「登入後 404」當證據，但「路由不存在」同樣回 404，無法證明有過 gate、進 handler。
    80	        現以暫存目錄放一個真檔案：登入後必須 200 且 body 與寫入 bytes 完全相等。"""
    81	        import app as appmod
    82	        payload = b"reach-s1-media-payload-\x00\xff"
    83	        with tempfile.TemporaryDirectory() as tmp:
    84	            media_dir = Path(tmp) / "media" / "aaaaaaaaaa"
    85	            media_dir.mkdir(parents=True)
    86	            (media_dir / "x.txt").write_bytes(payload)
    87	            with mock.patch.object(appmod, "DATA", Path(tmp)):
    88	                r = self.c.get("/media/aaaaaaaaaa/x.txt")
    89	                self.assertEqual(r.status_code, 302)
    90	                self.assertIn("/login", r.headers["Location"])
    91	                self.login(self.c)
    92	                got = self.c.get("/media/aaaaaaaaaa/x.txt")
    93	                try:
    94	                    self.assertEqual(got.status_code, 200)
    95	                    self.assertEqual(got.get_data(), payload)
    96	                finally:
    97	                    got.close()  # send_from_directory 的檔案句柄需關閉，否則 ResourceWarning
    98	                # 登入後但檔案不存在 → 仍為 404（handler 進得去、只是沒有這個檔）
    99	                self.assertEqual(self.c.get("/media/aaaaaaaaaa/missing.txt").status_code, 404)
   100	
   101	    def test_public_voices_hides_cloned_from_anonymous(self):
   102	        """S1-02：公開 /api/voices 不洩漏私人克隆音色；登入後才可見 cloned。"""
   103	        fixture = {"builtin": [{"id": "v1", "name": "系統", "desc": ""}],
   104	                   "cloned": [{"id": "clone-abc", "name": "私人克隆", "desc": ""}],
   105	                   "source": "fallback"}
   106	        with mock.patch("reach_video.voices.catalog", return_value=fixture):
   107	            anon_resp = self.client_factory().get("/api/voices")
   108	        anon = anon_resp.get_json()
   109	        self.assertEqual(anon["cloned"], [])
   110	        self.assertEqual([v["id"] for v in anon["builtin"]], ["v1"])
   111	        self.login(self.c)
   112	        with mock.patch("reach_video.voices.catalog", return_value=fixture):

--- applicable config guidance ---

--- possible scoped instruction directories ---

--- environment tools ---
/usr/local/bin/python3
/usr/local/bin/omx

exec
/bin/zsh -lc "PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import ast, copy, pathlib, threading, contextlib
from typing import Iterator
s = pathlib.Path('app.py').read_text()
t = ast.parse(s)
routes = []
for node in t.body:
    if not isinstance(node, ast.FunctionDef):
        continue
    for d in node.decorator_list:
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and isinstance(d.func.value, ast.Name) and d.func.value.id == 'app' and d.args and isinstance(d.args[0], ast.Constant):
            routes.append((d.func.attr.upper(), d.args[0].value, node.lineno))
print('app.py route declarations:', len(routes))
print('app.run calls:', sum(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == 'app' and n.func.attr == 'run' for n in ast.walk(t)))
print('waitress serve calls:', [n.lineno for n in ast.walk(t) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == 'waitress' and n.func.attr == 'serve'])
print('existing models route:', [r for r in routes if r[1].endswith('/models')])
print('project voices omitted in appendix:', [r for r in routes if '/projects/' in r[1] and '/voices' in r[1]])
# Exercise actual save_project and project_lock with an in-memory fake writer: no filesystem import or write.
store = ast.parse(pathlib.Path('reach_video/store.py').read_text())
selected = [n for n in store.body if isinstance(n, ast.FunctionDef) and n.name in {'_safe', 'save_project', 'project_lock'}]
mem = {}
class FakePath:
    def __truediv__(self, x): return x
ns = dict(re=__import__('re'), contextlib=contextlib, threading=threading, Iterator=Iterator,
          _LOCKS={}, _LOCKS_GUARD=threading.Lock(), PROJECTS=FakePath(),
          _atomic_write=lambda path,obj: mem.update({path:copy.deepcopy(obj)}))
exec(compile(ast.Module(body=selected, type_ignores=[]), '<store in-memory>', 'exec'), ns)
pid='aaaaaaaaaa'
ns['save_project']({'id':pid,'workspace_id':'source','rev':0})
stale = copy.deepcopy(mem[pid+'.json'])
with ns['project_lock'](pid):
    current = copy.deepcopy(mem[pid+'.json'])
    current['workspace_id']='target'
    ns['save_project'](current)
ns['save_project'](stale)
print('move followed by an existing stale save -> workspace_id:', mem[pid+'.json']['workspace_id'])
# Inspect schema/migration tracking without connecting to PostgreSQL.
print('users.id declaration:', next(x.strip() for x in pathlib.Path('reach_video/iam/migrations/001_init.sql').read_text().splitlines() if 'id ' in x and 'PRIMARY KEY' in x))
print('mutation probe used only memory; no application imports or DB access')
PY" in /Users/sky/REACH-AI-Video-Studio
 exited 1 in 14ms:
zsh:1: can't create temp file for here document: operation not permitted

exec
/bin/zsh -lc "PYTHONDONTWRITEBYTECODE=1 python3 -c 'import ast,copy,pathlib,threading,contextlib,re; from typing import Iterator
s=ast.parse(pathlib.Path(\"app.py\").read_text()); routes=[]
for n in s.body:
 if isinstance(n,ast.FunctionDef):
  for d in n.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and isinstance(d.func.value,ast.Name) and d.func.value.id==\"app\" and d.args and isinstance(d.args[0],ast.Constant): routes.append((d.func.attr.upper(),d.args[0].value,n.lineno))
print(\"app.py route declarations:\",len(routes)); print(\"app.run calls:\",sum(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id==\"app\" and n.func.attr==\"run\" for n in ast.walk(s)))
print(\"model routes:\",[r for r in routes if r[1].endswith(\"/models\")]); print(\"project voice routes:\",[r for r in routes if \"/projects/\" in r[1] and \"/voices\" in r[1]])
selected=[n for n in ast.parse(pathlib.Path(\"reach_video/store.py\").read_text()).body if isinstance(n,ast.FunctionDef) and n.name in {\"_safe\",\"save_project\",\"project_lock\"}]; mem={}
class FakePath:
 def __truediv__(self,x): return x
ns=dict(re=re,contextlib=contextlib,threading=threading,Iterator=Iterator,_LOCKS={},_LOCKS_GUARD=threading.Lock(),PROJECTS=FakePath(),_atomic_write=lambda path,obj:mem.update({path:copy.deepcopy(obj)}))
exec(compile(ast.Module(body=selected,type_ignores=[]),\"<store in-memory>\",\"exec\"),ns)
pid=\"aaaaaaaaaa\"; ns[\"save_project\"]({\"id\":pid,\"workspace_id\":\"source\",\"rev\":0}); stale=copy.deepcopy(mem[pid+\".json\"])
with ns[\"project_lock\"](pid):
 current=copy.deepcopy(mem[pid+\".json\"]); current[\"workspace_id\"]=\"target\"; ns[\"save_project\"](current)
ns[\"save_project\"](stale)
print(\"move followed by existing stale save -> workspace_id:\",mem[pid+\".json\"][\"workspace_id\"])
print(\"users.id declaration:\",next(x.strip() for x in pathlib.Path(\"reach_video/iam/migrations/001_init.sql\").read_text().splitlines() if \"id \" in x and \"PRIMARY KEY\" in x))
print(\"Probe used only memory; no application imports, filesystem writes, or DB access\")'" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 236ms:
app.py route declarations: 80
app.run calls: 0
model routes: [('PUT', '/api/projects/<pid>/models', 348), ('GET', '/api/comfy/models', 383)]
project voice routes: [('GET', '/api/projects/<pid>/voices', 448), ('PUT', '/api/projects/<pid>/voices', 457), ('POST', '/api/projects/<pid>/voices/preview', 474)]
move followed by existing stale save -> workspace_id: source
users.id declaration: id            BIGSERIAL PRIMARY KEY,
Probe used only memory; no application imports, filesystem writes, or DB access

 exited 130 in 183798ms:
/Users/sky/REACH-AI-Video-Studio
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-K7PFfd3e' (errno=Operation not permitted)
2026-11-30 02:53:58.770 xcodebuild[12179:13601758]  DVTFilePathFSEvents: Failed to start fs event stream.
2026-11-30 02:53:59.228 xcodebuild[12179:13601757] [MT] DVTDeveloperPaths: Failed to get length of DARWIN_USER_CACHE_DIR from confstr(3), error = Error Domain=NSPOSIXErrorDomain Code=5 "Input/output error". Using NSCachesDirectory instead.
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-8msXYEbx' (errno=Operation not permitted)
2026-11-30 02:54:00.436 xcodebuild[12254:13602022]  DVTFilePathFSEvents: Failed to start fs event stream.
2026-11-30 02:54:00.753 xcodebuild[12254:13601984] [MT] DVTDeveloperPaths: Failed to get length of DARWIN_USER_CACHE_DIR from confstr(3), error = Error Domain=NSPOSIXErrorDomain Code=5 "Input/output error". Using NSCachesDirectory instead.
?? .ctxk/
?? .scratch/
?? docs/design/s2-workspace-ownership.md
?? "skill/\345\260\210\346\245\255\345\275\261\350\246\226/reach-compute-pool"
?? skills/compute-pool/
---
name: code-review
description: "[OMX] Run a comprehensive code review"
---

# Code Review Skill

Conduct a thorough code review for quality, security, and maintainability with severity-rated feedback.

## When to Use

This skill activates when:
- User requests "review this code", "code review"
- Before merging a pull request
- After implementing a major feature
- User wants quality assessment

## GPT-5.5 Guidance Alignment

- Default to outcome-first progress and completion reporting: state the target result, evidence, validation status, and stop condition before adding process detail.
- Treat newer user task updates as local overrides for the active workflow branch while preserving earlier non-conflicting constraints.
- If correctness depends on additional inspection, retrieval, execution, or verification, keep using the relevant tools until the review is grounded; stop once enough evidence exists.
- Continue through clear, low-risk, reversible next steps automatically; ask only when the next step is materially branching, destructive, credentialed, external-production, or preference-dependent.

Delegates to the `code-reviewer` and `architect` agents in parallel for a two-lane review:

1. **Identify Changes**
   - Run `git diff` to find changed files
   - Determine scope of review (specific files or entire PR)

2. **Launch Parallel Review Lanes**
   - **`code-reviewer` lane** - owns spec compliance, security, code quality, performance, and maintainability findings
   - **`architect` lane** - owns the devil's-advocate / design-tradeoff perspective
   - Both lanes run in parallel and produce distinct outputs before final synthesis

3. **Review Categories**
   - **Security** - Hardcoded secrets, injection risks, XSS, CSRF
   - **Code Quality** - Function size, complexity, nesting depth
   - **Performance** - Algorithm efficiency, N+1 queries, caching
   - **Best Practices** - Naming, documentation, error handling
   - **Maintainability** - Duplication, coupling, testability

4. **Severity Rating**
   - **CRITICAL** - Security vulnerability (must fix before merge)
   - **HIGH** - Bug or major code smell (should fix before merge)
   - **MEDIUM** - Minor issue (fix when possible)
   - **LOW** - Style/suggestion (consider fixing)

5. **Architectural Status Contract**
   - **CLEAR** - No unresolved architectural blocker was found
   - **WATCH** - Non-blocking design/tradeoff concern that must appear in the final synthesis
   - **BLOCK** - Unresolved design concern that prevents a merge-ready verdict

6. **Specific Recommendations**
   - File:line locations for each issue
   - Concrete fix suggestions
   - Code examples where applicable

7. **Final Synthesis**
   - Combine the `code-reviewer` recommendation and the architect status into one final verdict
   - Deterministic merge gating rules:
     - If architect status is **BLOCK**, final recommendation is **REQUEST CHANGES**
     - Else if `code-reviewer` recommendation is **REQUEST CHANGES**, final recommendation is **REQUEST CHANGES**
     - Else if architect status is **WATCH**, final recommendation is **COMMENT**
     - Else final recommendation follows the `code-reviewer` lane
   - The final report must make architect blockers impossible to miss

## Agent Delegation

```
delegate(
  role="code-reviewer",
  tier="THOROUGH",
  prompt="CODE REVIEW TASK

Review code changes for quality, security, and maintainability.

This is the code/spec/security lane. Do not absorb architectural ownership.

Scope: [git diff or specific files]

Review Checklist:
- Security vulnerabilities (OWASP Top 10)
- Code quality (complexity, duplication)
- Performance issues (N+1, inefficient algorithms)
- Best practices (naming, documentation, error handling)
- Maintainability (coupling, testability)

Output: Code review report with:
- Files reviewed count
- Issues by severity (CRITICAL, HIGH, MEDIUM, LOW)
- Specific file:line locations
- Fix recommendations
- Approval recommendation (APPROVE / REQUEST CHANGES / COMMENT)"
)

delegate(
  role="architect",
  tier="THOROUGH",
  prompt="ARCHITECTURE / DEVIL'S-ADVOCATE REVIEW TASK

Review the same code changes from the architecture/tradeoff perspective.

Scope: [git diff or specific files]

Focus:
- System boundaries and interfaces
- Hidden coupling or long-term maintainability risks
- Tradeoff tension the main reviewer might miss
- Strongest counterargument against approving as-is

Output:
- Architectural Status: CLEAR / WATCH / BLOCK
- File:line evidence for each concern
- Concrete tradeoff or design recommendation"
)

Run both lanes in parallel, then synthesize them with the deterministic rules above.
```

## External Model Consultation (Preferred)

The code-reviewer agent SHOULD consult Codex for cross-validation.

### Protocol
1. **Form your OWN review FIRST** - Complete the review independently
2. **Consult for validation** - Cross-check findings with Codex
3. **Critically evaluate** - Never blindly adopt external findings
4. **Graceful fallback** - Never block if tools unavailable

### When to Consult
- Security-sensitive code changes
- Complex architectural patterns
- Unfamiliar codebases or languages
- High-stakes production code

### When to Skip
- Simple refactoring
- Well-understood patterns
- Time-critical reviews
- Small, isolated changes

### Tool Usage
Prefer native `code-reviewer` agent consultation or CLI-backed `ask_codex` surfaces when available. Optional MCP compatibility ask tools may be used only when already enabled. If consultation tools are unavailable, fall back to the `code-reviewer` agent.

**Note:** Codex calls can take up to 1 hour. Consider the review timeline before consulting.

## Output Format

```
CODE REVIEW REPORT
==================

Files Reviewed: 8
Total Issues: 12
Architectural Status: WATCH

CRITICAL (0)
-----------
(none)

HIGH (0)
--------
(none)

MEDIUM (7)
----------
1. src/api/auth.ts:42
   Issue: Email normalization logic is duplicated instead of reusing the shared helper
   Risk: Validation rules can drift between authentication paths
   Fix: Route both paths through the shared normalization helper

2. src/components/UserProfile.tsx:89
   Issue: Derived permissions are recalculated on every render
   Risk: Avoidable work during profile refreshes
   Fix: Memoize the derived permissions list or compute it upstream

3. src/utils/validation.ts:15
   Issue: Form-layer and server-layer validation messages are defined separately
   Risk: User-facing validation guidance can become inconsistent
   Fix: Share one validation message helper across both call sites

LOW (5)
-------
...

ARCHITECTURE WATCHLIST
----------------------
- src/review/orchestrator.ts:88
  Concern: Review result synthesis relies on implicit ordering rather than an explicit blocker contract
  Status: WATCH
  Recommendation: Define deterministic merge gating before expanding reviewers

SYNTHESIS
---------
- code-reviewer recommendation: COMMENT
- architect status: WATCH
- final recommendation: COMMENT

RECOMMENDATION: COMMENT

Address any WATCH concerns before treating the change as merge-ready.
```

## Review Checklist

The `code-reviewer` lane checks:

### Security
- [ ] No hardcoded secrets (API keys, passwords, tokens)
- [ ] All user inputs sanitized
- [ ] SQL/NoSQL injection prevention
- [ ] XSS prevention (escaped outputs)
- [ ] CSRF protection on state-changing operations
- [ ] Authentication/authorization properly enforced

### Code Quality
- [ ] Functions < 50 lines (guideline)
- [ ] Cyclomatic complexity < 10
- [ ] No deeply nested code (> 4 levels)
- [ ] No duplicate logic (DRY principle)
- [ ] Clear, descriptive naming

### Performance
- [ ] No N+1 query patterns
- [ ] Appropriate caching where applicable
- [ ] Efficient algorithms (avoid O(n²) when O(n) possible)
- [ ] No unnecessary re-renders (React/Vue)

### Best Practices
- [ ] Error handling present and appropriate
- [ ] Logging at appropriate levels
- [ ] Documentation for public APIs
- [ ] Tests for critical paths
- [ ] No commented-out code

## Architect Lane Checklist

The `architect` lane checks:

- [ ] Boundary or interface changes are explicit
- [ ] New coupling/tradeoff risks are surfaced
- [ ] Long-horizon maintainability concerns are evidence-backed
- [ ] Architectural status is one of `CLEAR`, `WATCH`, or `BLOCK`
- [ ] Any `BLOCK` concern cites the reason merge-ready status should be withheld

## Approval Criteria

**APPROVE** - `code-reviewer` returns APPROVE and architect status is `CLEAR`
**REQUEST CHANGES** - `code-reviewer` returns REQUEST CHANGES or architect status is `BLOCK`
**COMMENT** - `code-reviewer` returns COMMENT with architect status `CLEAR`, architect status is `WATCH`, or only LOW/MEDIUM improvements remain


## Scenario Examples

**Good:** The user says `continue` after the workflow already has a clear next step. Continue the current branch of work instead of restarting or re-asking the same question.

**Good:** The user changes only the output shape or downstream delivery step (for example `make a PR`). Preserve earlier non-conflicting workflow constraints and apply the update locally.

**Bad:** The user says `continue`, and the workflow restarts discovery or stops before the missing verification/evidence is gathered.

## Use with Other Skills

**With Team:**
```
/team "review recent auth changes and report findings"
```
Includes coordinated review execution across specialized agents.

**With Ralph:**
```
/ralph code-review then fix all issues
```
On the explicit Ralph path, review findings should flow into automatic fix follow-up without another permission prompt. Plain `code-review` itself remains read-only and does **not** promise auto-fix.

**With Ultrawork:**
```
/ultrawork review all files in src/
```
Parallel code review across multiple files.

## Best Practices

- **Review early** - Catch issues before they compound
- **Review often** - Small, frequent reviews better than huge ones
- **Address CRITICAL/HIGH first** - Fix security and bugs immediately
- **Consider context** - Some "issues" may be intentional trade-offs
- **Learn from reviews** - Use feedback to improve coding practices

--- instruction files ---
../.config/magpie/library/skills/video-podcast-maker/AGENTS.md
../.config/magpie/library/skills/book-to-skill/AGENTS.md
../.config/opencode/AGENTS.md
../.gemini/config/plugins/agy-fast/rules/AGENTS.md
../.gemini/config/plugins/agy-tokless/rules/AGENTS.md
../paperclip/node_modules/.pnpm/cytoscape@3.34.2/node_modules/cytoscape/AGENTS.md
../paperclip/server/src/built-ins/agents/reflection-coach/AGENTS.md
../paperclip/server/src/built-ins/agents/summarizer/AGENTS.md
../paperclip/server/src/onboarding-assets/first-task/chief-of-staff/AGENTS.md
../paperclip/server/src/onboarding-assets/default/AGENTS.md
../paperclip/server/src/onboarding-assets/ceo/AGENTS.md
../paperclip/packages/plugins/plugin-llm-wiki/agents/wiki-maintainer/AGENTS.md
../paperclip/packages/plugins/plugin-llm-wiki/templates/AGENTS.md
../paperclip/packages/plugins/plugin-llm-wiki/fixtures/basic-root/AGENTS.md
../paperclip/packages/teams-catalog/catalog/bundled/software-development/product-engineering/agents/cto/AGENTS.md
../paperclip/packages/teams-catalog/catalog/bundled/software-development/product-engineering/agents/senior-coder/AGENTS.md
../paperclip/packages/teams-catalog/catalog/bundled/software-development/product-engineering/agents/qa/AGENTS.md
../paperclip/packages/teams-catalog/catalog/bundled/product/product-design/agents/ux-designer/AGENTS.md
../paperclip/packages/teams-catalog/catalog/bundled/company-defaults/core-exec-team/agents/cto/AGENTS.md
../paperclip/packages/teams-catalog/catalog/bundled/company-defaults/core-exec-team/agents/qa/AGENTS.md
../paperclip/packages/teams-catalog/catalog/bundled/company-defaults/core-exec-team/agents/ceo/AGENTS.md
../paperclip/packages/teams-catalog/catalog/optional/content/content-machine/agents/content-lead/AGENTS.md
../paperclip/AGENTS.md
../go/pkg/mod/github.com/!hyaxia/blogwatcher@v0.0.2/AGENTS.md
../go/pkg/mod/github.com/ossianhempel/things3-cli@v0.2.0/AGENTS.md
../ClawRouter/node_modules/openclaw/docs/zh-CN/AGENTS.md
../ClawRouter/node_modules/openclaw/docs/zh-CN/reference/templates/AGENTS.md
../ClawRouter/node_modules/openclaw/docs/reference/templates/AGENTS.md
../motion-projects/.video-runtime/darwin-x64-node26-853c072d70f0f5e0d98f2ee3/node_modules/hyperframes/dist/templates/_shared/AGENTS.md
../context7/AGENTS.md
../openwork/AGENTS.md
../.dsh/profiles/desktop/node_modules/dsh-purge-community/AGENTS.md
../.local/share/uv/tools/kimi-cli/lib/python3.13/site-packages/kimi_cli/tools/AGENTS.md
../.local/share/uv/tools/kimi-cli/lib/python3.13/site-packages/kimi_cli/acp/AGENTS.md
../Projects/jev-ultrafast/AGENTS.md
../.bun/install/cache/fastify@5.7.4@@@1/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/@mermaid-js/mermaid-cli/node_modules/cytoscape/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/@agegr/pi-web/node_modules/cytoscape/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/ecc-universal/docs/ja-JP/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/ecc-universal/docs/zh-CN/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/ecc-universal/docs/tr/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/ecc-universal/.codex/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/ecc-universal/AGENTS.md
../.nvm/versions/node/v24.13.0/lib/node_modules/mcporter/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/openclaw/docs/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/openclaw/docs/reference/templates/roles/reviewer/workspace/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/openclaw/docs/reference/templates/roles/coordinator/workspace/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/openclaw/docs/reference/templates/roles/writer/workspace/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/openclaw/docs/reference/templates/roles/researcher/workspace/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/openclaw/docs/reference/templates/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/.openclaw.update-stage-pDMWp4/lib/node_modules/openclaw/docs/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/.openclaw.update-stage-pDMWp4/lib/node_modules/openclaw/docs/reference/templates/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/ecc-universal/docs/ja-JP/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/ecc-universal/docs/zh-CN/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/ecc-universal/docs/tr/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/ecc-universal/.codex/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/ecc-universal/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/.openclaw.package-backup-46431-1790326865772/docs/AGENTS.md
../.nvm/versions/node/v26.5.1/lib/node_modules/.openclaw.package-backup-46431-1790326865772/docs/reference/templates/AGENTS.md
../.nvm/versions/node/v24.18.0/lib/node_modules/ecc-universal/docs/ja-JP/AGENTS.md
../.nvm/versions/node/v24.18.0/lib/node_modules/ecc-universal/docs/zh-CN/AGENTS.md
../.nvm/versions/node/v24.18.0/lib/node_modules/ecc-universal/docs/tr/AGENTS.md
../.nvm/versions/node/v24.18.0/lib/node_modules/ecc-universal/.codex/AGENTS.md
../.nvm/versions/node/v24.18.0/lib/node_modules/ecc-universal/AGENTS.md
../dsh-build/native/system/AGENTS.md
../dsh-build/snapshots/AGENTS.md
../dsh-build/snapshots/session/agent-instructions-budget/workspace/.dsh/AGENTS.md
../dsh-build/snapshots/session/agent-instructions-budget/workspace/.agents/AGENTS.md
../dsh-build/snapshots/session/agent-instructions-budget/workspace/AGENTS.md
../dsh-build/snapshots/session/agent-instructions/workspace/.agents/AGENTS.md
../dsh-build/snapshots/session/agent-instructions/workspace/AGENTS.md
../dsh-build/snapshots/session/agent-instructions/workspace/nested/AGENTS.md
../dsh-build/snapshots/session/ptc-workspace-context/workspace/AGENTS.md
../dsh-build/snapshots/session/ptc-workspace-context/workspace/nested/AGENTS.md
../dsh-build/snapshots/session/agent-instructions-group-failure/workspace/.dsh/AGENTS.md
../dsh-build/snapshots/session/agent-instructions-group-failure/workspace/.agents/AGENTS.md
../dsh-build/website/AGENTS.md
../dsh-build/node_modules/.pnpm/cytoscape@3.34.2/node_modules/cytoscape/AGENTS.md
../dsh-build/node_modules/.pnpm/cytoscape@3.34.0/node_modules/cytoscape/AGENTS.md
../dsh-build/.agents/notes/implemented/AGENTS.md
../dsh-build/.agents/notes/AGENTS.md
../dsh-build/.agents/notes/archived/AGENTS.md
../dsh-build/docs/AGENTS.md
../dsh-build/benchmarks/AGENTS.md
../dsh-build/scripts/AGENTS.md
../dsh-build/packages/experimental/AGENTS.md
../dsh-build/packages/schedule/AGENTS.md
../dsh-build/packages/web/AGENTS.md
../dsh-build/packages/AGENTS.md
../dsh-build/packages/client/AGENTS.md
../dsh-build/.github/AGENTS.md
../dsh-build/AGENTS.md
../dsh-build/apps/cli/tests/profiles/AGENTS.md
../dsh-build/vendor/AGENTS.md
../SkyLine/AGENTS.md
../.claude/plugins/cache/mattpocock/mattpocock-skills/1.2.0/AGENTS.md
../.claude/plugins/cache/claude-plugins-official/superpowers/6.4.1/AGENTS.md
../.claude/plugins/cache/ecc/ecc/2.0.0/docs/ja-JP/AGENTS.md
../.claude/plugins/cache/ecc/ecc/2.0.0/docs/zh-CN/AGENTS.md
../.claude/plugins/cache/ecc/ecc/2.0.0/docs/es/AGENTS.md
../.claude/plugins/cache/ecc/ecc/2.0.0/docs/tr/AGENTS.md
../.claude/plugins/cache/ecc/ecc/2.0.0/.codex/AGENTS.md
../.claude/plugins/cache/ecc/ecc/2.0.0/AGENTS.md
../.claude/plugins/marketplaces/mattpocock/AGENTS.md
../.claude/plugins/marketplaces/superpowers-dev/AGENTS.md
../.claude/plugins/marketplaces/ecc/docs/ja-JP/AGENTS.md
../.claude/plugins/marketplaces/ecc/docs/zh-CN/AGENTS.md
../.claude/plugins/marketplaces/ecc/docs/es/AGENTS.md
../.claude/plugins/marketplaces/ecc/docs/tr/AGENTS.md
../.claude/plugins/marketplaces/ecc/.codex/AGENTS.md
../.claude/plugins/marketplaces/ecc/AGENTS.md
../.claude/AGENTS.md
../open-design/tools/pack/AGENTS.md
../open-design/tools/AGENTS.md
../open-design/tools/serve/AGENTS.md
../open-design/plugins/AGENTS.md
../open-design/design-templates/AGENTS.md
../open-design/packages/AGENTS.md
../open-design/skills/AGENTS.md
../open-design/AGENTS.md
../open-design/e2e/AGENTS.md
../open-design/apps/packaged/AGENTS.md
../open-design/apps/web/src/components/Theater/AGENTS.md
../open-design/apps/daemon/src/critique/AGENTS.md
../open-design/apps/landing-page/AGENTS.md
../open-design/apps/AGENTS.md
../open-design/design-systems/_schema/AGENTS.md
../Desktop/研發AI專案/wms/AGENTS.md
../Desktop/研發AI專案/BIM Vibe Modeling-V3/AGENTS.md
../Desktop/研發AI專案/memory-lancedb-pro/node_modules/@lancedb/lancedb/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/native/landlock-run/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/website/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/.agents/notes/implemented/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/.agents/notes/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/.agents/notes/archived/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/docs/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/examples/acp-agent/tests/snapshots/agent-instructions/workspace/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/examples/acp-agent/tests/snapshots/agent-instructions/workspace/nested/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/examples/acp-agent/tests/snapshots/code-mode-workspace-context/workspace/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/examples/acp-agent/tests/snapshots/code-mode-workspace-context/workspace/nested/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/examples/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/scripts/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/packages/experimental/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/packages/schedule/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/packages/web/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/packages/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/packages/client/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/.github/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/AGENTS.md
../Desktop/研發AI專案/deepseek-harness/vendor/AGENTS.md
../Desktop/研發AI專案/11_codex-memory-pack/template/AGENTS.md
find: ../Desktop/Hackintosh 文件/ASUS Z690 Proart Wifi/AI Skill/2/.TemporaryItems: Permission denied

exec
/bin/zsh -lc "PYTHONDONTWRITEBYTECODE=1 python3 -c 'import ast,pathlib,types,json
s=ast.parse(pathlib.Path(\"app.py\").read_text()); f=next(n for n in s.body if isinstance(n,ast.FunctionDef) and n.name==\"api_job_status\"); f.decorator_list=[]; writes=[]
ns=dict(load_job=lambda jid:{\"id\":jid,\"provider\":\"minimax\",\"task_id\":\"t\",\"state\":\"queued\"}, providers=types.SimpleNamespace(video_poll=lambda *a:{\"state\":\"running\"}), ProviderError=RuntimeError, save_job=lambda j:writes.append(dict(j)), jsonify=lambda **kw:kw)
exec(compile(ast.Module(body=[f],type_ignores=[]),\"<GET job in-memory>\",\"exec\"),ns); ns[\"api_job_status\"](\"aaaaaaaaaaaa\")
print(\"GET job status, provider running -> save_job writes:\",len(writes))
s=ast.parse(pathlib.Path(\"reach_video/store.py\").read_text()); f=next(n for n in s.body if isinstance(n,ast.FunctionDef) and n.name==\"list_jobs\")
class P:
 def __init__(self,i): self.i=i
 def stat(self): return types.SimpleNamespace(st_mtime=self.i)
 def read_text(self,**kw): return json.dumps({\"id\":self.i,\"workspace_id\":\"own\" if self.i==0 else \"other\"})
ns=dict(JOBS=types.SimpleNamespace(glob=lambda p:[P(i) for i in range(31)]),json=json)
exec(compile(ast.Module(body=[f],type_ignores=[]),\"<list jobs in-memory>\",\"exec\"),ns); visible=[j for j in ns[\"list_jobs\"]() if j[\"workspace_id\"]==\"own\"]
print(\"Filter own workspace after existing 30-job global limit -> visible own jobs:\",len(visible),\"(actual own jobs: 1)\")
print(\"All source functions exercised in memory; no DB/network/disk writes\")'" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 215ms:
GET job status, provider running -> save_job writes: 1
Filter own workspace after existing 30-job global limit -> visible own jobs: 0 (actual own jobs: 1)
All source functions exercised in memory; no DB/network/disk writes

codex
本次為設計審查：已完成指定檔案對照，並以純記憶體探針驗證 ownership 覆寫、GET 寫入與 Job 清單截斷問題；未執行資料庫 migration 或整合測試。SQL、D13 唯讀、D16b、移轉一致性與 rollback 尚有阻擋缺口，不能據此進入實作。VERDICT: 退回

Full review comments:

- [P1] 將使用者外鍵改為與現有 schema 相容的 BIGINT — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:38-38
  §2.1 的 `created_by`、`user_id`、`added_by`、`invited_by` 使用 TEXT，但現有 `001_init.sql` 的 `users.id` 是 BIGSERIAL／BIGINT。PostgreSQL 無法建立這些 TEXT→BIGINT 外鍵，003 會直接失敗，S2a 無法開始。所有引用 users 的欄位應統一為 BIGINT；workspace ID 才維持 TEXT。

- [P1] 將稽核讀取與現有 GET 的寫入副作用分離 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:140-141
  §6 將所有 `read` 放行，但現有 `GET /api/jobs/<jid>` 會更新 job、下載媒體並回寫專案，`GET .../report` 也會寫檔，`load_project()` 還可能落盤惰性遷移。以目前路由直接套用 `read`，admin 開啟稽核後仍能觸發他人作品的寫入；純記憶體執行現有 job handler，僅查詢 running 狀態就呼叫一次 `save_job()`。應提供無副作用的稽核讀取路徑，並以檔案內容不變驗證唯讀，而不只測寫入 API 回 403。

- [P1] 處理既有管理員重設密碼造成的稽核繞道 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:141-141
  §6／T8 宣稱稽核是唯一例外，但現有 `/api/admin/users/<uid>/reset` 會將 member 的 reset token 直接回傳給 admin；admin 可自行 redeem、登入該帳號，再以成員身分讀寫作品，完全不經稽核開關與逐次 `audit_read`。這是既有帳號救援能力與新 D13 契約的衝突，應在設計中解決，例如 token 僅交付被重設者，或另行決議受控的 break-glass 流程，不能直接宣稱不存在其他 bypass。

- [P1] 防止既有整份專案寫回撤銷已完成的移轉 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:132-132
  §5 只讓 move 持有 `project_lock`，不足以保護新的擁有權欄位。現有 `api_shot_video()` 等流程會載入 plan、執行耗時 Provider 呼叫，再以未持鎖的 `save_project(plan)` 整份覆寫；若期間完成移轉，舊快照會把 `workspace_id` 改回來源。以現有 store 函式做純記憶體重現已確認此結果。設計必須同時調整所有寫回入口，使一般更新不能覆寫 ownership，並在鎖內重讀／合併資料。

- [P1] 在移轉鎖內重新驗證來源擁有權 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:130-132
  §5 先授權來源、最後才取得鎖，存在兩次 move 的競態：使用者可同時對 personal 專案發出兩個移轉，第一個將作品移到自己僅為 editor 的 team，第二個仍沿用鎖外取得的 personal owner 授權，再次移走該作品。即使所有寫入都遵守同一把鎖，此問題仍存在；應在鎖內重讀目前 workspace 並重新檢查來源 owner 與目標 editor，然後才修改。

- [P1] 統一以專案現值決定所有 Job 的授權 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:108-108
  §3 的 `job(jid)` 明訂已有 `workspace_id` 就直接使用，只有缺欄才查專案，與 §5 移轉後以專案現值授權的規則相反。新 Job 在移轉後仍保有來源 workspace 快照，照此 resolver 會讓來源成員繼續讀取，目標成員反而被拒；專案不存在時也可能繼續放行。所有 Job 查詢、列表與操作都應先解析目前專案 ownership，job 欄位只能是非授權依據的衍生資料。

- [P1] 先解決音色索引與 D16b 單一事實來源的衝突 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:84-84
  §2.3 的 `voice_clones.json` 不是可由專案重建的快取，而是獨立、權威的 voice→workspace 擁有權映射；這直接超出上游 D16b「workspace_id 只存專案檔」，也未列入 §1 I1 的例外。現有一致性腳本只查專案與 PG，無法驗證這份新增權威資料。應先取得明確的獨立音色擁有權例外決議並納入一致性契約，或改為符合 D16b 的模型，不能將它視為已符合決議的衍生索引。

- [P1] 對音色使用入口授權而不只過濾目錄 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:84-84
  §2.3 只規定過濾 `/api/voices`，但現有專案 voices PUT、preview、TTS 與 compose 都接受／使用 `voice_id`，最後以共用 Provider 金鑰合成，沒有音色資源授權。其他 workspace 的使用者只要知道 clone ID，就能在自己的專案呼叫 preview 使用該私人音色，即使目錄已隱藏仍違反隔離。應補上音色 resolver 與所有合成／綁定入口的權限檢查，並測試已知他人 voice ID 的直接使用。

- [P1] 要求明確指定既有資料的承接帳號 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:171-171
  §9 的「第一個 owner／admin」沒有定義排序、owner 與 admin 的優先序，也沒有可驗證的歷史擁有權依據；多管理員時，選擇不同帳號會把全部既有作品與音色交給不同 personal workspace，並撤銷其他人的存取。這不能僅靠乾跑列出結果來消除歧義。應以明確的 legacy-owner 使用者 ID 或逐專案 mapping 作為輸入，存在多個候選而未指定時停止遷移。

- [P1] 將 rollback 定義為完整且有邊界的資料還原 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:170-173
  §9 實跑會修改 projects、jobs、voice_clones 與 PG，但 rollback 只還原專案檔並 DROP 表，無法還原執行前的一致狀態；若 S2 已開始使用或表原本就存在，DROP 還會刪掉團隊、成員及稽核資料。若沿用現有 `db.migrate()`，也必須同步處理 `schema_migrations`，否則重跑會跳過已被刪除的 003。應指定停機／可回滾窗口、備份識別與執行前 PG 狀態，並完整還原實際 `REACH_DATA_DIR` 下所有受影響資料，而非宣稱 DROP 新表必然無損。

- [P2] 為矩陣區分 workspace、列表、帳號與系統政策 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:155-158
  §7c 對每條非白名單路由套用 D→404、owner→200，與現有及本設計的合法路由行為不相容：D 呼叫 `/api/projects` 應取得自己的清單而非 404；workspace owner 若只是 system member，呼叫管理 API 仍應是 403；`/api/auth/me` 等也不受 team 角色控制。單一 `resource_kind` fixture 無法產生這些期望值與合法 payload。應保留全面漏宣告檢查，但按政策類型與 method 建立請求工廠、獨立期望值及每案例重置，否則矩陣無法按原規格全綠。

- [P2] 將 Job 的 created_by 設為實際發起者 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:83-83
  §2.3 將 `workspace_id` 與 `created_by` 一併描述為從專案檔複製，但 §4 的取消權限需要 Job 的實際發起使用者，不能沿用專案建立者，而且目前專案模型也沒有這個來源欄位。team editor 在他人建立的專案啟動 Job 時，照此歸屬會無法取消自己的 Job。應明訂 `workspace_id` 衍生自專案，而 `created_by` 在受理時取自已驗證的 `g.user.id`。

- [P2] 對目標 workspace 的既有 viewer 回傳 403 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:131-131
  §5 第 2 步把「不是 editor／owner」全部回成 404，但使用者已是目標 workspace 的 viewer 時，屬於 §1 I4 明訂的「成員但角色不足」，應回 403；此時 workspace 存在性本來就已對該使用者公開。應分開處理非成員 404 與 viewer 403，並將此情境加入移轉測試，避免通用 `authorize()` 與 move 出現不同契約。

- [P2] 在資料庫保證每位使用者只有一個 personal workspace — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:34-40
  §12 要在註冊／登入時自動建立 personal，但 §2.1 只有隨機 workspace ID 的唯一限制，沒有同一使用者只能建立一個 personal 的約束。兩個首次登入請求同時判定不存在時，可各自成功插入，讓 `personal()` 與預設建立位置失去唯一性。應加入 personal 對 `created_by` 的條件唯一索引，並以交易式 get-or-create 同步建立 owner 成員。

- [P2] 在 workspace 過濾後才截斷 Job 清單 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:110-110
  §3 的列表整合未處理現有 `store.list_jobs()` 已先取全系統最新 30 筆的行為。直接在回傳結果上套 workspace 過濾時，其他使用者新增 30 個 Job 就會讓自己的既有 Job 全部消失；以現有函式的純記憶體測試已重現。應將可見性過濾移到全域截斷之前，再對本人可見結果排序與分頁，避免其他租戶活動影響本人的清單。
本次為設計審查：已完成指定檔案對照，並以純記憶體探針驗證 ownership 覆寫、GET 寫入與 Job 清單截斷問題；未執行資料庫 migration 或整合測試。SQL、D13 唯讀、D16b、移轉一致性與 rollback 尚有阻擋缺口，不能據此進入實作。VERDICT: 退回

Full review comments:

- [P1] 將使用者外鍵改為與現有 schema 相容的 BIGINT — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:38-38
  §2.1 的 `created_by`、`user_id`、`added_by`、`invited_by` 使用 TEXT，但現有 `001_init.sql` 的 `users.id` 是 BIGSERIAL／BIGINT。PostgreSQL 無法建立這些 TEXT→BIGINT 外鍵，003 會直接失敗，S2a 無法開始。所有引用 users 的欄位應統一為 BIGINT；workspace ID 才維持 TEXT。

- [P1] 將稽核讀取與現有 GET 的寫入副作用分離 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:140-141
  §6 將所有 `read` 放行，但現有 `GET /api/jobs/<jid>` 會更新 job、下載媒體並回寫專案，`GET .../report` 也會寫檔，`load_project()` 還可能落盤惰性遷移。以目前路由直接套用 `read`，admin 開啟稽核後仍能觸發他人作品的寫入；純記憶體執行現有 job handler，僅查詢 running 狀態就呼叫一次 `save_job()`。應提供無副作用的稽核讀取路徑，並以檔案內容不變驗證唯讀，而不只測寫入 API 回 403。

- [P1] 處理既有管理員重設密碼造成的稽核繞道 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:141-141
  §6／T8 宣稱稽核是唯一例外，但現有 `/api/admin/users/<uid>/reset` 會將 member 的 reset token 直接回傳給 admin；admin 可自行 redeem、登入該帳號，再以成員身分讀寫作品，完全不經稽核開關與逐次 `audit_read`。這是既有帳號救援能力與新 D13 契約的衝突，應在設計中解決，例如 token 僅交付被重設者，或另行決議受控的 break-glass 流程，不能直接宣稱不存在其他 bypass。

- [P1] 防止既有整份專案寫回撤銷已完成的移轉 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:132-132
  §5 只讓 move 持有 `project_lock`，不足以保護新的擁有權欄位。現有 `api_shot_video()` 等流程會載入 plan、執行耗時 Provider 呼叫，再以未持鎖的 `save_project(plan)` 整份覆寫；若期間完成移轉，舊快照會把 `workspace_id` 改回來源。以現有 store 函式做純記憶體重現已確認此結果。設計必須同時調整所有寫回入口，使一般更新不能覆寫 ownership，並在鎖內重讀／合併資料。

- [P1] 在移轉鎖內重新驗證來源擁有權 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:130-132
  §5 先授權來源、最後才取得鎖，存在兩次 move 的競態：使用者可同時對 personal 專案發出兩個移轉，第一個將作品移到自己僅為 editor 的 team，第二個仍沿用鎖外取得的 personal owner 授權，再次移走該作品。即使所有寫入都遵守同一把鎖，此問題仍存在；應在鎖內重讀目前 workspace 並重新檢查來源 owner 與目標 editor，然後才修改。

- [P1] 統一以專案現值決定所有 Job 的授權 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:108-108
  §3 的 `job(jid)` 明訂已有 `workspace_id` 就直接使用，只有缺欄才查專案，與 §5 移轉後以專案現值授權的規則相反。新 Job 在移轉後仍保有來源 workspace 快照，照此 resolver 會讓來源成員繼續讀取，目標成員反而被拒；專案不存在時也可能繼續放行。所有 Job 查詢、列表與操作都應先解析目前專案 ownership，job 欄位只能是非授權依據的衍生資料。

- [P1] 先解決音色索引與 D16b 單一事實來源的衝突 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:84-84
  §2.3 的 `voice_clones.json` 不是可由專案重建的快取，而是獨立、權威的 voice→workspace 擁有權映射；這直接超出上游 D16b「workspace_id 只存專案檔」，也未列入 §1 I1 的例外。現有一致性腳本只查專案與 PG，無法驗證這份新增權威資料。應先取得明確的獨立音色擁有權例外決議並納入一致性契約，或改為符合 D16b 的模型，不能將它視為已符合決議的衍生索引。

- [P1] 對音色使用入口授權而不只過濾目錄 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:84-84
  §2.3 只規定過濾 `/api/voices`，但現有專案 voices PUT、preview、TTS 與 compose 都接受／使用 `voice_id`，最後以共用 Provider 金鑰合成，沒有音色資源授權。其他 workspace 的使用者只要知道 clone ID，就能在自己的專案呼叫 preview 使用該私人音色，即使目錄已隱藏仍違反隔離。應補上音色 resolver 與所有合成／綁定入口的權限檢查，並測試已知他人 voice ID 的直接使用。

- [P1] 要求明確指定既有資料的承接帳號 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:171-171
  §9 的「第一個 owner／admin」沒有定義排序、owner 與 admin 的優先序，也沒有可驗證的歷史擁有權依據；多管理員時，選擇不同帳號會把全部既有作品與音色交給不同 personal workspace，並撤銷其他人的存取。這不能僅靠乾跑列出結果來消除歧義。應以明確的 legacy-owner 使用者 ID 或逐專案 mapping 作為輸入，存在多個候選而未指定時停止遷移。

- [P1] 將 rollback 定義為完整且有邊界的資料還原 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:170-173
  §9 實跑會修改 projects、jobs、voice_clones 與 PG，但 rollback 只還原專案檔並 DROP 表，無法還原執行前的一致狀態；若 S2 已開始使用或表原本就存在，DROP 還會刪掉團隊、成員及稽核資料。若沿用現有 `db.migrate()`，也必須同步處理 `schema_migrations`，否則重跑會跳過已被刪除的 003。應指定停機／可回滾窗口、備份識別與執行前 PG 狀態，並完整還原實際 `REACH_DATA_DIR` 下所有受影響資料，而非宣稱 DROP 新表必然無損。

- [P2] 為矩陣區分 workspace、列表、帳號與系統政策 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:155-158
  §7c 對每條非白名單路由套用 D→404、owner→200，與現有及本設計的合法路由行為不相容：D 呼叫 `/api/projects` 應取得自己的清單而非 404；workspace owner 若只是 system member，呼叫管理 API 仍應是 403；`/api/auth/me` 等也不受 team 角色控制。單一 `resource_kind` fixture 無法產生這些期望值與合法 payload。應保留全面漏宣告檢查，但按政策類型與 method 建立請求工廠、獨立期望值及每案例重置，否則矩陣無法按原規格全綠。

- [P2] 將 Job 的 created_by 設為實際發起者 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:83-83
  §2.3 將 `workspace_id` 與 `created_by` 一併描述為從專案檔複製，但 §4 的取消權限需要 Job 的實際發起使用者，不能沿用專案建立者，而且目前專案模型也沒有這個來源欄位。team editor 在他人建立的專案啟動 Job 時，照此歸屬會無法取消自己的 Job。應明訂 `workspace_id` 衍生自專案，而 `created_by` 在受理時取自已驗證的 `g.user.id`。

- [P2] 對目標 workspace 的既有 viewer 回傳 403 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:131-131
  §5 第 2 步把「不是 editor／owner」全部回成 404，但使用者已是目標 workspace 的 viewer 時，屬於 §1 I4 明訂的「成員但角色不足」，應回 403；此時 workspace 存在性本來就已對該使用者公開。應分開處理非成員 404 與 viewer 403，並將此情境加入移轉測試，避免通用 `authorize()` 與 move 出現不同契約。

- [P2] 在資料庫保證每位使用者只有一個 personal workspace — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:34-40
  §12 要在註冊／登入時自動建立 personal，但 §2.1 只有隨機 workspace ID 的唯一限制，沒有同一使用者只能建立一個 personal 的約束。兩個首次登入請求同時判定不存在時，可各自成功插入，讓 `personal()` 與預設建立位置失去唯一性。應加入 personal 對 `created_by` 的條件唯一索引，並以交易式 get-or-create 同步建立 owner 成員。

- [P2] 在 workspace 過濾後才截斷 Job 清單 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:110-110
  §3 的列表整合未處理現有 `store.list_jobs()` 已先取全系統最新 30 筆的行為。直接在回傳結果上套 workspace 過濾時，其他使用者新增 30 個 Job 就會讓自己的既有 Job 全部消失；以現有函式的純記憶體測試已重現。應將可見性過濾移到全域截斷之前，再對本人可見結果排序與分頁，避免其他租戶活動影響本人的清單。
```
