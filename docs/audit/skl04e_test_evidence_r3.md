# SKL-04E r3 測試證據（Safety Guard & Verification Closure）

- **Candidate Commit**：`8e46d4cef5a47203c25f2866e85a2d92113f3bdf`（branch `feat/skl-04e-brand-normalization`）
- **Git Tree Hash**：`37975044582c67613b76c062feed3872a39951a6`（candidate `984099e` 測試後的測試修正 commit `8e46d4c`；三份日誌 tree hash 一致）
- **Worktree**：`/Users/sky/REACH-AI-Video-Studio-SKL04E`；**未 merge main**
- **執行器**：`tools/skl04_test_env.sh`（sha256 見各日誌 header，隨 commit 固定於 candidate 內）
- **證據 Commit**：本文件＋日誌的 evidence-only commit（見 git log；與 Candidate SHA 分明，兩者之間僅證據與稽核文件變更）

## 1. 執行順序（裁決 §9）

1. Commit 受測程式：`984099e`（r3 全部修復）→ 測試發現自身斷言缺陷 → 測試修正 commit `8e46d4c`（**最終 Candidate**）
2. 安全專項（無 DB）通過 → 才執行 DB 整合（裁決 §9 順序遵守）
3. 無 DB 全套件 → `--with-db` 全量（一次性隔離 PG 容器）

## 2. 結果總覽

| 套件 | 命令 | passed | failed | skipped | exit code | 日誌 |
|---|---|---|---|---|---|---|
| 無 DB 全套件 | `bash tools/skl04_test_env.sh -- pytest tests/ -q` | **527** | **0** | 222（DB-gated） | 0 | [skl04e_r3_full_suite_nodb.log](evidence/skl04e_r3_full_suite_nodb.log) |
| 安全專項 | `… -- pytest tests/test_skl04e_env_guard.py tests/test_skl04e_patch_guard.py tests/test_skl04a_name_alignment.py -q` | **36** | **0** | 0 | 0 | [skl04e_r3_security_suite.log](evidence/skl04e_r3_security_suite.log) |
| `--with-db` 全量 | `bash tools/skl04_test_env.sh --with-db -- pytest tests/ -q -rs` | **747** | **0** | 2 | 0 | [skl04e_r3_full_suite_withdb.log](evidence/skl04e_r3_full_suite_withdb.log) |

### skipped 明細（with-db，2 項）

- `tests/test_router_contract.py:55`：R3 last_workspace 寫入未實作（S2）——契約先行
- `tests/test_router_contract.py:59`：R3 路由未實作（S2）——契約先行
- 即裁決 §10 所列「2 項既有 R3 Router Contract skips」。**未為零 skipped 連正式服務、未修改原有測試。**

### DB-gated 測試（原 222 skipped → with-db 全數執行）——N10 分類更正

正確分類：無 DB 全套件的 222 個 skipped 中，**220 項為 DB-gated 整合測試**（with-db 全數
執行且通過：747 = 527 + 220），**另 2 項為既有 R3 Router Contract skips**（S2 未實作，
非 DB-gated，with-db 仍 skipped）。28 項 REQUIRED_BEFORE_MERGE 逐項 Test ID 於 r4 電池
（G2 階段）重建並逐項驗證，不以總數推定。

## 3. 隔離證據（日誌 header 實錄，非文件聲明）

- **Candidate**：git SHA／tree hash／dirty 狀態／worktree 路徑／指令／執行器 sha256——各日誌 header
- **dirty 旗標**：nodb=clean；withdb=dirty——偽髒（stat-cache；tree hash 與 candidate 完全一致，跑後 `git diff-index` 亦 clean）
- **DB 隔離**：一次性容器（唯一名 `skl04e-pg-<tag>`、隨機 host port、隨機密碼、唯一 DB 名、專用 user）；
  身分驗證通過（`current_database`／`current_user`／server port 一致；`reach_iam`／`reach_iam_test` 在隔離實例不可見）；
  migration 前先驗身分（fail-closed）；跑後無殘留容器（`docker ps` 0 筆）
- **憑證隔離**：env 白名單（`env -i`）構造子程序；探針實證 24 個憑證名未進入子程序；
  憑證值不落日誌（測試斷言輸出無 leak 值）
- **Store／DATA_DIR**：mktemp 隔離目錄（各日誌 header），跑後清理
- **Port**：`REACH_PORT=35404`（非正式 35350）；DB 為隨機 port
- **退出碼**：日誌末行 `*_EXIT=0`（程序實際退出碼，非聲明）
- **Cleanup**：`▶ cleanup : 完成（rc=0）`

## 4. 完整性（297 Skill／1575 資源）

- `git ls-tree -r HEAD --name-only skill/` = **1575** tracked files
- 守衛（`tests/test_skl04e_patch_guard.py::FullTreeGuardTest::test_full_tree_verified`）實證：
  - 路徑集合：基準 `08bdb6f` 樹 == Target tracked 樹；無未追蹤檔案
  - 74 個品牌適配檔：span 重放結果與現況**逐位元組相等**
  - 其餘 1501 檔：與基準逐位元組相等（無未批准修改）
  - meta.json／SOURCE.md／LICENSE：與基準相等
  - SKILL.md 數量 = 297
- Manifest：467 findings（r3 重算）；Approved Patch Manifest：74 檔／352 對行／433 批准替換 token（與 Codex r2 確認值一致）
- Skill 樹與 `e8200e2`（r2 受審版本）正文一致：E5 替換內容本輪零修改（僅測試／執行器／manifest／文件變更）

## 5. 剩餘風險與未驗證事項

- Codex r2 的 28 項 REQUIRED_BEFORE_MERGE：r4 依裁決分類重建（AuthzMatrixTest 11、
  M3RestTest 6、McpToolsSdkTest 5、R2Auth03IdemReplayReauthzTest 6），電池 G2 階段
  逐項 Test ID 驗證（tools/skl04e_run_battery.sh；r3 時僅以全量執行涵蓋）
- 網路隔離：r4 已以 transport 層 NetGuard 負向測試覆蓋（tests/test_skl04e_network_guard.py）；
  執行器本身仍不設 OS 層 firewall（macOS 本機限制），以憑證剔除＋mock＋阻擋測試組成防線
- SIGKILL 不可攔截（裁決已知）；異常殘留容器以 `tools/skl04e_gc_orphans.sh` 清理
  （N11：skl04e.owned/host/run_id labels＋狀態與年齡條件，無法辨識即拒刪並給診斷）
- MCP skill_read 走 ToolCtx 直呼工具函式＋SDK 欄位 `is_error`（.venv 的 mcp SDK 版本欄位為 snake_case）
