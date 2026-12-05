# SKL-04E r6 — Final Independent Delta Review（Codex 立場）

- 日期：2026-12-06
- 審查者：獨立架構／安全／QA 審查（本輪 Delta Review）
- 審查對象鎖定（ATT §1）：
  - Candidate：`37768201e2fbf6c399f41fabb5876e424aeac5d9`（branch `fix/skl04e-r6-final-blockers`，base `707e013`）
  - Candidate Tree：`34f73cea9bf11c07460ceb8c30c3f9a339d65ba7`
  - Evidence Commit：`0c335f49bcb083ec19ce9e57b317f716db7baac1`
  - Run ID：`skl04e-r6-20261206011631-1073750570`
- 本輪範圍：r5 阻擋項 N1／N2／N3／N6／N11 的限定 Delta Review＋本輪修改直接引入的回歸／安全風險／證據完整性。
- 本審查未修改任何程式／skill／既有測試；未 commit／merge／push；未觸正式 DB／DATA_DIR／Provider／LAN ComfyUI／Port 35350。

---

## 1. Candidate 與 Evidence 身分核對 — PASS

審查 worktree：`~/REACH-AI-Video-Studio-SKL04E-R6R`（detached，見第 9 節）。

| 檢查 | 命令 | 結果 | rc |
|---|---|---|---|
| HEAD == Candidate | `git rev-parse HEAD`（R6R） | `37768201e2fbf6c399f41fabb5876e424aeac5d9` | 0 |
| Tree SHA | `git rev-parse 'HEAD^{tree}'` | `34f73cea9bf11c07460ceb8c30c3f9a339d65ba7`（完整 40 碼，與聲明 `34f73cea` 一致） | 0 |
| Base ancestry | `git merge-base --is-ancestor 707e013 HEAD` | base 為 Candidate 祖先 | 0 |
| Evidence ancestry | `git merge-base --is-ancestor HEAD 0c335f4…` | Evidence 直接在 Candidate 之上 | 0 |
| 鏈 | `git log --oneline 707e013..0c335f4` | `0c335f4` ← `3776820` ← `707e013`（僅兩個 commit） | 0 |
| Evidence 樹未混入測試 | 審查 worktree checkout 停在 `3776820`，`git status --short` = 0；evidence 檔僅以 `git show 0c335f4:…` 讀取 | Candidate 測試樹乾淨 | 0 |
| Evidence 內容 | `git diff 37768201..0c335f4 --name-only` | 14 檔全在 `docs/audit/`（13 個 evidence log/json/md＋`skl04e_test_evidence_r6.md`），零程式檔 | 0 |

## 2. Skill Integrity — PASS

| 檢查 | 命令 | 結果 |
|---|---|---|
| skill/ 樹零變更 | `git diff 707e013 37768201 -- skill/` | 0 行（空 diff） |
| 禁區檔案 | `git diff 707e013 37768201 --name-only -- skill/ meta.json SOURCE.md LICENSE` | 0 檔 |
| 正式業務邏輯 | `git diff 707e013 37768201 --name-only -- app.py reach_video/` | 0 檔 |
| Provider ID／mapping | Candidate diff 24 檔清單（見下）不含 provider mapping／憑證／設定檔 | 不變 |
| Candidate 變更面 | `git diff 707e013 37768201 --name-only` | 僅 `tools/`（4 腳本）＋`tests/`（5 測試檔）＋`docs/audit/skl04e_qa_infra_followup.md` |
| Evidence commit 未含程式修改 | `git diff 37768201..0c335f4 --name-only` | 全為 `docs/audit/`，零程式檔 |
| r5 span replay 證據適用性 | `skill/`、`app.py`、`reach_video/` 自 `707e013`（r5 審證基準）起零變更 → r5 的 433 span replay 與 Skill Integrity 結論仍適用本輪 Candidate | 適用 |

## 3. 五項阻擋項逐項判定

### N1：隔離目錄及 Cleanup — PASS（1 項 residual risk：F2）

