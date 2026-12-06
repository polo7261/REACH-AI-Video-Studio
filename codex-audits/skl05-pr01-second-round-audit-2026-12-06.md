# SKL-05-R01 第二輪獨立工程稽核

日期：2026-12-06（Asia/Taipei）  
審查對象：固定 commit `c493489d4d186e3d01cee223b1925438232a9971`，tree `ec5110166e322476e94a73acb7e59ad11bdec694`  
裁決：**不予驗收；PRECONDITION_MERGE_GATE 維持關閉。**

## 1. 固定範圍與完整性

- Base `a1fb1545fb7edfd83fd6f91b02710aa0d56529ad`；Rejected `4d003af163dec4da9d864f5449edb8cd445d8c99`，tree `9d9740001fcbc7f31ea6500b1a7446c362740ce2`；Fixed commit/tree 均與指定值一致。Base → Rejected → Fixed 祖先關係成立。
- Base → Fixed 共 7 個提交：Rejected 的 1 個提交加 6 個 R01 修復提交。逐提交檢視 57 個檔案版本，最終 31 個變更路徑與 `source/change_manifest.json` 一致；未見 `app.py`、`reach_video/`、`templates/`、`static/`、`skill/` 越權變更。高辨識度憑證格式掃描無命中；此掃描不能證明不存在任何敏感敘述。
- 原始稽核 `SHA256SUMS.txt` 兩檔均符合：報告 `deb6373cdd5f57aa9c8750552396aae58a5d42a0d0a6e3c0a197138ec735acb7`，297 筆 Manifest `6b63f5055b301c65098d28bbda9142310181be325cadc18fb58724da25c6bc68`。
- 直接讀取 Fixed Git Tree/Blob 逐一比對原始 Manifest：297 個唯一 Skill ID、297 個唯一路徑、297 個 SHA256 全吻合；全部 `skill/` 1,575 個 tree entry 在 Base 與 Fixed 完全相同，tree 同為 `ba297a9aad88a1175cb1b9290d06c351974e5b91`。見 `skill_integrity_result.json`。
- **範圍提醒**：審查期間 `fix/skl05-r01-root-cause` 的 HEAD 多次前進；一次觀測到 `83c42bd` 與未提交變更，最後一次探測為 `1c61fd125023c140117eb95e59d1a928db494745`、工作樹乾淨。這些即時狀態與固定候選不同。本報告只對指定 commit/tree 裁決；不得以後續 HEAD 冒充本次審查對象。見 `git_scope_result.json`。

## 2. F1–F6 判定

### F1 關係來源與處置：未通過

- 固定資料的 32 條 `edges` 均可逐字回指有效 Skill 行，型別計數為 14 `sequential`、10 `delegates_to`、6 `prerequisite`、2 `alternative`。但逐字存在只證明引用有效，不證明關係語意。
- 對原 63 條建立 `relation_disposition_63.csv`：24 同型保留、6 同方向改型、3 反向、3 轉衝突裁定、24 有 `not_alternative` pair 理由、2 用 `not_alternative` 理由處理原 `sequential`（理由不對題）、1 完全未對應。未妥善處置的是舊 #3 `write → storyboard`、#5 `image-prompts → video-prompts`、#40 `image-prompts → write`。固定候選自身未交付逐條 63-row 對照表。
- 同一方向的 4 組 pair 同時列兩種型別：`develop → write`（`delegates_to` + `sequential`）、`novel-analyze → develop`（`prerequisite` + `sequential`）、`produce → edit`（同上）、`video-prompts → produce`（同上）。`SKL05_R01_RELATION_SEMANTICS.md:51–53` 明定首組是轉交而非 sequential，與正式資料衝突。
- 語意規則書 `:59,61–62,68–69` 與正式資料亦互斥：兩組被規則書判為 `alternative` 的近鄰在決策檔被列 `not_alternative`；一組被判為 `composable` 卻未建邊；規則書對男頻/女頻 `alternative` 要求兩端對稱證據，正式邊僅引用男頻單側原文。兩條正式 `alternative` 均無雙側契約與適用條件證據。

### F2 統計與文件邊界：數值通過，敘述未通過

