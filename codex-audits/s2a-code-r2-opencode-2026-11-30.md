# S2a 程式碼複審 r2（opencode，2026-11-30）

- 結論：核心全數 PASS（fail-closed 404、鎖序、save_project/save_job 鎖內合併、未知政策拒絕、404 body 統一、RESTORE_ORDER 拓撲）；不放行殘留 F1（audit-first）、F2（worker 錯誤路徑）High，F3（鎖內重驗覆蓋）、F4（save_project 重建）Medium，F5（rollback atomicity）、F6/F7 Low
- 修復：AppFix2（F1/F2/F3）、StoreFix2（F4 ProjectMissingError+create 參數）、整合者（F5 ON_ERROR_STOP+失敗即中止+僅還原 pre-existing 表；3 個建立端點補 create=True；測試 fixture 補參數）
- 修後驗證：全庫 discover 192 全綠（skipped=2）；rollback 全循環重驗（users/invitations 逐列一致、003 可重套）
- 原始輸出：/tmp/opencode_s2a_r2.log

## 1) 你明列的具名檢查

### 鎖序（lock ordering）
- `_locks_for(*pids)` `sorted(set(pids))`（app.py:152-159）；to-project `_locks_for(pid,target_pid)`（app.py:3478）；move 類操作 pid 字典序 ✓。
- 鎖次序 `project_lock(pid)` → `job_lock(jid)`，全 repo 不反轉；`save_project`/`save_job` 重入 `RLock` 且 key 域分離（`pid` vs `job:<jid>`）（store.py:33-43,194-203）✓；`_clone_index` 獨立 `_CLONE_LOCK` ✓。
- **`_job_apply`**（app.py:879-891）、`_job_finish_download`（app.py:1512-1524）、`_job_terminal_guard`（app.py:864-875）、`_local_wan_worker` 成功路徑（app.py:1325-1341）皆 `project→job` ✓。
- **殘留**：`_local_wan_worker` **錯誤路徑** `save_job(fresh)` 不在 `project_lock`/`job_lock` 內（app.py:1342-1349）→ 見 finding F2；`api_job_cancel` `_atomic_write` 不取 `job_lock`（app.py:847-849，但持 `project_lock` 與 `_job_apply`/`_local_wan_worker` 互斥，次要）。

### save_project / save_job 鎖內合併語義
- `save_project`（store.py:114-138）：`project_lock` → 鎖內重讀 `current` → caller `workspace_id` **一律丟棄、以現檔為準**；例外「現檔不存在（首次建立）」＋`ownership=True`；`plan==current` 不寫、不推進 rev；`_atomic_write` tmp+`os.replace`；`rev+1`。round-1 C4/#15 **大致到位**。
- `save_job`（store.py:210-233）：`job_lock` → 鎖內重讀 → 現狀態 `JOB_TERMINAL_STATES` → 丟棄；`cancelling` 僅允許寫 `cancelled`；`_atomic_write`。round-1 #15 **到位**，但見 F2/F4。
- **殘留**：`save_project` `current is None`（檔案缺失**或 JSON 損毀**）→ 視同首次建立**重寫**（store.py:126-137），無「專案已被 hard-delete」封鎖；合併僅覆寫 `workspace_id`，非完整 field-merge → 見 F4。`JOB_TERMINAL_STATES={"cancelled","done","failed"}`（store.py:207）與 app 終態 `succeeded`/`error` 字面不符，但 app 層 `_job_apply`/`_job_finish_download`/`_local_wan_worker`/`_job_terminal_guard`/`api_job_cancel` 已以 `not in queued/running` 收斂，`save_job` 最後一道僅缺 `succeeded/error`（次要）。

