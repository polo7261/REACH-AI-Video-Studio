# S2 設計：工作區擁有權（個人隔離 + 團隊工作區）

日期：2026-11-30 ｜ 狀態：**設計 v6（r5 4 項依 D36 定案修正後送 r6-verify——僅定向確認 4 項＋用詞一致性）** ｜ 上游決議：D12–D16、D28、D29、D34、D35、D36
前置：commit D `5a3af51`（S1.1）、commit E `736a6e9`（REACH_DATA_DIR）已提交；S1 gate／CSRF／RBAC 不降級。

## 0. 決議對照

| 決議 | 本設計落點 |
|---|---|
| D12 作品嚴格隔離 | `authorize()` 逐請求查 PG；非成員一律 404（§3） |
| D13 admin 預設看不到他人作品 | admin 無 bypass；稽核唯讀開關關閉時 admin 也 404（§6） |
| D14 擁有者是 workspace | personal workspace 自動建立、不可刪、不可加成員（§2、§9） |
| D15 團隊工作區本輪做 | S2b：team + 成員角色 + 邀請 + 移轉 + audit log |
| D16a 預設拒絕 | `@requires()` 裝飾器＋啟動時掃 `app.url_map` 驗證（§7） |
| D16b 單一事實來源 | 成員/角色只在 PG；workspace_id 只在專案檔；`scripts/check_workspace_consistency.py`（§7） |
| D16c 自動矩陣測試 | `tests/test_authz_matrix.py` 從 `app.url_map`×角色生成（§7） |

## 1. 範圍與不變式

- 儲存路徑**先不搬**：專案檔仍在 `DATA/projects/<pid>.json`、媒體在 `DATA/media/<pid>/`（commit E 後 DATA 由 `REACH_DATA_DIR` 決定）。
- 不變式（全程遵守）：
  - I1 `workspace_members` 與角色**只存 PostgreSQL**；`workspace_id` **只存專案檔**（`plan["workspace_id"]`）與衍生檔（jobs，不作授權依據）。音色歸屬**只記 `created_by`**（D29 追認：v1 克隆音色僅建立者本人可用；人→personal workspace 由 PG 唯一決定，非第二份 workspace_id 事實）。
  - I2 所有入口統一經 `authorize()`；路由**不得**自行判斷成員資格。
  - I3 每請求即時查 PG，**不快取**成員關係（被移出→下一 request 404）。
  - I4 沒有權限與資源不存在一律 **404**（同 body、同格式）；是成員但角色不足 **403**。
  - I5 admin 沒有 bypass `authorize()` 的路徑（唯一例外：§6 稽核唯讀，有開關＋逐次 log）。
  - I6 系統層（模型設定、Provider 金鑰、GPU、Skill 庫）不歸 workspace。

## 2. 資料模型

### 2.1 PostgreSQL（`reach_video/iam/migrations/003_workspaces.sql`）

```sql
CREATE TABLE IF NOT EXISTS workspaces (
  id          TEXT PRIMARY KEY,          -- 'w_<hex10>'
  type        TEXT NOT NULL CHECK (type IN ('personal','team')),
  name        TEXT NOT NULL,
  created_by  BIGINT NOT NULL REFERENCES users(id),  -- users.id 為 BIGSERIAL（001_init.sql），外鍵型別必須一致
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  archived_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS workspace_members (
  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  user_id      BIGINT NOT NULL REFERENCES users(id)    ON DELETE CASCADE,
  role         TEXT NOT NULL CHECK (role IN ('owner','editor','viewer')),
  added_by     BIGINT REFERENCES users(id),
  added_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace_id, user_id)
);
CREATE TABLE IF NOT EXISTS workspace_invitations (
  id          TEXT PRIMARY KEY,
  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  email       TEXT NOT NULL,             -- 邀請對象（接受時綁定該 email 的帳號）
  role        TEXT NOT NULL CHECK (role IN ('editor','viewer')),
  token_hash  TEXT NOT NULL UNIQUE,      -- sha256(token)；token 本身只出現一次
  expires_at  TIMESTAMPTZ NOT NULL,
  accepted_at TIMESTAMPTZ,
  invited_by  BIGINT NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS system_settings (
  key   TEXT PRIMARY KEY,
  value JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
  id            BIGSERIAL PRIMARY KEY,
  at            TIMESTAMPTZ NOT NULL DEFAULT now(),
  actor_id      BIGINT,
  action        TEXT NOT NULL,           -- 'audit_read' | 'project_move' | 'password_reset' | 'denied' | ...
  state         TEXT NOT NULL DEFAULT 'done' CHECK (state IN ('pending','done','failed')),
                                          -- r4 P1-2：狀態機欄位（§5 audit-first）
  resource_type TEXT NOT NULL,
  resource_id   TEXT NOT NULL,
  meta          JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_wm_user   ON workspace_members(user_id);
CREATE INDEX IF NOT EXISTS idx_inv_email ON workspace_invitations(email);
-- 每人恰有一個有效 personal workspace（r3 finding：併發登入不得產生第二個 personal）
CREATE UNIQUE INDEX IF NOT EXISTS uq_personal_per_user
  ON workspaces(created_by) WHERE type = 'personal' AND archived_at IS NULL;
```

- **personal workspace 的建立一律走交易式 get-or-create**（`ensure_personal_workspace(user_id)`，註冊核准/登入時呼叫；r4 P1-1 修正）：單一交易內
  `INSERT INTO workspaces … SELECT … WHERE NOT EXISTS …`，衝突目標用**索引推斷**——`ON CONFLICT (created_by) WHERE type='personal' AND archived_at IS NULL DO NOTHING`（PostgreSQL 以 predicate 推斷 §2.1 的 partial unique index，不引用不存在的 constraint）→ `SELECT`；併發下兩個首登請求只會有一個插入成功、兩者都取得同一列。**函式冪等**，`personal()` 由此保證唯一。
  **SQL 測試（§11）**：首次建立成功且帶 owner 成員；**併發（兩個連線同時 get-or-create）2 次 → 只 1 列**、兩者取回同一 workspace_id。

