# PUB-01：專案公開瀏覽（唯讀）— done.md

2026-12-03。範圍：僅資料模型＋後端路由授權＋前端唯讀標示／開關；不 push、不 merge。
設計對應：`smart-project-router.md`（路由沿用 `_routing` 決策表）、`s2-workspace-ownership.md`（§3/§4/§5 授權與稽核）。

## 資料模型

- 專案 JSON 新增 `visibility: "private" | "public"`（`reach_video/store.py`）。
- 缺欄位／非法值一律視為 `private`（向下相容；唯讀推斷 `project_visibility()`，不惰性遷移、不寫回）。
- 列表 API 每筆附 `visibility` 與 `role`（請求者對該專案工作區的角色；非成員／匿名為 `None`）。

## 路由清單（本變更新增／行為改變）

| 路由 | 方法 | 政策 | 匿名 | 非成員（登入） | 成員 |
|---|---|---|---|---|---|
| `/api/projects` | GET | `project:list`（既有） | **放行**：僅回 `public` 專案、`jobs=[]`、`role=None` | 照舊＋**其他工作區的 public（唯讀標示 `role=None`）** | 照舊（`role` 依角色） |
| `/api/projects/<pid>` | GET | `project:read`（既有） | `public` → 200（plan＋timeline＋`can_write=false`）；`private`/缺檔 → **404** | `public` → 200 唯讀；`private` → 404 | 照舊（200；`can_write` 依 write 權限） |
| `/media/<pid>/<name>` | GET | `project:read`（既有） | `public` 專案檔 → 200；其餘 → **404** | `public` → 200；`private` → 404 | 照舊 |
| `/media/director/<dp_id>/<name>` | GET | `director:read`（既有） | **404**（不改；dp_id 非本機制） | 照舊 | 照舊 |
| `/studio?pid=<pid>` | GET | `page`（既有） | `public` → 200（唯讀頁）；`private`/缺 pid → 302 `/login` | 照舊 | 照舊 |
| `/api/projects/<pid>/visibility` | PUT | `project:write`（**新增路由**） | 401（`code=login_required`＋`login_url`） | 404（非成員） | owner/editor 200、viewer 403 |

其餘所有寫入／生成／刪除／複製／匯出路由政策不變；匿名一律 401（gate default-deny），非成員照 I4 一律 404。
匿名速率限制：`GET` 上述唯讀路徑每 IP 每分鐘 `PUB_READ_MAX`（預設 120，env 可調）次，超量 429。

## 授權矩陣（PUB-01 面向）

| 動作 | 匿名 | 非成員 D | viewer C | editor B | owner A |
|---|---|---|---|---|---|
| 讀 public（詳情／製作過程／媒體／專案頁） | ✅ 唯讀 | ✅ 唯讀（標示「唯讀」） | ✅ | ✅ | ✅ |
| 讀 private | 404 | 404（不洩漏存在；body 與「不存在」一致，D34） | 404 | 404 | ✅ |
| 切換 visibility | 401→login | 404 | 403 | ✅ | ✅ |
| 任何寫入／生成／刪除／複製 | 401→login | 404 | 照角色（403） | ✅ | ✅ |
| 公開對寫入的降級 | — | 無：public 不授予寫入 | 無 | 無 | 無 |

- 切換動作 audit-first：`audit_logs` 新增 `project_visibility_change`（`detail={"from":…,"to":…}`）；DB 失敗 → 上拋、不落盤。同值重複切換不寫、不稽核、不推進 `rev`。
- 非成員唯讀的副作用防護：GET 類路由的狀態推進／落盤仍走 `_user_can_write()`（viewer／非成員 → 零副作用）。
- 安全：`/media` 匿名僅放行 `^/media/[a-f0-9]{10}/[^/]+$` 形（穿越形與 director 媒體 404）；handler 維持 `_MEDIA_NAME`＋symlink 逃逸防護；plan/列表不回 API key（供應商金鑰在 providers.json，從未進專案檔）。
- PAT（Bearer）token 的 `workspace_allowlist` 維持嚴格：allowlist 外的專案即使 public 也 404（token 限縮語義不因 PUB-01 放寬）。