### 未知政策拒絕（D16a）
- `@requires` 未知政策 → `RuntimeError`（workspace.py:134-151）；`verify_route_declarations(app)` 每 method 驗 `policy not in KNOWN_POLICIES` + `policy is None` → `RuntimeError`，啟動即敗，於 app.py 模組尾端呼叫（workspace.py:154-174；app.py:3784）；`POLICIES` 直填亦過 `KNOWN_POLICIES` ✓。
- `_ws_enforce`（app.py:74-112）：`policy not in KNOWN_POLICIES → raise ws.forbidden()`；`POLICY_ACTIONS` 對映 `project:read→read/project:write→write/project:delete→delete/project:list→read`；`to-project` 來源 `read`；`policy is None → return` 僅對白名單公開路由，非公開缺宣告已被 `verify` 攔（app.py:82-92）✓。round-1 H7/#23/#40 **到位**。
- §13 `POLICIES.update` IAM 宣告齊全（app.py:3767-3773）；`test_every_nonpublic_route_has_policy` 98 條 ✓。

### 404 body 統一（D34/I4）
- `ws.not_found()` → `_ws_authz_error`（app.py:3776-3781）**`{"error":"找不到專案"}` 404**；handler `jsonify(error="找不到專案"),404` 與之逐 byte 相同（含 `_ws_enforce` `_project_ws` `_ws_target_auth` `_ws_reverify` `_voice_guard` `api_job_cancel` `api_job_status` `_job_apply`/`_job_finish_download` hard-delete、`media_file`、nested shot/nid/conv_id/sid/target_pid `ws.not_found`）。403 `{"error":"權限不足"}` ✓。round-1 H11/#32 **到位**。
- 非成員與資源不存在同 body；deny 路徑不落盤（`_project_ws` 唯讀、`_ws_enforce` 先於 handler）✓。**`_ws_authz_error` 404 與 `jsonify(找不到專案),404` 一致，無混用 `找不到任務/鏡頭/對話…`**。
- **僅保證 status+body，不保證時序/IO**，與 §10 T1/D34 一致 ✓。

### migration rollback 拓撲順序
- `RESTORE_ORDER`（scripts/migrate_workspace_ownership.py:45-47）= `users → password_credentials → sessions → invitations → audit_logs → system_settings → workspaces → workspace_members → workspace_invitations → schema_migrations`，對齊 001/002/003 FK（users 先於所有引用它的表；`workspaces` 先於 `workspace_members`/`workspace_invitations`；無 FK 的 `schema_migrations` 最後）✓ round-1 C10/#21 **部分到位**。
- **殘留**：restore-then-`DROP TABLE IF EXISTS`、`psql` 無 `ON_ERROR_STOP=1`、schema 逆操作先於 `failed` 檢查、`schema_migrations` 僅刪 003 → 見 **F5**。

### 未標記 `workspace_id` → fail-closed 404（§9/§2.2/I4，運行期不猜）
- `_ws_enforce`：`wid is None → ws.not_found()`（app.py:105-106,110-111）；project 缺檔/壞 JSON → `_project_ws` `ws.not_found()`（app.py:128-133）；`_ws_reverify`：`wid is None → ws.not_found()`（app.py:168-171）；`_ws_target_auth`：`tws is None → ws.not_found()`（app.py:145-149）；`_project_ws` 回 `plan.get("workspace_id")`（None→上層攔）✓。
- **無 `wid→me`/`tws→me`/`workspace_id or _personal`/`setdefault` 回退**；唯一 `me` 落點 `api_project_create` `plan["workspace_id"]=me`（app.py:935-939）是「**首次建立**預設本人 personal + `ws.authorize("write",...)` + `me is None→409`」，非未標記救援。`mode=new` `new["workspace_id"]=src...; None→ws.not_found()`（app.py:3572-3575）✓。
- **列表**：`api_projects` `p.get("workspace_id") in wids`（app.py:785-786）、`_project_ws_ok`（app.py:793-799）、`_visible_wids`（app.py:747-751）未標記→不可見 ✓；`?workspace_id=` 只收自己所屬（設計 §3，policy `project:list` + `wids`）✓。
- `save_project` 對現檔強制 `workspace_id`、首次由伺服器授權、`ownership=True` 唯二入口；唯一設定入口 `api_project_create`(app.py:924-940) + `mode=new` + §5 `ownership=True`（**但 `ownership=True` 無呼叫點；無 `POST /move`**，S2a 範圍，不列 finding）✓。
- `_migrate_plan` 不觸及 `workspace_id`；`_project_ws` **唯讀、不落盤**；惰性遷移落盤僅在授權後（§3）✓。
- **殘留**：`_dev_anonymous()`（app.py:47-48；`not db.configured() AND APP_ENV=development`）時 `_ws_enforce`/`_ws_reverify`/`_ws_target_auth`/`_voice_guard` 跳過 + `_ws_target_auth return 0`（app.py:143-144）+ 未設 `workspace_id`。round-1 H9/#38 明列。`.env.example` `APP_ENV=production` + `DATABASE_URL`，**production `_dev_anonymous` 恆 false**，未標記→404 成立；詳見 F6（低）。**生產部署須保證 `APP_ENV=production` 且 `DATABASE_URL` 設定**（否則 `gate` 503，不放行匿名）。