**代碼審查**（Candidate `tools/skl04_test_env.sh`）：
- mktemp 以獨立呼叫取 rc：`:150-153`（`DATA_DIR="$(mktemp …)" || _DATA_RC=$?`；rc≠0 → fail-closed exit 1，實測見下）。
- 「本輪新建」判準：`require_data_dir()` `:222-240`（存在＋非 repo 內＋owner）；空目錄＋birth<300s 檢查 `:134-166` 一帶；身分記錄（inode＋birth）`:207-209`、cleanup 前比對 `:272-298`。
- CHILD_ERRLOG 專屬命名＋owner＋可寫檢查 `:228-236`。

**獨立負向實驗**（審查專屬暫存 `/tmp/r6r-n1`；stub 以 PATH 前綴注入，於 `/bin/bash` 3.2 顯式執行以繞過本機 bash 5.3 的 mktemp builtin——見 F3 說明；目標固定 Candidate 樹）：

| # | 向量 | 操作 | 實測結果 | 判定 |
|---|---|---|---|---|
| A2 | stub mktemp 回「既有空目錄、<300s」 | 接受並執行，cleanup 將其刪除 | `▶ DATA_DIR : /tmp/r6r-n1/prenew3-…`→`cleanup 完成 rc=0`→目錄已刪 | **缺口證實 → F2（residual，非阻擋）** |
| A2b | 既有「非空」目錄 | 拒絕 | `❌ N1 fail-closed：DATA_DIR 非本輪新建（目錄非空…）`；目錄存活 | ✓ |
| C | stub 回 symlink→含 sentinel 目錄 | 拒絕（非空），sentinel 存活 | `❌ 非本輪新建…`；`sentinel 存活; target 存活` | ✓ |
| C2 | stub 回 symlink→空 target（<300s） | 被接受（stat 跟隨 symlink）；cleanup 僅刪 symlink 本體 | `symlink 本體 已刪; target 存活` | ✓（rm -rf 不跟隨 symlink，target 內容不受損） |
| D/D2/D3 | 執行中替換／路徑缺失窗口 | 均被 require/cleanup 的身分驗證 fail-closed 擋下 | `❌ DATA_DIR 不存在`／`❌ 非本輪新建`；注入檔存活 | ✓ |
| — | stub 有效性（證明守衛執行，非測試提前退出） | 每個負向實驗的拒絕訊息均帶 N1 標籤且在 require_data_dir 階段發出（非測試自身 abort） | 見各列 ❌ 訊息 | ✓ |
| — | 交付方測試重放 | `N1DataDirFailClosedTest` 7/7 PASSED（evidence commit 上重放，程式 blob 與 Candidate 逐位相同——`git diff 37768201 0c335f4 -- tools/ tests/ reach_video/ app.py` = 0 行） | rc=0 | ✓ |

**F2（residual risk，非阻擋）**：ATT §4.3 的答案——birth<300s＋空目錄**不足以絕對證明**「由本程序建立」：攻擊者（或 stub）可預建一個 60 秒前的空目錄，executor 會接受、並在 cleanup 時 `rm -rf` 它（實驗 A2）。攻擊面＝**PATH 污染**（stub mktemp）；正式環境 mktemp 名隨機不可預測、單機單人測試環境 → 影響為「刪除一個恰好空且剛建立的他人目錄」，機率與影響均低。非阻擋；建議下一輪以「mktemp 傳回前後 `stat` 對照（呼叫前不存在→呼叫後存在）」取代時間近似。
**TOCTOU**：cleanup 的 `stat` 身分比對與 `rm -rf` 之間存在微秒級競態窗口（shell 無法原子化）；需本地攻擊者精確競態，同 F2 場景，記 residual。**sentinel 不變**：拒絕 cleanup 的所有情境（C/C2/D/D2/D3）中審查者 sentinel 均存活。

### N2：OS-level Network Isolation — PASS（1 項 finding：F1）