## 測試（紅燈先行；隔離庫 `reach_iam_test` @ 127.0.0.1:55440，未碰正式 `reach_iam`）

新增：

- `tests/test_pub01_public_browse.py`（11 案）：缺欄位＝private、匿名讀 public 全鏈（詳情／列表／媒體／專案頁／`can_write=false`）、匿名 private 404 不洩漏＋頁面導 /login、匿名全寫入 401（13 條路徑含 `login_url`）、非成員 public 唯讀＋private 404、成員 `can_write` 不降級、開關 audit-first／冪等／可逆、viewer 403、非法值 400、媒體穿越＋跨專案檔 404、匿名速率限制（429、跨路由共用限額、登入者不受限）。
- `tests/test_pub01_route.js`（node:test，2 案）：`projectHref(p, anon)` 匿名一律導 `/studio?pid`；登入 deep-link 與舊呼叫法不變。

更新：

- `tests/test_authz_matrix.py`：路由數 139→140；新路由 `PUT /api/projects/<pid>/visibility` 進 `ALLOW_400`（矩陣空 body → 400 語義）；`_fire` 改為即時關閉回應（pytest unraisable 衛生）。
- `tests/test_iam.py`（4 案隨新行為更新）：匿名列表 200（public 過濾）＋寫入仍 401；`/media` 匿名 404（原 302）；登出撤銷改以寫入 401 為證；encoded-path 測試車輛路徑改 `/canvas/…`（`/media` 匿名不再恆 302）。

## 實跑數字

- 紅燈先行：`tests/test_pub01_public_browse.py` 實作前 10 failed / 1 passed（匿名寫入 401 先綠）。
- PUB-01：`tests/test_pub01_public_browse.py` **11 passed**；`tests/test_pub01_route.js` **2 passed**。
- 授權矩陣：`tests/test_authz_matrix.py` **11 passed + 2 subtests**。
- `tests/test_iam.py` **56 passed**。
- 完整套件（pytest，隔離 reach_iam_test）：見下方「最終實跑」。
- JS（node --test，home zones／canvas projects／canvas save/pub01 route）：**17 + 2 passed**。

### 最終實跑（完整套件）

```
TEST_DATABASE_URL=…reach_iam_test .venv/bin/python -m pytest tests/ -q
561 passed, 2 skipped, 16 subtests passed in 228.86s (0:03:48)
```

- 0 failed。先前觀察到 MCP stdio／CLI boot／oauth 等 8 案的 `PytestUnraisableExceptionWarning`（GC 時序 flaky）已於乾淨 HEAD baseline（git worktree）重現確認為**既有問題、非 PUB-01 造成**；該輪未觸發。repo 慣例的 `python -m unittest` 不受此 pytest plugin 影響。

## 已知邊界／不洩漏說明

- 匿名 `/studio?pid=<private>` 為 302 `/login`（頁面登入牆 UX；API 層為 404）。兩者皆不洩漏專案存在性（登入後 API 仍 404）。
- 未遷移（無 `workspace_id`）專案：即使標了 public 也不對匿名/非成員可見（C1 fail-closed 一致）。
- 執行中 app（35350）載入的是舊程式；本機重啟 `app.py` 後生效（資料即時，程式非熱載）。
- 舊版 playwright e2e（`e2e_loginwall*`）僅針對 POST，行為不變，不需更新。

## 驗證（實機 UI，隔離埠 35361 + 隔離庫/資料）

- owner：專案頁出現「公開瀏覽」開關；UI 切換 → toast「已更新瀏覽權限」→ 匿名 detail 變 200、audit 新增 `{"from":"private","to":"public"}`。
- 匿名：首頁「專案」區僅列 public 卡片並標「唯讀」；卡片 href=`/studio?pid=…`；專案頁可讀（分鏡／旁白／任務面板完整、開關隱藏）；按「生成關鍵影格」→ 登入彈窗。
- curl：匿名 detail/list/media/page、非成員唯讀、private 404、穿越 404、切換往返＋audit 記錄全數符合矩陣。

## r1 退修（Codex VERDICT: FAIL→修復；1 P1、3 P2、2 P3）

