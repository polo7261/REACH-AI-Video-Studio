# REACH AI Video Studio — B1＋C1a Independent Code Review

日期：2026-11-29。結論：**CHANGES REQUESTED**。

## Executive Summary

目前不能合併為可依賴的 B1＋C1a，也不適合直接在此資料契約上接 D1。已確認存在 P1 的採用成果遺失、分鏡身份錯配、生成來源紀錄錯誤及安全驗證繞過。

核心問題是只有 Adopt／Bind 使用專案鎖，其他寫入者仍可用舊 plan 整份覆蓋；生成時未保存完整不可變快照；Workbench Save 可以改寫正式媒體與版本紀錄。測試全綠只涵蓋現有斷言，不能證明上述契約成立。

完整 unittest：**125 RUN = 89 PASS + 36 SKIP，0 FAIL、0 ERROR**。另有隔離 probe 與 browser 結果，見「測試結果」。未呼叫付費模型；未對正式 35350 發送 API 請求、重啟服務或修改正式專案。

## 審查基準與範圍

- 基準 HEAD：`76bce10`，分支 `feat/shot-versioning-adopt`；審查對象為未提交工作樹，而非獨立 B1 commit。
- 主規格：`docs/audit/canvas_adopt_writeback.md` 裁示定稿；`unified_data_architecture.md` 為較大階段藍圖。兩份有衝突時採用較具體的 B1＋C1a 裁示，並標記尚未一致的部分。
- 讀取核心 `store.py`、`app.py`、指定三份測試，追蹤 IAM、Canvas／Workbench Frontend、Generation Job、MCP store caller、啟動程式與相關回歸測試。
- 唯讀 code/security lane 與 architecture lane 分別檢查；本報告整合後由主審核對程式與隔離實驗。沒有修復、commit、stash、reset、checkout、merge、push 或素材刪除。
- 行號指本次工作樹；不是 HEAD 舊行號。

### 變更範圍與歸屬

缺少前一 Session 結束時的 patch／獨立 commit，不能精確還原逐行作者歸屬。以下「B1」指規格可對應的功能範圍，不代表可證明其全部來自同一次 Session。

| 類別 | 範圍 | 判斷依據與不確定性 |
|---|---|---|
| B1＋C1a 可辨識功能 | `store.py:31–95` 的鎖／遷移／rev；`app.py:1011,1069` 來源版本；`1470–1475` server 欄位；`1531–1534` divergence；`1563–1676` 版本／媒體／來源 helper；`1721–1725,1791–1798,1813–1819` generation identity；`1827–1904` Adopt/Bind；`2392–2422` shot 保留；`2558–2566` WB 版本；`2604–2693,2711–2721` identity/hash/sync | 與補充設計 §8 清單吻合。這些區域也可能包住先前功能，不能把整區每一行都認作純 B1 diff。 |
| B1 明確測試／設計範圍 | `tests/test_adopt.py`、`tests/test_shot_identity.py`；兩份指定設計文件；`test_director.py:157–160` 的 shot_id 排除 | 新檔未追蹤，沒有可比較的 Session 前版本；只可確認目前意圖及斷言。 |
| 先前 Session 已有修改的檔案 | `.gitignore`、`app.py`、`reach_video/comfy_presets.py`、`reach_video/config.py`、`static/app.css`、`static/shell.js`、`static/workbench.js`、`templates/api.html`、`templates/base.html`、`templates/plugin.html`、`templates/workbench.html`、`tests/test_workbench.py` | `.ctxk/handoff.md` 的 2026-11-28 機械現況已列出；該交接當時 12 檔、607 additions／159 deletions。只能證明檔案已髒，不能把今天整檔 diff 歸給先前 Session。WB 產圖功能亦已記載於交接。 |
| 先前 Session 已有 untracked 項目 | `.ctxk/`、`.scratch/`、`package*.json`、compute-pool skill、`static/plugin-logo.svg`、`tests/e2e_workbench.spec.js` | 同上；今天新增內容是否仍同一 Session 無法確定。 |
| 無法確認精確歸屬 | Director conversation/workbench 登錄／preview/跨專案流程、`_canvas_text_context`、Frontend 文案與版面；`static/api.js`、`static/canvas.js`、`static/director.js`、`templates/director.html`、`templates/skills.html`；其餘 audit 文件、screenshots、`test_canvas_run.py`、`test_wb_resync.py`、`test_director.py`（shot_id 斷言以外）、`e2e_director.spec.js` | HEAD diff 只能證明未提交；未取得逐 Session patch。列為整合風險／回歸背景，不宣稱是 B1 新增缺陷。 |

`app.py` 的 1023 行是 **956 additions + 67 deletions** 的累積 diff；不是 B1＋C1a 的獨立變更量。既有安全／並發弱點若直接影響新 Adopt 契約，仍需阻擋整合，但在 Finding 內區分其來源。

## 實際 Git 狀態

審查起始先執行使用者指定的六個 Git 查詢。無 staged diff。