---

## 2) 第 1 輪 finding 逐條核對（摘要）

**Critical（C1–C10 / 編號1–21）**：C1/編號1 unmarked→404 ✓；編號2 `PUT canvas`→`project:write` app.py:1939 ✓；編號3 `POST director`→write app.py:2618 ✓；編號4 PATCH→write app.py:2647 ✓；編號5 DELETE→write app.py:2670 ✓；編號6 `POST workbench`→write app.py:3019 ✓；編號7 `PUT workbench/<sid>`→write app.py:3046 ✓；編號8 `DELETE workbench/<sid>`→write app.py:3585 ✓；編號9 `POST uploads`→write app.py:1592 ✓；編號10 `POST tts`→`project:write`+`ws.authorize`+`_voice_guard` app.py:1546-1557 ✓；編號11 `POST narration`→write app.py:1574-1575 ✓；編號12 voices GET/PUT/preview/audio-plan→`project:read`/`project:write` app.py:607-668 + `_voice_guard` ✓（不再 `voice:use`）；編號13 `_ws_reverify` app.py:162-171 + `_locks_for` + `_ws_target_auth` + `_ws_reverify("delete"...)` ✓ **但僅套部分 handler→F3**；編號14 `_safe` 捕捉 + `_ws_target_auth` 先於 `load_project` + `tplan`→`ws.not_found` + 鎖內雙驗 app.py:3429-3492 ✓（少數回 `jsonify(找不到專案),404` 與 `ws.not_found` body 相同；見 404 段）；編號15 `save_project`/`save_job` ✓→**F4**；編號16 `_local_wan_worker`→**F2**；編號17 `_job_terminal_guard` `load_job` 失敗→已守衛 app.py:860-863 ✓；編號18 `_job_apply`/`_job_finish_download` + `_canvas_job_finish` app.py:879-905,1508-1543,2300-2331 ✓→**F3 註**；編號19 `mode=new new["workspace_id"]=server + ws.authorize` app.py:3564-3576 ✓；編號20 `api_project_delete` 鎖內重讀+`_ws_reverify("delete")`+audit app.py:802-823 ✓→**F1 註**；編號21 `do_rollback`→**F5**。

