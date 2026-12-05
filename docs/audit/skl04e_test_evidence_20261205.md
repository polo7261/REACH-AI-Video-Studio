# SKL-04E 測試證據（VERIFY-TEST-01 修復）

> [!WARNING] SUPERSEDED（r3，2026-12-05）
> 本文件為 r2 修復期間的歷史證據（HISTORICAL）。r3 重寫了執行器與守衛
> （R2-ENV-01/02/03、GUARD-02-01/02），正式證據見
> `docs/audit/skl04e_test_evidence_r3.md`。本文件數字不得與 r3 正式數字混用。

- **日期**：2026-12-05
- **Target commit**：`cf8d715`（E5 品牌適配）；守衛修復後重跑見下
- **環境**：`bash tools/skl04_test_env.sh`（已支援 SKL04E worktree）
  - worktree：`/Users/sky/REACH-AI-Video-Studio-SKL04E`
  - `APP_ENV=test`、獨立 `REACH_DATA_DIR`（mktemp，測後清理）、port 35404
  - `.env` 不存在 ✅、雲端 API keys 已清空 ✅、無 DB 模式（未連正式 reach_iam）

## 1. 全套件（隔離環境）

- **命令**：`bash tools/skl04_test_env.sh -- unittest discover -s tests -p "test_*.py"`
- **退出碼**：`0`
- **完整 stdout/stderr**：[skl04e_final_suite_20261205.log](evidence/skl04e_final_suite_20261205.log)（守衛修復後最終重跑，719 項）

| 項目 | 數量 |
|---|---|
| 總數 | 719（含守衛新拒絕案例 8 項） |
| passed | 501（719 − 218 skipped） |
| failed / errors | **0** |
| skipped | 218 |
| 執行時間 | 56.9s |

### skipped 明細（218）

- 216 項：`@skipUnless(TEST_DATABASE_URL, ...)` 之類的 **DB-gated** 測試
  （無 DB 模式不執行；如 `tests/test_mcp_tools.py:55` 的 MCP 整合測試）
- 2 項：無條件 skip
- **未驗證項目**：DB-gated 的 216 項整合測試本輪未執行（屬 SKL-04B1 測試環境隔離
  裁決的 --with-db 範圍，非本工單驗收項），明確標示**未驗證**而非 passed。

> [!IMPORTANT] 更正：先前報告寫「711 項 OK（218 skip）」易誤讀為 711 passed。
> 正確表述：**719 執行 → 501 passed / 0 failed / 218 skipped**。
> （修復期間的歷史基準：修復前 711 項 → 478 passed / 0 failed / 218 skipped，
> 完整日誌存 [skl04e_full_suite_20261205.log](evidence/skl04e_full_suite_20261205.log)）

## 2. SKL-04A 守衛測試（GUARD-02 修復後）

- **命令**：`python -m unittest tests.test_skl04a_name_alignment -v`
- **退出碼**：`0`
- **完整日誌**：[skl04e_guard_tests_20261205.log](evidence/skl04e_guard_tests_20261205.log)
- **結果**：16 項 OK＝SKL-04A 名稱對齊 8 項＋SKL-04E 守衛 8 項
  （守衛 8 項＝**7 個拒絕案例＋1 個正向接受案例**）：
  - `test_wrong_target_rejected`：Lib Image→REACH Nano2 被拒
  - `test_cross_brand_rejected`：Lib navo pro→REACH Image 被拒
  - `test_provenance_renamed_rejected`：LibTV→REACH 被拒
  - `test_param_change_rejected`：`--model` 跨品牌替換被拒
  - `test_content_deletion_rejected`：刪行被拒
  - `test_no_space_variant_rejected`：`REACHImage`（漏空格）被拒
  - `test_approved_mapping_accepted`：9 組批准映射正向通過
  - `test_reverse_mapping_rejected`：REACH→Lib 反向被拒

## 3. 覆蓋範圍（GUARD-02-02 修復後）

`test_body_unchanged_vs_base` 現在：
- 以**固定基準** `08bdb6f`（SKL04E_BASE_COMMIT）為比對起點，不再讀 `HEAD`
- 覆蓋**全庫 297 個 SKILL.md**（不再只遍歷名稱映射表的 28 筆）
- 比對方式：基準正文套用 `SKL04E_BRAND_MAP`（批准的單向精確映射）後，
  必須與現況**逐字元相等**
- `_git_show` 讀取失敗 → `AssertionError`（不再靜默略過）

## 4. 環境腳本相容性

`tools/skl04_test_env.sh` 的 `EXPECTED_WTS` 已接受
`REACH-AI-Video-Studio-SKL04` 與 `REACH-AI-Video-Studio-SKL04E` 兩個 worktree。