```text
branch: feat/shot-versioning-adopt
76bce10 feat(workbench): title suggestion as Q&A comparison card
e840501 feat(workbench): attribution confirm, work naming, splitter UI
3f19562 ui(workbench): prominent project name, calmer spacing
5cc8b7a feat(studio): 專案總覽＋工作區重構、新專案 Modal、深連結
be8fda8 test: reach-video CLI, canvas, skill test suites

18 files changed, 2313 insertions(+), 538 deletions(-)
git diff --cached --stat: (empty)
```

完整 status／stat／untracked 清單附於文末。本次只新增此審查報告。報告寫入前後對 1166 個可讀 repository 檔案做 SHA-256 比較，既有檔案內容差異為 0；tracked diff stat 與起始完全一致，staged 仍為空。既有 compute-pool untracked symlink 於起始清單已存在，不算本次新增。

## P0 Findings

沒有確認到 P0；這不代表正式多人環境安全。

## P1 Findings

### F01 — P1：鎖未涵蓋所有寫入者，Adopt 可被舊快照覆蓋

- **位置／證據**：`store.py:76–79` 直接以呼叫端 `plan.rev + 1` 整份寫回，沒有鎖／CAS；`app.py:1528–1535` Canvas PUT 不讀 body.rev；`2483–2518` WB PUT 先讀後改、僅檢查 session.rev；`1692–1799` generation、`1806–1824` completion 均不持同一鎖。只有 `1838–1881` Adopt 與 `1892–1903` Bind 包住完整交易。
- **重現**：Canvas PUT 在 load 後暫停；另一請求 Adopt 成功並寫入版本；恢復 PUT 的 save。讀磁碟可見採用版本／active 消失。WB Save 或生成完成以相同排程亦成立。甚至無需同時執行：先讀 WB shots、再 Adopt、再帶舊 shots 儲存，因 Adopt 不 bump session.rev 且 F03 信任版本欄位，亦可回滾版本。
- **預期**：所有寫入者在同一有效交易範圍重新讀取、檢查正確層級 rev、修改、持久化；不能只保護 Adopt vs Adopt。
- **最小修復**：建立共用 per-project transaction helper，遷移所有現有 writer；長模型呼叫放鎖外，但完成時鎖內重讀，只更新相符 generation 的欄位。單把鎖加在 save_project 內不足以修復舊快照覆寫。跨 process 另需 file lock/CAS 或 transactional store。
- **歸屬**：多數無鎖 writer 既有；B1 新增 rev/鎖未完成與其整合，是新服務的阻擋條件。

### F02 — P1：依陣列 index 保留身份／版本，重排或插入會接錯資料

- **位置／證據**：`app.py:2405` 使用 `prev[i]`，`2407–2422` 對缺省欄位從該位置 carry；`store.py:62` 僅補 falsy ID，不驗唯一性；`app.py:1593–1598` `_find_shot` 只回傳第一個匹配。
- **重現**：既有 `[A(image=a, versions=gA), B(image=b, versions=gB)]`；PUT `[ {shot_id:B,prompt:B}, {shot_id:A,prompt:A} ]`，省略 server 欄位。隔離實測 B 得到 a/gA、A 得到 b/gB。插入無 ID 的新 shot 也會繼承舊位置 ID；複製完整 shot 可保留相同 ID；刪除後後續項目同樣錯位。
- **預期**：以穩定 ID 找舊資料；新 shot 由 server 建新 ID；重排不變版本歸屬；duplicate／invalid ID 拒絕或明確修復並報衝突。
- **最小修復**：server 依 shot_id 建 map，檢查本專案／session 的唯一性及格式；新增／複製走顯式新身份分支，禁用 index carry。遷移遇到既有 duplicate/invalid ID 時應提供診斷，不默默讓第一筆勝出。
- **歸屬**：B1 修改範圍。

### F03 — P1：Workbench PUT 可直接偽造／清除正式版本，繞過 Adopt

- **位置／證據**：`app.py:2407–2411` 優先信任 client 非空值；`2415–2422` 接受 image/video/audio、shot_id、全部 versions。空 list 不等於 None 或空字串，因此會覆蓋歷史；`2508–2509` 直接持久化清洗結果。
- **重現**：送 WB PUT `shots:[{shot_id:既有ID,prompt:'x',image:'forged.png',image_versions:[{asset_version_id:'av_fake',generation_id:'g_fake',file:'forged.png'}]}]`，即寫入未生成／未驗證正式版。改傳 `image_versions:[]` 可清空歷史，已隔離實測。舊分頁回傳舊版本陣列也會靜默抹掉新採用版本。
- **預期**：client 僅可編輯創作欄位；正式指標及 version/generation identity 由 server 管理。
- **最小修復**：依 ID 從 fresh server shot 保留全部 managed 欄位，忽略／拒絕 client versions/active；媒體採用只能經驗證服務。補真正 HTTP＋磁碟持久化的惡意與 stale payload 測試。
- **歸屬**：B1 擴充 `_wb_clean_shots` 的直接缺口。

### F04 — P1：sync 身份找不到時仍無條件按位置改寫，會重綁錯誤節點