**代碼審查**（`tools/skl04_test_env.sh :244-332`）：
- `deny network*`＋`allow network-bind`＋`allow network-inbound`＋`allow network-outbound (remote tcp "localhost:*")`＋登記端點 literal socket（`:401-491` 段）。
- sandbox-exec 不可用 → fail-closed exit 1（`:250-253`）。
- child env 白名單 `:56-58`＋`build_child_env()` `:224-248`：`env -i` 後僅白名單變數；**無任何 proxy 變數**（http_proxy/HTTPS_PROXY/ALL_PROXY 不繼承）；HOME/XDG 一律指向本輪隔離目錄（`.netrc`／SDK 憑證不繼承）。

**獨立 Seatbelt 實驗**（審查者自建 profile＋審查專屬 loopback listener，不經執行器，`/tmp/r6r-n2`）：

| 探針 | 實測 | 判定 |
|---|---|---|
| TCP connect → TEST-NET `203.0.113.7:9` | `errno=1 type=PermissionError`（**EPERM，即時拒**） | ✓ 非 timeout（60）非 refused（61） |
| `connect_ex` 同址 | `rc=1`（EPERM） | ✓ |
| UDP sendto → TEST-NET | `errno=1` | ✓ |
| DNS `getaddrinfo("example.com")` | `gaierror` | ✓ |
| IPv6 → `2001:db8::1` | `errno=1` | ✓ |
| loopback → 審查專屬 listener | `ALLOWED`（正向控制） | ✓ |
| `/usr/bin/curl` 子程序 → TEST-NET | `rc=7`（1ms 內被 OS 擋） | ✓ 繼承沙箱 |
| python 子程序 `connect_ex` | `rc=1` | ✓ 繼承沙箱 |

- **正式 LAN／Provider 無法到達**：TEST-NET 端點 EPERM；env 白名單無 proxy；`public_config`/`verify07` 路徑由 N2SeatbeltTest（12/12 重放通過）以同法驗證（LAN `connect_ex` 被 EPERM 擋、subprocess 繼承）。
- **network-bind／network-inbound 全放行**（macOS Seatbelt 語法無位址 filter）：測試程式可 bind 任意位址／接受入站。單機測試環境下風險低；對外連出仍被 `deny network*` 擋（上述實證）。記 residual。
- **loopback 間接逃逸**：本機代理可被連（loopback 放行），但 child env 無 proxy 變數、測試代碼不主動使用代理 → 無自動逃逸路徑。記 residual（惡意測試代碼本可任意連 loopback——超出隔離目標）。

**F1（finding，非阻擋）**：**巢狀執行器 marker path 的洩漏探針無法區分 EPERM 與 timeout**。實測：偽造 `SKL04_NET_SANDBOX=1`＋無外層沙箱 → 巢狀 path 以裸探針（未 sandbox）連 TEST-NET → 無沙箱下連線**阻塞 ~75 秒**後 ETIMEDOUT（rc=60）→ 探針判準「rc≠0 即 blocked」**誤判為隔離生效**（全程 77s、rc=0）。攻擊前提：攻擊者控制 env 偽造 marker（marker 是流程識別被當授權憑據使用——ATT §5「marker 是否僅為流程識別」的答案：**否，目前被賦予跳過 sandbox 的授權效果**）。緩解：真實洩漏場景（連可達的正式服務，如 LAN ComfyUI）→ 探針 rc=0 → fail-closed abort（行為正確）；頂層 path（電池實際路徑）探針在沙箱內 EPERM 即時 rc=1，判準正確。建議：探針改為檢查 `errno==EPERM(1)`；timeout／refused 一律視為「無法證明隔離」→ fail-closed；長期將 marker 降級為純日誌識別。

### N3：Candidate Freeze — PASS

**代碼審查**：
- 執行器強制 `--expect-commit/--expect-tree`，缺即 exit 1（`tools/skl04_test_env.sh :108-127`）；HEAD≠expected、index/tree≠expected、tracked 髒、staged、載入面 untracked（`--untracked-files=all` 遞迴）五路 fail-closed。
- `tools/skl04e_freeze_check.sh :37-52`：比較 HEAD_SHA／HEAD_TREE／INDEX_TREE 三者；不自行取「當下 HEAD」當 expected（expected 必由呼叫端傳入）。
- 電池 `tools/skl04e_run_battery.sh :55-60`：`SKL04_EXPECTED_COMMIT/TREE` 缺即 fail——expected 由**可信呼叫端**（本輪為審查對象外的交付流程）指定；電池 A（測前）與 G3（測後 `--post`）雙 Freeze，各自獨立 stage log（`skl04e_r6_stage_A_freeze.log`、`skl04e_r6_stage_G3_post_freeze.log`）。

