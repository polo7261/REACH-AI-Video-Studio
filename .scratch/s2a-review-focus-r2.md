# S2a 複審 r2（修復驗證，第 2/最後一輪）

r1（VERDICT FAIL，無 P1、3 P2）的 3 個 P2 已修，diff 如附。驗證重點：
1. Finding C 修復：GET /api/jobs/<jid> 開頭以 _user_can_write(plan) 把關——viewer 純回 job 檔現況（零副作用）；owner/editor 流程不變（_job_terminal_guard/_job_apply/_job_finish_download/_canvas_job_finish 鎖內守衛原樣）。檢查：plan None 分支、dev_anonymous 行為、有無新洞。
2. C-2 修復：report 抽出 _build_report 共用；落盤分支在 project_lock 內重讀 fresh、_ws_reverify('write', fresh) 通過才寫；viewer 只回 markdown（path=None）。檢查：鎖內外 text 一致性、異常路徑。
3. JOB_TERMINAL_STATES 補 succeeded/error：全庫僅 store.py:245 一個使用點（save_job 終態 re-check）。檢查有無其他依賴被破壞。
4. 不強求處理 r1 的 P3；只標注「修復本身引入的新問題」。
輸出：findings（P1/P2/P3＋檔案行號）＋結尾 VERDICT: PASS 或 FAIL。只讀不改。

