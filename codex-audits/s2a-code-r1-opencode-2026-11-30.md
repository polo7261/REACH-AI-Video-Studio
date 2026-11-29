# S2a 程式碼複審 r1（opencode 代替 codex，2026-11-30）

- 審查者：opencode（codex 額度用罄，社長指示改用）
- 結論：**不能放行**——Critical 21 項、High 17 項、Medium 3 項（含同因分組）
- 修復：4 個 agent 按檔案分工完成（AppFix/IamFix/StoreFix/ScriptsFix）
- 修後驗證：IAM 系 67 綠、全庫 discover 192 綠（skipped=2）、遷移全循環（TEXT schema）重驗通過
- 原始輸出：/tmp/opencode_s2a_r1.log

以下為獨立複審結果（已讀設計文件 §1–§13 再讀實作，並對關鍵項做真實 PostgreSQL + Flask test-client 復現；僅列問題與嚴重度，不修改程式碼）。每條格式：`檔案:行號`、問題、嚴重度、建議修法一句話。若某子項無 finding 標 `PASS`。

---

## Critical

1. **app.py:93-98 / app.py:100-105 / app.py:132-138** — 未標記 `workspace_id` 的專案 `wid is None` 回退請求者 personal，`ws.authorize` 必過；違反 I4/D34/§1/§9 與列表 fail-closed；已實測非成員 `GET 200` 且 `POST narration 200` 落盤。修法：`wid/tws is None → raise ws.not_found()`, 不得回退 `me`.
2. **app.py:1843-1844** `PUT /api/projects/<pid>/canvas` `project:read` 應 `project:write`. 已實測 viewer→200.
3. **app.py:2518-2519** `POST /api/projects/<pid>/director` `project:read` 應 `project:write`. viewer→200.
4. **app.py:2547-2548** `PATCH /api/projects/<pid>/director/<conv_id>` `project:read` 應 `project:write`. viewer→200.
5. **app.py:2570-2571** `DELETE /api/projects/<pid>/director/<conv_id>` `project:read` 應 `project:write`. viewer→200.
6. **app.py:2919-2920** `POST /api/projects/<pid>/workbench` `project:read` 應 `project:write`. viewer→200.
7. **app.py:2946-2947** `PUT /api/projects/<pid>/workbench/<sid>` `project:read` 應 `project:write`. viewer→200.
8. **app.py:3449-3450** `DELETE /api/projects/<pid>/workbench/<sid>` `project:read` 應 `project:write`. viewer→200.
9. **app.py:1499-1500** `POST /api/projects/<pid>/uploads` `project:read` 應 `project:write`. viewer 鉴权通過.
10. **app.py:1454-1455** `POST /api/projects/<pid>/tts` `voice:use` 應 `project:write`; `_ws_enforce`(app.py:80-99)不處理 `voice:use`, 非成員可合成+寫 media+save_project. 改 `project:write` 並 `ws.authorize`.
11. **app.py:1482-1483** `POST /api/projects/<pid>/narration` `voice:use` 應 `project:write`. 已實測非成員 D→200 且 `narration` 落盤.
12. **app.py:577-607 / app.py:639-640** `GET/PUT /api/projects/<pid>/voices`, `POST voices/preview`, `POST canvas/<nid>/audio-plan` `voice:use`; 無 workspace auth; 設計 §13 `project:read/write`. 非成員→200 已實測. 改 `project:read/write`.
13. **app.py:65-105** `_ws_enforce` 鎖外授權、鎖內重讀不重驗（§3.1）. `_project_ws` 不持 `project_lock`, handler `with project_lock`/`_locks_for` 內重讀 `load_project`/`_ws_target_auth` 目標但**來源不重 `authorize`**; `api_project_delete` 同. 改：鎖→鎖內重讀 `workspace_id`→`authorize`→動作.
14. **app.py:3365-3372** to-project `mode=other` `with _locks_for(pid,target_pid): tplan=load_project(target_pid); _ws_target_auth(...)`. `_locks_for`→`project_lock→_safe` `ValueError`; `load_project` `FileNotFoundError/ValueError` 未轉 `ws.not_found`; `_ws_target_auth` 排在 `load_project` 後. 已實測不存在→500、非法 pid→500. 改：`_safe` 捕捉、`tplan` try→`ws.not_found`, `_ws_target_auth` 先, 鎖內重驗來源.
15. **reach_video/store.py:114-118** `save_project` 未實作 §3.1：不鎖、不鎖內重讀、不合併、不忽略 caller `workspace_id`、不保留現檔 `workspace_id`、不原子 recheck；`save_job`(store.py:174-176) 同. 改 `with project_lock`, 重讀, `workspace_id` 強制現檔(首次/`ownership` 例外), 原子寫.
16. **app.py:1225-1266 `_local_wan_worker`** 終態協定不完整 + hard delete. `_ws_enforce` 後長任務無鎖；仅 `providers.download` 前查一次 `fresh`(1244-1252), `download`(1253) 後不重讀；`except (FileNotFoundError,ValueError): fresh=job`(1248-1249); `fresh` 檢查 `("cancelled","cancelling")` 非「不是 queued/running→丢弃」；最終 `save_job(job)`(1266) 寫原始 `job`; 外層 `except Exception: job.update(error); save_job(job)`(1264-1266); `media_dir(plan_id)` recreate + 寫(1255-1256); `load_project` `FileNotFoundError`→`save_job`(1257-1266). 已實測 hard delete→重建 job + 寫 media. 改：`with project_lock`, 鎖內重讀 job+project, 缺→return(不 `fresh=job`/不 `save_job`/不寫 media), `download` 後再重讀, 僅 `state∈{queued,running}` 寫回 + 原子.
17. **app.py:819-831 `_job_terminal_guard`** `load_job` 失敗 `return None`（未守衛）; `cancelling→cancelled; save_job` 無鎖. 設計「已 cancelled／已隨專案刪除→不再推進」. 改 `load_job` 失敗→已守衛.
18. **app.py:1377-1449 `api_job_status`** 多處 `save_job` 不重檢終態/hard delete: `ProviderError`(1393-1397), no-url(1401-1405), `download` 失敗(1408-1412), `else`(1442-1446), 末尾(1448); `_job_terminal_guard` 後 `media_dir(...)`mkdir+寫+`save_job`; `_canvas_job_finish`. 改每個 `save_job` 前 `with project_lock` 重讀終態 + project/job 存在; `media_dir`/`save_job` 前查存在.
19. **app.py:3388-3442 `api_wb_to_project` `mode=="new"`** `new=pipeline.make_plan(...)`(無 `workspace_id`, `pipeline.make_plan` 不設); `save_project(new)`(3441) 無 `ws.authorize`, `workspace_id=None`. 設計 §2.2/§4. 改 `new["workspace_id"]=<server-resolved, ws.authorize>`.
20. **app.py:774-794 `api_project_delete`** `_ws_enforce`(lock外) + `with project_lock` `load_project` + 刪 jobs/media/project 不**鎖內重 `authorize`**; `_s2_audit`. 設計 §3.1/§4. 改鎖內重讀+重 `authorize`.
21. **scripts/migrate_workspace_ownership.py `do_rollback`(145-180)** `--rollback` 不完整 + return 0. `TRUNCATE users, audit_logs, schema_migrations RESTART IDENTITY CASCADE`(164) CASCADE 清空 `password_credentials/sessions/invitations/workspaces/workspace_members/workspace_invitations/system_settings`; `BACKUP_TABLES`(29-30) 不含 `password_credentials/sessions/invitations`; `_pg_run` psql 不恢復; sorted `*.sql`(165) 順序 `audit_logs/system_settings/workspace_members/workspace_invitations` before `users/workspaces` FK 違反; `_pg_run`(166-169) `returncode!=0` 仅 print; **先恢復再 `DROP TABLE IF EXISTS workspaces/workspace_members/workspace_invitations/system_settings`**(170-178); `BACKUP_TABLES` 含不存在 `audit_log`. 已實測 rc=0 但 `workspaces` 不存在 + `login` `UndefinedTable`. 設計 §9.4/§9.6. 改：備份+恢復所有被波及表、显式 `TRUNCATE`、正確順序/`session_replication_role`/`--disable-triggers`、失敗 return 1、不 `DROP` 已存在表、僅移除 003、七表回比对.