- **位置／證據**：`app.py:2671–2674` 對全 Canvas 建 shot map，不限此次 source record；`2680–2683` 找不到 ID 就使用 record node_ids 位置，沒有驗證節點是否已有不同身份；`2659` 接著重寫 `_source_shot_id`，`shot_id` 卻不變。
- **重現**：A/B 已送 Canvas；在前面插入新 shot X，再重送。X 不在 map，因此落到 A 的 N1/N2，改其 prompt/source ID；正式 bind 仍指 A。也可刪掉節點後在該位置放不同綁定節點。相同 shot 的實驗副本若位於全域 map 後方，會被選為同步目標。
- **預期**：新增／孤立／舊資料身份不明時，明確略過或新增對應節點；不改已知屬於別鏡的節點，不把自訂副本當 canonical。
- **最小修復**：先限制 record 節點集合；只有可證明未遷移且對應未改動的 legacy node 才允許一次性 fallback；其餘標 orphan/conflict。對新增 shot 建新 pair，不覆用已綁定節點。
- **歸屬**：B1 identity-aware sync 邊界。

### F05 — P1：Adopt 以採用當下設定冒充生成快照

- **位置／證據**：`app.py:1712–1744` 實際 prompt 可能包含上游 text、實際 references 為最多四張；`1724–1725` ran 只存 provider/model/gid/time。`1867–1869` 採用卻優先取可變 `node.model`、`node.prompt`、`node.negative`、`node.params`。video job `1793–1796` 也未存完整 prompt/negative/params/references；完成時沒有補回。
- **重現**：以 A 設定生成（或隔離 fixture 建立 ran Model A/gA），Canvas PUT 改 Prompt B／Model B／params B，不重生後 Adopt。實測版本回傳 provider A + model B + prompt B + params B。上游文字和 reference assets 無法由此還原。`_clean_canvas:1460–1475` 亦未保留 negative 欄位。
- **預期**：版本 metadata 對應實際呼叫的 Prompt A／Model A、已解析參數、實際傳送 negative／reference assets、gid/jid，未知值標未知。
- **最小修復**：在模型呼叫前建不可變 generation snapshot，保存有效 prompt/model/params/negative（僅真正傳送者）、reference/version IDs；job/output 綁定此紀錄，Adopt 只引用 snapshot。禁止回退到目前 node 設定捏造歷史。
- **歸屬**：B1 新版本 metadata；原生成紀錄不足是既有背景。

### F06 — P1：舊 Generation Job 可覆蓋新成果及其來源

- **位置／證據**：`app.py:1798` 每次執行更新 node.job_id；`1809–1824` completion 僅按 node_id 寫回，不檢查 job_id/gid 是否仍為目前任務。`1820–1821` 舊失敗亦可改掉新成功狀態；`1870` 又把目前 node.job_id 當版本 source_job_id。
- **重現**：同節點先啟 J1 再 J2；先完成 J2，再完成 J1。節點 output/ran 回到 J1，但 job_id 仍可為 J2；Adopt 得到 J1 媒體＋J2 job identity。先成功 J2 再失敗 J1 則變 error。
- **預期**：只有目前 token 的 job 可以更新目前 output；舊成果可存歷史，但不能取代新結果。
- **最小修復**：鎖內重讀並比較 job_id＋generation_id，stale completion 僅記 job 結果；source_job_id 來自不可變 output snapshot。同步 generation 亦需相同完成 token 規則。
- **歸屬**：completion overwrite 既有；新版本來源追蹤會把錯誤進一步正式化。

### F07 — P1：媒體／成功狀態／generation provenance 驗證不足

- **位置／證據**：`app.py:1610–1620` `_media_scope_ok` 僅檔名 regex 與 URL 中 pid 比對，沒有 exists/is_file/resolve/content-type；`1852–1861` 不驗 node.kind／status／job success，缺 gid 時現場隨機生成；regex `1253` 也允許 `.`、`..`。
- **重現**：在隔離 store 建 `status:error`、`output.type:image,file:does-not-exist.mp4` 的節點，Adopt 實測 200 並設正式圖；本專案目錄中 symlink 指向外部亦沒有 resolve 拒絕。Workbench 任意 image 注入經 to-project（`2716–2719`）轉成 server output 後可到達此流程，毋須直接改 Canvas output。缺 gid 的舊縮圖連續採用會每次新增不同 generation。
- **預期**：只接受成功且可使用、實體存在於本專案媒體根內、類型一致、具有可信生成來源的產物。
- **最小修復**：canonical resolve＋根目錄包含檢查＋is_file＋媒體類型校驗，排除 dot/dotdot；核對 node kind/output type 與完成的 generation manifest。legacy 檔案走獨立穩定 import identity，不以隨機 gid 偽裝生成。
- **歸屬**：B1 新 Adopt validator；跨專案複製既有問題也需在此拒絕。

### F08 — P1：Adopt／Bind 實際未要求登入

