# Module Capability Matrix — REACH AI Video Studio

> 依據：main `4d003af`（2026-12-06）唯讀盤點；每格證據為 file:line 或測試入口。
> Status 定義：IMPLEMENTED（有碼＋有測試＋已合併 main）／PARTIAL（部分實作）／DESIGN_ONLY（僅設計文件）／DEFERRED（明文延後）／UNVERIFIED（有碼但未實機驗證）。
> 格式註（r3 依 Codex r2 指正修正欄位計數；r4 依 Codex r3 指正補標籤對照）：本矩陣為逐模組段落敘述（非嚴格表格）；全檔實際使用的資訊類別共 **13 類**——責任/Entry/Service/API/依賴/資料/設定/啟停/Provider/資源/測試/安裝/Failure（初版審查 F-07 確認僅 ai-director 段 13 類齊備，其餘模組為其中子集，非每模組皆有全部 13 類）。缺失資訊以「無獨立檔」「N/A」或留空（＝未評估）明示。

## 0. 標籤對照（r4 新增，依 Codex r3 審查 F-07 指正）

> 普查方式：程式化抽取 17 個模組段落的行首「X：」標籤，與 13 類標準類別比對。**計數單位＝本表映射列**（一列＝一項額外標籤的歸屬記錄；「證據：」／「現行：」為併寫列，算 1 列、含 2 個標籤）。額外標籤共 **10 映射列**、對應 **11 個標籤**（r5 修正：原記「9 種」誤計），逐項歸屬如下——**均不構成第 14 類**（判準：內容可完整映射至既有類別的子欄位或補充說明；若映射後仍留有無法歸入任何標準類別的獨立資訊，則須如實調整類別數，本普查未發現此情況）。

| 額外標籤 | 出現位置 | 歸屬 | 判定理由 |
| --- | --- | --- | --- |
| `Auth chain：` | §4 mcp-remote | **依賴／資料**的鄰接安全子欄位，主體歸 **API** 的呼叫鏈描述 | 內容為 Origin→Bearer→resolve→PAT/OAuth→Principal→require_scope→authorize 的請求處理鏈——屬 API 進入後的內部控制流；閘門開關（fail-closed）屬 Failure 語意。非獨立類別：ai-director 段把同質內容寫進 API/Failure 內文。 |
| `Auth：` | §5 cli | **API** 的子欄位（認證與請求方式） | 內容為 Bearer/CSRF 標頭、redirect 政策、redact——全部是 CLI 呼叫 REST API 的方式細節，與 §1 ai-director「API：…MCP 工具」同質。 |
| `Config：` | §5 cli | **設定**的別名 | 內容為 REACH_CLI_CONFIG/XDG 檔與 resolve 順序——即環境變數與設定檔來源，與標準類別「設定」完全同義；視為別名，不改名以保留 4d003af 盤點原貌。 |
| `選用流程：` | §6 skill-library | **API** 的使用流程子欄位 | 內容為 slug→白名單→_skill_prompt→redact 的端點後處理順序——API 呼叫的行為描述，非新資訊類型。 |
| `Provider 清單：` | §8 model-provider | **Provider** 的子欄位（provider 列舉） | 標準類別「Provider」的內容本身即 provider 列舉；此標籤只是把列舉明示。別名性質，不計獨立類別。 |
| `**缺口**：` | §9,§10,§11,§12,§13,§14,§15,§17（8 模組） | **補充說明**（狀態註記），非資訊類別 | 內容為「該模組尚缺的能力」——屬 PARTIAL/IMPLEMENTED 狀態的限定說明，性質同 README §8 的 DEFERRED/DESIGN_ONLY 標記，非平行於 13 類的資訊類型。 |
| `Service/API：` | §17 install-deploy | **Service**＋**API** 兩類併寫 | 內容「無（純腳本）；無 /api/health 端點」同時回答 Service 與 API 兩問；併寫格式，非新類別。 |
| `責任（設計意圖）：` | §16 nle-bridge | **責任**的限定變體 | §16 為 DESIGN_ONLY，標註「（設計意圖）」表明所載為設計而非實作——修飾語，非新類別。 |
| `證據：`／`現行：` | §7 skill-router | **責任**段內的佐證子句＋**現況說明** | §7 為 DEFERRED 且無碼無測試，多數標準類別不適用；「證據」佐證「不存在」，「現行」描述替代路徑（使用者指定 slug）——屬 DEFERRED 狀態下的補充說明，非新類別。（併寫列：計數算 1 列、含 2 個標籤。） |
| `無碼無測試：` | §16 nle-bridge | **補充說明**（狀態註記） | 行內子句「無碼無測試：rg "xmeml\|fcpxml\|otio" 僅命中設計文件」——佐證 DESIGN_ONLY 狀態的證據陳述，非資訊類別。 |