- 個人 workspace 不用 invitations（不可加成員）→ role 檢查僅 `owner`。
- team 邀請角色僅 editor/viewer（owner 只能是建立者；owner 轉讓本輪不做）。
- 同一 003 併入：`ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_notice JSONB;`（D28 c：重設提示；登入回應帶出、ack 後清空）。

### 2.2 專案檔（`store.py`）

- `plan["workspace_id"]`：**專案層 workspace_id 的事實來源**（D16b）。缺欄＝未遷移（migration 補）。
- **ownership 的唯一設定入口有二**（r2 finding：初建路徑缺失）：
  1. **首次建立**：`api_project_create()`、`api_wb_to_project()` 的第一次 `save_project()` —— workspace_id 由**伺服器端**決定（建立者的 personal workspace；body 指定 team 時須通過對該 team 的 `manage`/`write` 驗證），**不接受 caller 未經授權的值**；寫入後即受 §3.1 保護。
  2. **移轉**：`POST /api/projects/<pid>/move`（§5，`ownership=True`）。
  除此之外，任何更新路徑 caller 的 `workspace_id` 一律忽略（§3.1）。
- canvas、workbench sessions、director 對話、生成歷史、assets：**都存在專案檔或專案 media 目錄內** → 授權**繼承**專案的 workspace_id，不另存欄位（盤點結論，§13 附錄）。

### 2.3 獨立衍生檔與索引

- **jobs**（`DATA/jobs/<jid>.json`）：新 job 寫入時帶 `workspace_id`（**衍生自受理當下專案檔現值**）與 `created_by`（**受理時已驗證的 `g.user.id`——實際發起者，非專案建立者**）。兩者皆為**衍生資料，不作成員授權依據**（§3）；舊 job 無欄亦以專案現值授權。`created_by` 供「取消自己發起」判定（§4）與矩陣建立者維度（§7c）。
- **cloned voices 索引**（`DATA/voice_clones.json`）：`{voice_id: {created_by, created_at}}` —— **只記建立者 user_id，不記 workspace_id**（D29 追認：workspace_id 只存專案檔；人→personal workspace 的映射由 PG 唯一決定，非第二份 workspace_id 事實）。clone 成功時寫入；使用規則見 §6.1（**v1 僅建立者本人可用；團隊共用音色延到 v2**，不在本輪範圍）。`check_workspace_consistency.py` 補檢（§7b）：`created_by` 必存在於 `users`。

## 3. 授權實作（`reach_video/workspace.py`）

```python
ROLE_ACTIONS = {
    "viewer": {"read"},
    "editor": {"read", "write"},
    "owner":  {"read", "write", "delete", "manage"},
}

def authorize(user, resource: Resource, action: str) -> None:
    """resource 提供 workspace_id；查 PG workspace_members 即時判斷。"""
    if user is None:                       # gate 保證已登入；此為 fail-closed 防禦
        raise NotFound()
    membership = db.query(
        "SELECT role FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
        (resource.workspace_id, user["id"]))
    if not membership:
        raise NotFound()                   # I4：非成員＝不存在（同 body/格式）
    if action not in ROLE_ACTIONS[membership[0]["role"]]:
        raise Forbidden()                  # I4：成員但角色不足
```

- `Resource` 型別：`project(pid)`（讀專案檔取 workspace_id；檔案不存在 → 404）、`job(jid)`（**一律解析 `project(job["project_id"])` 的目前 workspace**——job 檔內的 `workspace_id`/`created_by` 僅供顯示與「取消自己發起」判定，不作成員授權依據；專案不存在 → 404）、`personal()`（本人 personal workspace）、`workspace(wid)`。
- **授權路徑一律唯讀載入**（r3 finding：先載入後授權可能觸發寫入）：授權用的專案載入走 **raw 路徑**（整檔讀取＋解析，**不落盤**——`_migrate_plan` 的結果僅在記憶體套用）；惰性遷移落盤只允許發生在**授權通過之後**的動作內（`save_project` 時自然寫入）。
- 404 防洩漏（**社長 D34 裁定**）：`NotFound` 由統一 handler 輸出與「資源不存在」**完全相同的狀態碼與回應內容**（JSON／頁面）——防洩漏契約僅及於此；**不要求時間差一致或相同 IO**。時序側通道（檔案大小/存在造成的讀取時間差）列為**接受的風險**（§10 T1 揭露）。
- 列表（`/api/projects`、`/api/assets`、jobs 相關）：先取使用者全部 workspace 集合（一次 PG 查詢），再過濾 `plan["workspace_id"] ∈ 集合`（jobs 經其 project 解析後同樣過濾；**先過濾可見性、後做排序與截斷**——不得先取全系統前 N 筆再過濾，否則他人新增會擠掉本人清單）；支援 `?workspace_id=` 篩選（僅接受自己所屬的 wid，否則 404）。

### 3.1 ownership 防覆寫與鎖內授權（通用協定）

- `save_project(plan)` 統一改為**鎖內重讀、合併後原子寫**：caller 傳入的 plan 的 `workspace_id` **一律被忽略**，以鎖內重讀的現檔值為準（沿用 D4 於 router doc 的「鎖內重讀合併」模式；值未變不寫）。**例外**：首次建立（§2.2 入口 1——現檔不存在，workspace_id 由伺服器端授權決定後寫入）與 `ownership=True`（§5 移轉）。
- **所有專案層操作統一協定（r3 finding：移轉與一般操作的授權競態）**：`project_lock(pid)` 取得鎖 → **鎖內重讀**專案檔取得**目前** `workspace_id` → `authorize()` → 執行動作 → 釋放鎖。授權與實際操作因此綁定同一版本；移轉期間的並發操作在鎖上序列化。
- **鎖序**：需要多把鎖的操作（move：來源＋目標）依 **pid 字典序**取鎖，防死鎖。
- `load_project()` 的惰性遷移（`_migrate_plan`）落盤照舊（自身結構欄位，非 ownership），且只發生在授權通過後（§3 唯讀載入規則）。