**High（H1–H12 / 編號22–38）**：編號22 `_current_user_id` `(getattr(g,"user",None) or {}).get("id")`+`user_id is None→not_found` workspace.py:68-87 ✓ `owns_workspace` ✓；編號23/40 `@requires`+`KNOWN_POLICIES`+`(rule,method) REQUIREMENTS`+`_ws_enforce` deny unknown workspace.py:112-174 + app.py:82-112 ✓；編號24 `ROLE_ACTIONS["owner"]={read,write,delete,manage}` workspace.py:24-28 ✓；編號25 `_ws_target_auth tws None→not_found`+`return tws` app.py:137-149 ✓（→**F6**）；編號26/36 `_s2_audit`→**F1**；編號27 migration 003 schema vs §2.1：`id TEXT 'w_<hex10>'`、`name NOT NULL`、`added_by`+`added_at`、`workspace_invitations id TEXT`、`uq_personal_per_user`、`audit_logs`(+`state`) 既有映射（003 註明對應 `audit_log`→`audit_logs`）、`system_settings`、`users.reset_notice`、`workspaces.created_by→users`、CASCADE ✓（**`created_by ON DELETE CASCADE` 未在設計明文但符合意圖；設計命名 `audit_log` 實作 `audit_logs` 已註明映射**，不列 finding）；編號28 `workspace_id` 嚴格 `w_[0-9a-f]{10}`、排除 bool、非法→400 不回退 personal app.py:924-939 ✓；編號29 `--legacy-owner` 必填+驗 owner/admin+多候選列出+全歸 personal scripts…:118-151,329-343 ✓（**「多候選而未以參數指定直接停止」設計文字 vs 實作列出候選但已要求必填 `--legacy-owner`**，不列）；編號30 jobs 逐檔補 `workspace_id`+`created_by`、voice_clones 補 `created_by`、dry-run 計數、rollback 覆回 scripts…:176-235 + 311-316 ✓；編號31 `save_job` shadow 補 `workspace_id`(project 現值)+`created_by`(已驗證 id)+`has_app_context` app.py:46-62 ✓；編號32 統一 404 body ✓；編號33 `config.WORKFLOWS_DIR` + import-time 不綁 app.py:539-543 + `reach_video/config.py` `WORKFLOWS_DIR` ✓；編號34 `check_workspace_consistency` ③ `role='owner'` scripts…:95-101 ✓；編號35 `_create_user`+`bootstrap_owner`+`update_user`(active)+login backstop+`_create_user`(redeem) `ensure_personal_workspace` 交易式 service.py:78-134,218-219,259,451-453 ✓（pending `register` 不建，核准時建，§2.1）；編號37 `list_jobs` predicate 後截斷 + 排序後過濾 store.py:245-264 + app.py:787 + api_assets app.py:1637-1651 ✓；編號38 `_dev_anonymous` →**F6**。

**Medium（M1–M9 / 編號39–56）**：編號39 workspace_id `str`（`TEXT`）+`_roles_of` 不假設型別 workspace.py:53-65 + app.py `_project_ws` `str` ✓；編號41 `_project_ws` `_safe`→**F7**；編號42 `_ws_enforce` jid→job.project_id + handler `pid` recheck→`not_found` app.py:95-104,827-851 ✓；編號43 `_locks_for` sorted + `_safe`→**F3**；編號44 `_local_wan_worker` `created_by` 保留 + app `save_job` shadow `has_app_context`→**F2/F3**；編號45 `clear_reset_notice` CAS + notice id=`audit_logs.password_reset.id`(string) + 非字串→400 + `FOR`…（`mine` 無 `FOR UPDATE` 但 CAS `WHERE reset_notice->>'id'`+`rowcount`）service.py:411-438 ✓；編號46 self D35 `_ws_enforce` `self`+gate+`g.user`+403/409+`_body`→**400** http.py:290-302 + service.py:419-438 ✓；編號47 `_set_password` revoke + reset token + **不清 `reset_notice`（ack-only）** service.py:344-358,451-460 ✓；編號48 `create_reset` audit+revoke+`reset_notice`+notice id service.py:380-408 ✓；編號49 `voice_clones.json` `{voice_id:{created_by,created_at}}`+dict keyed+lock+atomic+舊 list 相容 voices.py:80-110 ✓；編號50 cloned→`is_clone`(本地+目錄)+`clone_owned_by` fail-closed voices.py:113-130 + app `_voice_guard`+tts app.py:588-604,1555-1557 ✓；編號51 `_voice_guard` `g.user` fail-closed app.py:594-604 ✓；編號53 `_visible_wids` `_dev_anonymous`→None production→filter ✓；編號54 `migrate_workspace_ownership`/`check_workspace_consistency` 不 import `reach_video.config`（避 mkdir）✓；編號55 `tag_projects` atomic tmp+os.replace（**未取 `project_lock`**——設計停機窗口，不列）；編號56 checker reads `audit_logs` `state='pending'` `project_move` scripts…:74-90 ✓。

---

## 3) Findings（僅列問題與嚴重度）

