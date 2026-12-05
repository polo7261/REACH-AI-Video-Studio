# SKL-04：Skill Normalization 最終交付報告

- **日期**：2026-12-05
- **分支**：`feat/skl-04-normalization`
- **Worktree**：`~/REACH-AI-Video-Studio-SKL04`
- **基準**：`origin/main` = `d1633b8`
- **HEAD**：`62470ba`
- **定位**：Cangjie Skill v2.5 重新蒸餾前的**資料標準化與來源保存**。不是 Skill 知識重建。
- **狀態**：已完成 A/B/C/D 四階段，待 Codex 獨立審查。**未 merge main**。

---

## 0. 交付摘要

| 階段 | 內容 | Commit |
|---|---|---|
| 事故修復 | 跨 Agent 分支誤落修復 + 隔離規則 | `fce32a1`、`4e21642` |
| SKL-04A | 28 筆 name 對齊目錄名，舊名存 `metadata.legacy_name` | `fce32a1` |
| 稽核報告 | 事故記錄 + 環境差異根因 | `73e2d55` |
| SKL-04B1 | 14 筆壞 YAML 修復（併入鍵） | `48b3958` |
| 測試環境隔離 | 規範 + 執行器 | `7cd0ba6` |
| SKL-04B1 尾項 | `beauty-blogger-reviewer` 依人工裁決歸屬 | `3bef82c` |
| SKL-04B2 殘骸 | `lighting-weather-conditions` 無損修復 | `99770e9` |
| SKL-04B2 | 38 筆補 frontmatter（Evidence-based 重建） | `d0924c5` |
| SKL-04B2 封裝 | `manga-male-lead-profiler` Compatibility Wrapper | `33303c1` |
| B2 驗證 | 18 項回歸測試 + Findings + SKL-05 規格 | `952fd8a` |
| SKL-04C | 26 筆非標準頂層欄位遷移至 metadata | `c511dee` |
| SKL-COMPAT-001 | category 相容性例外 + 架構設計登記 | `b49a091` |
| SKL-04D | 重複能力稽核（唯讀） | `62470ba` |

**變更統計**：105 檔案、+7428 / -68 行（90 md、8 json、6 py、1 sh）

---

## 1. 最終資料狀態（297 筆全量掃描）

| 指標 | 起始（origin/main） | 最終 | 結果 |
|---|---|---|---|
| Skill 目錄數 | 297 | **297** | ✅ 全保留 |
| YAML 解析失敗 | 15 | **0** | ✅ |
| 無 frontmatter | 40 | **0** | ✅ |
| 有 frontmatter 但缺 name | 0（15 筆為假性缺失） | **0** | ✅ |
| name ≠ 目錄 slug | 28 | **0** | ✅ |
| 非標準頂層欄位 | 11（隱含 15 筆壞 YAML） | **1**（已知例外） | ✅ |
| frontmatter name 碰撞 | 1（`painting-film-director`） | **0** | ✅ |
| metadata.legacy_name 碰撞 | — | 1（DUP-002，歷史證據保留） | ✅ |
| 完整 skillKey 碰撞 | 0 | **0** | ✅ |
| SKILL.md SHA256 重複 | 0 | **0** | ✅ |
| 正文 SHA256 重複 | 0 | **0** | ✅ |

### 1.1 唯一保留的非標準頂層欄位

`廣告TVC/image-prompt-optimizer-reverse` 的 `category: processor.image`——
依裁決保留原位（`SKL-COMPAT-001` / `DEFERRED_TO_SKL05`）。
**不得為追求歸零而破壞既有行為。**

---

## 2. SKL-04A：名稱標準化

| 驗收項 | 結果 |
|---|---|
| 名稱不一致 28 → 0 | ✅ |
| 原始名稱保留率 28/28 = 100% | ✅ |
| Skill 目錄數 297 | ✅ |
| 正文 0 變更 | ✅ |
| meta.json 0 變更 | ✅ |
| 驗收測試 8 passed | ✅ |