## 4. 權限矩陣（team workspace，實作即 `ROLE_ACTIONS`）

| 動作 | action | owner | editor | viewer |
|---|---|---|---|---|
| 看專案、媒體、產出 | `read` | ✓ | ✓ | ✓ |
| 建立、修改、生成、取消**自己發起**的 Job | `write` | ✓ | ✓ | ✗ |
| 刪除專案 | `delete` | ✓ | ✗ | ✗ |
| 邀請、移除成員、改角色 | `manage` | ✓ | ✗ | ✗ |
| 改名、封存 workspace | `manage` | ✓ | ✗ | ✗ |

補充規則：
- **write 的「自己發起」**：生成／取消 Job 時檢查 `job["created_by"] == user["id"]`（受理時記錄的實際發起者）；editor 取消他人 job → 403（owner 同理，無特權）。**矩陣必須含建立者維度**：同一角色、建立者與非建立者期望不同（§7c）。
- **新增 API 契約（r3 finding：現制無此端點，權限與測試無從驗收）**：
  - `DELETE /api/projects/<pid>`（`delete`，S2a）：**hard delete**——鎖內（§3.1 協定）刪除專案檔、`DATA/jobs/` 內該專案全部 job 檔、`DATA/media/<pid>/` 整目錄；回 `{"ok": true}`；寫 `audit_log('project_delete', actor, pid)`；**不可復原**（前端二次確認）。非成員 → 404；成員非 owner → 403。被移轉走之前的成員自此失去（專案已不存在）。
  - `POST /api/projects/<pid>/jobs/<jid>/cancel`（`write`＋`created_by` 本人，S2a）：**僅發起者可取消**（workspace owner 亦不可取消他人 job，同矩陣）；受理未開始 → 直接標記 `cancelled`；執行中 → 通知 worker 取消（worker 停止點由既有 job 生命週期定義），狀態改 `cancelling` → `cancelled`；已完成 → 409 `{"error":"job_finished"}`。D（非成員）→ 404；C（viewer，發起者不可能為 C）→ 403；他人 job → 403。
  - **worker 終態協定（r4 P2→D36 定案：JSON 檔原子協定；jobs 為 `DATA/jobs/` JSON 檔，非 SQL 表）**：worker 完成寫回前——①取得 store 的 **job 檔鎖**（§3.1 協定）；②**重新讀檔**；③狀態若已不是 `queued`/`running`（例如已被取消 → `cancelled`）→ **丟棄結果、不寫回**（不覆蓋取消狀態、不寫 media）；④否則寫入結果並以**原子寫入**（tmp + `os.replace`）落盤。polling（app.py:1106）同樣以終態守衛：重讀 job 檔，已 `cancelled`/已隨專案刪除 → 不再推進狀態。**hard delete 之後**（§4 `DELETE /api/projects/<pid>`）：worker 完成時發現專案/job 檔已不存在 → 丟棄結果、**不重建**目錄與 job 檔。
- **最後一位 owner**：`DELETE /api/workspaces/<wid>/members/<uid>` 與改角色 API 在動作前 `SELECT count(*) FROM workspace_members WHERE workspace_id=%s AND role='owner'`；=1 且目標是該 owner → 403。最後一位 owner 也**不能退出**（主動退出的 API 若非本輪範圍則由同一保護覆蓋）。
- **個人 → 團隊移轉**：使用者對來源（personal）是 owner（必然）＋對目標 team 是 editor 以上即可，與「來源 owner＋目標 editor 以上」規則一致。
- **跨專案轉送入口（r4 P1-4）**：`POST /api/projects/<pid>/workbench/<sid>/to-project` 與 `…/to-project/preview`（app.py:3050、app.py:2970）依 body 的 `target_project_id` 存取**另一個專案**——授權契約：**來源專案 `read` ＋ 目標專案 `write`**，兩者都在 §3.1 鎖內重讀並驗證（目標 workspace 現值為準，不信任請求時的舊值）；拒絕案例：目標不存在/非成員 → **404**、目標成員但低於 editor（viewer）→ **403**（矩陣專列，§7c/§11）。§13 已將這兩條另列 `to-project` 政策類別：**read(來源)＋write(目標)**（與本條同一套語義）。

## 5. 專案移轉

`POST /api/projects/<pid>/move` body `{target_workspace_id}`（**預設移動，不複製**）：
1. 依 §3.1 協定：取來源鎖（多鎖時 pid 字典序）→ 鎖內**重讀**專案檔取得**目前** `workspace_id`。
2. 授權分流（r3 finding：成員但角色不足不得回 404）——
   - 來源：非成員 → **404**；成員但非 owner → **403**。
   - 目標 `target_workspace_id`：非成員 → **404**（不洩漏目標存在）；成員但低於 editor（viewer）→ **403**。
3. **audit-first 狀態機（r3 finding：移轉生效但 log 缺落的一致性缺口）**：
   ① PG `INSERT audit_log(action='project_move', state='pending', actor, from/to, pid)`——**此步失敗 → 整個 move 中止（fail-closed），不動專案檔**；
   ② 鎖內 `save_project(plan, ownership=True)` 原子改寫 `workspace_id`；
   ③ `UPDATE audit_log SET state='done' WHERE id=①`。
   崩潰於①②③之間（`state` 停在 `pending`，兩種子情況：現值已等於目標／未等於）→ consistency checker（§7b⑥）一律回報 → 列入人工處理清單；成員授權不受影響（授權永遠隨專案現值）。
4. **不搬** `media/`；既有 jobs 的授權自此一律隨專案現值（§2.3）。

## 6. 系統層與 D13 稽核唯讀

- 系統層路由維持 `ADMIN_ONLY`（providers、routing、config/local、config/test）＋新增同級：`/api/comfy/workflows`（import）與 `/api/projects/<pid>/models` 改為「專案 `write` ＋ 系統模型清單讀取不受限」。
- **稽核唯讀開關**：`system_settings` 表（§2.1）存 `audit_readonly_enabled`（預設 **false**）。僅 `/api/admin/settings`（admin）可改。
  - 關閉（預設）：admin 存取他人 workspace 資源 → 與非成員相同 **404**。
  - 開啟：admin 對**純讀子集**放行並逐次寫 `audit_log(actor, action='audit_read', resource)`；**一切寫入（含隱性寫入）一律拒**（403＋`denied` log）。