### F1 — `_s2_audit` 稽核吞掉所有異常、非 `service.audit`、非 audit-first；`project_delete` 先刪後記且失敗不阻斷　**High**
- `app.py:761-775`：`try: ... INSERT INTO audit_logs ... except Exception: pass`（註記 `fail-closed 議題留複審`）。不復用 `reach_video.iam.service.audit`（service.py:60-70）。
- `app.py:814-822`（`api_project_delete`）：先 `unlink` jobs/media/project **再** `_s2_audit("project_delete", pid)`，且 `_s2_audit` `except: pass` → 專案已不可逆刪除但 `audit_logs` 可缺 `project_delete`。`app.py:850`（`api_job_cancel`）同。
- 違反 round-1 H5/H10/#26/#36 與設計 **§4**（`audit_log('project_delete', actor, pid)`）、**§5 audit-first fail-closed**（PG 失敗→整體中止，不動專案檔；`project_move` ①②③ 狀態機，`state` pending/done）。`_s2_audit` 記的 `job_cancel`/`project_delete` 無 `state` 機、不回傳 id、`detail` 無 `from/to/pid`。建議（不改碼，僅描述）：統一走 `service.audit(cur,...)`；至少 `project_delete` 在**刪除前** `INSERT`（fail-closed），失敗不刪；不再 `pass`。

### F2 — `_local_wan_worker` 錯誤路徑 `save_job` 不在鎖內、不驗存在，hard-delete 後可重建 job　**High**
- `app.py:1342-1349`：`except Exception: try: fresh=load_job(...); except: return; if fresh.state in ("queued","running"): fresh.update(state="error",...); save_job(fresh)`。**不 `with project_lock(plan_id)`**、不重讀 `project`、不查 `PROJECTS/<pid>.json`、不持 `job_lock` 重驗。
- 成功路徑 `app.py:1325-1341` 已修 `with project_lock + 鎖內重讀 + 缺→return + state∈{queued,running}`（round-1 C6/#16），**錯誤路徑未同步**。`save_job`（store.py:210-233）檔案不存在→`_atomic_write` **重建** job（docstring 明說 hard-delete 不重建由呼叫端重讀守衞，但此呼叫端未守衛）；`_atomic_write` `tmp.parent.mkdir`。
- `api_project_delete`（app.py:802-823，`project_lock` + `unlink` jobs）與此錯誤路徑 `save_job`（僅 `job_lock`）**不互斥**。違反 round-1 C6/#16 與設計 **§4 worker 終態協定**（hard delete → 丟棄、**不重建目錄/job**、僅 `state∈{queued,running}` 寫回）。建議：錯誤路徑 `with project_lock` → 鎖內重讀 job+project → 任一缺→`return` → `state∈{queued,running}` → 原子寫，不 `mkdir` 不重建。

### F3 — `_ws_reverify`（§3.1 鎖內重驗）只套用部分 `project:write` handler；其餘仍「`_ws_enforce` 鎖外 + `load_project` + `save_project`、無 `project_lock`」　**High（邊界；production 無 `/move` 時較緩）**
- `_ws_reverify` app.py:162-171（`wid is None→not_found` + `ws.authorize`）。已套用：`api_project_delete`813、`api_job_cancel`838、`api_canvas_put`1947、`api_canvas_adopt`2364、`api_canvas_bind`2436、`api_canvas_run`2177、`_canvas_job_finish`…2364…、director/wb to-project 等 app.py:2436,2657,3055,3108,3111,3145,3148,3151,3489,3572…。
- **未套用**（`_ws_enforce` 先 `_project_ws` 授權→handler `load_project`→mutate→`save_project`，**不持 `project_lock`、不重 `authorize`**）：`api_project_models`477、`api_character_add`1004、`api_character_approve`1038、`api_character_regenerate`1053、`api_script_expand`1079、`api_project_script`1140、`api_shot_update`956、`api_shot_image`1206、`api_shot_video`1354、`api_project_tts`1548、`api_project_narration`1576、`api_upload`1593、`api_project_voices_put`619、`api_audio_plan`669、`api_director_*`（create 2619/patch 2648/delete 2671/chat 2689/to-workbench 2754/get 2604…）、`api_wb_*`（create 3020/put 3047/shot-image 3097/chat 3598/delete 3586…）、`api_project_create`（新建，無需重驗）、`_job_apply`（app.py:879-891，持 `project_lock` 重讀 job 但**不 `load_project`/不重 `authorize`**，設計已 `_ws_enforce`+硬刪互斥，次要）。
- 違反 round-1 C4/#13 與設計 **§3.1「所有專案層操作 `project_lock` → 鎖內重讀 `workspace_id` → `authorize` → 動作」**。無 `POST /move` 時 `workspace_id` 不會併發改變（`save_project` 保留現檔），但**鎖外授權 + 鎖內不重讀**仍使「`_ws_enforce` 通過後、`save_project` 前被 hard-delete / 重建」等競態未被綁定（→F4）。建議對齊 `api_canvas_put` 模式統一套 `_ws_reverify`。