## 修復 diff（未提交，相對 3537dfa）
```diff
diff --git a/app.py b/app.py
index eaf75fd..6df9337 100644
--- a/app.py
+++ b/app.py
@@ -171,6 +171,17 @@ def _ws_reverify(action: str, plan: dict) -> None:
     ws.authorize(action, wid)
 
 
+def _user_can_write(plan: dict | None) -> bool:
+    """Finding C／C-2（s2a r1-omp P2）：GET 類 read 路由的副作用閘——requester 具
+    project:write 才允許「查詢觸發」的狀態推進／落盤；viewer 純唯讀（零副作用）。
+    plan 無法取得（專案已刪）→ False（fail-closed，不推進不落盤）。"""
+    try:
+        _ws_reverify("write", plan or {})
+        return True
+    except ws.AuthzError:
+        return False
+
+
 @app.context_processor
 def _asset_helper():
     """/static 檔案加上修改時間當版本號，避免瀏覽器快取舊檔。"""
@@ -1542,6 +1553,14 @@ def api_job_status(jid: str):
         job = load_job(jid)
     except (FileNotFoundError, ValueError):
         raise ws.not_found()  # 編號32：統一 404 body（D34）
+    # Finding C（s2a r1-omp P2）：read 路由不得隱性寫——viewer（無 project:write）只回
+    # job 檔現況、零副作用；狀態推進與結果落袋由有寫權者的查詢或 worker 驅動（§4/§6）。
+    try:
+        plan = load_project(job["project_id"])
+    except (FileNotFoundError, ValueError):
+        plan = None
+    if plan is None or not _user_can_write(plan):
+        return jsonify(job=job)
     guarded = _job_terminal_guard(jid, known=job)  # §4 終態守衛：已取消／檔案已刪 → 不再推進
     if guarded is not None:
         return jsonify(job=guarded)
@@ -3815,14 +3834,9 @@ def api_wb_chat(pid: str, sid: str):
         return jsonify(session=ss | {"id": sid})
 
 
-@app.get("/api/projects/<pid>/report")
-@ws.requires("project:read")
-def api_project_report(pid: str):
-    """每支影片／每個角色的製作說明（Markdown）。"""
-    try:
-        plan = load_project(pid)
-    except (FileNotFoundError, ValueError):
-        return jsonify(error="找不到專案"), 404
+def _build_report(plan: dict) -> str:
+    """每支影片／每個角色的製作說明（Markdown）本體——由 api_project_report 於
+    鎖外（viewer 唯讀分支）與鎖內（write 落盤分支）共用。"""
     lines = [f"# {plan.get('title')} — 製作說明", ""]
     lines += [
         f"- 一句話：{plan.get('idea')}",
@@ -3851,10 +3865,37 @@ def api_project_report(pid: str):
             + (f"（{m.get('provider')}/{m.get('model')}，task {m.get('task_id')}，{round((m.get('size_bytes') or 0)/1048576,1)} MB，{m.get('created_at')}）" if m else ""),
             "",
         ]
-    text = "\n".join(lines)
+    return "\n".join(lines)
+
+
+@app.get("/api/projects/<pid>/report")
+@ws.requires("project:read")
+def api_project_report(pid: str):
+    """每支影片／每個角色的製作說明（Markdown）。
+
+    Finding C-2（s2a r1-omp P2）：落盤是寫入——僅具 project:write 者（鎖內重讀後以
+    現值組 report）才寫 <pid>-report.md；viewer 只回 markdown、不落盤（§3.1/§6）。"""
+    try:
+        plan = load_project(pid)
+    except (FileNotFoundError, ValueError):
+        return jsonify(error="找不到專案"), 404
+    text = _build_report(plan)
     out = DATA / "projects" / f"{pid}-report.md"
-    out.write_text(text, encoding="utf-8")
-    return jsonify(markdown=text, path=str(out))
+    written = None
+    try:
+        with project_lock(pid):
+            fresh = load_project(pid)
+            try:
+                _ws_reverify("write", fresh)
+            except ws.AuthzError:
+                pass  # viewer：不落盤，只回 markdown
+            else:
+                text = _build_report(fresh)  # 鎖內現值為準
+                out.write_text(text, encoding="utf-8")
+                written = str(out)
+    except (FileNotFoundError, ValueError):
+        return jsonify(error="找不到專案"), 404
+    return jsonify(markdown=text, path=written)
 
 
 @app.get("/media/<pid>/<name>")
diff --git a/reach_video/store.py b/reach_video/store.py
index 8e05e67..8aee480 100644
--- a/reach_video/store.py
+++ b/reach_video/store.py
@@ -218,8 +218,9 @@ def job_lock(jid: str) -> Iterator[None]:
 
 
 # job 生命週期（設計 §4）：queued/running 可推進；cancelling 僅能推進到 cancelled；
-# cancelled/done/failed 為終態——任何寫回一律丟棄（不覆寫取消／完成狀態）。
-JOB_TERMINAL_STATES = frozenset({"cancelled", "done", "failed"})
+# cancelled/done/failed/succeeded/error 為終態——任何寫回一律丟棄（不覆寫取消／完成狀態；
+# succeeded/error 補全為 s2a r1-omp P2：store 級 save_job 終態 re-check 之前漏此二值）。
+JOB_TERMINAL_STATES = frozenset({"cancelled", "done", "failed", "succeeded", "error"})
 
 
 def save_job(job: dict) -> dict:
```

## r1 findings 節錄（對照用）

**点3 无 P1。**

---

## 4. 404 / 403 語義（D34：不存在→404 body 一致；角色不足→403；非成员==資源不存在）

**結論：成立。** `ws.not_found()→AuthzError(404)`、`ws.forbidden()→AuthzError(403)`（workspace.py:44-50）。`@app.errorhandler(ws.AuthzError) _ws_authz_error`（app.py:3911-3917）：**404 `{"error":"找不到專案"},404`**；403 `{"error":"權限不足"},403`。`_ws_enforce`/`_project_ws`/`_ws_target_auth`/`_ws_reverify`/`_voice_guard` 全 `ws.not_found`；handler `return jsonify(error="找不到專案"),404` 與之**逐 byte 相同**；`_to_project_preview` `{"error":"找不到專案"},404`。**非成员 vs 資源不存在同狀態+同 body**；**成员但角色不足→403**；`_ws_reverify` `ws.forbidden`。**已修 r1 C1（未標記 workspace→404 不回退 personal）、C*（`project:read`→`project:write`）、編號32（統一 404 body，`ws.not_found`，不再 `找不到任務/鏡頭/對話/工作階段/目标项目/项目` 混用）。** `_ws_enforce` `_project_ws` + `_ws_reverify`。`_ws_reverify`. 