| # | 項目 | 修法 | 測試 |
|---|---|---|---|
| P1 | `/api/projects` 的 public 過濾繞過 PAT `workspace_allowlist`（member 分支 `workspace_id in wids or public` 第二條件無 allowlist） | member 分支 public 條件再交集 `principal.workspace_allowlist`（與 `_ws_enforce` 單筆讀取同語意：allowlist 外的 public 專案列表不列；單筆因該路由未宣告 token_scopes 為 M2-3 403，先於 allowlist 404） | `test_tokens_iam.py::test_projects_list_public_also_allowlisted`（紅燈確認：列表曾含 allowlist 外 public 專案） |
| P2 | `/media/<pid>/<name>` 僅擋 `/`、`..`＋`is_file()`，未防 symlink 逃逸 | 改用既有 `_media_file_ok()`（`_MEDIA_NAME` 格式＋resolve＋媒體根 containment，app.py 素材驗證同一套）＋`media_dir()` 服檔 | `test_media_symlink_escape_blocked`（逃逸 symlink 404、專案內 symlink 200、非法字元檔名 404） |
| P2 | 匿名／非成員讀 public 觸發 `store.load_project` 惰性遷移落盤（store.py:283 `_atomic_write`） | `load_project(pid, persist_migration=False)` 唯讀載入路徑：記憶體補欄位（plan 形狀與落盤版一致，timeline 不受影響）、不寫回；`/api/projects/<pid>` GET 全部改走唯讀路徑 | `test_anonymous_read_does_not_persist_migration`（舊格式專案＋匿名 GET 前後整個 REACH_DATA_DIR 檔案 sha256 不變） |
| P2 | 列表／詳情／媒體檔回應可被共享快取（回應隨請求者不同） | `iam_http.harden()`（after_request）對 `/api/projects`、`/api/projects/…`、`/media/…` 設 `Cache-Control: private, no-store`＋`Vary: Cookie, Authorization` | `test_cache_headers_on_public_read_routes` |
| P3 | `PUB_READ_WINDOW` 定義未接線（`_rate_limited` 寫死 `LOGIN_WINDOW`） | `_rate_limited(key, limit, window=LOGIN_WINDOW)` 增 window 參數；pubread 呼叫點傳 `PUB_READ_WINDOW` | `test_pub_read_window_is_the_actual_window`（0.05s 視窗：429 後過窗放行） |
| P3 | `test_iam.py` 匿名列表 `all(...)` 空列表恆真 | `_vis_fixtures()` 補 public＋private 專案 fixture（列表非空、private 不列入） | `test_anonymous_api_and_page_denied`、`test_logout_revokes_session` 強化 |

**代理後部署注意（速率限制）**：pubread/login/register 限流 bucket 以 `request.remote_addr` 為 key——反向代理後部署需設定可信 `X-Forwarded-For`（或代理層傳遞真實 IP），否則所有匿名請求共用同一 bucket，會在 `PUB_READ_MAX`（預設 120/分）提前集體 429。

### r1 回歸

```
TEST_DATABASE_URL=…reach_iam_test PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest tests/ -q
565 passed, 2 skipped, 16 subtests passed（1 failed：test_m1_package.py
IdempotencyTest::test_failed_takeover_concurrent_one_project——並發時序 flaky，
單獨重跑（含修改後）與 HEAD baseline（git stash 後）皆綠，非本次變更引入）
test_pub01_public_browse.py＋test_tokens_iam.py＋test_iam.py：95 passed
test_m1_package.py 全檔：52 passed
```

---

# SKL-01：外部 skill「chaoge-storyboard」納入 Skill 庫＋S3 分鏡匯入 M3 導演 — done.md

2026-12-03。分支 `feat/skl-01-chaoge-storyboard`（自 main@9db8eed）。範圍：skill 庫檔案、scripts 模組化、S3→M3 proposal 轉換器與匯入（REST＋UI 入口）；不 push、不 merge。

## 來源與去向（對照表）