- **位置／證據**：`reach_video/iam/http.py:127–130` 僅對 GEN_PATH_RE 的非 safe method 擋匿名；`24–37` 不含 adopt/bind/WB PUT；`app.py:1828–1904` 未補 `g.user` 檢查，`1563–1565` fallback 記為「訪客」。
- **重現**：在 db.configured=True、session_user=None 的隔離 IAM stub，以 `X-Requested-With:fetch` 匿名呼叫有效 project/node Adopt 或 Bind；gate 允許進入 handler。這個 header 只能滿足 CSRF 格式，不是身份認證。development 無 DB 更會在 gate:114 提前放行。
- **預期**：依補充設計，採用至少要求身分；專案 ACL 未完成另列已接受限制，不能以此免除登入。
- **最小修復**：新端點明確 require user，或擴充 authenticated mutation policy；補真實 IAM 整合測試。修正文檔「既有閘已擋未登入」的錯誤前提。
- **歸屬**：匿名可操作資料是既有 policy；新端點依賴不存在的登入閘是本次缺口。

### F09 — P1：以 file 表示 active 無法區分同檔不同 generation

- **位置／證據**：`app.py:1876` 僅 `shot[kind]=file`，沒有 active_version_id；`1623–1628` `_shot_image_version_ids` 取所有同 file 版本；`1657–1663` source_updated 只要任一同 file 版本符合就回 False。
- **重現**：同 same.png 分別採用 gA、gB（現有測試允許兩筆）；正式版本無法指出最後採用哪個 identity。實測 source helper 回 `[av_A,av_B]`，即使最後採用 gB，使用 gA 的影片仍顯示未更新。
- **預期**：檔名可相同但版本不同；active、I2V 來源與 source_updated 必須能唯一解析。
- **最小修復**：新增明確 `active_*_version_id`，保留 image/video/audio 為相容 file alias；採用兩者一起更新，來源只記唯一的實際 active identity。
- **歸屬**：B1 資料模型；不是 source_updated 尚無 UI 接線的問題。

### F10 — P1：影片來源紀錄含未實際使用的圖片

- **位置／證據**：`app.py:1778` I2V 只傳 `images[0]`；`1631–1643` `_canvas_video_sources` 收集所有上游 image gid；`1792` 不管 mode 是 i2v 或 t2v 都保存它們，並優先信 ran 而非 output generation。
- **重現**：兩張上游圖 g1/g2 接影片，I2V 真正首幀為 first.png/g1，實測 source helper 回 `[g1,g2]`。若正式採用 g2，source_updated 可錯判一致；t2v 有 image edge 時根本沒傳首幀仍記有來源圖。
- **預期**：只記實際傳給 provider 的圖及版本；T2V 不記未使用的 I2V 首幀。
- **最小修復**：在解析有效 provider request 時同步產生 source snapshot，與真正 first_frame 一起決定，校驗 output identity，禁止事後從整張 mutable graph 推測。
- **歸屬**：B1 新 source helper。

### F11 — P1：欄位各自保護仍會混用相依 Prompt／Model／Params

- **位置／證據**：`app.py:1666–1676` 僅逐欄累積 divergence；`2652–2660` 未分歧欄位逐一更新，沒有相依群組／來源衝突檢查，且直接推進 `_source_rev`。
- **重現**：Canvas 只改 prompt，`_diverged_fields=['prompt']`；Workbench 改 model A→B 與 ratio 1:1→16:9，重送。隔離實測留下 Canvas draft prompt，但自動套 Model B 和新 params，沒有任何衝突提示／保留待同步狀態。
- **預期**：設計要求相依 Prompt/Model/Params 不安全混合時停止自動同步並保留雙方來源；未修改且獨立的欄位才可同步。
- **最小修復**：定義 generation-config 相依群組，群組有 divergence 且來源更新時保留群組、回傳 conflict/source snapshot；不要把 `_source_rev` 更新成已同步成功。UI 提示可留 D1，但後端需先提供正確契約。
- **歸屬**：B1 divergence 邏輯。

## P2 Findings

### F12 — P2：歷史版本沒有可用的重新採用 API

- **位置／證據**：`app.py:1848–1876` 只讀目前 node.output/generation，未讀 body.asset_version_id；`tests/test_adopt.py:160–165` 為回復測試直接把磁碟上的 node output/ran 改回舊版。
- **重現**：依序採用 A、B，保留 node output B，呼叫 Adopt 帶 A 的 asset_version_id；實測 HTTP 200 但 active 仍為 b.png。正常 Canvas PUT 又禁止 client 改 output，故測試使用的是一般 client 不可用的旁門。
- **預期**：給既有 version ID 可明確切回歷史，不需要竄改節點生成紀錄。
- **最小修復**：支援明確 version ID restore，鎖內驗證該 shot/kind 的既有版本及媒體；或獨立 revert service。補只透過公開 API 的 A→B→A 測試。
- **歸屬**：B1＋C1a 未完成的服務能力；歷史 UI 留 D1 合理，服務不可只靠 fixture。

### F13 — P2：舊正式圖未回填穩定版本，採用後舊 active 無法回復