### F4 — `save_project` `current is None` → 視同首次建立重寫，hard-delete 後可重建專案；合併僅覆寫 `workspace_id`　**Medium**
- `reach_video/store.py:126-137`：`if path.is_file(): try... except: current=None`；`if current is not None and not ownership: plan["workspace_id"]=current...`；**`if current is not None and plan==current: return`**；`_atomic_write(path, plan)`。`current is None`（缺檔**或 JSON 損毀**）**不阻斷寫入**；`_atomic_write` `mkdir`。
- §3.1 唯一「現檔不存在→寫入」例外是**首次建立**；其餘 `current` 缺失應拒。配合 F3，`_ws_reverify` 通過的 `plan` 在 `save_project` 前被刪→`current=None`→重建。合併**僅** `workspace_id`（§3.1 ownership 防覆寫）已滿足；「值未變不寫」`plan==current` 但 `rev`…`plan["rev"]=...+1` 在比較後 ✓。**`save_project` 不 `_migrate_plan(current)` 比較**，但 `load_project` 已先遷移落盤（次要）。

### F5 — `do_rollback`：`RESTORE_ORDER` 拓撲正確，但 restore-then-`DROP TABLE`、無 `ON_ERROR_STOP`、schema 逆操作先於 `failed` 檢查　**Medium**
- `scripts/migrate_workspace_ownership.py:298-319`：`TRUNCATE ... CASCADE`（296，僅 `BACKUP_TABLES` 存在者，已補 `password_credentials/sessions/invitations`、無 `audit_log`，round-1 #21 部分）→ 依 `RESTORE_ORDER` `psql -q -f -` → `with db.tx` schema 逆操作 → `if failed return 1`。
- `_pg_run`（94-96）`subprocess.run` `psql` **無 `-v ON_ERROR_STOP=1`**；僅 `returncode !=0` `failed.append`，但 `psql` 對 script 內 SQL 錯誤預設 `ON_ERROR_STOP=off` **仍回 0** → restore 失敗可能未被記入 `failed`（`_pg_run returncode!=0 仅 print` 殘留）。restore `workspaces`/`workspace_members`/`workspace_invitations`/`system_settings` **之後** `DROP TABLE IF EXISTS`（310-315）→ 該 restore 無效。設計 §9.4②「**若表在 003 之前已存在，回存原始内容而非 DROP**」；round-1 #21「不 `DROP` 已存在表、僅移除 003」。
- `ALTER TABLE users DROP COLUMN reset_notice`、`DROP TABLE…`、`ALTER TABLE audit_logs DROP COLUMN state`、`DELETE FROM schema_migrations WHERE name='003_workspaces.sql'`（309-316，**`users` reset_notice 已 restore 再 drop**，`state` 已 restore 再 drop）**即使 `failed` 非空仍執行**；非單一交易。schema 逆操作本身 §9.4③④⑤ `ALTER TABLE users DROP COLUMN IF EXISTS reset_notice` + 刪 003 + `\d users` 驗收正確。**`RESTORE_ORDER` 拓撲順序本身 PASS**；殘留為上述 atomicity/`ON_ERROR_STOP`/pre-existing-DROP。（user 註明 validated full cycle on test DB；獨立判斷仍列出。）