**D34 剩餘 native 404：** 不存在的 **route**（Flask 預設 HTML 404）、`/download/skill`、skills、`api_doc`、`send_from_directory` 競態、`_project_ws`... 但 `media_file` 先檢 `is_file`+`ws.not_found`，`_ws_enforce` 先 `_project_ws`。**D34 僅保狀態+body，不保時序/IO**（T1 接受風險，§3/§10）。 

**已修 r1 #32：** `_ws_authz_error`. `_project_ws`. `media_file`. `ws.not_found`. 

**Findings:**

- **P2（Finding C，=点1/3/7）** 見點1/3。`GET /api/jobs/<jid>` `project:read` + 隱性寫回；`_ws_reverify("write"...)` 未呼叫。**viewer 可改 project/job/media。** 違 §4 `write`。 
- **P3** `api_job_cancel` 他人 job → `jsonify(error="僅發起者可取消"),403`（app.py:859-860），**403 body 不同於 `_ws_authz_error` `權限不足`**。D34/I4 **只要求 404 body 一致**，403 不要求統一；§4 cancel他人→403。無泄漏。 
- **P3** `_ws_enforce` 對 `/api/jobs/<jid>/cancel` `_project_ws(job["project_id"])`（jid 優先），非 `v["pid"]`；handler 再 `job.project_id==pid`+`_ws_reverify`。無繞過（編號42）。 
- **P3** `_ws_reverify`... `_ws_reverify`. `_ws_reverify`. 
- **P3** `_to_project_preview` `_ws_target_auth` 在 `project_lock(tp)` 內 `_ws_reverify`，釋放後 `_to_project_preview` 重讀目標不再重 `_ws_reverify`。preview **不 mutate**，但目標標題在 `_ws_target_auth` 後讀；§4 要求鎖內重讀現值判定。實際無寫。 
- **P3** 404 `_ws_authz_error` body 字串 `找不到專案`；某些 handler 同。 

**点4 无 P1。**

---

## 5. migration 003 與 rollback 正確性（含 users.reset_notice DROP COLUMN）