## 1. 矩陣（17 模組，逐模組段落，全檔資訊類別共 13 類；額外標籤歸屬見 §0 標籤對照）

### 1. ai-director — IMPLEMENTED
責任：前期製作中心（劇本/分鏡/角色/場景/Visual Bible 版本化＋turn/proposal）。Entry：app.py:322,344（頁）、:4304（REST）。Service：services/director.py（1269 行；create:253、upsert:333、start_turn:525、apply:903、import_storyboard:999、upgrade_from_legacy:1200）。API：/api/director/projects 全套（app.py:4304-4600）＋MCP 13 支 Director 工具（tools.py:115-385；server.py:152-183 全 17 支 P0 工具＝13 Director＋2 Skill（skill_list/skill_read）＋2 Model（model_list/model_capabilities））。依賴：store、authz、flags、providers.chat、schemas/director-turn/1.json。資料：data/director/dp_*.json＋data/media/director/（director.py:127-131）。設定：DIRECTOR_V3=false、DIRECTOR_LEGACY_WRITE=true（flags.py:23-28）。啟停：隨 app；recover_stale_turns（app.py:4666）。Provider：providers.chat（max_tokens=8000、timeout=300 director.py:580-639）。資源：JSON+flock、turn daemon thread。測試：test_m1_director(24)/test_m3_services(30)/test_m3_rest(6)/test_m3_flags(5)/e2e_director_v3(.visibility)。安裝：flask/waitress/PyJWT/argon2-cffi/opencc（缺→silent passthrough storyboard_import.py:54）。Failure：DirectorError→JSON（app.py:4593-4602）、RevisionConflict 409 帶 current_revision、turn 例外落庫、provider 失敗回原始錯誤。

### 2. workbench — IMPLEMENTED
責任：Skill 導向結構化創作（DRAFT→IN_REVIEW→APPROVED→SUPERSEDED）＋冪等 adopt 進 Canvas。Entry：app.py:317。Service：無獨立檔——helpers 全在 app.py（_wb:3303、_wb_blocks:3387、_wb_content_hash:3678、_sync_node:3739、_wb_sync_existing:3754）。API：sessions GET/POST/GET/PUT/DELETE（:3463-4088）、shots/<i>/image :3572（Provider 鎖外呼叫）、to-project :3941（mode=current 鎖內 re-verify :4009-4037、mode=other 雙鎖 :3967）。依賴：store、providers.chat/image、canvas adopt。資料：plan["workbench"]["sessions"]＋plan["canvas_sources"]（data/projects/<pid>.json 內）。啟停：隨 app。Provider：chat（同步）、image。測試：test_workbench(12)/test_wb_resync(11)/test_adopt(30)/e2e_workbench(11+)。安裝：flask/waitress 共用。Failure：OCC 409（:3377）；冪等=_ingested dedup key＋content_hash 二次指紋。