- **位置／證據**：`store.py:49–50,69–71` 明確建立空 versions、不記既有 image；`app.py:2716–2719` 將舊圖帶入 Canvas 亦無 gid；`1861` 每次採用缺 gid 都產新值。
- **重現**：舊 shot.image=old.png 首次 load 後 versions=[]；採用新圖，歷史只有新圖，old.png 檔案還在但失去版本路由；對舊 Canvas 縮圖連續採用產生重複版本。現有 migration 測試 `test_shot_identity.py:65–66` 反而鎖定不 backfill 的行為。
- **預期**：保留舊素材並給穩定 legacy asset identity；無法得知的模型 metadata 可空白，不能因此完全不建版本。
- **最小修復**：在首次遷移／首次取代舊 active 前建立 deterministic legacy version，標來源 unknown/legacy，不可捏造 generation metadata；移轉舊節點時引用該 identity。
- **歸屬**：B1 遷移取捨與設計「舊圖可穩定還原」不一致。

## 測試結果

### unittest

執行核心命令（僅以環境變數強制關閉正式 IAM DB 並禁止 pycache）：

```sh
PYTHONDONTWRITEBYTECODE=1 TEST_DATABASE_URL='' DATABASE_URL='' APP_ENV=development \
  .venv/bin/python -m unittest discover -s tests -p 'test_*.py'
```

| 執行 | 結果 |
|---|---|
| sandbox 首輪 | Ran 94，58 PASS、36 SKIP，另 3 個 setUpClass ERROR：CanvasCliTest/CliTest/HardeningTest 綁 127.0.0.1:0 被拒 `PermissionError: Operation not permitted`，非功能斷言失敗 |
| 經工具核准後同命令重跑 | Ran 125 in 3.370s；**89 PASS、36 SKIP、0 FAIL／ERROR** |
| 指定新測試數量 | adopt 12、shot_identity 3、director 10，皆在上述結果中 |

資料隔離：Flask 測試 patch store PROJECTS/MEDIA/JOBS 至 tempfile；CLI 測試使用 127.0.0.1 ephemeral mock server，不連正式 35350。未設定或使用正式 TEST_DATABASE_URL。tests/test_workbench.py 原 setUp 僅 patch PROJECTS/MEDIA，本套用到的分支沒有 job 寫入；adopt/canvas-run 測試有額外 patch JOBS。

36 SKIP 都是 `tests/test_iam.py:11` class-level `skipUnless(TEST_DATABASE_URL)`，理由 `TEST_DATABASE_URL 未設定`。與 `git show HEAD:tests/test_iam.py` 相同，該檔沒有未提交 diff，未新增／擴大 skip。

### 測試有效性

- adopt 的 `test_version_history_persists` 和多數版本斷言會重新 load 真正臨時 JSON，並非只檢查 mock return；確實驗證一部分磁碟持久化。
- 但 `_gen`（`test_adopt.py:85–91`）直接寫 output/ran，沒有建立對應媒體檔，也未走真正 generation snapshot；因此「不存在檔案照樣成功採用」被測試當作正常。
- `test_concurrent_adopt_409:200–209` 是依序兩次 POST，同 rev 的 OCC 測試，沒有並行 barrier，更未涵蓋其他 writer。
- history 測試直接修改 server generation 記錄；I2V 測試 mock provider，僅驗回傳 job 中的 ID，不足以證明真正首幀內容／多上游選擇正確。
- `test_director.py:157–160` 的目前斷言只排除 shot_id，其餘完整 shot dict、順序及 script 仍比較；沒有排除版本陣列或其他欄位、沒有新增 skip。但此檔全檔 untracked，缺少先前 Session 版本，**不能證明其歷史修改只有這幾行**。

### 額外隔離 probe

以 `PYTHONDONTWRITEBYTECODE=1`、temp store／純函式執行，沒有修改 repository tests：

| Probe | 實測 |
|---|---|
| 8 threads／24 次舊專案首次 load | 唯一 shot_id 數=1；再 load JSON bytes 相同；Studio shots 保持原樣 |
| 重排僅送 shot_id/prompt | B 得 A 的 image/version，A 得 B 的 image/version |
| 傳空 image_versions | 歷史變成 [] |
| divergence 僅 prompt | prompt 保留 draft、model/params 卻更新來源值 |
| Canvas PUT output/gid 注入 | `_clean_canvas` 忽略 client output/ran/shot_id，維持 server 值；直接注入這條路有保護 |
| error 節點＋不存在 .mp4 採用為 image | 200，正式 image 設為該不存在檔名 |
| ran Model A、目前節點 Model B/Prompt B | 版本寫入 Model B/Prompt B，provider 仍為 A |
| body 帶歷史 asset_version_id | 200，仍採用目前 B，沒有恢復 A |
| 同 file 兩 generation | active image helper 回傳兩個版本；使用舊 generation 的影片 source_updated=False |
| 兩上游圖 I2V | 實際首幀 first.png，記錄卻是兩張 gid |

雙軌獨立 probe 另確認：真實 temp JSON 的 stale writer 保存後 `ADOPT.png` 消失且 rev 仍為 2；production IAM stub（configured=True、session_user=None）匿名 Adopt／Bind 均 200；J2 先完成再 J1 完成，磁碟 output 成為 old.mp4/gOld；WB PUT 注入 image/versions/forged shot ID 後，to-project 與 Adopt 都能 200；無 gid 節點連續採用新增兩個不同 gid。以上為動態證據；symlink 逃逸未另動測，只依缺少 resolve containment 的程式證據判定。

### 隔離 Workbench Browser E2E

