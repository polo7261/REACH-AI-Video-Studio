# SKL-04E r4 測試證據（Final Safety & Evidence Closure）

- **Candidate**：`a8bc2110be360a3873c64979b0503eb8f5b3fda9`（tree `7c79ac022a1dfe6b08cd768678a3c4ef462e980a`）
- **Branch**：`fix/skl04e-r4-final-closure`（自 r3 證據提交 `a9c5714` 建立）
- **Run ID**：`skl04e-r4-20261205215724-1073744270`（電池 A–I 同一 Run ID 綁定，見 [skl04e_r4_battery.log](skl04e_r4_battery.log)）
- **Worktree**：`~/REACH-AI-Video-Studio-SKL04E-R4`（Codex r3 審查 Worktree `SKL04E-R3` 未動）
- **Skill Tree 完整性**：`git diff a9c5714 HEAD --name-only -- skill/` = **0 檔**（凍結通過）；
  全 diff 僅 15 檔（tools／tests／docs）

## 電池結果（固定順序 A–I；正式報告 [skl04e_r4_report.md](skl04e_r4_report.md)）

| 階段 | 內容 | 結果 | rc |
|---|---|---|---|
| A | Candidate Freeze（HEAD/tree/index/tracked/untracked 載入面） | head_tree=index_tree 一致；untracked 0 | 0 |
| B | 隔離初始化（各執行器開頭：N1 fail-closed＋N2 HOME/XDG/NETRC 探針＋憑證探針） | 探針通過 | 0 |
| C | 安全專項（N1 6＋N2 6＋N3 5＋guard/alignment 全部） | **58 passed / 0 failed** / 4 skipped（verify07 DB-gated，無 DB 階段未設 TEST_DATABASE_URL） | 0 |
| D | 安全專項 PASS Gate | 通過才進 G | — |
| E | 無 DB 全套件 | **554 passed / 0 failed** / 222 skipped | 0 |
| F | 一次性 PG 前置 | docker＋image 檢查通過；身分驗證於 G 執行器開頭 fail-closed 執行並回驗 | 0 |
| G | DB 全量（一次性隔離容器；身分驗證通過；正式 DB 不可見） | **774 passed / 0 failed** / 2 skipped | 0 |
| G2 | 原 28 項 REQUIRED_BEFORE_MERGE 逐項 Test ID | AuthzMatrixTest **11/11**、M3RestTest **6/6**、McpToolsSdkTest **5/5**、R2Auth03IdemReplayReauthzTest **6/6**——逐 ID PASSED（清單見 [skl04e_r4_report.json](skl04e_r4_report.json) required28） | 0 |
| H | Cleanup 驗證（本 run_id 容器零殘留；labels 精確識別） | 0 殘留 | 0 |
| I | 最終證據報告 | 本檔＋report.json/md | 0 |

- skipped（with-db，2）＝既有 R3 Router Contract（S2 未實作）——與裁決一致，**無新增未解釋 skipped**
- 測試數 774（r3 為 747）：+27 來自 N1/N2/N3/N6/N7/N9 新增測試，符合裁決「不得硬性要求等於 747」

## N1–N11 修復摘要（詳 commit `a8bc211`）

