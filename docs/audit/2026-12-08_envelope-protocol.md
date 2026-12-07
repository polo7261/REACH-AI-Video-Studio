# R-ENVELOPE — Director 回覆協定強化＋Phase F 提示詞紀律報告

- 日期：2026-12-08
- BRANCH：`fix/director-envelope-protocol`（自 `main` `3096bc9` 切出）
- WORKTREE：`/Users/sky/REACH-AI-Video-Studio-ENVELOPE`
- 上游：UI-IMMersive R2/R3（`fix/director-structured-response-rendering` `3edc753`，凍結待實機驗收）之裁示 D.3d＋Phase F
- 禁區遵守：`parse_envelope` 未動（D.3c 裁示不採）；Skill Registry／MCP 契約／DB Schema／Provider／IAM 未動

## ROOT_CAUSE（承 DIR-RENDER 報告 Round 3）

1. 模型在特定要求下省略信封（裸 `{"shots":[…]}`）→ 降級 text，proposal 未寫入。
   前端傷害已由 R3（DIRRENDER `3edc753`）修復：提示「模型未依協定回覆，分鏡未寫入」＋原文收合。
2. Phase F 更正後結論：MJ 尾串（`--ar/--v/--style`）為**模型自發附加**（對話未附 Skill）。
   根因層面：`_ENVELOPE_PROTOCOL`／system prompt 未規範這兩種行為。

## CHANGED_FILES

| 檔案 | 變更 |
|---|---|
| `reach_video/services/director.py:415-429` | `_ENVELOPE_PROTOCOL` 增兩句：①特定輸出格式放進 `text` 欄、不得省略信封或以裸 JSON 取代；②未指定目標圖像模型不得附任何模型專屬參數（--ar/--v/--style 等），僅使用者明確指定目標模型時允許 |
| `tests/test_m3_services.py:129-142` | 新增 2 測試：裸 shots 降級不升級（D.3c 契約釘死）；`_system_prompt` 三模式皆含兩句紀律 |

## TEST_RESULTS

| 檢查 | 結果 |
|---|---|
| `pytest tests/test_m3_services.py tests/test_m3_rest.py tests/test_director.py`（隔離 `REACH_DATA_DIR` 暫存＋無 DB） | **52 passed, 8 skipped**（skip＝既有條件式跳過，非本輪新增） |
| 裸 shots 維持降級（D.3c 不採的契約回歸釘） | PASS |
| `_system_prompt` 三模式含 envelope 紀律兩句 | PASS |
| 真實模型 A/B | **NOT RUN——待社長核准呼叫次數**（見下） |

## MODEL A/B 測試提案（真實 Provider 呼叫，先報估計）

| 設計 | 內容 |
|---|---|
| 對象 | 阿里雲 MaaS chat 模型（與正式 `.env` 同一 provider；不觸 GPU/NLE） |
| Arms | A＝舊 prompt（main）、B＝新 prompt（本分支），各跑同 2 情境 |
| 情境 | ①「請用表格列出三個鏡頭的畫面與秒數」（格式要求）；②「給我一段雨夜街頭空鏡的分鏡提示」（無格式要求，觀察尾串） |
| 重複 | 每情境 3 次（溫度非零下觀察穩定性） |
| **呼叫估計** | **12 次 chat 呼叫**（2 arms × 2 情境 × 3 重複），單次 max_tokens=8000；失敗重試另計 ≤2 次 → 上限 14 次 |
| 判準 | B-arm ①：回覆含 ```json 信封且 text 內含表格＝PASS；B-arm ②：0 筆 `--ar/--v/--style` 尾串＝PASS；A-arm 作對照 |
| 證據 | 原始回覆逐則歸檔 `docs/audit/evidence/2026-12-08_envelope_ab/` |

**未經社長同意不會執行任何真實呼叫。**

## 各項狀態與 MERGE_GATE

| 項目 | 狀態 |
|---|---|
| D.3d（格式要求仍用信封） | IMPLEMENTED（prompt 層）＋單元測試 PASS；真實模型驗證 NOT RUN |
| Phase F（未指定模型不得附參數） | IMPLEMENTED（prompt 層）＋單元測試 PASS；真實模型驗證 NOT RUN |
| D.3c 裸 shots | NOT ADOPTED（裁示不採；回歸測試釘死現狀契約） |
| MODEL_PROMPT_COMPATIBILITY | NOT TESTED（待 A/B） |
| 實機（社長瀏覽器）目視 | NOT TESTED（待社長驗收） |

MERGE_GATE：
- [x] prompt 變更＋單元測試全綠（隔離環境）
- [ ] 真實模型 A/B：社長核准 12–14 次呼叫後執行，結果歸檔
- [ ] 社長實機驗收後始可 merge（本輪未授權 merge/push/deploy）

## ROLLBACK

`git revert <COMMIT>`；prompt 屬純文字變更，無 DB/data 遷移。

# A/B Smoke Test 結果（2026-12-08，社長核准上限 20 次）

- **執行**：18 次 chat 呼叫（2 arms × 3 情境 × 3 重複；0 次重試），provider/model＝**aliyun / qwen3.7-plus**（`config.resolve("script")` 預設路由）。隔離環境（暫存 `REACH_DATA_DIR`），未寫正式 data/。
- **原始回覆**：`docs/audit/evidence/2026-12-08_envelope_ab/`（逐則 JSON＋summary.json）。

## 結論：**INCONCLUSIVE（依裁示判準）**

判準「A 組③（原始重現）必須至少 1 次重現問題（裸 JSON 或 `--ar/--v` 尾串），否則 INCONCLUSIVE、不得宣稱 B 有效」——A③ 重現 **0/3** → 標 INCONCLUSIVE，樣本數 3×3，僅作 smoke 觀察，不作統計宣稱。

## 觀察（非宣稱）

| 情境 | Arm A（舊 prompt） | Arm B（新 prompt） |
|---|---|---|
| ① 格式要求（表格） | **2/3 降級**（表格先出、信封區塊在尾端且解析失敗） | **0/3 降級**——3/3 為有效 `text` 信封，表格在 `text` 欄內 ✅ |
| ② 無格式要求 | 3/3 降級（純散文、無 json 區塊） | 3/3 降級（同左）；尾串 0/3 |
| ③ 原始重現（優化 shots） | 0/3 問題——3/3 為有效 `question` 信封（模型反問素材） | 同左（3× question 信封） |
| `--ar/--v/--style` 尾串 | 全 18 則 **0 筆** | 同左 |

- 情境①呈現正向訊號（B 臂信封遵循改善），但因 A③ 未重現、且②情境兩臂皆未走信封（模型對「單純要提示」的請求直接輸出散文——降級防線在 UI 端接住），**不足以支撐有效性結論**。
- 尾串紀律（Phase F 第二句）在本組情境無法被觸發（qwen3.7-plus 對這些 prompt 自發附加尾串 0 次）——需設計能誘發尾串的情境（例如明確提到 Midjourney 風格的 prompt）才能驗證。
- 情境③兩臂都正確以 `question` 信封反問——與 DIRRENDER 報告「模型自發附加」的原始觀察情境（長對話、有 history）不同；單輪短 prompt 的重現條件尚未找到。

## 後續建議（待社長裁示）

1. A③ 重現需更接近原案條件：帶 history（多輪對話）＋既有 shots 素材；或先在 UI 端用真實對話蒐集重現樣本再設計 A/B。
2. 尾串驗證情境：prompt 明確寫「電影感、Midjourney 風格」誘發自發附加，再比對兩臂。
3. 兩項都需另報呼叫次數估計（估 ≤14 次），經核准後執行。