**4 PASS／0 FAIL／0 SKIP**，實際 Chromium 操作：

1. 深連結載入指定 session。
2. 編輯劇本後重新讀取獨立 JSON，確認內容已保存。
3. 送入 Canvas 建立五節點、重送仍為五節點。
4. 假圖片 Provider 生成後，active image 與版本紀錄持久化。

在臨時 source/template/static 副本執行；未複製正式 `.env`／`data`，所有 Store 指向 temp；Port `56205`，測後已停止測試 server。使用假 cookie admin 帳號、mock IAM、base64 假圖片模型，其他付費 provider 禁止；停用 Comfy 偵測，Python requests 外連全部封鎖。啟動所需 Port 初輪遭 sandbox 拒絕，依工具核准後執行。

證據目錄：`/var/folders/wm/4nxkfmc16k7dvggn1dhg4bsc0000gn/T/reach_review_e2e_914gdicm`，包含 `server.log`、`fixture.json`、`browser.js` 與測試 JSON。此為自訂四項 smoke，**不是原完整 22 項 Workbench 驗收**，不涵蓋真實 IAM／ACL、Adopt UI 或多 process。原完整 spec：**NOT RUN**；沒有把 stub 身分驗證計為登入安全通過。

## 未驗證項目

- 真正 PostgreSQL IAM、登入 session、Project ACL、跨帳號隔離：未跑；IAM stub 不代表真實驗證。
- 真實圖片／影片／音訊模型、下載及扣款：未跑；全部禁止付費呼叫。
- 完整原版 Workbench／Director E2E、D1 Adopt UI：未宣稱通過；目前 Frontend 沒有完整 Adopt／版本歷史接線。
- 多 process、機器重啟／斷電、網路檔案系統、磁碟滿／寫入中斷：未執行破壞性或正式環境測試。
- 實際正式 server 的完整 process／worker topology 未證實；僅唯讀 lsof 確認 35350 有 Python listener PID 66359，ps 顯示 PPID 1。未以正式 API 讀取任何 project，避免 load_project 惰性遷移造成正式資料寫入。
- 缺少 B1 前乾淨 patch、原版 user data fixture，不能證明所有工作樹修改歸屬或逐版本 rollback 無損。

## 已接受限制

- B1＋C1a 使用 shot-local versions，不建立全域 assets registry；Studio `plan.shots[]` 暫不納入 Adopt。
- Project ACL 尚未實作是已揭露限制；**只可視為受信任單機用途，不能宣稱正式多人協作安全**。F08 的缺登入不是 ACL 限制可涵蓋的內容。
- RLock 僅 process 內有效。`start.command` 最後 exec `.venv/bin/python app.py`；`app.py:3090–3098` 為一個 Waitress process、`threads=8`，不是 8 個 process workers。非同步 `_local_wan_worker` 與 API poll 仍可能與請求競爭。
- 同一 process、同一 store module、相同合法 pid 的 project_lock 會取得同一 RLock（有 `_LOCKS_GUARD`）；問題是多數 writer 不用它。多個 app process／獨立 MCP process 沒有共享 RLock；`.tmp` 名亦固定，跨 process 並寫除了 lost update 還有 rename 競爭。
- `source_updated` 尚未 API/UI 接線是已揭露後續工作；本報告只指出其推導資料／函式錯誤，沒有把 UI 視為已完成或新增 UI 缺陷。
- Canvas I2V 維持自由上游圖，沒有強制改用正式圖；沒有上游時的明確選圖 UI 留 D1。現況 `1771–1774` 會自動轉 T2V，D1 接線前需明示此語意。

## 資料相容性

- 遷移只針對 workbench sessions，保留原 shot 內容、新增欄位；隔離首次 load 穩定且第二次不重寫，單 process 並行首次 load 能取得同一 ID。Studio shots 不因遷移新增身份或重建。
- 舊 active file 保留，但未轉穩定版本；不滿足歷史回復與唯一 active 契約（F09/F13）。duplicate／非字串 truthy ID／錯型 versions 不會被遷移檢查，可能造成 first-match 或後續 500。
- 缺 versions 的一般舊專案可載入；已存在但型別錯誤的 versions／workbench.sessions 不在目前遷移容錯能力內。
- 保留 image/video/audio 字串及 schema、不搬檔，舊版 reader 一般仍能讀；但 **舊版 writer 不知道新版本欄位**。HEAD 的 `_wb_clean_shots` 只保留原創作欄位，rollback 後一次 WB save 即可丟掉 shot_id/video/audio/versions，因此不可宣稱雙向無損／可隨意回滾。
- 圖片 Adopt 只改 image/versions/status，不刪既有 video；音訊只動 shot-local audio，不碰全域旁白／配樂。Adopt 不改 script、不搬媒體、不呼叫 providers，這些局部設計符合規格。
- WB 直接產圖成功後更新 image（`2566`），失敗在保存前返回，舊 active 保留。Canvas 生成只改 node，不自動改正式 shot。WB 再產圖的 `adopted_at` 卻只對首次圖設值（`2562`），之後雖更新 active 仍未標 adopted；補充設計「append candidate + 更新 active」與 Unified「之後只候選」本身不一致，D1 前應明確定稿狀態契約，不能把二者宣稱同時滿足。
- Workbench 沒有直接 I2V route；`api_shot_video` 操作 Studio `plan.shots[]`，不是工作台 session shot。`test_adopt.py:286–305` 測的是 Studio，不是 Workbench I2V。`_wb_plan_shots:2598` 轉換建立 Studio shot 時也把 image 設 None，並未帶工作台正式圖版本。Workbench I2V 應列未實作，不以這份測試冒充已驗證。