**獨立實驗**（審查 worktree＝Candidate 樹本身）：

| 實驗 | 結果 | rc |
|---|---|---|
| `--post` 乾淨樹 | `✅ freeze: Candidate 一致性驗證通過（測後）` | 0 |
| `--post`＋root untracked `.py` | `❌ freeze: 可能影響程式載入的 untracked 檔案： untracked_review_probe.py` | **1** |
| `--post`＋**巢狀** untracked `sub_probe/nested.py` | 抓到 `nested.py`（遞迴驗證 ✓） | 1 |
| `--post`＋錯 expected commit（`000…0`） | `❌ freeze: HEAD … ≠ expected commit 000…` | 1 |
| executor 測前擋載入面 untracked | `❌ N3 fail-closed：可能影響程式載入的 untracked 檔案` | 1 |
| **rc=90 傳遞**（watcher 在測試期間於 repo root 落 probe，executor cleanup 測後 Freeze 抓到） | `❌ N3 測後 Freeze FAIL：Candidate 在測試期間被竄改（sha=… tree=… dirty=0）` → **執行器 exit 90**；`run_stage` 原樣回傳（`run_battery.sh :45-51` `rc=$?; record_stage; return $rc`）→ 電池 fail。實驗後 `git status --short`=0 | **90** |
| 電池 G3 正向證據 | `stage_G3_post_freeze.log`：FREEZE head/tree/index 與測前全等，rc=0 | 0 |

**偵測邊界（聲明，不誇稱）**：Freeze 僅驗證「測試結束當下」的最終狀態；**測試中途修改＋完全復原不可偵測**（無逐段 snapshot／hash chain）。G3 能保證的是：結束時 Candidate 樹與 expected 一致。

### N6：Prompt 完整性 — PASS（設計邊界聲明：F4）

**代碼審查**（`tests/test_skl04e_verify07_usage.py`）：
- expected 來源：`_expected_block()` `:375-378` 在 `test_request_context` 內呼叫**業務函式** `appmod._skill_prompt(slug)`（`app.py:2962` 一帶）——非由實際輸出反推、非測試自寫字串。
- `_assert_full_skill_block()` `:380-390`：`assertIn(expected, sys_msg)`——完整區塊逐字比對。
- 負向控制 `test_middle_truncated_prompt_rejected` `:405-415`：保留前 500＋REACH 行＋尾 200 的截斷假 Prompt 必被拒（重放通過）。
- 注入點 `app.py:3153/4108`：`system += "\n\n" + _skill_prompt(...)`——區塊以固定分隔注入。

**獨立向量實驗**（審查 worktree 直接呼叫 helper，expected 9,949 字）：

| 向量 | 實測 | 判定 |
|---|---|---|
| 順序調換（前後半對調） | helper FAIL（被拒） | ✓ |
| 中段缺失（500＋尾 200） | helper FAIL（被拒） | ✓ |
| 額外注入（區塊後加 `[INJECTED]`） | helper PASS（綠） | **F4** |
| 重複片段（整塊重複） | helper PASS（綠） | 同 F4 |
| Unicode normalization | `_skill_prompt` 與比較皆為 Python str 逐位（NFD 後逐位相同＝無自動 normalization；契約＝無 normalization） | ✓ 明確 |
| 截斷上限 | 正文含 header 9,949 字 < `_skill_prompt` 的 24,000 截斷上限 → 驗證涵蓋全文 | ✓ |