### 3. canvas — IMPLEMENTED
責任：節點 graph（text/image/video/audio/compose）、Job 執行、AssetVersion、adopt 分歧偵測。Entry：app.py:312。Service：無獨立檔——_clean_canvas:2220（client 只能改 layout/config）、_track_diverged:2488、_canvas_job_finish:2662（F06 stale-job guard）、_activate_version:2696。API：GET/PUT canvas :2260/:2296（PUT 帶 _track_diverged :2308）、run :2510（text/image/audio 同步、video→Job）、adopt :2708（冪等 by generation_id、OCC 409）、bind :2785。依賴：store、providers、ffmpeg、Job。資料：plan["canvas"]、data/media/。設定：CANVAS_KINDS/RATIOS 硬編碼（:2014/2016）、ffmpeg fallback 路徑（:2059-2071）。啟停：隨 app＋recover_orphan_local_jobs。Provider：image/tts/video_create＋本地 compose。測試：test_canvas(14)/test_canvas_run(4)/test_canvas_projects(6)/test_adopt(30)＋JS 單元 3 支。安裝：ffmpeg 系統二進位。Failure：_media_scope_ok F07 symlink escape（:2401）、F06 stale-job、adopt OCC 409。

### 4. mcp-remote — IMPLEMENTED
責任：官方 SDK Streamable HTTP `/mcp` 暴露 17 支 P0 工具（全經 services）＋stdio 過渡守衛。Entry：serve_asgi.py:52,80；reach_mcp/server.py:147。Service：tools.py 經 svc_director/package/idempotency/skill_access/authz（例外：skill_read/model_* 直接讀檔/registry，tools.py:366,429-460）。API：/mcp GET/POST/DELETE（serve_asgi.py:64）、RFC 9728 metadata（:34-44）；17 支工具清單 server.py:152-183。Auth chain：Origin 白名單（server.py:61-66）→Bearer→resolve(reach:mcp)（iam/tokens.py:22）→PAT/OAuth 開關 fail-closed（server.py:120-124）→Principal→每工具 require_scope→authorize＝allowlist∩工作區角色（authz.py:27-35）→冪等回傳前重驗（tools.py:72-84）。依賴：iam 全套、services/*。資料：不擁有；稽核寫 PG tool_calls/audit_logs（audit.py:16-44，參數只存 sha256）。設定：MCP_REMOTE=true、REACH_MCP_ORIGINS、PAT_ENABLED、OAUTH_ENABLED、DATABASE_URL、MCP_STDIO_DIRECT（僅舊 stdio）。啟停：MCP_REMOTE=off→/mcp 與 metadata 固定 404（serve_asgi.py:29-31）；舊 stdio 多用戶拒啟 exit 2（reach_mcp.py:206-229）。測試：test_mcp_tools（AST 邊界＋SDK）、test_reach_mcp_guard(4)、test_mcp_stdio(3)、test_m2c_oauth(67)、test_m2c_cimd_tls(8)、test_m2c_lock_order(5)。安裝：mcp==2.3.0/a2wsgi/uvicorn/starlette 等 requirements.txt:5-16。Failure：DB 失敗→401 fail-closed（server.py:114-119）、稽核失敗只記 stderr（audit.py:43-44）、Idempotency 409、revision 409。

### 5. cli — IMPLEMENTED
責任：`reach` CLI——REST 薄包裝（JSON 輸出、exit code 0-6）。Entry：reach_cli/main.py:145。Service：無（basic.py:1 自述薄包裝；dag.py 純函式）。API：profile/doctor/project/model/job/token/mcp stdio/canvas|node|edge（main.py:53-137）。Auth：REACH_TOKEN Bearer（client.py:47-48）＋X-Requested-With 過 CSRF（:44）＋不跟隨 redirect（:25-32）＋輸出 redact（:63,76-77）；token 管理走 session cookie（REACH_EMAIL/PASSWORD，token.py:13-25）。Config：REACH_CLI_CONFIG>XDG config.json（profiles.py:21-27）；resolve 順序 --base-url>REACH_BASE_URL>profile>預設 127.0.0.1:35350（:71-93）。依賴：REST API；stdlib-only 核心（client.py:1-7），mcp stdio 需 mcp/anyio/httpx2。資料：僅自己的 profile 檔。測試：test_cli(17)/test_cli_hardening(9)/test_cli_optional_deps/test_tokens_iam(24)。Failure：exit code 分類 client.py:14、連線中斷提示 :66-68、mode hint main.py:167-173。

### 6. skill-library — IMPLEMENTED
責任：257→實際 297 個內容 Skill（14 分類）讀取管道＋admin-only 存取控制＋防外洩遮蔽。Entry：app.py:50（SKILLS=ROOT/"skill"）、路由 :438。Service：services/skill_access.py（can_view:22-29、redact_leak:48-82 連續≥120 字遮蔽）。API：GET /api/skills[/slug|/name|/cover]（app.py:438-549；附檔 name 白名單＋必 .md :525,538、cover 副檔名白名單 :549）、stale :4522。選用流程：使用者指定 slug→白名單驗證（app.py:2973-2974）→_skill_prompt 注入（:2979-2993，受限加 NO_REVEAL）→_skill_guard redact（:2996-3011）。依賴：iam gate（PUBLIC_PREFIXES iam/http.py:85）、PyYAML。資料：skill/ 純 DATA。設定：REACH_SKILL_CONTENT（預設 admin）。測試：test_skl02_skill_access(8)/test_skill_detail(14：LF/CRLF/BOM/safe_load/object tag)/test_repair_skill_escapes。安裝：PyYAML==6.0.4。Failure：meta 損壞→{}（app.py:432-434）、缺翻譯退繁中（:502-503）。⚠ SKILLS-INDEX.md:3 稱 257 個、實際 297 個 meta.json——索引過時（P3）。

### 7. skill-router — DEFERRED
責任：自動 Skill 選擇——**不存在**。證據：SKL05_TRIGGER_EVAL_SPEC.md:3 NOT_IMPLEMENTED；SKL04_FINDINGS.md:8 ARCH-SKL-001 RECORDED_NOT_IMPLEMENTED；rg "router|trigger" 零業務命中（store.py:366 _routing 為工作區導航，無關 Skill）。現行：使用者明確指定 slug（app.py:2973-2974）。無碼無測試；SKL05 規格明文禁止假造 PASS。

### 8. model-provider — IMPLEMENTED
責任：.env 載入、Provider 註冊表、金鑰遮罩、雲端+地端 chat/image/tts/video 呼叫。Entry：config.py:52-202（PROVIDERS import 時建構）、providers.py（同步 requests）。Service：無獨立層（providers.py 即服務層）。API：GET /api/config（app.py:1186-1192）、POST /api/providers（system:admin）、POST /api/config/test（:891）。Provider 清單：aliyun/minimax/volcano(+plan)/local-wan(:35331)/local-ltx(:35332)/local-bluemagpie(:35333)/local-comfy-240(:8188)/libtv(MCP SSE, timeout 600)/custom（REACH_CUSTOM_<ID>_KEY config.py:231）。資料：.env、data/routing.json、hidden_providers.json、model_status.json（mark_model config.py:329）、providers.json。設定：ALIYUN_/MINIMAX_/VOLC_/VOLC_PLAN_/REACH_WAN_/REACH_LTX_/REACH_BM_/COMFYUI_*/LIBTV_ACCESS_TOKEN、REACH_MOCK_CHAT（僅 dev/test）。測試：test_providers_mock(3)/test_m4_capabilities/test_pipeline/test_config_data_dir。安裝：requests>=2.31。Failure：ProviderError(provider,code)（providers.py:98）、_quota_like 標記 quota（:24）、無重試。