- 從正式 `source/review_decisions.json` 重算：297 Skill；execution 65 atomic／174 workflow／3 router／55 unknown；media 220 no／27 partial／48 unknown／2 yes；status 296 needs_review／1 unknown；32 關係及各型別；副作用 present 分別 gpu 3／paid 23／unknown 60；IO present read 67／write 76／external_api 12／project_state 1；48 media unknown 中 18 非 atomic。這些數字與 `generated/registry_stats.json` 一致。
- `README.md:33–40` 已標明舊 `skill_*` JSON 與舊報告 SUPERSEDED；正式統計讀 `generated/registry_stats.json`。但生成報告 `generated/SKL05_PRECONDITION_12_REPORT.md:44` 斷言 media unknown Skill 仍有 `side_effects.unknown` 旗標；實際 48 筆只有 8 筆為 present、40 筆為 absent。生成文字與資料不符。
- `SKL05_R01_ROOT_CAUSE_REPORT.md:139` 寫「27 項檢查」，`:20` 及驗證證據寫 29 項；`SKL05_R01_VALIDATION_EVIDENCE.md:132` 的重建輸出又寫 verified 19，與正式 0 不符。文件需標明這些輸出所屬版本或更正，避免過期結果被當現況。

### F3 媒體與副作用契約：未通過

- 分離通道已建立，`media_capability=no` 中有 93 筆至少一項 IO `present`、63 筆至少一項 side effect `present`，沒有把 no 全部當成零副作用。297 筆目前皆 `blocked_unverified`，未直接自動放行。
- `skill/通用技能/canghe-seedance-video/SKILL.md:3,26–30,43–61` 明確呼叫 `scripts/generate_video.py` 生成及下載影片，`:79–101` 要求 API Key；正式決策卻標 `media_capability=no`、`io.external_api=present`、`side_effects.unknown=present`。媒體分類本身錯誤，必須修訂，不可僅靠執行閘門掩蓋。
- 48 media unknown 中 40 筆 `side_effects.unknown=absent`。目前因 media unknown 與未 verified 仍封鎖，但資料與報告的風險敘述不一致；18 筆非 atomic 及外部程序、服務啟動、付費 API 類應逐項列證據與未決事項。

### F4 Router、觸發與狀態語意：未通過

- 原 12 router → 3：保留 `short-drama`、`script-writing-studio`、`cinematic-travel-vlog-maker`；其餘 9 改為 workflow。三者原文確有路由職責，其中 `short-drama` 同時有專案初始化／Dashboard 等 IO。全部維持 `needs_review`；verified 為 0，這是審慎狀態，並非語意正確的證據。
- 三個 router 的 `execution_type_reason` 一律稱「且只交付提示詞」，與 `short-drama` 的專案/服務職責及 `script-writing-studio` 的劇本、資產庫等交付不符。分類理由需按實際職責分寫。
- `ai-song-composer` 的 `positive_triggers[0]` 引用 `SKILL.md:68` 的「耳語→咆哮→耳語」風格範例，非使用者啟用條件；`negative_triggers[0]` 引用 `:228` 的平臺 UI 操作限制，非整支 Skill 的負向觸發。`short-drama` 的負向觸發引用 Dashboard 局部限制（`:115`），不能推為整支 Skill 不適用。需區分觸發、範例、輸出規則與限制作用域。

### F5 六條 prerequisite：未通過

- 六條均有可回指引文，但缺條件作用域，不能作全域硬前提。`produce → review` 來源明說「如需品質複核」；`produce → edit` 僅特定音樂混音情境；`video-prompts → produce` 僅 PLAN 槽位缺真檔情境；三條 `novel-analyze → develop/write/assets` 只在小說改編資料流成立。`short-drama/SKILL.md:37–38` 明准依既有成果直接進入後續階段，禁止補造名義上游。
- `dongtai-man-*` 各支依原始劇本等輸入運作；是否存在跨 Skill 硬依賴仍缺足夠證據，需明列為待覆核，不能聲稱主鏈完整。

### F6 29 項驗證規則：結構控制部分有效，完整性未通過

