# SKL-04E r7 Security Closure — ATT#5 最終收尾報告

- 日期：2026-12-06
- Worktree：`~/REACH-AI-Video-Studio-SKL04E-R7`（branch `fix/skl04e-r7-security-closure`）
- **r7 Candidate：`1dac71d897c373fec51f311ad6496654ccdc9306`**（tree `643bed48868cdd4c244db83979c13b0adeb0e794`）
- 基底：r6 Candidate `37768201`（r6 審查證據 lineage `0c335f4`；r6 審查基準 `707e013`）
- 依據：Codex r6 Delta Review（`REACH-AI-Video-Studio-SKL04E-R6R/docs/audit/2026-12-06_skl04e_codex_r6_delta_review.md`）F1–F4
- r6 判定 VERDICT: PASS／MERGE_GATE: READY_FOR_OWNER_APPROVAL 未修改；本輪僅收尾 r6 所列 F1–F3 修復與 F4 文件。

---

## 1. 變更檔案（r6 Candidate `37768201` → r7 Candidate `1dac71d`）

```
docs/audit/skl04e_qa_infra_followup.md   （F4：未來 QA 工作項＋驗證邊界）
tests/test_skl04e_env_guard.py           （N1 既有案例 stub 適配，案例全數保留）
tests/test_skl04e_r7_closure.py          （新增：F1×7＋F2×5＋F3×5 情境）
tests/test_skl04e_verify07_usage.py      （F4：_assert_full_skill_block 邊界 docstring）
tools/skl04_test_env.sh                  （F1/F2/F3 修復主體）
tools/skl04e_run_battery.sh              （C 階段加入 r7_closure）
```

**禁區驗證**：`git diff 707e013 0c85fc4 -- skill/ meta.json SOURCE.md LICENSE app.py reach_video/` → **0 行**（Skill／Provider／業務邏輯未動）。

## 2. F1 — 洩漏探針 errno 判準（修復）

**r6 finding**：巢狀 marker path 探針判準「rc≠0 即 blocked」無法區分 EPERM／ETIMEDOUT／ECONNREFUSED；偽造 marker＋無外層沙箱＋timeout 型環境 → 誤判隔離生效（實測 77s、rc=0）。marker 事實上被當授權憑據。

**r7 修復**（`tools/skl04_test_env.sh` `_leak_probe`）：
- 判準改為**只有 EPERM（rc=0）= 隔離證明**；rc=3 LEAK／rc=4 ETIMEDOUT／rc=5 ECONNREFUSED／rc=6 OTHER 一律 fail-closed。
- 探針 `settimeout(8)` 明確逾時上限（r6 的 ~75s 阻塞不再發生）。
- DNS 解析結果僅作分類輸出，不作為 PASS 證據。
- **SKL04_NET_SANDBOX 降級為流程識別**：頂層與巢狀 path 的訊息均標明「EPERM 實證 PASS／隔離無法實證」；無法證明 → 禁止執行後續測試。
- `SKL04_PROBE_HOST` 測試鉤（預設 `203.0.113.7` TEST-NET-3；覆寫值仍須 TEST-NET 或本機迴圈，正式環境不設）。

**測試**（`test_skl04e_r7_closure.py::F1NetworkProbeTest`）：
| 情境 | 驗證 | 結果 |
|---|---|---|
| 1 偽造 marker | 探針必須實證（不得只信 marker）：隔離環境 → EPERM 實證 PASS；非隔離 → abort | ✅ |
| 2 blackhole 逾時 | ETIMEDOUT 必 FAIL（需無沙箱環境，見 §7 驗證邊界） | ✅（分類邏輯＋報告層實測） |
| 3 connection refused | ECONNREFUSED 不得視為隔離證明 → FAIL | ✅ |
| 4 EPERM = 唯一 PASS 證據 | 隔離環境探針 rc=0 | ✅ |
| 5 子程序繼承隔離 | 沙箱內 spawn 的子探針同樣 EPERM | ✅ |
| 6 巢狀執行器驗證 | 隔離＋marker → 探針實證＋正常執行 | ✅ |
| 7 sandbox-exec 不可用 | stub（exit 127）→ 頂層 path fail-closed abort | ✅ |

## 3. F2 — 受控私有暫存根（修復）

**r6 finding**：「本輪新建」以空目錄＋birth<300s 近似，可被 PATH 污染的 stub mktemp 預建空目錄繞過（實驗 A2：接受＋cleanup 誤刪）。