**F4（設計邊界，資訊級）**：`assertIn` 語意＝「系統訊息**包含**完整 Skill 區塊」，不驗證「無額外內容」。系統 prompt 本就含 AI Director 指令（非 Skill 部分），完全相等比較不可行；且注入點固定（`system += "\n\n" + _skill_prompt(...)`），「區塊內加料」與 expected 同源（同函式產出）——r5 指控的「截斷／壓縮」向量已被本輪修復，區塊外附加內容本不在 N6 驗證目標內。報告如實聲明，不誇稱「無額外注入偵測」。

### N11：GC Orphan Safety — PASS

**代碼審查**（`tools/skl04e_gc_orphans.sh`）：
- `--run-id` 僅過濾 `:45-53`（不匹配→continue；running 檢查在其後，**不得繞過**成立）。
- running 一律跳過 `:69-72`；缺 host label 拒刪 `:56-58`；缺 run_id 拒刪 `:59-62`；非本機 host 略過 `:63-68`。
- `docker rm`（**無 -f**）`:83`；rm 失敗 → `❌ 刪除失敗…請人工確認`＋`exit 1` `:87-88`（不宣告零殘留——H 階段另行獨立驗證）。
- `while IFS= read -r`＋`${}` 防禦＋re-exec（bash≥4）。

**獨立實驗**（審查專屬 stub docker，`/tmp/r6r-n11`；/bin/bash 3.2 顯式執行）：

| 情境 | 實測 | rc |
|---|---|---|
| `/bin/bash -n` 語法檢查（GC／executor／battery／freeze_check 四腳本） | 全部通過 | 0 |
| 超齡**停止**容器（host/run_id label 齊） | `已刪除: ctr-old-1 … run=run-old state=exited`；`GC 完成：刪除 1` | 0 |
| 超齡 **running** 容器（`--run-id` 也不繞） | `略過（running 一律不刪）`；`刪除 0、略過 1` | 0 |
| 缺 host label | `拒絕刪除（所有權不明…）`／`略過`（不刪） | 0 |
| **list→inspect→rm 競態**（inspect 失敗→空值） | 不刪（fail-safe；有 `--run-id` 時因過濾 continue，無 `--run-id` 時走「所有權不明拒刪」） | 0 |
| bash 3.2 **實跑**（非僅語法） | 上述三情境皆在 3.2 完成且行為正確 | 0 |

交付方 `TestGcOrphans` 7/7 重放通過（evidence commit 上，rc=0）。

## 4. 新發現的回歸／安全缺陷（本輪全部非阻擋級）

| # | 嚴重度 | 描述 | 建議 |
|---|---|---|---|
| F1 | 中低 | N2 巢狀 marker path 探針無法區分 EPERM/timeout；偽造 marker＋無外層沙箱＋timeout 型環境下誤判「隔離生效」；marker 事實上被當授權憑據 | 探針檢查 errno==EPERM；timeout/refused 一律 fail-closed；marker 降級為日誌識別 |
| F2 | 低 | N1「本輪新建」以空目錄＋birth<300s 近似，可被剛建立的既有空目錄滿足（實驗 A2：接受＋被 cleanup 刪除）；攻擊面=PATH 污染 | mktemp 呼叫前後 stat 對照（呼叫前不存在）取代時間近似 |
| F3 | 中低 | 執行器 re-exec 找不到新版 bash 時 fallback 帶傷續跑：`/bin/bash` 3.2 顯式執行時 `:310` 報 `_post_dirty…: unbound variable`（`:304` 註解行全形括號觸發 3.2 multibyte 吃行 bug；locale export 防禦無效）→ rc=1（fail-closed 性質保住、非假綠），但 **rc=90 路徑在 3.2 環境不可達**。電池實際環境（bash 5.3）不受影響，電池證據有效 | re-exec 找不到新版 bash 時應直接 fail-closed exit（明確訊息）；或全檔註解 ASCII 化 |
| F4 | 資訊 | N6 helper 對「區塊外額外注入／整塊重複」為綠（assertIn 語意）；注入點固定且 expected 同源，r5 指控向量已修 | 報告聲明即可；如需更強可加「區塊邊界（分隔符）」斷言 |