- **純讀子集與隱性寫入的隔離**（對應 Codex 設計審 P1：現有 GET 有寫入副作用）：
  - 現制會寫檔的 GET：`GET /api/jobs/<jid>`（回寫 job state、下載媒體、回寫專案）、`GET /api/projects/<pid>/report`（落盤 markdown）、`load_project()` 的惰性遷移落盤。
  - 稽核唯讀模式：**不重用現有 handler**——admin 稽核走**唯讀檢視路徑**（直接讀專案檔/canvas/workbench/director 的 JSON 與 media 位元組、job 狀態的**唯讀視圖**），**不觸發** save_job／report 落盤／惰性遷移落盤（遷移結果僅在記憶體套用）。
  - 驗證基準：以「`REACH_DATA_DIR` 下檔案 mtime＋hash 全目錄不變」驗證唯讀，而非只驗 API 回 403（§11）。
- **受控例外 II：admin 重設密碼（社長 D28 裁定——方案 A 加強版）**：`POST /api/admin/users/<uid>/reset` 現制會把 member 的 reset token 回傳給 admin，admin 可 redeem 登入該帳號讀寫作品。D28 對策：
  - a) **每次 reset 寫 `audit_log(action='password_reset', actor, target, meta={at})`**；
  - b) **重設時立刻撤銷目標帳號的全部 session**（被冒用的舊 session 全部失效）；
  - c) **成員下次登入後強制顯示一次提示**「你的密碼已由管理員 \<name\> 於 \<time\> 重設」——`users` 表加欄 `reset_notice JSONB`（reset 時寫入 `{id, by, at}`，**id 為該次 reset 的唯一識別**（audit_log 的 password_reset 記錄 id 或時間戳）；登入回應帶此欄、未確認前每次登入都再次顯示（**不是可選 header**）。
    **ack 契約（r4 P1-3/P2：清除必須綁使用者確認動作＋通知版本）**：前端彈窗**渲染本身不清除任何狀態**；僅當使用者**明確點擊「我知道了」按鈕**才呼叫 `POST /api/auth/reset-notice-ack` body `{id}`（self 動作，D35——本人 only）。伺服端 compare-and-set：`UPDATE users SET reset_notice=NULL WHERE id=%s AND reset_notice->>'id'=%s`——**0 列更新 = 通知已被更新的 reset 覆寫 → 不清除**（回 409 `{error:"notice_superseded"}`，前端重新顯示最新通知）；舊版本的延遲 ack 不會清掉新通知。
  - d) **未來接上 SMTP 後改用方案 B**（token 只寄給本人、admin 端不再顯示）——設計保留此演進路徑。
  - 殘餘揭露：admin 仍可經 reset 得知成員新密碼並登入——但 (a) 有 log、(b) 使成員舊 session 全滅、(c) 強制提示讓成員知情；D13 的「預設看不到他人作品」契約在 admin 未主動使用 reset 時成立。

### 6.1 音色授權（D29：v1 僅建立者本人可用）

- `resolve_voice(voice_id, user)`：builtin → 放行；cloned → **必須 `voice_clones[voice_id]["created_by"] == user["id"]`**，否則 **404**（不洩漏音色存在）。
- 套用於**所有**接受/使用 `voice_id` 的入口：`/api/voices`（目錄過濾）、`/api/voices/clone`、`/api/projects/<pid>/voices` PUT（綁定 roles）、`…/voices/preview`、`…/tts`、compose／audio-plan 等合成入口——知道他人 voice ID 也無法借用（共用 Provider 金鑰合成亦不外流）。
- 本輪限制（D29 明列）：**v1 音色僅建立者本人可用；團隊共用音色（owner 用 editor 的音色等）延到 v2**，不在本輪範圍。

## 7. D16：防呆三件套

### a) `@requires(action, resource_kind)` 預設拒絕
- 裝飾器註冊 `(rule, method) → (action, resource_kind)` 到模組級 `REQUIREMENTS`。
- **啟動檢查的執行時機（r3 finding：實際入口覆蓋）**：`iam_http.init_app(app)` 在 `app.py:47`（**路由註冊之前**），正式入口是 `__main__` 的 `waitress.serve(app)`（**沒有 `app.run()`**），WSGI 匯入亦不經 `__main__`——因此檢查放在 **`app.py` 模組尾端（全部路由註冊完成之後）呼叫 `iam_http.verify_route_declarations(app)`**：三種載入方式（`python app.py`、waitress/WSGI import、測試 `app.test_client()` 的 import）都會執行模組層程式碼 → 檢查必然運行。測試另在 `tests/test_authz_matrix.py` setUp 顯式呼叫同一函式（缺宣告 → 該測試 fail）。`verify_route_declarations` 比對 `app.url_map` 全部規則與 `REQUIREMENTS`＋`PUBLIC_ROUTES` 白名單常數（集中於 `reach_video/iam/http.py`，現 `PUBLIC_PATHS`/`PUBLIC_PREFIXES` 併入並擴充）——**缺宣告的路由直接 raise**。
- 頁面路由（`/`、`/docs`、`/plugins*` 等）與資源無關 → `@requires("page", None)` 或列入白名單；`PRIVATE_PAGES` 維持登入門檻（不做 workspace 判斷）。

### b) `scripts/check_workspace_consistency.py`（只讀）
- 檢查：①孤兒專案——專案檔缺 `workspace_id` 欄；②無效 `workspace_id`——不存在於 PG `workspaces`；③PG workspace 無任何 owner（personal 除外——personal 建立時必帶 owner，同樣檢查）；④`workspace_members` 引用不存在的 user（FK 應擋，仍列出）；⑤`voice_clones` 索引的 `created_by` 不存在於 `users`（§2.3）；⑥**移轉 audit 殘留（r4 P2：條件更正）**——`audit_log` 有 `action='project_move' AND state='pending'`（**未達 `done` 即殘留，兩種子情況都回報**）：專案現值**已等於** `meta.to`（②完成、③前崩潰——move 已生效僅缺 done 標記）或**不等於**（②前崩潰——move 未生效）→ 都列入人工處理清單（§5 狀態機）。
- 輸出逐筆清單＋總結；**任一發現 → 結束碼 1**；無發現 → 0。CI／部署前檢查用。