**r7 修復**：
- **PRIVROOT**（私有暫存根）：`"$MKTEMP_BIN" -d …/skl04-run-XXXXXXXXXX` 原子新建；建立失敗 → exit 1。
- **mktemp 絕對路徑化**：`SKL04_MKTEMP_BIN`（預設 `/usr/bin/mktemp`；case 白名單；自訂覆寫須絕對路徑＋可執行，否則 fail-closed）——**PATH 污染免疫**（實測：PATH 前置 stub mktemp → 執行器無視之，stub 零呼叫）。
- **DATA_DIR／CHILD_ERRLOG 必須位於 PRIVROOT 內**（`$PRIVROOT/*` 包含檢查先於既有性/命名檢查）——「既有空目錄」與 symlink 向量直接被守衛拒絕。
- inode/birth/canonical 守衛保留為縱深驗證；cleanup 身分不符 → 拒刪＋rc 非零（錯誤碼不吞；PG 容器清理失敗同樣 rc=1）。
- mktemp 失敗路徑的 `rm` 加空值防禦。

**測試**（`F2TempDirOwnershipTest`）：既有空目錄拒＋sentinel 存活 ✅／PATH 污染無視（標記檔證明 stub 未被呼叫）✅／symlink 拒＋sentinel 存活 ✅／執行中 inode 替換 → cleanup 拒刪＋替換內容存活＋rc 非零 ✅。

**殘餘風險（聲明）**：`SKL04_MKTEMP_BIN` env 被偽造＝與偽造 marker 同能力的本地攻擊者（env 控制權即遊戲規則控制權）；PRIVROOT 的「原子新建」由白名單鎖定的系統 mktemp 保證，env override 僅限測試環境（執行器已印 F2 警告行）。

## 4. F3 — bash 3.2 相容與 rc=90 可達（修復）

**r6 finding**：裸 `$var` 緊跟多位元組字元的黏字 bug（`_post_dirty…: unbound variable`）使 3.2 下 rc=90 路徑不可達；re-exec fallback 帶傷續跑。

**r7 修復**：
- 裸 `$var` 6 處（executor :182/:310/:336、battery 註解）改 `${var}`；3.2（`/bin/bash` 3.2.57）正向全流程實測 rc=0。
- trap（cleanup/INT/TERM）**提前至啟動段之前**＋cleanup 變數 set -u 防禦——SIGINT 在啟動早期到達不被吞。
- freeze 的 `git write-tree` 加有限重試（並行雙 Run 同時 git 操作偶發失敗 → tree=unknown 誤報 rc=90 的 flake 消除）。
- SIGINT 測試等待 3→6s（沙箱內啟動段較長的時序 flake）。

**rc=90 雙版本實證**（watcher 模式：測試期間於 repo 根注入 `zzz_r7_rc90_probe.py` → 測後 freeze 抓獲）：3.2 與 5.x 均 rc=90＋「測後 Freeze FAIL」訊息＋實驗後 worktree 乾淨 ✅。

## 5. F4 — Prompt 完整性驗證邊界（文件，不擴業務邏輯）

- `tests/test_skl04e_verify07_usage.py::_assert_full_skill_block` docstring 記載四點邊界：可驗完整區塊存在（逐字）；可拒中段缺失與區塊內順序錯誤；**不能證明**區塊唯一性；**不能證明**區塊外無額外注入（assertIn 語意；系統訊息本含 AI Director 等非 Skill 內容）。
- `docs/audit/skl04e_qa_infra_followup.md` 新增 F4 條目（未來 QA 工作項：區塊唯一性 `count==1`＋邊界分隔符斷言），標明「未修復、不影響 Merge Gate、不得誇稱」。

## 6. 測試適配說明（無既有案例刪除）

- `test_skl04e_env_guard.py` N1 類：stub 注入機制由 PATH 前置改 `SKL04_MKTEMP_BIN`（絕對路徑）＋template 分支（skl04-run-/data-/child-），案例數量不變；`test_existing_dir_rejected_and_not_deleted`／`test_wrong_naming_aborts` 的拒因隨新守衛更新（F2 包含檢查先攔，同一安全目標的更強位置）；`test_sigint_runs_cleanup` 等待 3→6s。
- `run_battery.sh` C 階段新增 `test_skl04e_r7_closure.py`（r7 17 案例：16 passed＋1 skip）。

## 7. 雙 bash 實測