**回歸檢查**：本輪 diff 僅 tools/tests/docs；五項 targeted 測試重放 rc=0（見第 6 節）；電池 C（90/0/4）較 r4（58/0/4）增加 32 個測試＝本輪新增 N1 7＋N2 12＋N3 11＋N6 2 等，無既有測試被改動或刪除（`git diff 707e013 37768201 --stat -- tests/` 顯示僅增補與既有檔內擴充）。

## 5. Skill Integrity 判定

**PASS**（見第 2 節逐項）。r5 的 433 span replay 與 Skill Integrity 證據對本輪 Candidate 仍適用（相關檔面零變更）。

## 6. 測試證據一致性 — PASS

**核對方式**：evidence 檔自 `git show 0c335f4:docs/audit/evidence/…` 讀取（不混入測試樹），逐項比對交付聲明。

| 聲明 | evidence 實載 | 一致 |
|---|---|---|
| Run ID 綁定 | `skl04e_r6_battery.log` 首行與全程同一 `run_id=skl04e-r6-20261206011631-1073750570` | ✓ |
| Candidate SHA 綁定 | `stage_A_freeze.log`：`FREEZE head=37768201… head_tree=34f73cea… index_tree=34f73cea… untracked_nonloading=0 mode=pre`；battery log `HEAD=37768201…` | ✓ |
| A–I 全 rc=0 | 階段序列 A_freeze→C_security→E_nodb→G_withdb→G2×4→G2_required28→G3_post_freeze→H_cleanup_check→I_report 全 `rc=0`（B 為各執行器開頭環境初始化，無獨立 stage，與 r4 電池設計一致） | ✓ |
| C 90/0/4 | `stage_C_security.log`：`90 passed, 4 skipped in 449.86s`；4 skipped＝`SkillReferenceLifecycleTest` 4 項（DB-gated verify07——與聲明原因一致） | ✓ |
| E 575/0/222 | `stage_E_nodb.log`：`575 passed, 222 skipped`；skip 抽樣＝`TEST_DATABASE_URL 未設定`（DB-gated） | ✓ |
| G 795/0/2 | `stage_G_withdb.log`：`795 passed, 2 skipped, 16 subtests passed`；2 skipped＝`test_router_contract.py` R3 未實作（契約先行） | ✓ |
| G2 28/28 | `stage_G2_ids.txt` 28 項；逐類 11＋6＋5＋6 全 PASSED | ✓ |
| G3 PASS | `stage_G3_post_freeze.log`：head/tree/index 與測前全等 | ✓ |
| H 零殘留 | `✅ H 通過：本 run_id 容器零殘留` | ✓ |
| 階段順序 | 時戳單調遞增（01:16:31→01:44:52），無跳段 | ✓ |

**獨立重放**：`bash tools/skl04_test_env.sh --expect-commit … -- pytest tests/test_skl04e_{env_guard,network_guard,freeze_check,gc_orphans,verify07_usage}.py -q` → rc=0（於 evidence commit 重放；程式 blob 與 Candidate 逐位相同——`git diff 37768201 0c335f4 -- tools/ tests/ reach_video/ app.py` = 0 行）。R6 worktree 在 R6R 審查全程未被寫入；實驗後 `git status --short`=0。

**審查執行器白名單限制（聲明）**：執行器 `EXPECTED_WTS`（`tools/skl04_test_env.sh :39`）僅允許 SKL04/SKL04E/R4/R6 四目錄名——審查 detached worktree（R6R）內無法呼叫執行器（fail-closed，設計行為）。因此執行器相依的重放於 R6 原地（HEAD=0c335f4，tree `76bbd04d`）執行，並以「blob 逐位相同」證明等同 Candidate；審查者全程未在 R6 建立任何持久檔案（實驗 stub／probe 皆在 /tmp，R6 內的臨時 probe 檔即建即清，終態 status=0）。

**雜湊**：執行器檔案 sha256 於執行時印出（`▶ 執行器 : …/skl04_test_env.sh（sha256 2b817917…86ddc3）`），與 Candidate 樹中該檔一致（同一 worktree 檔案）。