## High

22. **reach_video/workspace.py:64-71 `authorize`** `getattr(g,"user",{}).get("id")`. `gate` `g.user=None`. `getattr`→`None`. `.get`→**AttributeError 500**; 無 `if user_id is None→NotFound`. 設計 §3 `if user is None: raise NotFound`. `owns_workspace`(86-88) 同. 改 `(getattr(g,"user",None) or {}).get("id")` + `user_id is None→not_found`.
23. **reach_video/workspace.py:94-124 `@requires`/`POLICIES`/`verify_route_declarations`** 登記 `fn.__name__`, 非 `(rule,method)→(action,resource_kind)`; `verify` 只查 `rule.endpoint not in POLICIES`, 非 per-method; `_ws_enforce` `policy is None: return`, `action.get(policy)`, 未知 policy 不拒; `@requires` no-op. 設計 §7a. 改 `@requires(action,resource_kind)`, `(rule,method)`, valid policy, `_ws_enforce` deny unknown.
24. **reach_video/workspace.py:23-27 `ROLE_ACTIONS`** owner `{"read","write","delete"}` 缺 `"manage"`. 設計 §3/§4. 加 `manage`.
25. **app.py:125-139 `_ws_target_auth`** `_project_ws`→`tws`; `tws is None→tws=me.id`; `ws.authorize("write",tws); return tws`. 目標未標記時授权/回**請求者**, 非目標. 改 `tws is None→ws.not_found`, `return tws`.
26. **app.py:733-752 `_s2_audit`** `INSERT INTO audit_logs`, `except Exception: pass`. 設計 `audit_log('project_delete'...)`; §5 audit-first fail-closed. `service.audit` audit_logs. 改統一 `audit_log` + 不吞（至少 `project_delete` 失敗處理）.
27. **reach_video/iam/migrations/003_workspaces.sql** vs 設計 §2.1. `workspaces.id BIGSERIAL` vs `TEXT 'w_<hex10>'`; `CREATE TABLE workspaces` vs `IF NOT EXISTS`; `name NOT NULL DEFAULT ''`; `workspace_members.created_at` vs `added_at`, 無 `added_by`; `workspace_invitations.id BIGSERIAL` vs `id TEXT`; `ALTER TABLE audit_logs` vs `CREATE TABLE audit_log(...)`. 代碼 int 型別擴散. 改按設計 schema + 型別.
28. **app.py:863-875 `api_project_create`** `if isinstance(twid,int)... else me`. `isinstance(True,int)`; 字符串/`w_xxx`/`"5"` 靜默落 personal; `bool`→`workspace_id=true`. 設計 §2.2. 改嚴格 `w_<hex10>`, 不回退, `ws.authorize`, 排除 bool.
29. **scripts/migrate_workspace_ownership.py** `--legacy-owner` 未實作. 設計 §9.2 必填 + 驗 owner/admin + 多候選停止 + 全部歸該 personal. 現 `--owner-map/--default-owner`, `legacy_owner(plan)`, 無法判定跳過. 已實測未补 `workspace_id`. 改 `--legacy-owner`.
30. **scripts/migrate_workspace_ownership.py** jobs/voice_clones 不补. `JOBS` 未用; `tag_projects` 只 `PROJECTS`. 設計 §9.1/§9.3/§2.3. 改逐 job 补 `workspace_id`+`created_by`, voice_clones 补 `created_by`, dry-run 报数, rollback 覆回.
31. **app.py:42-54 `save_job` shadow** 只 `setdefault("created_by",g.user["id"])`; 無 `workspace_id`. `_local_wan_worker/api_job_status/cancel` job 無 `workspace_id`. `_orig_save_job`. 設計 §2.3. `has_app_context`. 改补 `workspace_id`(project 現值), `created_by` 已驗證 id.
32. **app.py:3640-3646 `_ws_authz_error` + handlers** 404 `{"error":"找不到项目"}`; 成員+資源不存在 → `找不到任务/鏡頭/對話/工作階段/目标项目/项目`; `api_job_cancel` pid 不符 `找不到任务`. 設計 D34/I4/§11 非成員==資源不存在 body 完全相同. 改统一 404 body + `ws.not_found`.
33. **app.py:498-522 `api_comfy_import`** `out=Path(__file__).parent/"workflows"/"comfyui"`. `config.WORKFLOWS_DIR`(config.py:13)+`comfyui.WORKFLOW_DIR`(comfyui.py:23) 不用; 設計 §7c S2a `config.WORKFLOWS_DIR`. 改 `config.WORKFLOWS_DIR/"comfyui"`, import-time 不綁.
34. **scripts/check_workspace_consistency.py:77-84** ③ `counts==0` 非 **owner**. 設計 ③「無任何 owner」. 改 `role='owner'`.
35. **reach_video/iam/service.py `_create_user`/`bootstrap_owner`(108-163) `update_user`(178-207)** 不 `ensure_personal_workspace`. 設計 §2.1 註冊核准/登入. `login` backstop + `redeem` invite. 改核准/建立也 call.
36. **app.py `_s2_audit`**(733-752) 靜默. 見 26.
37. **reach_video/store.py `list_jobs`(188-195)** `sorted(...mtime reverse=True)[:30]` **前 30 截斷**; app `api_projects`(751-759) `_project_ws_ok` 過濾**之後**. 設計 §3「先過濾可見性、後排序與截斷——不得先取全系统前 N 等再过滤」. 改先 `_project_ws_ok`/`_visible` 過濾再 `[:30]`.
38. **app.py `_ws_enforce`(74-78) + `_ws_target_auth`(129-131) `_dev_anonymous`** 無 DB dev 關閉所有 workspace 鉴权. 設計 S1 `_dev_anonymous`. production `APP_ENV=production`+`DATABASE_URL`. 確認. (非 bug 但需保證 production.)