### c) `tests/test_authz_matrix.py` 自動矩陣
- 從 `app.url_map` 列出所有路由（**以 commit F 後實際 dump 為基準：94 條＋static，見 §13**）；對每條非白名單路由：
  1. 查 `REQUIREMENTS` 有宣告 → 缺 → **fail**（新路由沒宣告就失敗）。
  2. 依路由的**政策類型**分組，各有獨立 fixture、請求工廠（method 對應合法 payload）與期望值：
     - **list/own**（`/api/projects` GET、`/api/assets`、`/api/auth/me`…）：D→200（取得**自己的**清單／身分，斷言不含他人資源）；A/B/C→200。
     - **team-resource**（`/api/projects/<pid>/...`、`/media/<pid>/*`、job 入口）：D→404、C 寫→403、B 寫→✓、B 刪→403、A→✓。
     - **team-resource＋建立者維度**（r2 finding：通用期望表達不了建立者政策）——子政策與專屬 fixture/期望值：
       - job **cancel**（`POST …/jobs/<jid>/cancel`）：發起者本人→✓；**同 workspace 的他人（含 owner A）→403**；C→403；D→404。
       - voice **使用/綁定/預覽**（voices PUT、preview、tts、audio-plan 帶 `voice_id`）：**建立者本人→✓；他人（任何角色）→404**（§6.1）；目錄 `/api/voices` 的 cloned 清單只見本人的。
     - **system**（providers/routing/comfy import…）：非 admin（含 A/B/C/D 任何 workspace 身分）→**403**；admin→✓。
     - **account**（`/api/admin/*`、admin settings）：admin→✓、member→403。
     - **self**（**D35：本人動作**，與 admin 類分離）：`POST /api/auth/reset-notice-ack`、改自己密碼、登出自己的 session——**本人→✓；非本人（含 admin 對他人）→403**；未登入→401。
     - **跨專案轉送（r4 P1-4，§4 契約）**：`to-project`／preview——來源 `read`＋目標 `write`（鎖內雙驗證）：目標非成員→404、目標 viewer→403、目標 editor/owner→✓；**來源 viewer＋目標 editor → 允許**（來源只需 read）。
  3. 每案例**獨立重置** fixture（workspace/專案/jobs 由 setup 重建），避免案例間狀態污染。
  4. 無請求工廠或 fixture 的路由 → **fail**（新路由沒對應測試資料就失敗）。
- **環境隔離邊界（r3 finding：暫存 REACH_DATA_DIR 涵蓋不了 ROOT 下資源）**：隔離 PG（reach_iam_test）＋`REACH_DATA_DIR` 暫存資料夾之外——①**`.env` 中性化**：測試以 `config.ENV_PATH` 覆寫/mocked，不讀 ROOT/.env（Provider 金鑰等不入測試）；②**workflows 目錄**：`POST /api/comfy/workflows` 的寫入路徑由 `config.WORKFLOWS_DIR`（S2a 新增，預設 `ROOT/"workflows"`）決定，矩陣測試將其指向暫存資料夾；③**Provider/外部呼叫**：矩陣的 system 類合法案例以 monkeypatch stub 阻斷真實網路（fixture 斷言狀態轉移，不打真 API）；④不啟真 server、不碰 35350。

## 8. UI（最小可用，S2c）

- 頂部 workspace 切換器（shell.js）：「個人」＋「我加入的團隊」下拉；選擇存 localStorage（`reach.lastWorkspace`），下次進站預選（個人為 fallback）。
- 建立團隊、成員管理頁（邀請 email＋選角色＋移除＋改角色）、接受邀請頁（`/invite/<token>`：顯示 workspace/角色、登入後接受）。
- 專案卡片顯示所屬 workspace 名稱；專案選單加「移到…」（列出自己是 editor 以上的團隊 workspace）。
- 繁中 i18n、暗色主題；沿用既有 shell.js／app.css 風格，不改動 workbench.js／workbench.html 既有行為。

## 9. Migration（`scripts/migrate_workspace_ownership.py`）

1. `--dry-run`：列出將建的 workspace、將改的專案檔（pid → workspace_id）、jobs/voice_clones 補欄數量；**不改任何資料**。
2. **承接帳號明確化**（對應 Codex 設計審 P1：legacy 承接歧義）：`--legacy-owner <user_id>` **必填**；腳本啟動時驗證該 user 存在且為 owner／admin。偵測到 repo 內有**多個** owner/admin 候選而未以參數指定時**直接停止**（不猜）；dry-run 顯示將承接者。既有專案與資源（jobs 逐檔、voice_clones）全部歸到該帳號的 personal workspace。
3. 實跑（**宣告停機窗口**——單機產品，執行期間要求 server 停止寫入）：
   - 備份：`data/`（受 `REACH_DATA_DIR` 邊界）→ `data.bak-<ts>/` **整目錄**；PG `pg_dump` `workspaces`、`workspace_members`、`workspace_invitations`、`audit_log`、`system_settings`、`schema_migrations`、`users`（r4 P2：含 `reset_notice` 欄）相關列到同一備份層。
   - PG 003 建表（冪等 IF NOT EXISTS）；為**每個既有使用者**建 personal workspace（type='personal'，name=顯示名，owner=本人，**不可刪除/加成員**——API 層擋，非 DB 約束）；既有專案檔原子寫入補 `workspace_id`（＝legacy-owner 的 personal）。