## 安全性

| 邊界 | 實際結論 |
|---|---|
| 專案／node／shot 存在性 | Adopt 有檢查；非法 pid 在進入 handler try 前先交 project_lock `_safe`，可能 ValueError→500，應統一 4xx |
| kind/type | 僅驗 output.type==body.kind；未驗 node.kind／成功 job／媒體檔實體類型 |
| 一般 `../` 或帶 slash 的絕對 file | 檔名 regex 拒絕；但 dot/dotdot、symlink、任意 URL／實體媒體來源驗證不足 |
| 跨專案 URL | URL 中匹配 `/media/<不同pid>/` 會拒絕；並非完整 URL canonicalization／ownership 證明；缺本專案實體檔仍通過 |
| Canvas PUT client output/ran | 有 server preserve 保護；但可改 kind、可重複 node id，且 WB PUT 可繞過（F03/F07） |
| generation_id | Canvas PUT 不可直接指定；WB versions 可偽造；legacy missing gid 採用現場造新 ID，未驗可信 manifest |
| 登入／ACL | 非生成 mutation 可匿名；沒有 per-project ACL；不可用 pid 難猜當授權 |

## Merge Readiness

**CHANGES REQUESTED**。F01–F11 的 P1 必須先修復並補對應 regression；尤其要測真實公開 API＋磁碟結果，而非先手動改 store 再證明 mock payload 自洽。

最低重新審查門檻：統一 writer 交易、身份唯一與 ID carry、禁止 WB managed 欄位注入、不可變 generation snapshot、stale-job guard、媒體實體／來源／登入檢查，以及 active version 與實際 I2V 首幀的一致性。補齊歷史 restore API／legacy 版本後再驗 A→B→A、不同 generation 同檔、重排／插入／複製／刪除與完整並發矩陣。

## D1 Readiness

目前服務契約尚未穩定：Frontend 無唯一 active version、無真正歷史 restore、無可靠快照／來源版本，且 WB Save 可抹歷史；不建議開始依賴它的正式採用與版本 UI。可以維持唯讀 UI 規劃，但 D1 驗收須等上述契約修復。

code/security 結論與 architecture blocking concerns 均要求修改；最終結論：**CHANGES REQUESTED**。

## 附錄 A：全部 save_project 呼叫路徑與 OCC 矩陣

靜態 AST／rg 全 repository 查詢（非 tests）。巢狀 done 只計一次；`store.load_project` migration 雖不呼叫 save_project，仍會直接 `_atomic_write`，另列。

| 檔案／函式 | save 行號 | 鎖／revision |
|---|---|---|
| app api_project_models | 363 | 無 project transaction |
| api_project_voices_put / api_audio_plan | 459 / 556 | 無 |
| api_project_create | 595 | 新專案首次寫入，無 |
| api_shot_update | 633 | 無 |
| api_character_add / approve / regenerate | 684 / 697 / 723 | 無 |
| api_script_expand / api_project_script | 783 / 834 | 無 |
| api_shot_image | 933 | 無；模型期間持舊 plan |
| _local_wan_worker | 966 | 無；background thread |
| api_shot_video | 1017,1074 | 無 |
| api_job_status | 1136 | 無；Studio job completion |
| api_project_tts / narration | 1169 / 1181 | 無 |
| api_canvas_put | 1535 | 無；不檢 project rev |
| api_canvas_run（含 done） | 1705,1709,1726,1786,1799 | 無 |
| _canvas_job_finish | 1824 | 無；也無 stale-job check |
| api_canvas_adopt | 1881 | 同一 RLock 範圍 load/check/mutate/save；只有整數 body.rev 才檢查，缺值／錯型放行 |
| api_canvas_bind | 1903 | 同一 RLock；無 body rev check |
| api_director_create / conv_patch / conv_delete | 2087 / 2121 / 2138 | 無 |
| api_director_chat / to_workbench | 2202 / 2253 | 無 |
| api_wb_create / put / shot_image | 2462 / 2518 / 2570 | 無；put 僅 session.rev 且 check 不原子 |
| api_wb_to_project | 2855,2860,2865,2877,2884,2916,2919 | 無；含跨 project 多次獨立保存 |
| api_wb_delete / chat | 2931 / 3016 | 無 |
| reach_mcp.py tool_create_project | 63 | 新專案首次保存；獨立 process 不共享 server RLock |
| store.load_project migration | store.py:93（直接 atomic write） | 同 process 鎖內重讀後遷移；不增 rev，不保護其他無鎖 writer |