## Medium

39. **reach_video/workspace.py:64 / app.py `_project_ws`,`_ws_target_auth`,`_visible_wids`,`_personal_wid`,`_ws_target_auth`** `workspace_id: int`. 設計 `TEXT 'w_<hex10>'`. 見 27. 改 `str`.
40. **app.py:80-99 `_ws_enforce` `policy is None: return` + `action.get(policy)`.** 見 23.
41. **reach_video/workspace.py `_project_ws`(app.py:108-122)** `DATA` + `[\w-]{1,80}` vs `store.PROJECTS`+`_safe [a-f0-9]{10}`; raw read 不 `_migrate`. `_ws_enforce` raw authz; `load_project` `_migrate_plan` 写. 設計 §3 raw + `_migrate` 授权後. 改复用 `store.PROJECTS`+`_safe`.
42. **app.py `_ws_enforce` `_project_ws(job["project_id"])`.** `/api/projects/<pid>/jobs/<jid>/cancel`, `/api/jobs/<jid>`. `_ws_enforce` 用 job 的 project 授權, `pid` 二次 recheck handler. `_ws_target_auth`. 改一致.
43. **`_locks_for`(app.py:142-149)** sorted set. to-project `_locks_for(pid,target_pid)`. `_ws_enforce` source outside. `_safe`. 見 13/14.
44. **`_local_wan_worker` `created_by`.** worker 线程 `has_app_context` False. `save_job`. job retains. 但 `_local_wan_worker` `fresh`... 見 31. 
45. **`reach_video/iam/service.py clear_reset_notice`(381-406)** M: `mine` read no `FOR UPDATE`, 最終 `UPDATE...WHERE reset_notice->>'id'=%s` CAS rowcount→409; 403(他人 id)+409(本人版本不符) ordering OK; **notice id = `str(invitations.id)`, 非 `audit_log` password_reset id**; `reset_notice` JSONB. `_body` `v if isinstance(v,str) else ""`. 設計 §6 `id 为该次 reset 唯一识别（audit_log password_reset 记录 id 或时间戳）`. 改 notice id 用 audit record id/timestamp. **`id` 非字符串→400** not `""`.
46. **`reach_video/iam/http.py reset_notice_ack`(290-298) + `_body`(194-199)** `POST /api/auth/reset-notice-ack`, policy `"self"`. gate. `_body` strips non-string. `clear_reset_notice`. `IamError`. D35 本人 only. `_ws_enforce`. **PASS self 403/409**. 
47. **`reach_video/iam/service.py _set_password`(327-334) `redeem`(409-429)** `_set_password` revokes sessions + reset tokens; **不 `reset_notice=NULL`.** `create_reset` D28. `_set_password` `keep_session_id`. `_set_password` reset redeem `keep=None`. `reset_notice` ack-only. 設計 ack-only. (確認.)
48. **reach_video/iam/service.py `create_reset`(357-378)** `notice_id`. `reset_notice={id,by,at}`. `audit password_reset`. `DELETE sessions`. `_now`. 見 45. `by`. 
49. **reach_video/voices.py `_clone_index`(75-81)/`_clone_index_add`(84-92)** `voice_clones.json` **list**; 設計 `{voice_id:{created_by,created_at}}`. checker list. `_clone_index_add` no lock. `tmp=path.with_suffix(".tmp")`. `os.replace`. 改 dict keyed `voice_id` + 鎖.
50. **app.py `api_voices` + `_voice_guard` + `api_project_tts` + `api_project_voice_preview`** `voices.is_clone` local only; `voices.catalog` cloned from MiniMax `voice_cloning`+`voice_generation`. `not is_clone or owned`; `is_clone and not owned`. 本地未記 clone 不擋. D29. 改 cloned→`clone_owned_by`.
51. **app.py `_voice_guard`** `_dev_anonymous`/not `g.user` return. D29. `g.user`. 
52. **app.py `api_project_voices_put` `_voice_guard`...** `voice:use`. 見 12.
53. **app.py:863-875 `_visible_wids() is not None`.** `_visible_wids` `_dev_anonymous`/not user→None. production. `_dev_anonymous`. 不設 `workspace_id`. 見 10. 
54. **`scripts/migrate_workspace_ownership.py do_dry_run`** `reach_video.config` import `mkdir`; reads. `untagged`. `do_dry_run` no PG change. `_pg...`. 設計 dry-run 不變基线 + 不改. `reach_video.config` `for p...mkdir`. **`check_workspace_consistency`** read-only but `reach_video.config` `mkdir`. **`config.DATA...mkdir`** on import. 空 dir 建立. (§7b 只读.) `load_project` `_migrate_plan` writes... `check_workspace_consistency` doesn't `load_project`. `scripts/check_workspace_consistency`. But `config`. 
55. **`scripts/migrate_workspace_ownership.py tag_projects`** atomic `tmp=path.with_suffix(".tmp")`, `os.replace`, no `project_lock`. `_atomic_write`. 
56. **`scripts/check_workspace_consistency.py`** reads `audit_logs`. 見 26/27. `move_pending`. `detail`. `audit_log`. 