### 9. compute-gpu — PARTIAL
責任：ComfyUI 多端點供應、地端 Wan/LTX server、GPU 併發限制。Entry：comfyui.py:28、comfy_presets.py:392（DEFAULT_BY_KIND）、app.py:1564-1566（LOCAL_GPU_CONCURRENCY）。Service：comfyui.py（submit:165/poll:199/wait:221/health:282/installed:296 per-endpoint cache ttl=60 :73）。API：/api/comfy/*（workflows 匯入 admin）；canvas 拒 local-wan/ltx（app.py:2617-2618；ComfyUI 與雲端 provider 允許進 Canvas video）。資料：workflows/comfyui/*.json。設定：REACH_LOCAL_GPU_CONCURRENCY（預設 1）；server 端 REACH_LTX_KEY（server_ltx.py:24 未設拒啟）。測試：test_comfy_multi(~20，本機 mock HTTP)。Failure：ComfyError、無自動重試。**缺口**：僅 BoundedSemaphore 包 local-wan/ltx worker；ComfyUI 與雲端 job 無併發上限；無真 GPU scheduler（M6 DESIGN_ONLY）。另 skills/compute-pool 的 SKILL.md 等已不在磁碟（僅剩 data/pool_state.json，node offline）——CONTEXT.md:65 記載與磁碟不符（P3 文件漂移）。

### 10. authn-authz — IMPLEMENTED
責任：帳密登入、session/PAT/OAuth 2.1、default-deny gate、CSRF/遮蔽/安全標頭、S2 工作區授權。Entry：iam/http.py:570-577 init_app（掛 app.py:79）、_ws_enforce app.py:82-152。Service：iam/service.py（ensure_personal_workspace:101-137）、tokens.py（FOR KEY SHARE 鎖 user）、oauth.py（AS 核心；enabled:94-98）、workspace.py（authorize:77-87、POLICIES:112-146）、services/authz.py。API：/login、/api/auth/*、/api/admin/*（http.py:352-567）、/oauth/*（off→404 oauth_http.py:36-40）；業務路由 POLICIES 宣告（app.py:4624-4638）＋D16a 啟動驗證（verify_route_declarations workspace.py:174-198）。資料：PG users/password_credentials/sessions/invitations/audit_logs/workspaces/workspace_members/access_tokens/refresh_tokens/oauth_*/user_identities（migrations 001-009,011）。設定：DATABASE_URL（prod 未設 gate 503）、APP_ENV、OAUTH_ENABLED/PAT_ENABLED（prod 預設 off）、REGISTRATION_ENABLED=false、PUB_READ_MAX。啟停：隨 app；migration 手動（iam/__main__.py）。測試：test_iam(60)/test_tokens_iam(24)/test_m2c_oauth(67)/test_authz_matrix（url_map×角色）/test_s2_personal_ws(4)/e2e_loginwall。安裝：psycopg/argon2-cffi/PyJWT+cryptography。Failure：psycopg.Error→503 不洩細節（http.py:328-341）、retriable_tx 死鎖重試（db.py:71-110）、CLI unlock（iam/__main__.py）。**缺口**：S2b 團隊工作區建立/成員邀請 API 未實作（workspace_invitations 僅 schema，測試用 raw SQL fixture test_authz_matrix.py:192）。