4. `--rollback`（**完整且邊界明確**——對應 Codex 設計審 P1）：指定 `--from data.bak-<ts>/`：①還原 `data/` 受影響資料（專案檔、jobs、voice_clones——以備份目錄**整體覆回**）；②PG：還原備份的表（DROP 後重建／回存 dump；**若表在 003 之前已存在**，回存原始內容而非 DROP）；③**schema 還原（r5 P2→D36 定案：明定逆操作，不依賴整表回存）**——執行 `ALTER TABLE users DROP COLUMN IF EXISTS reset_notice;`（003 `ALTER users` 的唯一逆操作）；④同步 `schema_migrations`：移除 003 的記錄（使重跑 003 可行）、保留既有記錄；⑤驗收：`\d users` **無 `reset_notice` 欄**（§9.6）。
5. 執行驗證僅在測試 DB（reach_iam_test）＋`REACH_DATA_DIR` 暫存資料夾；正式 data/ 不碰。
6. **驗收擴充（r3 finding：rollback 驗收不足以證明完整還原）**——
   - `--dry-run` 不變基準：**專案檔 hash ＋ PG 七表（workspaces、workspace_members、workspace_invitations、audit_log、system_settings、schema_migrations、users）內容 dump** 前後皆不變（不僅專案檔）。
   - 實跑後：舊專案原擁有者可開啟；jobs 與 voice_clones 補欄正確、原擁有者可存取；PG 表列數/內容符合預期。
   - `--rollback` 後：專案檔＋jobs＋voice_clones 與備份一致（逐檔 hash）**且** PG 七表逐表 row count＋關鍵欄 hash 與備份一致＋`users.reset_notice` 欄已移除；並跑一次 smoke（原擁有者開專案）。
   - **部分失敗**：腳本冪等（重跑不重複建 workspace／重複補欄）；`schema_migrations` 狀態與實際表結構一致。
7. 完成後跑 `check_workspace_consistency.py` 應為 0。

## 10. 威脅模型

| # | 威脅 | 對策 | 殘餘風險 |
|---|---|---|---|
| T1 | 越權讀（非成員讀專案／媒體） | 404 語義（I4＋D34）；`/media/<pid>/*` 接 authorize(`read`)；404 **狀態碼與回應內容**統一 | **時序側通道（D34 接受的風險）**：檔案大小/存在造成的讀取時間差可探測存在性——不要求相同 IO |
| T2 | 越權寫（viewer 寫專案） | `write` action 檢查 → 403 | — |
| T3 | 列表洩漏 | 列表過濾 `workspace_id ∈ 本人集合`；`?workspace_id=` 只收自己所屬 | 專案數量不回露（僅回本人可見集合） |
| T4 | Job 越權（查進度／取消／取結果） | **授權一律隨專案現值**（解析 `project(job["project_id"])`）；取消限 `created_by`（受理時的實際發起者）；查／取結果過 `read`；D 查 T1 job → 404、C 取消 → 403 | 專案被刪後 job 檔仍在 → 一併 404 |
| T5 | 移轉越權 | 鎖內重讀＋重驗（來源 owner＋目標 editor；非成員 404、角色不足 **403**）；`save_project` 防一般寫回覆寫 ownership（§3.1）；audit-first 狀態機＋checker 檢崩潰殘留（§5） | 崩潰於 move 半途 → checker 列人工處理 |
| T6 | 被移除成員殘留權限 | I3 每請求查 PG；無快取；worker 內長任務**不**重查（任務已受理，結果寫回專案目錄）——文件化為設計選擇 | 進行中任務的結果仍會寫入（受理時合法） |
| T7 | 邀請 token 重放 | token_hash 唯一；接受時 `UPDATE ... SET accepted_at=now() WHERE id=%s AND accepted_at IS NULL AND expires_at>now()`，0 列更新 → 404（token 無效／過期／已用同訊息）；token 只顯示一次 | email 收件箱安全不在系統範圍 |
| T8 | admin 越權 | 無 bypass；稽核唯讀預設關；開啟後走**唯讀檢視路徑**（不觸發隱性寫入）＋逐次 log（§6）；reset 繞道依 **D28**：audit log＋即時撤銷目標全部 session＋下次登入強制提示（未 ack 不消失） | admin 可經 reset 取得成員身分（救援能力，log＋強制提示揭露；SMTP 後改方案 B） |

## 11. 測試計畫

- **隔離矩陣**（D16c + 任務書）：A/B/C/D 四帳號、T1 團隊（A=owner、B=editor、C=viewer）、D 非成員；盤點表（附錄 §13）每條專案層路由：D→404、C 寫→403、B 寫→✓、B 刪→403、A→✓；**建立者維度**（§7c）：job cancel（發起者✓／同 workspace 他人 403／D 404）、voice 使用（建立者✓／他人 404）。
- **個人隔離**：A personal 對 B、C、D 全 404；`/api/projects` 互不可見；`/api/voices` 的 cloned 互不可見（voice_clones 索引過濾）。
- **personal get-or-create（r4 P1-1）**：SQL 級測試——首次建立成功（含 owner 成員列）；**兩連線併發 get-or-create → 只 1 列**、兩者取回同一 workspace_id；既有使用者重複呼叫冪等。
- **成員生命週期**：B 被移出後**下一個 request** 404；最後一位 owner 移除／降級 → 403；邀請過期、重放 → 404。
- **Job**：D 查不到也取消不了 T1 的 job；C 取消 → 403；B 取消自己的 → ✓、取消 A 的 → 403（含已完成 job → 409）；`DELETE /api/projects/<pid>`（§4 契約）：A→✓ 且專案檔/jobs/media 全除、B/C/D→403/403/404、刪後 job 一併 404。
- **稽核唯讀**：關閉時 admin 對他人資源 404；開啟時可讀＋audit log 有紀錄＋寫入 403；**唯讀驗證＝稽核期間 `REACH_DATA_DIR` 全目錄檔案 hash/mtime 不變**（涵蓋隱性寫入，§6）。
- **D28 reset**：reset 後寫 audit_log、目標帳號全部 session 立即 401、目標下次登入回應帶 `reset_notice` 且**未 ack 前重複登入仍帶**、**渲染不清除——僅點擊「我知道了」後的 ack 清除**；ack 為 **self 動作（D35）**：本人→✓、非本人（含 admin 對他人）→403；**版本綁定**：R1 通知未 ack 期間發生 R2 reset → R1 的延遲 ack 回 409、不清除 R2。
- **404 一致性（D34）**：斷言「資源不存在」與「非成員」兩分支的**狀態碼與回應 body 完全相同**；deny 路徑無任何落盤（目錄 hash/mtime 不變）。時序側通道已列接受風險（§10 T1），不測 IO 計數。
- **跨專案轉送（r4 P1-4）**：to-project／preview——目標非成員→404、目標 viewer→403、目標 editor→✓；**目標 workspace 在鎖內被併發改變** → 以重讀現值判定。
- **worker 終態（r4 P2）**：取消後 worker「完成」→ job 狀態仍 `cancelled`、media/job 檔未被覆寫或重建；hard delete 後 worker 完成 → 不重建目錄/job。
- **移轉**：§5 授權分流（來源非成員 404／來源非 owner 403／目標非成員 404／目標 viewer 403）；audit-first——PG 失敗時專案檔不變（fail-closed）；鎖內並發操作序列化；**崩潰殘留**（手動造 `state='pending'`）→ checker 回報。
- **Migration**：dry-run 前後**專案檔 hash＋PG 七表 dump** 不變；實跑後所有舊專案原擁有者可開啟、jobs/voice 索引正確；rollback 後**檔案逐檔 hash＋PG 七表 row count/hash** 與備份一致＋smoke；部分失敗重跑冪等；`check_workspace_consistency.py` 結束碼符合（§9）。
- **回歸**：IAM 與全庫 unittest 數字 ≥ commit F 基準（IAM 56、全庫 181、node 42）；E2E 僅對隔離 server（`REACH_DATA_DIR` 暫存、port ≠ 35350）。