---

## 重點設計核對

### 1) `tests/test_authz_matrix.py` vs §7c/§11
- `test_team_roles_matrix`: D→404, C read✓ C写→403, B写→✓ B刪→403, A→✓, `test_hard_delete`, `test_to_project...`, job cancel 建立者. **但** C2/C3 實際策略錯，測試未覆蓋。`test_personal_isolation`, `test_not_found_body_matches_missing_resource`. `test_every_nonpublic_route_has_policy len==98`. 
- **job cancel**: `test_team_roles_matrix` 發起者✓ / owner A 他人→403 / D→404. `api_job_cancel` `created_by`. 
- **voice**: `/api/voices` + `_voice_guard`. **矩陣無 voice**. §7c. 
- **self** `test_reset_notice_ack_self_and_version_cas` + IAM. 
- **to-project**. **C8/C9**. 
- **PASS 子項**: `test_reset_notice_ack_self_and_version_cas`, `test_personal_isolation`, `test_not_found_body_matches_missing_resource`(僅 `/api/projects/<pid>`), `test_s2_personal_ws`(concurrent), IAM reset tests.

### 2) personal isolation / 404 D34
- personal auto `ensure_personal_workspace`, no delete/no members (no such APIs); `uq_personal_per_user`. `_visible_wids` + `_ws_enforce`. **C1** untagged. **H11** body. 
- `_ws_authz_error` `{"error":"找不到项目"}`. native 404 differ. **non-member==not-exist?** project-level PASS; nested not. 