- 固定 commit 的隔離控制組 `tools/skl05_validate_data.py --base a1fb154 --candidate c493489` 實際 exit 0，29/29 PASS。可偵測已提交越權變更及非法關係型別。29 項並不等同完整語意驗證。
- 獨立污染證明 ID/路徑綁定缺口：在隔離 clone 中把 `short-drama.positive_triggers[0]` 改為 `script-writing-studio/SKILL.md:2` 真實引文，重建衍生資料後 commit；驗證器仍 exit 0、29/29 PASS。`skl05_validate_data.py:327–349` 的 `sid_hint` 未使用；`skl05_build_registry.py:484–491` 不檢查 trigger 證據。見 `id_path_probe_result.json`。
- `check_schema`（驗證器 `:280–305`）僅組出精簡的 capability payload，沒有把正式 `review_decisions.json`、trigger、relationship、conflict 全物件逐一送入完整 Schema。Builder 補部分檢查，但不能宣稱完整 Schema 覆蓋。
- 獨立 unknown→verified 注入時驗證器 exit 1，原因是媒體證據、人工審查與 gate；`[state] 狀態轉換合法` **沒有失敗**。該狀態規則 `:403–423` 沒有直接拒絕 verified 且 media/exec unknown；第 14 個開發者測試期望的錯誤原因與實測需重新對照。

## 3. 隔離負向測試

- 先在固定 commit 的完整隔離 clone 驗證無污染控制組：exit 0、29/29 PASS。另獨立建立三個案例，每案污染前控制組皆 29/29 PASS：真實 commit 的 `app.py` 越權變更 exit 1，命中 `[scope]` 禁區及 manifest；unknown→verified exit 1，命中 `[state]` 審查證據與 `[gate]`，但未命中「狀態轉換合法」；非法關係型別 `supersedes` exit 1，命中 `[relations] edges[0].type 合法`。見 `independent_case_results.json`。
- 開發者測試 harness 的無污染 fixture **本身不能 PASS**：用其 `copy_project` + `init_repo` 建立未污染副本後，驗證器 exit 1、23/25，原因是 `base→candidate` 無 Git 變更，且其副本 `skill/` tree 與抽取紀錄不同。見 `harness_control_result.json`。因此 20 個案例即使逐案命中特定 FAIL，也不能以該 fixture 證明「污染造成拒絕」。
- 在固定 commit 隔離 clone 重跑開發者 20 項 harness，程式回報 20/20、各案 exit 1。但 helper `expect_fail`（`tools/skl05_negative_tests.py:126–141`）對整份 stdout 搜尋 regex，沒有限定 `FAIL` 行；因此 `PASS [state] ...` 或 `PASS [stats] ...` 也可算「命中」。另存本次 `negative_test_results_rerun.json`。
- 獨立截取第 14、18、20 案完整驗證器輸出：第 14/20 案的 `matched="[state] 狀態轉換合法"` 實際來自 **PASS 行**，雖另有審查證據或 gate 失敗；第 18 案的 `matched="[stats] registry 與 generated/ 一致"` 也來自 **PASS 行**，因 helper 在驗證前重建 registry，已抹去 stats 污染。第 18 案 exit 1 僅由無變更的 Git fixture 與 Skill Tree 不符造成。三案仍被 harness 記作 `ok=true`。見 `harness_false_positive_result.json`。因此 20/20 不能證明每案符合預期錯誤原因。

## 4. 處置與邊界

1. 補齊原 63 條逐條處置，修正 3 條缺口與正式關係/規則書矛盾；六條 prerequisite 加入條件作用域，無證據者降為待覆核。
2. 修正媒體能力明顯誤判與 trigger 語意，重新生成統計及報告敘述。
3. 讓驗證器檢查 Skill ID 與每筆證據路徑的合法綁定，擴展正式物件 Schema 覆蓋；負向測試須先證明 fixture 控制組通過，並對預期 FAIL 行精確比對。
4. 以上修復完成後，應以新的固定 commit/tree 另行送審；目前分支 HEAD 已不同於本次指定 commit。

本輪未修改正式工作樹、Skill、DB、Store、服務設定或 Git 歷史；未呼叫付費 API 或媒體生成。全部污染只在 `/private/tmp` 的隔離 clone 執行。