**結論：成立，並動態驗證。** `reach_video/iam/migrations/003_workspaces.sql`：`workspaces`（id TEXT PK `w_<hex10>`、type CHECK personal/team、name NOT NULL、created_by BIGINT REFERENCES users ON DELETE CASCADE、created_at、archived_at、**`uq_personal_per_user`**、`workspaces_created_by_idx`）；`workspace_members`（workspace_id TEXT、user_id BIGINT、role CHECK owner/editor/viewer、**added_by**、**added_at**、PK(workspace_id,user_id)、ON DELETE CASCADE、`workspace_members_user_idx`）；`workspace_invitations`（**id TEXT**、email、role CHECK editor/viewer、**token_hash UNIQUE**、invited_by、expires_at、accepted_at、created_at、CASCADE、idx_inv_email）；**`system_settings`**；**`audit_logs` 加 `state`** CHECK pending/done/failed DEFAULT done + index；**`ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_notice JSONB`**；`IF NOT EXISTS`。**設計 §2.1 `audit_log` 對應實作既有 `audit_logs`（001，`detail` 非 `meta`，state 補）** 明文映射。`db.migrate`（iam/db.py）`schema_migrations`、按檔名、`ON ... conn.execute`、`name` 記 `003_workspaces.sql`。`_s2_audit`/`service.audit` 寫 **`audit_logs`**。`check_workspace_consistency.py` 讀 `audit_logs`、`action='project_move' AND state='pending'`。`scripts/migrate_workspace_ownership.py`：`BACKUP_TABLES` 含 users/password_credentials/sessions/invitations/audit_logs/system_settings/schema_migrations/workspaces/workspace_members/workspace_invitations（**無不存在 `audit_log`**，含 reset_notice 於 users 整表）；`pg_dump --data-only`（**含 `setval`**）；備份 `data/`（REACH_DATA_DIR 邊界）+ PG。`--rollback`：①data projects/jobs/media/voice_clones 整體覆回；②**TRUNCATE ... RESTART IDENTITY CASCADE**（僅 existing）+**RESTORE_ORDER FK 拓撲**（users→…→audit_logs→schema_migrations，不還原 003 表）+`ON_ERROR_STOP=1`+**failed→return 1**+**失敗時不執行 schema 逆操作**；③schema 逆操作**`ALTER TABLE users DROP COLUMN IF EXISTS reset_notice`**（D36）+**`DROP TABLE IF EXISTS workspace_invitations/workspace_members`**+`DROP INDEX uq_personal_per_user`+**`DROP TABLE IF EXISTS workspaces`**+`ALTER TABLE audit_logs DROP COLUMN IF EXISTS state`+`DROP TABLE IF EXISTS system_settings`；④**`DELETE FROM schema_migrations WHERE name='003_workspaces.sql'`** 保留既有記錄。**不 `DROP` 已存在表**（若 pre-003 存在則還原原始內容而非 DROP；實作只 DROP 003 新建表）。**003 之前的表全還原、序列 `setval`、七表 row count/內容、users 無 reset_notice。** `_pg_cmd`/`_pg_run` local/docker、`__BIN__`、`-i`。**動態：reset_notice_col=0、workspaces=0、state_col=0、schema_migrations 回 001/002、users 還原、新插入 id=2。** `--legacy-owner` 必填+驗存在/active/owner|admin（§9.2）。`tag_projects/tag_jobs/tag_voice_clones` 補 `workspace_id`/`created_by`、原子 tmp+os.replace、冪等、dry-run 不改。`config.DATA`/`REACH_DATA_DIR`。**无 finding on point5 core.**

**Findings:**

- **P3** `migrate_workspace_ownership.py` `tag_projects`/`tag_jobs`/`tag_voice_clones`/`atomic_write_json`（scripts:69-73,161-244）**不取 `project_lock`/job lock**（設計 §3.1/§9.3 要求停機窗口 + 原子）。實跑要求 server 停止寫入（§9.3），原子 `os.replace`，故可接受；嚴格鎖內重讀合併未實作（編號55）。 
- **P3** `tag_projects` 用 `_plan_owner_hint(plan.get("owner_id") or created_by)` + `owner_map` + `legacy_uid`（scripts:76-78,170-178）。設計 §9.2「**既有專案與資源全部歸 `--legacy-owner` personal**」。若舊 plan 有 `created_by`/`owner_id` 且該 user 存在，會歸**該 user personal** 而非 `--legacy-owner`。`--legacy-owner` 必填、驗 owner/admin。**隱含契約差異。** `_plan_owner_hint`. 
- **P3** `_s2_audit` audit-first 但 `audit_logs.state` 直接 `'done'`，**不用 §5 project_move pending/done 狀態機**。點7「audit-first 是否落實」：project_delete/job_cancel **audit-first fail-closed** ✓；**project_move 狀態機本輪不做**（無 `POST /move`，§5/§12 S2a）。`_s2_audit`. 
- **P3** `_s2_audit` `with iam_db.tx()` 與專案檔操作**非同一交易**；audit 已 commit 後再刪檔/寫回。**audit-first**（先寫稽核、失敗→不動檔）✓，但檔案操作失敗時稽核已記 `done`。設計 §5 的 pending/done 對 project_move；project_delete/job_cancel 用 audit-first。 
- **P3** `_s2_audit` `_dev_anonymous or not g.user→return`；`_dev_anonymous`. production. 

**点5 无 P1/P2。**

---

## 6. 測試正確性與隔離（誤打正式 data/？REACH_DATA_DIR？）