### 3) 建立者維度 job cancel / voice clone created_by D29
- `api_job_cancel` `job["created_by"]==g.user["id"]`, owner not privileged, member+role... `_ws_enforce write`. `_ws_enforce` job→project. created_by set in `save_job` shadow (`setdefault`) **but no `workspace_id`**, no verify. 
- `voices.clone created_by=g.user.id`; `clone_owned_by`. **_voice_guard** + tts/preview + `api_voices`. **D29 issues M8** + `is_clone`. 
- `_ws_enforce`. 

### 4) D28 reset_notice CAS + D35 self
- `create_reset` + `clear_reset_notice` + `reset_notice_ack`. **a** `audit password_reset`(audit_logs), **b** `DELETE sessions`, **c** `reset_notice={id,by,at}` 未 ack 每次登入, render doesn't clear, `POST reset-notice-ack{id}`, `UPDATE...WHERE reset_notice->>'id'=%s`, 0→409 `notice_superseded`, `id` CAS, `notice_id`. **self** `user["id"]`, 他人 id→403. `_body`. 
- **issues**: `notice_id` source (45), `audit_log` naming (26), `_body` (45). 
- **PASS** CAS + D35 self in code + test.

### 5) worker/polling 終態守衛 cancelled/cancelling
- `api_job_cancel` `queued→cancelled, running→cancelling`, `_atomic_write`. 
- `_job_terminal_guard`, `_local_wan_worker`, `api_job_status`. **C6/C7/16/17/18**. 
- `_local_wan_worker`. `_job_terminal_guard`. 
- `_ws_enforce`. 