## 12. 分段實作與驗收

| 段 | 內容 | 驗收 |
|---|---|---|
| S2a | 003 SQL＋migration 腳本＋personal workspace（交易式 get-or-create＋uq_personal_per_user）＋`workspace.py` authorize＋**全部路由接上**（僅 personal 也要完整隔離）＋D16 a/b/c＋job/voice_clones 欄位＋`DELETE /api/projects/<pid>`＋`POST …/jobs/<jid>/cancel`＋`config.WORKFLOWS_DIR`＋啟動檢查（`verify_route_declarations` 於 `app.py` 模組尾端） | 矩陣測試全綠（含建立者維度、self 類、跨專案轉送案例）；A/B personal 互不可見；404 body/狀態一致（D34）；personal get-or-create 併發測試通過；migration dry-run/rollback 通過；回歸數字不減 |
| S2b | team workspace＋成員角色＋邀請＋專案移轉＋audit log＋D13 稽核唯讀 | 矩陣（team 視角）全綠；最後 owner 保護；重放/過期拒；移轉有 log |
| S2c | UI：切換器、建立團隊、成員管理、邀請接受、移轉「移到…」 | 手動驗收＋既有測試不減；i18n/暗色完整 |

每段各自送 Codex 程式碼複審（最多 2 輪），放行才 commit；**全程不 push**。

## 13. 附錄：盤點表（commit F 後 `app.url_map` 實際 dump 自動產生）

**共 95 條規則（含 static）**。r3 finding 指出舊表「78 條」有遺漏與 method 錯誤（`config/local` 實為 PUT、`script` 實為 POST、uploads 寫入實為 POST；遺漏 project voices、shot PATCH、director PATCH、account 多條）——本表改為腳本自 `app.url_map` 產生的完整清單，policy 對照 §2.2/§4/§6。**實作 D16a 的 `verify_route_declarations` 與矩陣測試以此表為基準（重新執行同腳本比對），不再維護手寫副本。**

### 政策類別 `account` — admin（5 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/admin/audit` | `iam.admin_audit` |
| POST | `/api/admin/invitations` | `iam.admin_invite` |
| GET | `/api/admin/users` | `iam.admin_users` |
| PATCH | `/api/admin/users/<int:uid>` | `iam.admin_user_update` |
| POST | `/api/admin/users/<int:uid>/reset` | `iam.admin_reset` |

### 政策類別 `account` — login（auth/session）（5 條）

| method | route | endpoint |
|---|---|---|
| POST | `/api/auth/logout` | `iam.logout` |
| GET | `/api/auth/me` | `iam.me` |
| POST | `/api/auth/password` | `iam.change_password` |
| GET | `/api/auth/sessions` | `iam.sessions` |
| DELETE | `/api/auth/sessions/<int:sid>` | `iam.revoke` |

### 政策類別 `create` — create→personal/team 授權（§2.2）（1 條）

| method | route | endpoint |
|---|---|---|
| POST | `/api/projects` | `api_project_create` |

### 政策類別 `list` — list（本人 workspace 集合過濾）（1 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/projects` | `api_projects` |

### 政策類別 `list` — read＋本人 workspace 過濾（1 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/assets` | `api_assets` |

### 政策類別 `project` — read（11 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/jobs/<jid>` | `api_job_status` |
| GET | `/api/projects/<pid>` | `api_project_get` |
| GET | `/api/projects/<pid>/canvas` | `api_canvas_get` |
| GET | `/api/projects/<pid>/director` | `api_director_get` |
| GET | `/api/projects/<pid>/director/<conv_id>` | `api_director_conv_get` |
| GET | `/api/projects/<pid>/report` | `api_project_report` |
| GET | `/api/projects/<pid>/uploads` | `api_uploads_list` |
| GET | `/api/projects/<pid>/voices` | `api_project_voices` |
| GET | `/api/projects/<pid>/workbench` | `api_wb_list` |
| GET | `/api/projects/<pid>/workbench/<sid>` | `api_wb_get` |
| GET | `/media/<pid>/<name>` | `media_file` |

### 政策類別 `project` — write（29 條；to-project／preview 兩條另列 `to-project` 類）