### F6 — `_ws_target_auth` `_dev_anonymous` `return 0`；`_dev_anonymous` 全面繞過 workspace 授權　**Low**
- `app.py:143-144`：`if iam_http._dev_anonymous(): return 0`，但型別 `-> str | None`（app.py:137）；呼叫端 `if _ws_target_auth(...) is None`（app.py:3434,3479）。`0` 非 `None`、非合法 `w_<hex10>`。**非「未標記→請求者」fallback**，round-1 H9/#38/#25 已補 `tws None→not_found`。**production `_dev_anonymous` 恆 false**（`reach_video/iam/http.py:47-48` + `APP_ENV=production`+`DATABASE_URL`，`.env.example`；無 DB→`gate` 503 app.py http.py:140-141）。仍列：dev-anon 下 `_ws_enforce`/`_ws_reverify`/`_ws_target_auth`/`_voice_guard` 跳過、`_ws_target_auth` 回 `0`、`mode=new` 不寫 `workspace_id`（app.py:3566-3576 `if not _dev_anonymous`）、`_visible_wids`→`None`（app.py:749-750），**production 設定不當可降為未標記 404 失效**。建議 `_ws_target_auth` `_dev_anonymous` 與 `_ws_reverify` 一致，或 `return` 不污染 `workspace_id`。

### F7 — `_project_ws` 讀 `app.DATA/"projects"` 而非 `store.PROJECTS`，與 `save_project`/`api_project_delete` 對齊僅靠部署相等　**Low**
- `app.py:115-134`：`_safe(pid)`（app.py `_safe` → `store._safe [a-f0-9]{10}`）+ `DATA / "projects" / f"{pid}.json"`；`save_project` 寫 `store.PROJECTS`（store.py:123-124）；`api_project_delete` `PROJECTS`（app.py `PROJECTS`, `_safe` via `project_lock`+`load_project`）。`app.DATA`=`config.DATA`，`app.PROJECTS`=`config.PROJECTS`，`store.PROJECTS`=`config.PROJECTS`；production `app.DATA/projects==store.PROJECTS` ✓。round-1 M11/#41「復用 `store.PROJECTS`+`_safe`」**部分**：用 `DATA/projects` 非 `store.PROJECTS`；`_safe` ✓、`_migrate` **不觸發** ✓。測試 patch `appmod.DATA`+`PROJECTS`+`store.*` 同步。生產無問題，列為一致性殘留。

---

## 4) 明列具名檢查結論

- **鎖序**：**PASS**（`_locks_for` sorted、`project→job`、RLock、key 分離）；殘留 F2（錯誤路徑無鎖）、F3（部分 handler 無 `project_lock`）、`api_job_cancel` `_atomic_write` 不 `job_lock`（次要）。
- **save_project/save_job 鎖內合併**：`save_project`/`save_job` 本身**PASS**；殘留 F4（`current=None` 重建）、F2、`JOB_TERMINAL_STATES` 字面（次要）。
- **未知政策拒絕**：**PASS**。
- **404 body 統一**：**PASS**（`ws.not_found`→`_ws_authz_error`↔`jsonify(找不到專案),404` 同 body；nested `ws.not_found`；`_ws_target_auth`；無 `jsonify(找不到任務…),404` 殘留）。
- **migration rollback 拓撲順序**：`RESTORE_ORDER` **PASS**；殘留 F5。
- **未標記 `workspace_id` → fail-closed 404（§9 migration 補標、運行期不猜）**：**PASS**（production；`_ws_enforce`/`_ws_reverify`/`_ws_target_auth`/`_project_ws` `None→not_found`；列表過濾；`_migrate_plan` 不碰 `workspace_id`；無 `wid→me`/`tws→me`/`workspace_id or _personal` 殘留；`save_project` 現檔強制）；**前提 `_dev_anonymous` production 不成立**（F6）。
- **`_s2_audit`/audit-first**：**F1**（round-1 H5/#26/#36 未完整修復）。