### 11. project-isolation — IMPLEMENTED
責任：JSON 專案/Job 儲存（原子寫入、兩層鎖、ID 白名單、懶遷移）、Director 隔離 namespace、媒體路徑防護。Entry：store.py（無 server；呼叫端 app.py:1080-1152 create、:3026-3218 legacy、:4304-4600 V3）。Service：store.py＋services/director.py（NS:23）＋package.py（safe_extract）＋idempotency.py（file store 權威 :26）＋flags.py。API：/api/projects/*（create body workspace_id 嚴格 w_[0-9a-f]{10} 且需 authorize("write") app.py:1080-1152）、visibility PUT（audit-first :1152-1171）。資料：data/projects/<pid>.json（10-hex）、jobs/（12-hex）、director/dp_*.json、idempotency/、locks/、voice_clones.json。啟停：隨 app＋recover_orphan_local_jobs（:1570,:4651-4670）＋recover_stale_turns。測試：test_m1_director(24)/test_m1_store(6)/test_store_flock(3)/test_m1_rest(10)/test_m1_crossproject(2)。Failure：原子寫 tmp+os.replace（store.py:66-70）、RevisionConflict 409、冪等 os.link 原子佔位 24h TTL+TAKEOVER（idempotency.py:79-147）、懶遷移只增不刪。**缺口**：POST /api/projects/<pid>/move 未實作（save_project(ownership=True) 無呼叫點）。

### 12. asset-mgmt — PARTIAL
責任：生成素材落盤/引用、AssetVersion 紀錄與啟用、adopt 冪等。Entry：store.py:199-242（_migrate_plan 回填 sh_/av_）、app.py:2343（_shot_version）、:2696（_activate_version）、:2708（adopt）。Service：無獨立檔。API：shots/<sid>/image（:1466）、tts（:1885）、uploads（:1941 白名單）、GET /api/assets（:1985 top 500）、adopt（:2708）。資料：data/media/<pid>/（實測 496MB）＋版本清單內嵌 plan JSON。測試：test_adopt(30+)/test_shot_identity。Failure：OCC 409、media containment（_media_file_ok :2385-2399）。**缺口**：M4「AssetVersion 選定/比較」完整能力 CONTEXT.md:77 視為未完成；無版本 GC；無 retention。

### 13. db-migration — IMPLEMENTED（遷移機制）
責任：PG 連線/交易原語、schema_migrations 檔名排序遷移、IAM/OAuth/workspace DDL。Entry：手動 CLI `python -m reach_video.iam migrate`（iam/__main__.py:24）；app 啟動**無**自動 migrate。Service：iam/db.py（url/configured:23-31、tx:63-68、retriable_tx:71-110、migrate:113-125）。資料：12 個 migration（001-012）。測試：test_m1_pg(3，顯式跑 migrate)、test_m2c_oauth::test_migration_shape(:218)。安裝：psycopg[binary]>=3.1。**缺口**：005 四表（idempotency_keys/import_records/agent_runs/export_records）無任何寫入端（僅 tool_calls 有 audit.py:16-44）——schema-only；migration 單向無 down；忘跑 migrate 則 IAM 查詢失敗（INSTALL.md:103-104 警告）；wtemplates.py docstring 宣稱 migration 007 實為 012（過時註解）。

### 14. job-mgmt — PARTIAL
責任：生成 job 生命週期（建立/輪詢/下載/取消）、終態協定、地端 worker、孤兒回收。Entry：store.py:566-606（job_lock、JOB_TERMINAL_STATES、save_job 終態防線）、app.py:55-73（wrapper 記 created_by）。Service：app.py 內嵌（_job_terminal_guard:1046、_job_apply:1071、_job_finish_download:1847、_local_wan_worker:1601）。API：shots/<sid>/video（app.py:1660）、jobs/<jid>/cancel（:1017 發起者限定、audit-first）、GET /api/jobs/<jid>（:1786）。資料：data/jobs/*.json。測試：test_store_flock(4)/test_adopt stale-job 守衛。Failure：三道終態防線、Provider 錯誤原樣落 job、孤兒回收。**缺口**：重試/預算扣抵/per-endpoint 併發上限＝DESIGN_ONLY（rg 零命中；IMPLEMENTATION_ROADMAP.md:113-119 M6 驗收項）。

### 15. prod-bridge — IMPLEMENTED（僅匯入）
責任：Director 專案外部匯入通道（JSON/ZIP、Schema 驗證、安全解壓、媒體落盤、合併、冪等+crash recovery）。Entry：app.py:4338-4373（POST import；Idempotency-Key :4346；multipart 有界解壓 :4349-4359）、GET /api/schemas/production-package（:4287）、MCP t_director_import_package（tools.py:193-209）。Service：services/package.py（793 行：validate:130、_apply_merge:405-502、_plan_media:550-577、_publish_media:602-623 os.replace、import_package:650-792 JSON-last commit :781-785）＋schema.py（自包含最小 JSON Schema 2020-12 驗證器，SCHEMA_PATH:14）＋idempotency.py（claim os.link :94-124、TTL 86400、complete/fail :127-147）。資料：data/director/、.staging/<import_id>/（try/finally 清理 :786-788）、data/idempotency/。測試：test_m1_package(52：zip slip/炸彈/謊報 header/冪等並發+takeover/孤兒媒體修復 :274-319/F-02 hash 涵蓋)。安裝：stdlib only。**缺口**：匯出面**未實作**（無 export route/函式/CLI 子命令；僅測試端 client-side roundtrip test_m1_package.py:331-342）。

### 16. nle-bridge — DESIGN_ONLY
責任（設計意圖）：Canonical Timeline→Premiere(FCP7 XML/XMEML)/Resolve(OTIO)/FCP(FCPXML 1.10)。無碼無測試：rg "xmeml|fcpxml|otio" 僅命中設計文件。NLE_EXPORT_BRIDGE.md:12 明列「計畫（M7）、未驗證」。依賴 Canonical Timeline（同為 DESIGN_ONLY）。

### 17. install-deploy — PARTIAL（macOS/git clone 路徑 IMPLEMENTED；安裝包路徑（macOS／Linux）BROKEN）
責任：安裝腳本、systemd/launchd 服務化、migration 執行、健康自癒 cron。Entry：INSTALL.md(189 行)、install.command(73 行)、start.command(43 行)、scripts/install_server.sh(160 行)、scripts/reach_healthcheck.sh（cron 每分鐘：DB 埠檢查→docker restart、HTTP 打首頁、kickstart/restart 自癒）、docs/07-dgx-deploy.md（4 systemd 服務）。Service/API：無（純腳本）；**無 /api/health 端點**。測試：test_config_data_dir；**安裝腳本本身無自動化測試**。Failure：STAB-01 自癒；孤兒 job 回收。**缺口**：無 Dockerfile/compose；無 backup/restore 腳本；無 rollback 流程；README 安裝段過時（僅 3 套件缺 10+）；build_installer.sh 白名單漏 schemas/reach_mcp/reach_cli/skill/workflows（G-01）；**install_server.sh:12 包根執行 `cd ..` 缺陷（G-18，P0：父目錄無 app.py 則 :61 中止、父目錄恰有 app.py 則於錯誤目錄繼續）**（見 readiness matrix §3）。

## 2. 交叉檢查結果（anti-pattern 掃描）

| 檢查項 | 結果 | 證據 |
| --- | --- | --- |
| Circular Dependency | 1 處（刻意，回呼注入解） | app↔iam：`PUBLIC_PROJECT_CHECK` app.py:4648 |
| 跨模組不當耦合 | 2 處 | monkey-patch save_job app.py:52-71；四入口共用 plan JSON 靠 project_lock |
| 重複業務邏輯 | 5 處 | 四套對話解析器（legacy/_wb_blocks/parse_envelope/parse_storyboard）；`_skill_dirs` 兩份（app.py:419-435、tools.py:370-385）；`_SKILL_LANG_FILES` 兩份（app.py:487、tools.py:367）；`_dev_anonymous` 兩份（http.py:105-106、director.py:65）；CLI canvas 客戶端樂觀鎖（canvas.py:11-13,47-48） |
| 權限繞過面 | 2 處 | 舊 stdio reach_mcp.py 直呼 store/providers 無 IAM（:18-21，MCP_STDIO_DIRECT=1 殘留即繞過）；director 側媒體防護無 symlink 檢查（app.py:4579-4592 vs projects 側 :2385-2399） |
| 啟停順序 | OK | recover_stale_turns＋recover_orphan_local_jobs 於 app.py:4651-4670；migration 需手動（忘跑→IAM 壞，INSTALL.md:103-104 已警告） |
| 缺少依賴 | 2 處 | pytest 未入 requirements；build_installer.sh 白名單漏 schemas/ 等（P1 安裝會壞） |
| 錯誤傳遞 | 良好 | ProviderError 原樣回、DirectorError 統一映射、psycopg→503 不洩細節；例外：MCP 稽核失敗吞掉只記 stderr（audit.py:43-44，設計取捨） |
| 版本相容性 | 1 處矛盾 | INSTALL.md 3.11+ vs install.command/install_server.sh MIN_PY=3.10（3.10 機器放行後 httpx2 安裝必敗） |
| 資源競爭 | 2 處 | GPU 僅單一全域 semaphore（local-wan/ltx）；ComfyUI/雲端 job 無併發上限；磁碟 media 496MB 無 GC |
| Recovery | 良好 | 孤兒 job/turn 回收、冪等 TAKEOVER、staging 必清、原子寫；缺口：無 backup/restore |