**結論：大體隔離；有細節缺口。** 動態 `python -m unittest discover` **192 OK skipped=2** + Node **42**（基線 181+11、node 42；IAM 67 子集）。`tests/test_authz_matrix.py`：`_tmp_data` `tempfile.mkdtemp` + projects/jobs/media；`REACH_DATA_DIR`=tmp；`DATABASE_URL`=`TEST_DATABASE_URL`（隔離 `reach_iam_test`，不碰 35350、不起 server）；`APP_ENV=production`；`mock.patch.multiple(appmod,DATA,PROJECTS)` + `mock.patch.multiple(store,PROJECTS,JOBS,MEDIA)` + `mock.patch.object(voices,DATA)` + `db.migrate()` + `TRUNCATE`；每案例 `setUp` 清 + fixture 重建（§7c.3/4 未對每案例獨立重置全部？`setUp` TRUNCATE+清 jobs+重建 A/B/C/D+T1）。`test_s2_personal_ws`：隔離 PG、`APP_ENV=production`、`TRUNCATE`。`test_iam`. `test_config_data_dir`. `REACH_DATA_DIR`. `reach_video.config`. `_dev_anonymous`. 

**Findings:**

- **P3** `tests/test_authz_matrix.py` **不中性化 `.env`**：未 patch `config.ENV_PATH`、未 mock `load_env`。`reach_video/config.py` `ENV_PATH=ROOT/".env"` + `load_env()` `os.environ.setdefault`。設計 §7c r3：「`.env` 中性化...不讀 ROOT/.env（Provider 金鑰不入測試）」。本 repo `.env` 不存在故通過，但在有 `.env` 的機器上，Provider 金鑰會 `setdefault` 進測試環境。`mock.patch.dict(DATABASE_URL=TEST_URL...)`. 
- **P3** `tests/test_authz_matrix.py` **不指向暫存 `config.WORKFLOWS_DIR`**。`POST /api/comfy/workflows`（`api_comfy_import`, app.py）`out=WORKFLOWS_DIR/"comfyui"/...`.write_text`+mkdir`，`WORKFLOWS_DIR=ROOT/"workflows"`（`REACH_WORKFLOWS_DIR` 可覆寫）。**app.py 已用 `config.WORKFLOWS_DIR`（非硬編 repo `__file__/workflows`，編號33/§7c②）** ✓；但**測試未 patch**。本矩陣當前未對該 route 發 mutating 請求故未污染；設計要求「矩陣指向暫存」。`config.WORKFLOWS_DIR`. 
- **P3（=点2）** `test_s2_personal_ws` `_make_user`→`_create_user` 已建 personal；`test_concurrent_creates_make_single_row` **未測並發首建**。 
- **P3** `tests/test_config_data_dir.py::test_default_is_root_data`（:43-50）spawn subprocess **`REACH_DATA_DIR` popped** → `config` `mkdir` **repo `ROOT/data`**（projects/jobs/media，gitignored、不寫專案）。不誤打 production data **內容**，但**觸碰 `ROOT/data`** 且未還原。§7b 只讀類腳本已刻意不 import `config`。 
- **P3** `check_workspace_consistency.py` `migrate_workspace_ownership.py` **不 import `reach_video.config`**（避免 import-time `mkdir`）、只讀、但 `config` 本身 `mkdir`（設計 §7b 只讀受限；本腳本已規避）。 

**点6 无 P1/P2。**

---

## 7. 明顯安全問題：越權、洩漏、audit-first 是否落實

**結論：越權基礎紮實；有一 P2 隱性寫回 + 數 P3。** 

