# SKL-04E — QA-Infra Follow-up（N5／N8／N10；r6 記錄不修）

- **性質**：Codex r5 審查列為 `FOLLOW_UP` 的三項（N5、N8、N10）——非阻擋項，不影響
  span 重放正確性與隔離安全性，故不在 r6 Candidate 修復範圍（r6 僅修 N1/N2/N3/N6/N11
  五個阻擋項）。本文檔記錄原始 Finding、風險、建議修法與延期理由。
- **來源**：`~/REACH-AI-Video-Studio-SKL04E-R5/.scratch/skl04e_codex_r5.md`（VERDICT: FAIL，
  其中 N5/N8/N10 為 FOLLOW_UP）。

---

## N5 — 跨品牌錯引（Skill 樹內 10 處 offset 引用錯誤 Finding）

### 原始 Finding
Audit Manifest 的品牌 Finding 引用有 10 筆錯引：4 處「Lib Navo Pro→REACH Navo Pro／
Lib Navo→REACH Navo」的改寫點，引用到 **SKL04E-0383／0384／0385**（實為 Lib Image 的
finding），正確應引用對應的品牌 Finding：

| 檔案 | 行 | offset（起／止） | 錯引 Finding | 實際內容 |
|---|---|---|---|---|
| `fashion-commerce-video-workflow/SKILL.en.md` | :252 | 41513／41528 | SKL04E-0383 | Lib Navo Pro → REACH Navo Pro |
| 同上 | :252 | 41528／41542 | SKL04E-0383 | Lib Navo → REACH Navo |
| `fashion-commerce-video-workflow/SKILL.md` | :31 | 30627／30642 | SKL04E-0384 | Lib Navo Pro → REACH Navo Pro |
| 同上 | :31 | 30642／30657 | SKL04E-0384 | Lib Navo → REACH Navo |
| 同上 | :31 | 32096／32111 | SKL04E-0385 | Lib Navo Pro → REACH Navo Pro |
| 同上 | :31 | 32111／32126 | SKL04E-0385 | Lib Navo → REACH Navo |
| `fashion-commerce-video-workflow/SKILL.zh-Hans.md` | :31 | 30561／30576 | SKL04E-0384 | Lib Navo Pro → REACH Navo Pro |
| 同上 | :31 | 30576／30591 | SKL04E-0384 | Lib Navo → REACH Navo |
| 同上 | :31 | 32030／32045 | SKL04E-0385 | Lib Navo Pro → REACH Navo Pro |
| 同上 | :31 | 32045／32060 | SKL04E-0385 | Lib Navo → REACH Navo |

### 風險
審計追溯鏈斷裂：從改寫點回查 Finding 會落到「Lib Image」的證據（SKL04E-0383/0384/0385），
而非「Lib Navo」改寫的實際依據；不影響 Skill 執行行為，僅影響審計查證效率與正確性。

### 建議修法
1. 補 Audit Manifest：為上述 10 個 offset 補上正確品牌的 Finding 條目（或更正既有
   Finding 的 offset 映射）。
2. 加防護：manifest 生成／校驗邏輯**拒絕跨品牌 fallback**——當改寫點的品牌與 Finding
   品牌不符時視為錯誤（fail-closed），不得以「相近 finding」兜底。

### 延期理由
- 純審計元資料（manifest offset 對映），不觸及 span 重放、Skill 執行、隔離與安全；
- 修正需重跑 Audit Manifest 生成與其驗證電池，屬獨立工作項（涉 Skill 樹外圍工具鏈）。

---

## N8 — 隔離容器所有權驗證的 sentinel／baseline 強化

### 原始 Finding
r5 認為 N8 的所有權驗證可再加強：`skl04e.owned=true` 標籤由執行器自寫自驗，缺外部
sentinel／baseline 對照（例如 GC 前的 owned 容器數 baseline、外部可驗的 run 清單檔），
理論上無法察覺「標籤被第三方竄改」或「GC 誤刪他人容器」的殘餘風險。

### 風險
低——現行已有多層（host 標籤比對、run_id 綁定、精確 CID 清理、GC r6 後一律跳過 running
＋所有權不明拒刪）；r6 已修 N11 的 GC 三項缺陷，sentinel 為縱深防禦的再加強。