| 來源（`~/Downloads/AI 制作/…/相关Skill/chaoge-storyboard`） | 去向 |
|---|---|
| `SKILL.md`（frontmatter name/description/metadata author=超级AI客 v1.1.0） | `skill/短劇漫劇/chaoge-storyboard/SKILL.md`（繁中化＋「本環境接線」註記，沿 `ai-short-drama-flow` 的本環境適配慣例）＋ `SKILL.zh-Hans.md`（簡中，僅接線路徑修正，其餘保真） |
| `references/workflow.md` | 頂層 `workflow.md`（tc）＋ `workflow.zh-Hans.md`（sc） |
| `references/storyboard-schema.md` | 頂層 `storyboard-schema.md`（tc）＋ sc 版 |
| `references/quality-control.md` | 頂層 `quality-control.md`（tc）＋ sc 版 |
| `scripts/analyze_source.py` | `reach_video/services/chaoge_tools.py::analyze/classify`（邏輯原樣、純計算、無 I/O）＋單元測試 |
| `scripts/estimate_timeline.py` | 同模組 `estimate/estimate_shot`；**加法**：>8s 拆鏡告警（`should_split`／`summary.long_shots`／`summary.warnings`；=8s 不告警）＋單元測試 |
| `agents/openai.yaml` | `meta.json`（`cn_tc`＝超哥分鏡劇本、`desc_tc`、`default_prompt`、`author`、`version`="1.1.0"、`allow_implicit_invocation` 註記保留） |

- REACH Skill 庫格式約束（`app.py:360-486`）：掃描必須 `meta.json`、slug `[a-z0-9\-]+`、extras＝頂層非 SKILL*.md（`lang=tc|sc|en` 退回）→ 參考資料放頂層 md，無 `references/` 子目錄先例。
- 繁中化：OpenCC `s2twp`＋影視用語補刀（橫屏→橫式、豎屏→直式）；簡中版保留原文。
- 分類掛 `短劇漫劇`（`分鏡前期` 為備選——待裁決）。

## 匯入接線（S3 → M3 directorv3）

- 轉換器 `reach_video/services/storyboard_import.py`（純函式）：
  - 雙格式：S3 逐鏡塊（`【鏡頭 1-01｜3.5s｜近景｜平視·緩慢推進】`＋`【場景】【畫面】【表演】【台詞/VO】【聲音】【銜接】【資產】`；簡繁欄位名同收）與分鏡表（markdown 表，表頭欄位模糊對位；`人物/场景资产` 欄先於 `场景` 判定）。
  - id 預簽（`sh_/chr_/scn_`＋12hex，符合 production-package pattern）；跨鏡同名資產共用同 id → shot 的 `character_ids[]`／`scene_id` 落到同批建立的角色／場景實體（名稱去重、不重複建立）。
  - `LOCK`（行尾／獨立欄／`🔒`）→ `camera.locked=true`＋描述前綴`【LOCK】`（接力版契約：技術欄位僅建議、LOCK 不被靜默改寫——導演側重構責任既有 M3 流程）。
  - 時長 → 有理數字串（3.5s → `"7/2"`，`Fraction`，≤32 字元）；`【場景】地點 - 時段` → scene `location`/`time_of_day`；內容簡→繁（OpenCC；未安裝時原樣、不視為錯誤）。
  - 無結構可解析 → `StoryboardParseError`（服務層轉 422 `invalid_storyboard`）。
- 服務層 `director.import_storyboard()`（`director.py`）：
  - dp_id="new" → 建新導演專案（個人工作區；dry_run 預覽**不**建專案）；既有專案需 `expected_revision`（缺 400、不符 409，同 package 匯入慣例）。
  - 套用與 chat apply 共用原語：抽出 `_apply_proposal_entities()`（apply_proposal 重構呼叫，行為不變）；schema 驗證 422（`_validate_proposal_blocks`）、衝突 409 零寫入（`_import_entity_conflicts`：提案自帶 entity `revision`＝base，不符即 `revision_conflict`；無帶 revision 以鎖內現值為 base——無競態窗）、逐實體 `_push_history` 快照（可 restore：既有 entity_history/diff）、原子 save。
  - 順序（I4）：既有專案**授權先於解析**——非成員 404，不得先 422（矩陣實測回歸抓到後修正）。
  - 收據記 `dp["import_receipts"]`（package 匯入同欄位；`source: "chaoge_storyboard"`）。