**已確認安全：** 
- **C1 已修**：未標記 `workspace_id`→404，**不回退 requester personal**（`_ws_enforce` app.py:105-106、`_ws_target_auth`:146-147、`_ws_reverify`:169-170、`_project_ws`、`mode=new` C1、list fail-closed、`api_project_create`、`save_project` 現檔強制 workspace_id + `create=True` 唯二入口）。 
- **r1 C2–C12 已修**：`project:write`、`project:read→write`、voice:*→`project:read/write`、tts/narration/uploads、`_ws_reverify`. 
- **`_ws_reverify`.** hmm. 
- **鎖內重讀+重 `authorize`**：`api_project_delete`、`api_job_cancel`、canvas/director/workbench/wb/`api_audio_plan`/`api_project_tts`/shots/`api_shot_image`/`api_shot_video`/`_local_wan_worker`/`_job_apply`/`_job_finish_download`/`_job_terminal_guard`/`_canvas_job_finish`、`mode=other/current/new`、`_locks_for`. 
- **r1 C13 鎖外+鎖內** `_ws_enforce` 預檢 + `_ws_reverify` 鎖內重驗. 
- **r1 C14 to-project** `_safe`+`_ws_target_auth` 先+`load_project`→not_found+`_locks_for`+鎖內重讀+`_ws_reverify`+mode=new C1+`_ws_reverify("write",src)`. 
- **r1 C15 `save_project/save_job`** 鎖內重讀+`workspace_id` 現檔+`create`/`ownership` 例外+原子+`ProjectMissingError`. 
- **r1 C16/17/18 worker** 見點3. 
- **r1 C19 mode=new** `new["workspace_id"]=server+ws.authorize`. 
- **r1 C20 `api_project_delete`** 鎖內重讀+`_ws_reverify("delete")`+audit-first. 
- **r1 H22/23/24/25** `_current_user_id`、`@requires`/`KNOWN`/`(rule,method)`、owner `manage`、`_ws_target_auth`. 
- **r1 H28** `workspace_id` 嚴格 `w_[0-9a-f]{10}` 排 bool. 
- **r1 H31** `save_job` shadow. 
- **r1 H32** 統一 404. 
- **r1 H37** `list_jobs` 過濾後截斷. 
- **列表 T3** `/api/projects`,`/api/assets` 先 filter 後排序/截斷，`workspace_id∈wids`,`_project_ws_ok`,`_visible_wids`,`list_jobs(predicate)`. 
- **`GET /media`** `_ws_reverify`... `_ws_enforce project:read` + `_safe`+`is_file`+`..`/`/`+`ws.not_found`+`send_from_directory`. 
- **D29** `_voice_guard`,`is_clone`,`clone_owned_by`,`created_by`,`/api/voices` 過濾. 
- **D28** `create_reset` audit+session revoke+reset_notice; `clear_reset_notice` **CAS** `WHERE reset_notice->>'id'=%s` rowcount→**409**; `_set_password` **ack-only 不清 notice**; `reset_notice_ack` **self D35**+非本人→403; `_body`... `_body`. hmm. **notice_id=audit_logs.id**. 
- **audit-first** `_s2_audit`. 
- **無金鑰洩漏** workspace 無. `_ws_authz_error`. no. 
- **admin 無 workspace bypass**. 

**Findings:**