### 建議修法
1. 電池開始時記錄 owned 容器 baseline 清單（ID＋labels）至證據目錄，結束時比對
   「本 run 之外零變動」。
2. GC 刪除前列印完整 inspect 診斷（labels／created）進證據檔，供 Codex 複核。

### 延期理由
- r6 已修復 N11 的實質缺陷（running 保護、所有權不明拒刪、--run-id 不繞檢查）；
- sentinel/baseline 是加強項，不擋 merge；電池 H 階段已有本 run 容器零殘留驗證。

---

## N10 — 證據文件連結／統計／時間紀錄勘誤

### 原始 Finding（逐筆）

| # | 位置 | 問題 | 狀態 |
|---|---|---|---|
| 1 | `skl04e_test_evidence_r4.md` :5 | 連結 `[skl04e_r4_battery.log](skl04e_r4_battery.log)` 缺 `evidence/` 前綴 | 勘誤建議（r4 檔為歷史證據，r6 不回改） |
| 2 | `skl04e_test_evidence_r4.md` :10 | 同上（`skl04e_r4_report.md` 連結缺 `evidence/`） | 勘誤建議 |
| 3 | `skl04e_test_evidence_r4.md` :21 | G2 諸連結缺 `evidence/` | 勘誤建議 |
| 4 | `skl04e_test_evidence_r4.md` :16 | C 階段描述「N1 6＋N2 6＋N3 5＋guard/alignment 全部」易誤導為含 network_guard／freeze_check 測試（r4 的 C command 實際只含 env_guard／patch_guard／name_alignment／verify07 四檔） | **已於 r6 修正來源**：C 階段現加入 `test_skl04e_network_guard.py`、`test_skl04e_freeze_check.py`、`test_skl04e_gc_orphans.py`，r6 之後此描述為真 |
| 5 | `skl04e_test_evidence_r3.md` :19 | 「222（DB-gated）」為舊統計文字；正確為「220 DB-gated＋2 Router Contract」 | 勘誤建議 |
| 6 | `skl04e_run_battery.sh` G2 類別 stage | 起始時間在執行後才記錄（start=end） | **已於 r6 修正**：執行前記錄 `_g2_t0` |

### 風險
審查者循舊連結 404／統計文字與實際日誌不一致——純文檔層面，不影響測試與重放。

### 建議修法
- r3／r4 證據文件為歷史證據 commit，**不回改**（保持 evidence 不可變性）；本文件即為
  勘誤公告。r6 起新證據文件（`skl04e_test_evidence_r6.md`）一律用相對於 `docs/audit/`
  的 `evidence/` 前綴連結，並逐行核對統計數字與日誌一致。

### 延期理由
- 全部為文檔連結／文字勘誤；r4 電池日誌本體（`docs/audit/evidence/`）完整無缺。

---

## 記錄者與時間
- 記錄於 r6 修復輪（2026-12-06）；依 r5 裁決「FOLLOW_UP 不擋 merge，但必須成文」。
- 驗收電池與證據見 `skl04e_test_evidence_r6.md`。

---

## F4 — Prompt 完整性驗證邊界（r7 記載；未來工作項）

### 驗證邊界（現有 `test_skl04e_verify07_usage.py::_assert_full_skill_block`）
- **可驗證**：完整 expected 區塊存在於系統訊息（逐字比對，expected 來自業務函式 `_skill_prompt`）。
- **可拒絕**：中段缺失、區塊內順序錯誤／截斷（負向控制 `test_middle_truncated_prompt_rejected`）。
- **不能證明**：區塊只出現一次（整塊重複會通過）。
- **不能證明**：區塊之外沒有額外注入（`assertIn` 語意＝「包含」；系統訊息本就含 AI Director 等非 Skill 內容，完全相等比較不可行；注入點固定 `system += "\n\n" + _skill_prompt(...)`，實際加料只可能發生在區塊外）。

### 後續最小修復（未來 QA 工作項，未實作）
1. 區塊唯一性：斷言 `sys_msg.count(expected) == 1`。
2. 區塊邊界：斷言區塊以固定分隔符（`\n\n`）注入且其後內容不屬於 Skill 區塊。

### 狀態
- **未修復**（僅文件記載）；不影響本輪 Merge Gate。
- 不得宣稱現有測試已證明完整 Prompt 無任何附加內容。