| Finding | 修復檔案 | 最小修復 | 正向/負向測試 |
|---|---|---|---|
| N1 | tools/skl04_test_env.sh | require_data_dir fail-closed（空/不存在/repo 內/非本輪命名/HOME 下 → 中止；不回退 ROOT/data） | 正向 1／負向 5（stub mktemp；test_skl04e_env_guard.py::N1DataDirFailClosedTest） |
| N2 | 同上＋tests/test_skl04e_network_guard.py（新） | HOME/XDG/NETRC 全指向本輪隔離目錄；NetGuard 於 socket.connect 阻擋非 loopback | 正向 1（loopback 放行）／負向 5（.netrc 繼承、public_config 冷啟動 LAN GET、未宣告端點、Mock 未命中 fallback、真實 .netrc 不可達） |
| N3 | tools/skl04e_freeze_check.sh（新）＋tests/test_skl04e_freeze_check.py（新） | index/staged/tracked/untracked 載入面全檢；guard_lib＋工具鏈 git 顯式 `-c core.quotepath=false`（env -i 隔離 HOME 後全域設定不可依賴——執行中發現並修復的實例） | 正向 2／負向 3（dirty/staged/untracked .py） |
| N4 | tools/skl04e_run_battery.sh（新） | 固定順序 A–I＋RUN_ID 綁定；證據寫 repo 外；G2 重建 28 項逐項 Test ID | 本電池即證據 |
| N5 | tools/skl04e_build_patch_manifest.py | occurrence 級關聯索引（路徑/行/品牌/occurrence；同 finding 可覆蓋同行多 occurrence；同品牌多 finding 輪替）；xref_report 落檔 | **關聯修正 43＋fallback 10＝53**（與 Codex 指出數一致）；433 span 全交叉引用＋重放逐位元組相等（未動 Skill 正文） |
| N6 | tests/test_skl04e_verify07_usage.py::N6RealChatRouteTest | 5 例走真實 `POST /api/projects/<pid>/director/<conv>/chat`；僅 mock providers.chat；完整正文（含尾段 200 字）驗證；未知 slug 剝除；未選不注入；草稿跨專案隔離 | 正向 4／負向 2 |
| N7 | tests/test_skl04e_patch_guard.py | 負向測試改 `base.index(b"...")` 實際定位（修「透過 LibImage」offset 9→7 的假陽性）；新增 N7PositiveControlTest 3 例（正確 span+正確值接受／漏空格拒／錯誤 span 拒） | 正向 1／負向 2 |
| N8 | 執行器 labels＋tests/test_skl04e_env_guard.py | 容器 labels（skl04e.owned/host/run_id）＋精確 CID 清理；雙 Run 並行測試（各自容器清理、run_id 相異、他人容器不動） | 雙 Run 並行 1／負向（殘留驗證） |
| N9 | tests/test_skl04e_verify07_usage.py | 受限案例改臨時 fixture＋`appmod.SKILLS` 注入；**不再還原式寫入真實 meta.json**；正常／失敗路徑均驗證真實樹不變 | 正向 1／負向 1 |
| N10 | docs/audit/* | r3 證據連結補 `evidence/`；222/220 分類更正（220 DB-gated＋2 Router Contract）；provider mapping 對齊正式品牌裁決（品牌改寫已執行／能力映射仍草案；Provider/Model ID 不變） | — |
| N11 | tools/skl04e_rescan_manifest.py＋tools/skl04e_gc_orphans.sh（新） | `by_loc` 無條件初始化（UnboundLocalError 修復）；GC 以 labels＋狀態＋年齡判斷，無法辨識即拒刪並給診斷；--dry-run／--run-id | dry-run 冒煙通過（無標籤容器 → 無事可做） |

## 隔離證據（日誌實錄）

- 執行器 header：run_id／candidate SHA＋tree＋dirty／worktree／執行器 sha256／指令（各 stage log）
- G 階段：容器 cid＋labels、DB 身分驗證通過（db/user/port 一致、正式 DB 不可見）、
  憑證探針（24 名未進子程序）、N2 探針（隔離 HOME/XDG、NETRC 未繼承）
- Cleanup：rc=0；H 階段以 run_id label 驗證零殘留
- dirty 旗標：全部 stage 皆 clean（r4 證據先行寫入 repo 外 /tmp）

## 剩餘風險

- OS 層 firewall 未設（macOS 本機限制）——以憑證剔除＋mock＋NetGuard 阻擋測試組成防線
- SIGKILL 不可攔截（裁決已知）；殘留由 skl04e_gc_orphans.sh 依 labels 安全清理
- G2 逐項對照係依 r4 裁決 §6 的類別與數量重建（11/6/5/6＝28），非 Codex 原始清單檔