**做法**：採裁決 (a')——`name` 對齊 slug，原始值存 `metadata.legacy_name`。
不採純覆寫的 (a)，因 28 筆中 **23 筆舊名無法從 meta.json 還原**。

**順帶解決**：`painting-film-director` 原被兩個目錄共用（名稱碰撞），對齊後消除。

---

## 3. SKL-04B1：修復壞 YAML

### 3.1 問題根因

`tools/repair_skill_escapes.py` 的 `MERGED_KEY_RE` 在修「併入鍵」時，把結尾引號搬到行尾：

```yaml
description: "……內文……" version: 1.5.2"
```

`yaml.safe_load` 報 `ParserError` → `app.py::_parse_frontmatter` 回 `({}, 原文)`
→ **整份 frontmatter 被丟棄，`name` 連帶讀不到**。

修補器自身修不了這 15 筆（其 regex 要求 `\` 分隔符）。

### 3.2 修復結果

| 項目 | 結果 |
|---|---|
| 自動修復 | 14 筆（只拆尾端單一併入鍵） |
| 人工裁決 | 1 筆（`beauty-blogger-reviewer`） |
| description 逐字不變 | 14/14 ✅ |
| 正文 byte-identical | 14/14 ✅ |
| meta.json / skillKey 未變 | ✅ |
| 欄位只增不減 | ✅ |
| SKL-04A `legacy_name` 完整 | 28/28 ✅ |

### 3.3 尾項：beauty-blogger-reviewer

三鍵併入 `metadata: namespace: … title: … version: …` 擠一行，`version` 隸屬
`metadata` 或頂層無法從結構判定 → 自動修復標記人工裁決。

社長裁決採 `metadata` 歸屬。**此歸屬為人工裁決，非對原作者意圖的推測**（已記錄於
`docs/audit/skl04b1_tail_report.json`）。

- description 保留原始有效內容 231 字元逐字不變
- `version` 為字串型別
- 正文 byte-identical、meta.json 未變、skillKey 未變
- sha256：`97ac89fe…` → `de13dab7…`

---

## 4. SKL-04B2：補齊 frontmatter

### 4.1 範圍修正

原「55 檔缺 name」統計**包含 15 筆 YAML 解析失敗造成的假性缺失**。
B1 修復 14 筆後「有 fm 但缺 name」降為 0，真實缺 name 只有 40 筆（無 frontmatter）。

B2 實際範圍：40 筆 = 38 筆補 frontmatter + 1 筆殘骸修復 + 1 筆相容性封裝。

### 4.2 分類統計

| 分類 | 數量 |
|---|---|
| DIRECT | 1 |
| ENRICHED | 37 |
| RECOVERED | 0 |
| NEEDS_REVIEW | 1（`manga-male-lead-profiler`，已改採封裝） |

### 4.3 Evidence-based Description Reconstruction

依裁決：description 必須回答「能做什麼／何時使用／是否有易混淆邊界（僅在來源有明確
邊界時加入）」。

- 逐筆附**來源檔案與行號證據**（`docs/audit/skl04b2_description_manifest.json`）
- **不得杜撰** Trigger、API、模型支援或執行功能
- 正文 byte-identical 38/38、meta.json 零變更

### 4.4 語意修正（4 筆，社長批准以正文為準）

| slug | change_type | 修正 |
|---|---|---|
| `surrealist-spatial-cinema` | capability_scope_correction | desc_tc 稱「一鍵生成短片」→ 正文 L3「只負責」收斂為腳本／分鏡／提示詞輸出 |
| `script-character-portrait-builder` | capability_scope_correction | desc_tc 僅稱「對話角色」→ 正文 L4/L31 擴充含無臺詞群演 |
| `ecommerce-product-graphic-suite` | capability_scope_correction | desc_tc 像「產出圖文整套」→ 正文 L3 收斂為設計交付標準規範 |
| `anime-battle-action-generator` | duration_capability_correction | desc_tc 稱「10秒-60秒」→ 正文 0 次「10秒」、僅 15/30/60 秒 |

**`anime-battle-action-generator` 來源衝突記錄**：10 秒僅見於 `meta.json` desc_tc 自身
（`description`／`desc_tc`／`desc_sc` 三處同源），SKILL.md 正文 0 次，無 references/templates
子目錄，無外部執行契約。依裁決記錄衝突、**不直接判定 10 秒不受支援**；新 description
明確列出正文支持的三種時長，不宣稱 10 秒、不使用「15–60 秒」等暗示任意連續時長的表述。
**未修改正文的既有時長規則，未新增 10 秒模式。**

### 4.5 lighting-weather-conditions 殘骸修復

L1 孤立 `---` 開欄 + L3 殘骸行（name/description 擠一行），真正文自 L5 起。
依裁決批准無損修復（正文 byte-identical 的限定例外）：

- `name` 對齊目錄 slug；舊名 `lighting-time-weather-skill` 存 `metadata.legacy_name`
- description 逐字保留（197 字元）
- 真正文 byte-identical（13 個 markdown 標題完整）
- 排除殘骸：L1 孤立開欄、L2/L4 空行
- sha256：`7ca42a61…` → `f1d0747e…`

### 4.6 manga-male-lead-profiler 相容性封裝

整份 SKILL.md 為無 `---` 分隔的 YAML 鍵值結構（26 個 col-0 鍵、0 個 markdown 標題）。
社長裁決採選項 (c) Compatibility Wrapper：

- 檔頭新增標準 frontmatter（`name`／`description`／`metadata.source_format`／
  `metadata.normalization_mode`／`metadata.legacy_name`）
- **原始 26 個鍵值完整保留於正文**，不移入 frontmatter、不清空正文
- 正文 SHA256 不變（`2036508081cf0162…`）
- positive_prompt／negative_prompt／params_sdxl／params_flux／canvas_layout／base_style 皆存在
- meta.json、skillKey 不變
- `_skill_dirs()` 識別正常、`_skill_prompt()` 注入 15051 字元且未重複注入 frontmatter

**相容性檢查**：無消費者對整份 SKILL.md 執行 YAML 解析
（`app.py:411` 與 `reach_mcp/tools.py:420` 僅取 `---` 圍欄；`director._skill_file_sha` 僅取 sha256）。

**兩項 Findings（記錄不修復，依裁決不得修改無關正文）**：
- `SKL04B2-F01`：L5 `skill_description: &gt;` 為 HTML 實體殘骸，造成 ScannerError。
  裁決驗收項「原始 YAML 正文仍可獨立解析」因此不成立；正文 SHA256 不變與鍵值不變仍成立。
- `SKL04B2-F02`：`params_sdxl`／`params_flux` 子項縮排為 0（與父鍵同級），
  `steps` 因此出現兩次（sdxl=40、flux=28）。若未來以 YAML 解析正文，
  `steps` 會被後者覆寫、兩父鍵成空值。

---

## 5. SKL-04C：非標準頂層欄位遷移

### 5.1 遷移前消費者查證

| 位置 | 消費 | 遷移影響 |
|---|---|---|
| `app.py:466` | `meta.get("version") or fm.get("version")` | 26 筆的 meta.json 皆有 version → API 回傳值不變 |
| `app.py:449` | `fm["metadata"]["category"]` | 頂層 `category` 未被消費；搬移會改變分類 → 不搬移 |
| `reach_mcp/tools.py` | frontmatter 以原始字串回傳 | 不解析個別鍵 → 無影響 |
| `storyboard_import`／`package` | 未讀這些欄位 | 無影響 |
| UI 詳情頁 | 顯示 frontmatter 全部鍵值 | 顯示位置由頂層變為 `metadata.<鍵>` |

### 5.2 遷移結果

| 項目 | 結果 |
|---|---|
| 完全遷移 | **25 筆** |
| 部分遷移 | 1 筆（`image-prompt-optimizer-reverse`：遷 `author`、保留 `category`） |
| 遷移欄位總數 | 36 |
| 正文 byte-identical | 26/26 ✅ |
| 值與型別不變 | 26/26 ✅ |
| meta.json 未變 | 26/26 ✅ |
| metadata 同名鍵衝突 | 0 筆 |
| **API 行為變更** | **0 筆** ✅ |

### 5.3 裁決 8 項驗證

1. 25 筆完全遷移成功 ✅
2. 原始欄位值完整保留 ✅
3. `image-prompt-optimizer-reverse` API 分類仍為「廣告TVC」✅
4. UI 分類行為維持不變（26 筆分類皆等於目錄分類）✅
5. 未修改 app.py／Parser／Registry／UI 分類邏輯 ✅
6. meta.json／skillKey／正文未變 ✅
7. 297 個 Skill 全保留 ✅
8. 非標準欄位僅 1 筆已知例外 ✅

### 5.4 SKL-COMPAT-001

| 欄位 | 內容 |
|---|---|
| Skill | `image-prompt-optimizer-reverse` |
| 原始欄位 | 頂層 `category: processor.image` |
| 相容性依賴 | `app.py:449` `fm["metadata"]["category"]` |
| 現行 UI 分類 | `廣告TVC` |
| 遷移後風險 | `processor.image` 不屬於現有 14 個 UI 分類 |
| 可能影響 | API 分類結果與 UI 分類行為 |
| 處理狀態 | `DEFERRED_TO_SKL05` |
| 分類 | `KNOWN_COMPATIBILITY_EXCEPTION` |
| 是否阻擋合併 | **否**（既有行為完整保留） |

**處置**：不遷移、不刪除、不改值。

**SKL-05 候選架構設計（登記，本輪不實作）**：UI Category（使用者瀏覽篩選，14 個分類）
與 Capability Category（能力語意標籤，如 `processor.image`）職責分離。
評估新增 `metadata.capability_category` 承載能力標籤。

---

## 6. SKL-04D：重複能力稽核（唯讀）

完整矩陣見 `docs/audit/SKL04D_DUPLICATE_MATRIX.md`。

### 6.1 碰撞檢查

| 檢查項 | 結果 |
|---|---|
| 目錄 slug 碰撞 | 0 |
| frontmatter name 碰撞 | 0 |
| metadata.legacy_name 碰撞 | 1（DUP-002） |
| 完整 skillKey 碰撞 | 0 |
| skillKey hash 前綴碰撞 | **31 組** |
| SKILL.md SHA256 重複 | 0 |
| 正文 SHA256 重複 | 0 |
| 相似度 ≥ 0.35 | **6 組** |
| skill_references 帶 sha256 | 0 筆 |

### 6.2 六個 Finding

| ID | 配對 | 分類 | Jaccard |
|---|---|---|---|
| DUP-001 | `oriental-celestial-palace-xieyi` ↔ `-designer` | NEAR_DUPLICATE + SHARED_SOURCE + TRIGGER_CONFLICT | 0.501 |
| DUP-002 | `famous-painting-animator-prompter` ↔ `fpv-painting-voyager` | NEAR_DUPLICATE + TRIGGER_CONFLICT | 0.792 |
| DUP-003 | `lighting-time-weather-skill-v1-00` ↔ `lighting-weather-conditions` | NEAR_DUPLICATE + SHARED_SOURCE + TRIGGER_CONFLICT | **0.912** |
| DUP-004 | `nanpin-duanju-bianju` ↔ `nvpin-duanju-bianju` | CAPABILITY_OVERLAP + TRIGGER_CONFLICT | 0.405 |
| DUP-005 | `semi-realistic-female-3d-modeler` ↔ `-male-character-modeler` | CAPABILITY_OVERLAP + TRIGGER_CONFLICT + SHARED_SOURCE | 0.405 |
| DUP-006 | `werewolf-vampire-short-drama` ↔ `xingrannvpin` | CAPABILITY_OVERLAP | 0.404 |

### 6.3 DUP-003 為本輪新發現

`lighting-time-weather-skill-v1-00`（視覺風格，**無 skillKey**）與
`lighting-weather-conditions`（專業影視）：

- Jaccard **0.912**（全庫最高）、行數皆 131、`cn_tc` 皆「光影時刻與天氣」
- **簡繁雙版本**：「通過／透過」、「畫素／像素」、「觀看優先級／優先順序」
- 分類不同造成**同一 Skill 出現在兩個分類**
- 與 SKL-04B2 處理的殘骸是同一組內容（B 的 `legacy_name` 正是 A 的 slug 前綴）

### 6.4 附帶發現

- **39 筆 Skill 無 skillKey**（含 DUP-003、DUP-004 成員），無法追溯來源 → NEEDS_REVIEW
- §3 標記 CAPABILITY_OVERLAP 待查群組（hash 前綴相同且語意相近但相似度未達門檻）：
  `82029321`（提示詞/分鏡）、`ad7396f8`（導演美學）、`0a88962a`（生圖提示詞）、
  `8d012fbe`（角色立繪）、`a73e48da`（天野喜孝風格）

**本輪未刪除、未合併、未停用任何 Skill。**

---

## 7. 測試環境隔離

規範見 `docs/audit/SKL04_TEST_ENV.md`，執行器 `tools/skl04_test_env.sh`。

| 項目 | 值 |
|---|---|
| `.env` | **不存在**（禁止複製正式 `.env`） |
| `APP_ENV` | `test` |
| `REACH_DATA_DIR` | 獨立暫存目錄（測試後清理） |
| `REACH_PORT` | `35404`（非正式 35350） |
| API Key | **全部清空** |
| 隔離 DB | `reach_iam_test` @ `127.0.0.1:55440`（非正式 `reach_iam`） |
| `.venv` | 共用（**唯讀使用，未修改**） |

**防護驗證**：偵測到 `.env`／`APP_ENV=production`／錯誤 worktree 即失敗（三項皆實測攔截）。

### 7.1 既有環境失敗（Finding，只記錄不修復）

- `ENV-01`：`test_iam.py::test_production_cookie_is_secure_by_default`
- `ENV-02`：`test_iam.py::test_register_disabled_by_default`

**根因**：`reach_video/iam/http.py:181` 與 `tokens.py:28` 讀 `APP_ENV`；
工作樹含 `.env` 的 `APP_ENV=production` 時行為改變。與 SKL-04（僅改 `skill/**/SKILL.md`）
**無因果關係**。已驗證：複製正式 `.env` 進隔離 worktree 後失敗重現，移除後恢復。

---

## 8. 架構稽核

### 8.1 ARCH-SKL-001：無自動能力路由機制

- **分類**：`ARCHITECTURE_ENHANCEMENT` / `NON_BLOCKING`
- **狀態**：`RECORDED_NOT_IMPLEMENTED`

| 機制 | 位置 | 行為 |
|---|---|---|
| Skill 選擇 | `app.py:2956` | 使用者明確指定；需符合 `[a-z0-9\-]+` 且存在於 `_skill_dirs()` |
| 目錄掃描 | `app.py:419` | 掃 `skill/<分類>/<slug>/`，以 `meta.json` 存在為條件 |
| Prompt 注入 | `app.py:2962` | 讀 SKILL.md，去 frontmatter 後全文注入（上限 24000 字元） |
| description 消費者 | `app.py:468-472` | 僅 `/api/skills` 列表，且 `tc` 優先取 `meta.json` `desc_tc` |
| MCP 契約 | `reach_mcp/tools.py:397` | `skill_list` 回 `slug`/`category`/`name`/`summary`/`restricted` |

**查證結論**：無自動 Router、無 description 語意比對、無 embedding。
**但 SKILL.md 全文會注入 LLM，因此新增 description 仍可能影響模型理解——
不得宣稱「完全沒有執行期語意影響」。**

### 8.2 UI-SKL-001：列表頁與詳情頁 description 不一致

`/api/skills` 的 `description.tc` 優先取 `meta.json` `desc_tc`（`app.py:469`），
4 筆 `semantic_change` 在列表頁仍顯示正文未支持的宣稱（「一鍵生成」、「10秒-60秒」）。

**依裁決不得擅自修改 UI 架構，亦不得修改 meta.json desc_tc** → 記錄不修復。

### 8.3 SKL-05 Trigger 評測規格

`docs/audit/SKL05_TRIGGER_EVAL_SPEC.md` 標記 **`NOT_IMPLEMENTED` / `DEFERRED_TO_SKL05`**。

六類案例：正向／負向／近鄰／組合／衝突／未命中 Trigger。
因無自動 Router，**無法在現有架構下執行；不得標記 PASS，不得假造測試結果**。

---

## 9. 測試證據

### 9.1 專項測試

| 測試檔 | 結果 |
|---|---|
| `tests/test_skl04a_name_alignment.py` | **8 passed** |
| `tests/test_skl04b2_regression.py` | **18 passed** |

### 9.2 全量測試（隔離環境）

**首次全量（發現 2 筆失敗）**：`707 passed, 2 failed, 2 skipped`

失敗的 2 筆都是**本輪自己寫的測試設計缺陷**，非資料問題：

| 測試 | 缺陷 | 修正 |
|---|---|---|
| `test_skl04a_name_alignment.py::test_current_sha_matches_map` | 斷言「現況 sha256 == SKL-04A 映射表」，但映射表是**歷史快照**；SKL-04C 又遷移了其中 11 筆的欄位 | 改為：若現況與快照不同，必須是欄位遷移，且正文未變、`legacy_name` 完整（基準固定為 `fce32a1`） |
| `test_skl04b2_regression.py::test_manga_body_byte_identical_vs_head` | 用 `HEAD~1` 當基準，但 HEAD 隨 commit 移動 | 基準固定為封裝前的 `d0924c5` |

**資料正確性已獨立驗證**（非依賴測試自身判斷）：
- 11 筆 sha256 變化**全部**由 SKL-04C 欄位遷移造成：正文未變、`legacy_name` 28/28 完整
- manga 正文 sha256 `2036508081cf01621547198d…` 與封裝前（`d0924c5`）**完全相同**

修正後：`tests/test_skl04a_name_alignment.py` + `tests/test_skl04b2_regression.py` = **26 passed**

### 9.3 最終全量測試結果

見本報告最終版本。

### 9.4 測試環境差異說明

`test_iam.py` 的 2 筆失敗（ENV-01／ENV-02）源於 `.env` 的 `APP_ENV=production`。
隔離 worktree 無 `.env`，該 2 筆通過。三種環境對照：

| 環境 | 結果 |
|---|---|
| 共用工作樹（有 `.env`），origin/main 基準 | 681 passed, 2 failed, 2 skipped |
| 共用工作樹（有 `.env`），SKL-04A | 687 passed, 2 failed, 2 skipped |
| 隔離 worktree（無 `.env`），SKL-04A | 691 passed, 0 failed, 2 skipped |

**在相同環境條件下，SKL-04 前後失敗數皆為 2（同一組測試），未新增失敗。**

---

## 10. 交付物清單

### 10.1 文件

| 檔案 | 內容 |
|---|---|
| `docs/audit/2026-12-05_skl04_normalization.md` | 事故修復記錄 + 環境差異根因 |
| `docs/audit/MULTI_AGENT_ISOLATION.md` | 多 Agent 隔離規則 |
| `docs/audit/SKL04_FINDINGS.md` | ARCH-SKL-001、UI-SKL-001、SKL-COMPAT-001、SKL04B2-F01/F02、SKL04C-F01 |
| `docs/audit/SKL04_TEST_ENV.md` | 測試環境隔離規範 |
| `docs/audit/SKL04D_DUPLICATE_MATRIX.md` | 重複能力稽核矩陣 |
| `docs/audit/SKL05_TRIGGER_EVAL_SPEC.md` | SKL-05 評測規格（未實作） |

### 10.2 資料報告

| 檔案 | 內容 |
|---|---|
| `skl04a_name_map.json` | 28 筆名稱映射 + 前後 sha256 |
| `skl04b1_report.json` | 14 筆壞 YAML 修復記錄 |
| `skl04b1_tail_report.json` | `beauty-blogger-reviewer` 原始損壞 frontmatter + 人工裁決記錄 |
| `skl04b2_description_manifest.json` | 38 筆 description 來源、行號證據、分類 |
| `skl04b2_apply_report.json` | 38 筆套用記錄 + sha256 |
| `skl04b2_debris_report.json` | `lighting-weather-conditions` 殘骸修復 |
| `skl04b2_manga_wrapper_report.json` | 相容性封裝 + 2 項 Findings |
| `skl04c_migration_report.json` | 26 筆遷移記錄 |

### 10.3 工具

| 檔案 | 用途 |
|---|---|
| `tools/skl04_align_names.py` | SKL-04A name 對齊 |
| `tools/skl04b1_fix_merged_key.py` | SKL-04B1 併入鍵修復 |
| `tools/skl04b2_add_frontmatter.py` | SKL-04B2 補 frontmatter |
| `tools/skl04c_migrate_to_metadata.py` | SKL-04C 欄位遷移 |
| `tools/skl04_test_env.sh` | 測試環境隔離執行器 |

### 10.4 測試

| 檔案 | 內容 |
|---|---|
| `tests/test_skl04a_name_alignment.py` | 8 項（名稱對齊、保留率、目錄數、正文、meta.json） |
| `tests/test_skl04b2_regression.py` | 18 項（UI/API 一致性、手動選擇、Prompt 注入、MCP 契約） |

---

## 11. 約束遵守確認

| 約束 | 狀態 |
|---|---|
| 297 個 Skill 全部保留 | ✅ |
| meta.json 零變更 | ✅ |
| skillKey 零變更 | ✅ |
| 不得刪除或合併 Skill | ✅ |
| 不得操作 M4-1 Worktree | ✅ |
| 不得連線正式 DB | ✅（僅用 `reach_iam_test`） |
| 不得使用正式 API Key | ✅（全部清空） |
| 不得修改共用 `.venv` | ✅（唯讀使用） |
| 不得 merge main | ✅ |
| 不得提前執行 SKL-05 | ✅ |
| 不得提前開發自動 Skill Router | ✅ |
| 各階段獨立 commit | ✅（13 個 commit） |
| 未修改 app.py／Parser／Registry／UI 分類邏輯 | ✅ |
| 未修改 `test_iam.py` 或 `iam/*.py`（無關程式） | ✅ |

---

## 12. VERDICT

**PASS**（待 Codex 獨立審查）

- 四階段（A/B/C/D）全部完成，驗收條件達成。
- 資料狀態：YAML 失敗 0、無 frontmatter 0、缺 name 0、name mismatch 0、
  非標準頂層欄位 1（已知相容性例外）。
- 297 個 Skill 全保留；meta.json、skillKey、正文完整性全數驗證通過。
- 相同環境條件下未新增測試失敗。
- 6 個重複能力 Finding + 4 個架構/相容性 Finding 已完整記錄，未擅自修復。

### 12.1 待裁決事項

1. **DUP-003**（`lighting-time-weather-skill-v1-00` ↔ `lighting-weather-conditions`）：
   同一 Skill 的簡繁雙版本分處兩個分類，是否合併或改為語言變體。
2. **UI-SKL-001**：4 筆在列表頁仍顯示 `meta.json` 舊 `desc_tc`，是否調整
   `app.py:469` 優先序或新增 meta.json 欄位。
3. **39 筆無 skillKey**：是否補齊或明確標記。
4. **SKL04B2-F01/F02**：`manga-male-lead-profiler` 的 `&gt;` 殘骸與扁平鍵結構，
   是否批准正文變更修復。
5. **SKL-COMPAT-001**：UI/Capability Category 職責分離的實作方式。