### 6) migration `--dry-run` 不變基线 / `--rollback` 完整
- `do_dry_run`. `--dry-run`. 
- **C10/21** rollback. `dry-run`. 
- `_pg_cmd`. 

### 7) `verify_route_declarations` 覆盖
- app.py:3658. `init_app` before routes. `_ws_enforce`. `POLICIES`. **H2/23** + `_ws_enforce`. `_ws_enforce`... 
- `EXACT_PUBLIC/PREFIX_PUBLIC/static`. `POLICIES.update(iam)`. 

### 8) concurrency 鎖順序 / to-project 鎖內重讀
- `project_lock` RLock. `_locks_for sorted`. `save_project`. **C4/13**, `_ws_target_auth` target under `_locks_for` + `project_lock`. to-project target recheck. **C8**, **C9**. source not. `_local_wan_worker`. `api_project_delete`. 
- `ensure_personal_workspace` concurrency PASS. `clear_reset_notice` CAS. 

---

## `reach_video/iam/service.py` `_s2...` `clear_reset_notice` `_body`
- `_body`. `_ws_enforce`. 

## `reach_video/store.py` `_safe` `_atomic_write` `_migrate_plan`
- `_safe [a-f0-9]{10}`; `_atomic_write tmp+os.replace`. `_migrate_plan` under `project_lock` re-read. `list_jobs[:30]`(37). `list_projects`. `save_job`. `load_job`. `JOBS`. 
- **§3.1 `save_project` PASS? NO** (15). 

## `reach_video/config.py` / `comfyui.py`
- `DATA/PROJECTS/JOBS/MEDIA mkdir`, `REACH_DATA_DIR`, `WORKFLOWS_DIR`(H12). `load_env`, `set_provider_config`, `key_mask`. `comfyui.WORKFLOW_DIR`. 

---

### 無 finding 子項（PASS）
- `tests/test_s2_personal_ws.py`: `ensure_personal_workspace` 首建 owner、concurrent→1、idempotent、login. **PASS.**
- `clear_reset_notice` CAS + D35 self + `test_reset_notice_ack_self_and_version_cas`. **PASS** (除 `notice_id` source M).
- `create_reset` D28 a/b/c. **PASS** (naming).
- `_set_password` revoke sessions. **PASS.**
- `api_job_cancel` created_by + `_ws_enforce`. **PASS** 核心，除鎖/`_ws_enforce`.
- `_locks_for` sorted. **PASS** (與 `_safe`/source).
- `ensure_personal_workspace` concurrency. **PASS.**
- `config.WORKFLOWS_DIR` 已定义. (但 H12.)
- `_ws_target_auth` target under lock. **PASS** (但 C1/H4/C8).
- `_local_wan_worker` 本身無 `_ws_enforce` recheck (T6 documented) **但终態协议 C6**.

### 最终判斷
**S2a 核心授權基础（authorize, personal workspace, `_ws_enforce`, `save_project`, job/voice created_by, D28, worker 终態, verify, migration）存在多项 Critical/High 缺口，不能放行；矩陣測試通過不代表 §7c/§11/§13 真實強制，且遷移 `--rollback` 實際不可逆、`dry-run` 基线/`--legacy-owner`/jobs·voice 補欄不符 §9。** 上述問題僅列出，未改動任何程式碼。
