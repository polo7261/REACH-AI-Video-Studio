# 待派工單（2026-12-03）

| # | 工單 | 專案 | 交給 | 狀態 |
|---|---|---|---|---|
| 1 | PUB-01 r1 退修 | REACH-AI-Video-Studio | OMP | 待派 |
| 2 | P0 doc gate0 r4 | REACH-AI-BOX | 文件 agent | 待派 |
| 3 | SKL-01 chaoge-storyboard | REACH-AI-Video-Studio | OMP | 待派（先確認授權） |
| 4 | BLK-P0 調查 | REACH-AI-Video-Studio | OMP | 待派（全文見 blocking-studio-v030-phase0.md §2） |

---

## 1. PUB-01 r1 退修

```
PUB-01 r1 退修（Codex VERDICT: FAIL）。分支 feat/pub-01-public-browse，worktree ~/REACH-AI-Video-Studio-pub01。只修以下，修完停，不 push／不 merge。

P1
1. app.py:929 /api/projects 的 public 過濾須再套用 PAT workspace_allowlist（與 app.py:121 單筆讀取、http.py:241 語意一致）；補測試：限縮 token 列表不得出現 allowlist 外的 public 專案。

P2
2. app.py:4149 /media/<pid>/<name> 改用既有 _MEDIA_NAME＋resolve＋symlink containment（app.py:2304 同一套）；補 symlink 逃逸測試。
3. app.py:1103 匿名／非成員讀 public 不得觸發 store.py:283 惰性遷移落盤：改用唯讀載入路徑；補測試：匿名 GET 前後 REACH_DATA_DIR 檔案 mtime/sha256 不變。
4. /api/projects、/api/projects/<pid>、/media/<pid>/* 加 Cache-Control: private, no-store（或 no-cache）＋Vary: Cookie, Authorization；補 header 斷言。

P3（順手）
5. http.py:95 PUB_READ_WINDOW 接進 _rate_limited() 或刪除；done.md 註明「代理後部署需設定可信 X-Forwarded-For，否則匿名共用 bucket」。
6. test_iam.py:49/231 補一筆 private fixture，避免 all(...) 空列表恆真。

紅燈先行；隔離測試庫；回報完整 pytest 數字，新增 commit「fix(pub-01-r1): …」，更新 done.md。
```

修完後 Codex r2（在 -pub01 worktree 內跑，只驗以上 6 項）。

---

## 2. REACH-AI-BOX P0 doc gate0 r4

```
P0 doc gate0 r3 退修（Codex VERDICT: FAIL，僅 R3-P1-01）。只改文件，修完停。

R3-P1-01：統一 runtime gate 定義（採方案 A）
- _runtime_required(module) =
  (requires ∪ 必選 dependencies ≠ ∅)
  ∨ (enabled(module) ∧ enabled_capabilities ∩ provides.capabilities ≠ ∅)
- 同步修正：
  07-template-module-contract.md:127（定義）、:190／:200（Office Vision 範例與說明需與新定義一致）
  13-office-capability-coupling.md:89-91
  11-p0-work-orders.md B0-R1（驗收條件寫入新定義與兩個測試情境：requires 空但有 capability 勾選→啟動；全未勾選→不啟動）
  00-decisions.md D-14 描述
- 全 docs 掃描舊說法：git grep -n "_runtime_required\|聚合非空" -- docs

另：Codex 指出 R2 Codex 報告在 index 但未進 c962bb3 tree——確認是否應 commit；若應保存，併入本次 commit。

交付：新 commit「docs(p0-gate0-r4): runtime gate 定義統一（R3-P1-01）」，更新完工報告，附 git grep 結果。
```

修完後 Codex r4（只驗 R3-P1-01，並確認無新矛盾）。

---

## 3. SKL-01 chaoge-storyboard 納入 Skill 庫

派工前：確認原作者「超级AI客」是否允許二次散布與修改；未確認前於第 1 步加「僅供內部使用，Skill 庫標為私有」。

```
【SKL-01】chaoge-storyboard 納入 REACH Skill 庫＋接 AI 導演——修完停，不 push／不 merge

來源：~/Downloads/AI 制作/chaoge-storyboard（SKILL.md、references/{workflow,storyboard-schema,quality-control}.md、scripts/{analyze_source,estimate_timeline}.py、agents/openai.yaml）
新分支：feat/skl-01-chaoge-storyboard（自最新 main），專用 worktree＋專用測試庫，禁碰正式 reach_iam。

0. 先盤點（不寫程式）
- 讀現有 Skill 庫格式：Skill 存放位置、/api/skills 載入方式、既有 Skill 範例結構。
- 讀 M3 directorv3 的 proposal／production package 資料結構與匯入路徑（含 MCP 入口）。
- 回報兩者對照表後再動工。

1. 轉換
- 簡體 → 繁體（OpenCC s2twp），人工複核術語：景別／機位／運鏡用台灣影視慣用語；禁止改動規則語意與數字門檻（4 字/秒、3,000/12,000/20,000/50,000 字門禁等）。
- agents/openai.yaml → REACH Skill 格式；保留 metadata author「超级AI客」與 version 1.1.0（來源標註）。
- 兩支 scripts 原樣保留邏輯，改為後端可呼叫模組（純計算，不得加入網路／subprocess）；補單元測試。

2. 接 AI 導演（核心）
- 新增轉換器：S3「AI導演接力版」逐鏡塊／分鏡表 → M3 proposal 結構。
- 對應規則：
  - 鎖定事實（劇情節點、人物、場景、台詞、事件順序、可見動作結果、連續性）→ proposal 不可變欄位
  - 鏡號／景別／機位／運鏡／時長／節奏 → 建議值，導演可重構
  - LOCK 標記鏡頭 → 導演不得靜默改寫
  - 【資產】@人物 @場景 → 對應導演專案人物／場景資產；不建立 @道具
- 匯入走既有 apply 流程（base_revision 檢查、409 衝突、可 restore），不得繞過授權。
- 匯入後的專案歸屬：建立者的 workspace（依 creation_source 規則屬「自由創作」或導演專案，不得混入首頁「專案」區）。

3. 測試（紅燈先行）
- Skill 載入：/api/skills 可列出、內容為繁體、references 可讀
- scripts：analyze_source 五級門禁邊界值；estimate_timeline 取 max(對白,動作) 不相加、超 8 秒告警
- 轉換器：逐鏡塊與表格兩種輸入 → proposal；LOCK 保留；無 @道具；缺欄位省略不報錯
- 匯入：授權矩陣（匿名／非成員 拒）、base_revision 衝突 409、restore
- 回歸：Workbench／Canvas／M3 既有測試全綠

4. 交付
- docs/audit/<日期>_skl01_done.md：盤點對照表、轉換規則、對應表、實跑完整 pytest 數字、待裁決
- commit 分段：skill 轉換／scripts 模組化／導演轉換器＋匯入／測試
- 審查 diff：git diff origin/main..HEAD > docs/audit/skl01.diff（附行數）
```

可同場加入：topdown-blocking Skill（`topdown-blocking.zip`）一併轉為 REACH Skill 格式。

---

## 4. BLK-P0 Blocking Studio V0.3.0 Phase 0 調查

全文見 `blocking-studio-v030-phase0.md` 第 2 節。分支 `feat/blk-p0-survey`，只讀、只產出 `docs/blocking/phase0-survey.md`。