## 7. QA-Infra Follow-up 是否影響 Merge Gate — NON_BLOCKING

`docs/audit/skl04e_qa_infra_followup.md`（Candidate 內，97 行）逐項檢查：

| 項 | 原始問題 | 可重現證據 | 影響範圍 | 剩餘風險 | 最小修復 | Merge Gate 影響 |
|---|---|---|---|---|---|---|
| N5 跨品牌錯引 | ✓（10 筆逐筆表：檔案/行/offset/錯引 Finding/實際內容） | ✓（表格即重現路標） | ✓（僅審計元資料；不觸 span 重放/Skill 執行/隔離） | ✓（追溯鏈查證效率） | ✓（補 Manifest＋拒跨品牌 fallback fail-closed） | 明示不擋（獨立工作項） |
| N8 sentinel/baseline | ✓ | ✓（r5 finding 描述＋現行多層防護清單） | ✓（縱深防禦再加強） | ✓（低） | ✓（baseline 清單＋GC 刪除前 inspect 診斷） | 明示不擋 |
| N10 證據文件勘誤 | ✓（6 筆逐筆表） | ✓（檔案:行號） | ✓（文檔連結/文字） | ✓（r4 日誌本體完整） | ✓（勘誤公告＋r6 起新慣例） | 不擋 |

- N10 中兩項標記「**已於 r6 修正來源**」經核對屬實：G2 `_g2_t0` 於執行**前**記錄（`run_battery.sh :122→126`）；C 階段實際指令含七個測試檔（`stage_C_security.log` ▶指令行）。
- 文件明示依 r5 裁決「FOLLOW_UP 不擋 merge，但必須成文」；**未將任何未實作項標記為已修復**。
- 無 Follow-up 項構成直接安全阻擋或導致本輪證據失效。

## 8. 剩餘風險及未驗證事項

- F1／F2／F3／F4 如上（皆非阻擋級；建議列入下一輪修復清單）。
- N1 TOCTOU 微窗口、N2 network-bind/inbound 全放行、loopback 代理理論逃逸——皆記 residual（見各節）。
- **未驗證事項**：N3「測試中途修改＋完全復原」不可偵測（偵測邊界，非缺陷）；N1 birth-time 近似在「PATH 污染＋預建空目錄」場景的可繞過性已**實測重現**（F2），非未驗證，但屬已知可繞。
- 本審查未重跑完整電池（交付方 A–I 證據完整、逐項一致、五項 targeted 已獨立重放通過——依 ATT §10「優先重放 targeted tests，再判定是否需要重跑完整電池」，判定**不需要**）。

## 9. 審查 Worktree 最終狀態

- 路徑：`/Users/sky/REACH-AI-Video-Studio-SKL04E-R6R`（detached HEAD @ `37768201e2fbf6c399f41fabb5876e424aeac5d9`）。
- `git status --short`：僅本報告檔（`?? docs/audit/2026-12-06_skl04e_codex_r6_delta_review.md`）——**未 commit**（依 ATT §2）。
- 審查全程產生的暫存資源皆在 `/tmp/r6r-n1`、`/tmp/r6r-n2`、`/tmp/r6r-n11`（審查專屬，可全刪）；未觸 R6/R5/R3/main 等任何既有 worktree 的內容（R6 原地讀取＋/tmp 實驗，終態 `git status --short`=0）。
- 未 merge、未 push；結論交使用者裁決。

---

## 最終 Gate

```text
CANDIDATE_IDENTITY: PASS
SKILL_INTEGRITY: PASS
N1: PASS
N2: PASS
N3: PASS
N6: PASS
N11: PASS
TEST_EVIDENCE: PASS
QA_INFRA_FOLLOWUP: NON_BLOCKING
VERDICT: PASS
MERGE_GATE: READY_FOR_OWNER_APPROVAL
```

附註：VERDICT 為 PASS 係基於「五項阻擋項全部獨立驗證通過＋新發現 F1–F4 皆非阻擋級（前置場景特定、正式流程不受影響）」。F1–F3 建議由所有者決定是否列為 r7 修復項。本審查不自行合併。