| method | route | endpoint |
|---|---|---|
| PUT | `/api/projects/<pid>/canvas` | `api_canvas_put` |
| POST | `/api/projects/<pid>/canvas/<nid>/adopt` | `api_canvas_adopt` |
| POST | `/api/projects/<pid>/canvas/<nid>/audio-plan` | `api_audio_plan` |
| POST | `/api/projects/<pid>/canvas/<nid>/bind` | `api_canvas_bind` |
| POST | `/api/projects/<pid>/canvas/run` | `api_canvas_run` |
| POST | `/api/projects/<pid>/characters` | `api_character_add` |
| POST | `/api/projects/<pid>/characters/<cid>/approve` | `api_character_approve` |
| POST | `/api/projects/<pid>/characters/<cid>/regenerate` | `api_character_regenerate` |
| POST | `/api/projects/<pid>/director` | `api_director_create` |
| DELETE | `/api/projects/<pid>/director/<conv_id>` | `api_director_conv_delete` |
| PATCH | `/api/projects/<pid>/director/<conv_id>` | `api_director_conv_patch` |
| POST | `/api/projects/<pid>/director/<conv_id>/chat` | `api_director_chat` |
| POST | `/api/projects/<pid>/director/<conv_id>/to-workbench` | `api_director_to_workbench` |
| PUT | `/api/projects/<pid>/models` | `api_project_models` |
| POST | `/api/projects/<pid>/narration` | `api_project_narration` |
| POST | `/api/projects/<pid>/script` | `api_project_script` |
| POST | `/api/projects/<pid>/script/expand` | `api_script_expand` |
| PATCH | `/api/projects/<pid>/shots/<sid>` | `api_shot_update` |
| POST | `/api/projects/<pid>/shots/<sid>/image` | `api_shot_image` |
| POST | `/api/projects/<pid>/shots/<sid>/video` | `api_shot_video` |
| POST | `/api/projects/<pid>/tts` | `api_project_tts` |
| POST | `/api/projects/<pid>/uploads` | `api_upload` |
| PUT | `/api/projects/<pid>/voices` | `api_project_voices_put` |
| POST | `/api/projects/<pid>/voices/preview` | `api_project_voice_preview` |
| POST | `/api/projects/<pid>/workbench` | `api_wb_create` |
| DELETE | `/api/projects/<pid>/workbench/<sid>` | `api_wb_delete` |
| PUT | `/api/projects/<pid>/workbench/<sid>` | `api_wb_put` |
| POST | `/api/projects/<pid>/workbench/<sid>/chat` | `api_wb_chat` |
| POST | `/api/projects/<pid>/workbench/<sid>/shots/<int:index>/image` | `api_wb_shot_image` |

### 政策類別 `to-project` — **read(來源)＋write(目標)**（§4 契約，r4 P1-4；D36 用語定案）（2 條）

| method | route | endpoint |
|---|---|---|
| POST | `/api/projects/<pid>/workbench/<sid>/to-project` | `api_wb_to_project` |
| POST | `/api/projects/<pid>/workbench/<sid>/to-project/preview` | `api_wb_to_project_preview` |

### 政策類別 `public` — 白名單（Skill 庫唯讀）（4 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/skills` | `api_skills_list` |
| GET | `/api/skills/<slug>` | `api_skill_detail` |
| GET | `/api/skills/<slug>/<name>` | `api_skill_extra` |
| GET | `/api/skills/<slug>/cover` | `api_skill_cover` |

### 政策類別 `public` — 白名單（auth）（4 條）

| method | route | endpoint |
|---|---|---|
| POST | `/api/auth/login` | `iam.login` |
| POST | `/api/auth/redeem` | `iam.redeem` |
| POST | `/api/auth/register` | `iam.register` |
| GET | `/login` | `iam.login_page` |

### 政策類別 `public` — 白名單（static）（1 條）

| method | route | endpoint |
|---|---|---|
| GET | `/static/<path:filename>` | `static` |

### 政策類別 `public` — 白名單（文件）（2 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/docs` | `api_docs_list` |
| GET | `/api/docs/<slug>` | `api_doc` |

### 政策類別 `public` — 白名單（系統唯讀清單）（1 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/comfy/models` | `api_comfy_models` |

### 政策類別 `public` — 白名單（遮蔽設定）（1 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/config` | `api_config` |

### 政策類別 `public` — 白名單（頁面）（18 條）

| method | route | endpoint |
|---|---|---|
| GET | `/` | `page_home` |
| GET | `/api-page` | `page_api` |
| GET | `/assets` | `page_assets` |
| GET | `/canvas` | `page_canvas` |
| GET | `/director` | `page_director` |
| GET | `/docs` | `page_docs` |
| GET | `/docs/` | `page_docs` |
| GET | `/download/blender` | `download_blender` |
| GET | `/download/skill/<slug>` | `download_skill` |
| GET | `/libtv` | `page_libtv` |
| GET | `/plugin` | `page_plugin` |
| GET | `/plugins` | `page_plugins` |
| GET | `/plugins/blender` | `page_plugins_blender` |
| GET | `/plugins/each-cli` | `page_plugins_each_cli` |
| GET | `/skills` | `page_skills` |
| GET | `/skills/` | `page_skills` |
| GET | `/studio` | `page_studio` |
| GET | `/workbench` | `page_workbench` |

### 政策類別 `system` — system:admin（7 條）

| method | route | endpoint |
|---|---|---|
| POST | `/api/comfy/workflows` | `api_comfy_import` |
| PUT | `/api/config/local` | `api_config_local` |
| POST | `/api/config/test` | `api_config_test` |
| POST | `/api/providers` | `api_providers_add` |
| DELETE | `/api/providers/<pid>` | `api_providers_delete` |
| GET | `/api/routing` | `api_routing_get` |
| PUT | `/api/routing` | `api_routing_put` |

### 政策類別 `voice` — voice:clone（建立者索引）（1 條）

| method | route | endpoint |
|---|---|---|
| POST | `/api/voices/clone` | `api_voice_clone` |

### 政策類別 `voice` — 白名單 builtin＋cloned 過濾（§6.1）（1 條）

| method | route | endpoint |
|---|---|---|
| GET | `/api/voices` | `api_voices` |