## 5) PASS（無 finding 子項）

- Round-1 C1–C10 主授權/鎖/save_job/to-project/`_ws_target_auth`/`api_project_delete`/migration `--legacy-owner`…除 F1–F5 註明者，核對已修。
- `@requires`+`verify_route_declarations`+`KNOWN_POLICIES`+`POLICY_ACTIONS`+§13；`ROLE_ACTIONS` owner `manage`；`_current_user_id`/`authorize` `user None→NotFound`；`_ws_reverify` `wid None→not_found`；`_dev_anonymous` production。
- `api_job_cancel` created_by + `_ws_enforce` + 僅發起者 + `job_finished` 409 + `_ws_reverify("write")` + `ws.not_found` 404 + `_atomic_write`；`_job_terminal_guard` `load_job`失敗→已守衛 + cancelling→cancelled 鎖內；`_job_apply`/`_job_finish_download`/`_canvas_job_finish` 終態/硬刪守衛（F3 註）；`_local_wan_worker` **成功路徑**終態協定（F2 註）；`save_job` shadow `created_by`+`workspace_id`+`has_app_context`（F3 註）。
- `_voice_guard` + `is_clone`+`clone_owned_by` fail-closed + `api_voices` 過濾+no-store + `voice_clones.json` dict keyed+lock+atomic（編號49/50/51）；voices GET/PUT/preview/audio-plan/tts/narration 政策。
- D28 `create_reset`+`_set_password` revoke+ack-only + `clear_reset_notice` CAS+notice id+D35 self + `_body` + http `reset_notice_ack`（編號45–48）。
- `ensure_personal_workspace` 交易式 get-or-create + `uq_personal_per_user` + `_create_user`/`bootstrap_owner`/`update_user`/`login` backstop/`redeem`（編號35）。
- 003 schema vs §2.1（含 `audit_logs` 映射、`state`、`system_settings`、`reset_notice`、CASCADE、`uq_personal_per_user`）。
- `check_workspace_consistency` ①–⑥ owner + pending `project_move` + 只讀不 import `reach_video.config` + `audit_logs`；`migrate_workspace_ownership` `BACKUP_TABLES`+`RESTORE_ORDER`+`atomic_write`+`_atomic`+`pg_dump` 七表+**不 import `reach_video.config`**（F5 註）；`--legacy-owner`+`owner_map`+jobs/voice（編號29/30/54/55）。
- `config.WORKFLOWS_DIR` + `api_comfy_import` 呼叫時取值（編號33）；`_project_ws` `_safe`+唯讀（F7 註）。
- `list_jobs` predicate→sort→truncate + `api_projects`/`api_assets` 過濾後截斷（編號37）。
- `_locks_for` sorted；`api_wb_to_project` to-project `_ws_target_auth`+`_ws_reverify`+`_locks_for`+`_safe`+`mode=new` `workspace_id` server + `_ws_reverify("write")`（編號14/19/43）。
- `_ws_enforce` `_dev_anonymous`/`_ws_reverify`/`_ws_target_auth`/`_voice_guard`/`_visible_wids`/`_s2_audit` dev-anon（F6 註）。
- tests `test_authz_matrix` / `test_iam` / `test_s2_personal_ws`：192 green skipped=2。

**整體**：production fail-closed 未標記→404、鎖序、`save_project`/`save_job` 鎖內 `workspace_id` 保留、未知政策拒絕、404 body 統一、migration `RESTORE_ORDER` 拓撲**均成立**；**不放行的殘留為 F1（audit-first 未落實）、F2（`_local_wan_worker` 錯誤路徑 hard-delete 重建 job）**，輔以 F3/F4（§3.1 鎖內重驗覆蓋不全 + `save_project` `current=None` 重建）、F5（rollback atomicity/`ON_ERROR_STOP`/pre-existing `DROP`）、F6/F7（dev-anon/`return 0`/`PROJECTS` 一致性，低）。**未改任何程式碼。**