| 並發組合 | 目前判斷／可重現排程 |
|---|---|
| Adopt vs Adopt | 同 process 且雙方帶同整數 rev：序列化，第二筆 409；缺 rev 不保證衝突回應。跨 process 不成立 |
| Adopt vs Canvas PUT | PUT load→Adopt save→PUT save：採用／versions 遺失 |
| Adopt vs Workbench Save | WB load→Adopt save→WB save：遺失；此外舊 WB payload 可在後續無競爭請求中抹版本 |
| Adopt vs Generation Job Completion | completion load→Adopt save→completion save：遺失；running generation 持舊 plan 更危險 |
| Adopt vs Migration | 兩者自身在同 process 共用 RLock，遷移鎖內重讀，不互相覆寫；但無鎖 writer／跨 process 不受保護 |
| Canvas PUT vs Workbench Save | 雙方 load 同 rev，各改不同區塊，各 save 整份；後寫覆蓋先寫，甚至 plan.rev 一樣 |

增 rev 本身不等於 OCC；以舊 plan 計算可能兩次寫出相同 rev。`_atomic_write` 的 os.replace 只保證讀者不見半份 JSON，不提供 read-modify-write 原子性。


## 附錄 B：Git 查詢原始清單

### git status --short

```text
 M .gitignore
 M app.py
 M reach_video/comfy_presets.py
 M reach_video/config.py
 M reach_video/store.py
 M static/api.js
 M static/app.css
 M static/canvas.js
 M static/director.js
 M static/shell.js
 M static/workbench.js
 M templates/api.html
 M templates/base.html
 M templates/director.html
 M templates/plugin.html
 M templates/skills.html
 M templates/workbench.html
 M tests/test_workbench.py
?? .ctxk/
?? .scratch/
?? docs/audit/
?? package-lock.json
?? package.json
?? "skill/\345\260\210\346\245\255\345\275\261\350\246\226/reach-compute-pool"
?? skills/compute-pool/
?? static/plugin-logo.svg
?? tests/e2e_director.spec.js
?? tests/e2e_workbench.spec.js
?? tests/test_adopt.py
?? tests/test_canvas_run.py
?? tests/test_director.py
?? tests/test_shot_identity.py
?? tests/test_wb_resync.py
```

### git diff --stat

```text
 .gitignore                   |    6 +
 app.py                       | 1023 +++++++++++++++++++++++++++++++++++++++---
 reach_video/comfy_presets.py |   26 ++
 reach_video/config.py        |    2 +-
 reach_video/store.py         |   62 ++-
 static/api.js                |    6 +-
 static/app.css               |  344 +++++++++-----
 static/canvas.js             |    2 +-
 static/director.js           |  371 +++++++--------
 static/shell.js              |    6 +
 static/workbench.js          |  640 ++++++++++++++++++++++----
 templates/api.html           |   37 +-
 templates/base.html          |    3 +-
 templates/director.html      |   35 +-
 templates/plugin.html        |    3 +-
 templates/skills.html        |    6 +-
 templates/workbench.html     |   94 +++-
 tests/test_workbench.py      |  185 +++++++-
 18 files changed, 2313 insertions(+), 538 deletions(-)
```

### git ls-files --others --exclude-standard（排除本報告）

```text
.ctxk/handoff.md
.scratch/shot_canvas.js
.scratch/unslop-shots/after-desktop-dark-shots.jpg
.scratch/unslop-shots/after-desktop-light-script.jpg
.scratch/unslop-shots/after-desktop-light-shots.jpg
.scratch/unslop-shots/before-desktop-light-shots.jpg
.scratch/verify_draft_chip.js
.scratch/workbench-after/ai-focus.jpg
.scratch/workbench-after/doc-focus.jpg
.scratch/workbench-after/dual.jpg
docs/audit/canvas_adopt_writeback.md
docs/audit/director_workflow_review.md
docs/audit/director_workflow_test.md
docs/audit/rea_workbench_analysis.md
docs/audit/screenshots/canvas_red_umbrella_grid.png
docs/audit/screenshots/director_after_conversations.png
docs/audit/screenshots/director_after_mobile.png
docs/audit/screenshots/director_after_summary_card.png
docs/audit/unified_data_architecture.md
docs/audit/workbench_project_canvas_review.md
docs/audit/workbench_project_canvas_test.md
package-lock.json
package.json
"skill/\345\260\210\346\245\255\345\275\261\350\246\226/reach-compute-pool"
skills/compute-pool/SKILL.md
skills/compute-pool/meta.json
skills/compute-pool/references/pool-playbook.md
skills/compute-pool/references/troubleshooting.md
skills/compute-pool/scripts/make_cell.py
skills/compute-pool/scripts/payloads/comfy_deploy_cell.py
skills/compute-pool/scripts/payloads/comfy_fix.py
skills/compute-pool/scripts/payloads/comfy_fix_line.txt
skills/compute-pool/scripts/payloads/comfy_launch.py
skills/compute-pool/scripts/payloads/wan_pull.py
skills/compute-pool/scripts/reach_wire.sh
static/plugin-logo.svg
tests/e2e_director.spec.js
tests/e2e_workbench.spec.js
tests/test_adopt.py
tests/test_canvas_run.py
tests/test_director.py
tests/test_shot_identity.py
tests/test_wb_resync.py
```