- **P2（Finding C）** **read-only `viewer` 可觸發隱性寫入**：`GET /api/jobs/<jid>`（`project:read`, app.py:1540-1618）`_job_apply`（897-912 `save_job`）、`_job_finish_download`（1587-1616 `save_job`+`save_project`+**寫 media**）、`_canvas_job_finish`（2392-2422 `save_project`）、`_job_terminal_guard`（872-895 `save_job` cancelling→cancelled）**未 `_ws_reverify("write",...)`、未 `project:write` 重驗**；`_ws_enforce` 僅 `authorize("read")`. **T2/§4 `write`.** （`_ws_reverify`. hmm.） 
- **P2（Finding C-2）** `GET /api/projects/<pid>/report`（`project:read`, app.py:3807-3852）**`out.write_text(DATA/projects/<pid>-report.md)`** 且 **無 `project_lock`、無 `_ws_reverify("write"...)`.** 不寫 `<pid>.json`（不覆盖專案）、`pid` `[a-f0-9]{10}` 不能跳脫、`*.json` 不受 `list_projects`/`_project_ws`/`check_workspace_consistency` 影響，但 **viewer 仍觸發磁碟寫入**，且設計 §6 `GET .../report（落盘 markdown）` + strict-readonly 要求隱性寫入攔截。 
- **P3** **`_migrate_plan` 惰性落盤**（store.py:77-120,156-168）在 `load_project` 內 `_atomic_write`；`_ws_enforce` 用 raw `_project_ws`、`_ws_reverify`... `_migrate` 在 `ws.authorize` **前**寫；但 `_ws_reverify`. `_ws_enforce`. `project:read`. viewer. `_migrate`. 設計 §3「`_migrate_plan` 落盘只允许授权通过之后」+§6 strict-readonly。`_migrate_plan`. 
- **P3（Finding D，=点1）** `api_wb_to_project mode=new` `_ws_reverify("write", src)`（app.py:3704）**在 `with project_lock(pid):` 區塊外**（3699-3701）；`moved` `save_project(plan)`（3711）用**頂層 `load_project` 取的 stale `plan`** 而非 `src`，`save_project` 不重 `_ws_reverify`。設計 §3.1「授權與實際操作綁同一版本/同一鎖」。`_ws_reverify`. 
- **P3** `_ws_reverify`. `_ws_reverify`. 
- **P3** `_ws_target_auth` `_dev_anonymous→return 0`. 
- **P3** `_s2_audit`. `_s2_audit`. 

**点7 无 P1。**

---

## 總結

**設計符合度（S2a）：** `authorize`+D16a+`_ws_reverify`+`_project_ws`+`_ws_target_auth`+C1 fail-closed+`_ws_authz_error`(D34)+`_locks_for`+`save_project`/`save_job` 鎖內合併原子+`_migrate_plan`+worker 終態守衤+`_s2_audit` audit-first + `_job_apply`.** **已修 r1 C1–C21/H22–38 + r2 F1–F7。** 

**Residual findings:** 
- **P2 (Finding C)**: `GET /api/jobs/<jid>` `project:read` → `_job_apply`/`_job_finish_download`/`_canvas_job_finish`/`_job_terminal_guard` 隱性寫 job/project/media，未 `_ws_reverify("write"...)`. **viewer 可寫.** 
- **P2 (Finding C-2)**: `GET /api/projects/<pid>/report` `project:read` → 寫 `<pid>-report.md`, 無 `_ws_reverify("write"...)`, 無 `project_lock`. 
- **P2**: `store.JOB_TERMINAL_STATES` 缺 `succeeded`/`error`; store 級 `save_job` 終態 re-check 不完整 (§4③). 
- P3s: `_dev_anonymous` 全旁路(需 production `APP_ENV`+`DATABASE_URL`); `EXACT_PUBLIC` 命名; `api_job_cancel` `_atomic_write` 不 `job_lock`; `_job_apply`/`_job_finish_download` `return known`; `_job_terminal_guard` 不擋 succeeded/error; to-project-preview 目標讀不再重 `_ws_reverify`; `_migrate_plan` 授權前寫; `api_wb_to_project mode=new` `_ws_reverify` 鎖外+`save_project(plan)` stale; `mode=new` `_ws_reverify("write",src)` 鎖外; `_ws_target_auth return 0`; `_s2_audit` `state='done'` 無 pending(project_move 本輪不做)+非同一交易; migration `tag_*` 無 `project_lock`; `tag_projects` `_plan_owner_hint` 可能歸非 `--legacy-owner`; `test_authz_matrix` 不中性化 `.env` + 不 patch `WORKFLOWS_DIR`; `test_s2_personal_ws` 並發首建未真正測; `test_config_data_dir` 建 repo `data/`; `audit_log` vs `audit_logs` 映射已註明. 

**無 P1.** 

VERDICT: FAIL