- REST：`POST /api/director/projects/<dp_id>/storyboard-import`，政策 `director:write`（`app.py`）；body `{"proposal_text"|"proposal", "title"?, "expected_revision"?, "dry_run"?}`。
- UI（`templates/director3.html`＋`static/director3.js`）：列表頁與工作區側欄各一「匯入 S3 分鏡」→ 對話框貼文 →「解析預覽」（dry_run：計數＋衝突）→「套用匯入」→ 新專案跳轉／既有專案刷新；409 以 toast 顯示訊息。i18n 三語（`shell.js` dv3.importSb/dv3.sb*）。
- MCP 入口（盤點）：既有 `director_import_package`／`director_import_markdown`（reach_mcp/server.py:143-169）走 package 路徑；本 proposal-apply 路徑僅 REST＋UI——MCP 工具未加（待裁決）。

## 測試證據（紅燈先行；隔離 DB `reach_iam_test@127.0.0.1:55440`）

- 新增：`tests/test_skl01_chaoge_tools.py`（13 案：五級門禁邊界 2999/3000/12001/20001/50001、章節門禁、有效字元統計、max 不相加、0.1s 進位、轉場加總、>8s 告警、參數驗證）、`tests/test_skl01_storyboard_import.py`（14 案：雙格式解析、LOCK、資產對應去重、id pattern、schema 驗證、新專案/既有專案/expected_revision 409 零寫入/實體衝突 409 零寫入/history restore/dry_run/422/非成員 404/REST 路由）、`tests/test_skl01_skill_entry.py`（7 案：_skill_dirs 掃描、meta.json 欄位、frontmatter、繁中化抽查無殘留簡體、sc 版與三支參考檔、extras 形狀）。
- 矩陣：`test_authz_matrix.py` 補路由 body fixture（最小合法逐鏡塊；B/A 2xx 成功分支、C 403、D 404）與路由總數 pin 139→140（M3 17→18 條）。
- 全量：`python -W error -m unittest discover -s tests`（隔離 DB）→ **Ran 588 tests, OK (skipped=2)**。
- pytest 全量（同 DB）：`577 passed, 2 skipped, 16 subtests`；`-W error` 下 9 档 `PytestUnraisableExceptionWarning`（mcp_stdio×3、m2c_oauth×2、cli_optional×2、m1_rest dry_run×1、authz_matrix×1）——**HEAD 基線（main worktree、無本變更）同樣重現**，屬 anyio/檔案 finalizer GC 時序 flaky，非本變更引入。
- UI 實測（worktree dev server :35351，DIRECTOR_V3=true）：/director 列表與工作區按鈕 → 貼入 S3 逐鏡塊 → 預覽「角色 × 1 · 場景 × 1 · 分鏡 × 2」→ 套用 → 分鏡頁顯示兩鏡（`7/2`、`4/1`、LOCK 前綴、提示詞=畫面＋表演）、rev 1→2。修復過程中抓到 UI bug：dialog 外層 onOk 停用按鈕後預覽換手不恢復 → 已修（`okBtn.disabled = false`）。

## 待裁決

1. 分類掛 `短劇漫劇`（現行）或 `分鏡前期`。
2. `allow_implicit_invocation`（openai.yaml）REACH 無對應欄位——REACH skill 本就經設定隱式注入 director chat prompt；值保留於 meta.json 僅作來源註記。
3. 匯入收據記 `dp["import_receipts"]`，不建合成對話 turn（避免污染對話列表）；restore 走同套 history 快照（entity_history/entity_diff＋PUT 覆寫）。若 UI 需要「匯入歷史」操作區，另案。
4. MCP 未加 proposal 匯入工具（既有 `director_import_package` 為 package 路徑）；需要時得以 `import_storyboard` 直加。
5. 繁中化取 OpenCC `s2twp` 直轉＋少量影視用語補刀（橫式/直式）；「中视频→中影片」等直轄結果未逐一潤飾。