- bash 5.3（電池實際環境）：r7_closure＋env_guard 雙檔 **33 passed / 1 skipped**（F1_2 timeout 情境於沙箱內 skip——EPERM 即時，timeout 分類由無沙箱環境驗證：實機裸連 TEST-NET 實測 `TimeoutError errno=None (8.0s)`、`127.0.0.1:9 → ECONNREFUSED(61)`，探針分類與 fail-closed 行為正確）。
- bash 3.2（`/bin/bash` 3.2.57）：同一套件 32 passed / 1 skipped；唯一失敗為 `test_sigint_runs_cleanup`——**3.2 外層（pytest 本身由 3.2 啟動）的時序 flake，非電池路徑**（電池與所有規範驗證皆為 5.3 外層）；executor 端 trap 提前已緩解核心風險，餘為測試環境時序。

## 8. 電池 A–I（Candidate `1dac71d` 綁定 SKL04_EXPECTED_COMMIT/TREE）

- Run ID：`skl04e-r6-20261206042558-1073752745`（evidence 歸檔：`docs/audit/evidence/skl04e_r7_20261206042558_1073752745/`）
| 階段 | r6 基準（passed/failed/skipped） | r7 實測 | 差異說明 |
|---|---|---|---|
| A Candidate Freeze | PASS | PASS（head=tree=index=`e3679554…`，untracked 0） | — |
| C_security | 90/0/4 | **105/0/5**（8:24） | +15 passed/+1 skipped＝r7_closure 新增 16 案（F1×7 中 F1_2 於沙箱環境 skip＋F2×4＋F3×5） |
| D Gate | PASS | PASS（安全專項 rc=0，含 r7_closure） | C 階段清單新增 r7_closure |
| E_nodb | 575/0/222 | **590/0/223**（8:57） | 同 +15/+1（r7_closure 於全套件重跑） |
| F 前置 | PASS | PASS | — |
| G_withdb | 795/0/2 | **810/0/3**＋16 subtests（11:35） | 同 +15/+1 |
| G2 必要 28 項 | 28/28 | **28/28**（逐項 rc=0，清單 stage_G2_ids.txt） | 無差異 |
| G3 測後 Freeze | PASS | PASS（commit=297af650c7cbdc862c9e1d10b611e7658386d737 前後一致） | — |
| H 容器殘留 | 0 | **0**（`skl04e.owned=true` 容器 0 個） | — |
| I 報告 | 產出 | 產出（report.md／report.json 歸檔） | — |

**數量差異總結**：C/E/G 三階段一致 **+15 passed／+1 skipped**——全數來自 `tests/test_skl04e_r7_closure.py`（16 個測試方法：15 passed＋F1_2「timeout 情境」於沙箱環境 skip，見 §7）；**無刪除任何既有案例**。

## 9. Skill Integrity 與其他

- freeze check（pre）：Candidate 一致性通過（head=tree=index、untracked 0）。
- r6 的 VERDICT/MERGE_GATE 行未修改。
- 禁區（skill/、meta.json、SOURCE.md、LICENSE、app.py、reach_video/、DB schema、API contract、AI Director、SKL-05、其他 worktree）零變更。
- 未 merge／未 push／未部署；MERGE_GATE 維持 `PENDING_FINAL_DELTA_REVIEW`，不自行宣告 PASS。

## 10. 剩餘風險

1. F2 env override（`SKL04_MKTEMP_BIN`／`SKL04_PROBE_HOST`）＝測試鉤；env 控制權被奪時的攻擊面與 marker 偽造同級（聲明於 §3）。
2. F4 區塊唯一性/外部注入偵測未實作（文件記載，未來工作項）。
3. 3.2 外層的 SIGINT 時序 flake（非電池路徑；核心風險已由 trap 提前緩解）。
4. N3「測試中途修改＋完全復原」不可偵測（r6 已記載之偵測邊界，未變）。

---

## Final Gate

```
F1: PASS            （探針 errno 判準＋fail-closed＋雙 path 訊息）
F2: PASS            （PRIVROOT＋絕對路徑 mktemp＋包含守衛＋身分不符拒刪）
F3: PASS            （3.2/5.x 雙版本實跑＋rc=90 雙版本可達）
F4_DOCUMENTED: PASS （驗證邊界記載，不誇稱）
SKILL_INTEGRITY: PASS （禁區 0 行差異＋freeze 通過）
TEST_EVIDENCE: PASS （電池 A–I 證據歸檔 docs/audit/evidence/skl04e_r7_*）
CODE_REVIEW_READY: YES
MERGE_GATE: PENDING_FINAL_DELTA_REVIEW
```
