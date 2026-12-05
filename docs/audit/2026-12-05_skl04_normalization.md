# SKL-04：Skill Normalization 稽核報告

- 日期：2026-12-05
- 分支：`feat/skl-04-normalization`
- Worktree：`~/REACH-AI-Video-Studio-SKL04`
- 定位：Cangjie Skill v2.5 重新蒸餾前的資料標準化與來源保存。**不是** Skill 知識重建。
- 基準：`origin/main` = `d1633b8`

---

## 0. 事故記錄與修復

### 0.1 事故根因

SKL-04A 的 commit 誤落在 M4-1 Agent 的分支 `feat/m4-1-registry-capabilities` 上。

**直接原因**：SKL-04A 在共用工作樹 `/Users/sky/REACH-AI-Video-Studio` 開發。開發期間
（08:12 建立 `feat/skl-04-normalization` → 08:50 commit）另一個 Agent 在同一工作樹執行了
`git checkout feat/m4-1-registry-capabilities`，reflog 記錄：

```
HEAD@{2}: checkout: moving from feat/skl-04-normalization to feat/m4-1-registry-capabilities
HEAD@{0}: commit: data(skl-04a): ...
```

我未在 commit 前重新確認分支，於是 `git commit` 建立在 M4-1 的 `e07f018` 之上。

**根本原因**：兩個 Agent 共用同一個工作樹，違反「一 Agent 一 worktree」原則。

**連帶影響**：無。M4-1 的 `e07f018` 未被修改、未被 push、未被刪除；工作樹內容在事故
期間未被覆寫（`git status` 全程乾淨）。

### 0.2 原始與新 Commit SHA

| 角色 | SHA | 說明 |
|---|---|---|
| 事故 commit | `739e219` | parent `e07f018`；誤落 M4-1 分支 |
| 正確 commit | `fce32a1` | parent `d1633b8`（origin/main）；cherry-pick 無衝突 |
| 隔離規則 | `4e21642` | parent `fce32a1` |
| 保留的 M4-1 commit | `e07f018` | 未受影響 |

### 0.3 分支修復前後狀態

| 分支 | 修復前 | 修復後 |
|---|---|---|
| `feat/m4-1-registry-capabilities` | `739e219`（含 SKL-04A） | `e07f018`（= 遠端，同步 `0 0`） |
| `feat/skl-04-normalization` | `d1633b8`（無 SKL-04A） | `4e21642`（含 `fce32a1` + 規則） |
| `rescue/skl04a-739e219` | — | `739e219`（事故 commit 保留） |
| `main` / `origin/main` | `d1633b8` | `d1633b8`（未變） |

### 0.4 Worktree 配置

```
/Users/sky/REACH-AI-Video-Studio        e07f018  [feat/m4-1-registry-capabilities]
/Users/sky/REACH-AI-Video-Studio-SKL04  4e21642  [feat/skl-04-normalization]   ← 本輪
/Users/sky/REACH-AI-Video-Studio-m2     945377d  [m2-remote-mcp]
/Users/sky/REACH-AI-Video-Studio-m2c    f45a58e  [m2c-oauth-v2]
/Users/sky/REACH-AI-Video-Studio-m3     b9c817b  [m3-director-v3]
/Users/sky/REACH-AI-Video-Studio-m3ui   a7804a3  [hotfix/m3-ui]
```

SKL-04 已不再於共用工作樹開發。規則見 `docs/audit/MULTI_AGENT_ISOLATION.md`。

### 0.5 M4-1 遠端完整性確認

| 檢查 | 結果 |
|---|---|
| `origin/feat/m4-1-registry-capabilities` | `e07f018`（修復前後一致） |
| `origin/main` | `d1633b8`（未變） |
| 是否 force-push | **否**（僅本地 `git reset --keep`） |
| 遠端是否曾含 `739e219` | **否**（`git branch -r --contains 739e219` 為空） |
| M4-1 合法 commit 是否被刪 | **否**（`e07f018` 完整保留，6 檔 245 行） |
| M4-1 工作樹內容 | 與 `e07f018` 完全一致（`git diff e07f018` 為空） |

### 0.6 是否存在其他 Agent 的工作受到影響

**否。** M4-1 的 `e07f018`（`feat(m4-1): Model Registry capabilities＋生成端點 size 預檢`）
內容完整：`.scratch/m4-plan.md`、`app.py`、`reach_video/config.py`、`static/canvas.js`、
`static/studio.js`、`tests/test_m4_capabilities.py` 全部在工作樹中且與該 commit 一致。

事故期間 SKL-04A 的變更只觸及 `skill/**/SKILL.md` 與 3 個新增檔，與 M4-1 的 6 個檔案
無交集，因此未覆寫任何 M4-1 工作。

### 0.7 Phase D 還原前置條件（裁決要求逐項確認）

| # | 條件 | 結果 |
|---|---|---|
| 1 | M4-1 Agent 已停止 | ✅ 工作樹乾淨、`.git/index` 停於 08:50:57、近 3 分鐘 0 檔案變更 |
| 2 | 工作樹乾淨 | ✅ `git status --porcelain` 為空 |
| 3 | `739e219` 尚未 push | ✅ 遠端無任何分支含此 SHA |
| 4 | `739e219` 仍為 M4-1 HEAD | ✅ |
| 5 | `e07f018` 為應保留的上一個 commit | ✅ 且確認為遠端 HEAD |
| 6 | SKL-04A 已成功 cherry-pick | ✅ `fce32a1` |
| 7 | rescue 分支已建立 | ✅ `rescue/skl04a-739e219` |

---

## 1. 現況盤點（297 個 SKILL.md）

| 類別 | 數量 | 歸屬 |
|---|---|---|
| frontmatter 可解析 | 242 | 其中 28 筆 name ≠ slug → SKL-04A |
| **frontmatter 為壞 YAML** | **15** | SKL-04B1 |
| 真的沒有 frontmatter | 40 | SKL-04B2 |

### 1.1 15 筆壞 YAML 的成因

`tools/repair_skill_escapes.py` 的 `MERGED_KEY_RE` 在修「併行鍵」時，把結尾引號搬到行尾，
產生畸形 YAML：

```yaml
description: "是枝裕和電影美學。生活肌理包裹剋制情感。" version: 1.5.2"
```

`yaml.safe_load` 報 `ParserError`，`_parse_frontmatter` 因此回傳 `({}, 原文)`——整份
frontmatter 被丟棄，`app.py` 完全讀不到這些 Skill 的 `name`。

修補器本身**修不了這 15 筆**（`repair_text` 改動 0/15）：其 regex 要求 `\` 分隔符，
而這些檔案沒有。屬 SKL-01 r1 P2 全庫修補的後遺症。

### 1.2 40 筆無 frontmatter 的特殊個案

- `lighting-weather-conditions`：有 `---` 開欄但**閉欄遺失**，`## name: … description: …` 擠在一行
- `manga-male-lead-profiler`：用 `skill_name:` / `skill_display_name:` 非標準鍵（開頭無 `---`）
- 其餘 38 筆：開頭直接是 `# 標題` 或裸文

全部 40 筆的 `meta.json` 都有 `cn_tc`（0 缺），識別不受影響。

### 1.3 SHA256 / stale 影響評估

掃描全部 `data*/**/*.json`：**0 筆** `skill_references` 記錄帶 sha256。5 個 director 專案的
`skill_references` 均為空陣列。

→ 修改 SKILL.md **不會觸發任何 stale 警告**，亦無既有雜湊需要保留或更新。
未來若有專案建立 skill_reference，應以修改後的 sha256 為準（由正常流程記錄，
不得為消除警告而回填）。

---

## 2. SKL-04A：名稱標準化（已完成）

### 2.1 執行結果

| 驗收項 | 目標 | 實測 | 結果 |
|---|---|---|---|
| 名稱不一致 | 0 | 0 | ✅ PASS |
| 原始名稱保留率 | 100% | 28/28 | ✅ PASS |
| Skill 目錄數 | 297 | 297 | ✅ PASS |
| SKILL.md 正文 | 不變 | 0/28 變更 | ✅ PASS |
| 既有 meta.json | 不變 | 0 變更 | ✅ PASS |
| 驗收測試 | 8 項通過 | 8 passed | ✅ PASS |

### 2.2 做法

採裁決 (a')：`name` 對齊目錄 slug，原始值完整保留於 `metadata.legacy_name`。

不採純覆寫的選項 (a)，因為 28 筆中有 **23 筆舊名無法從 `meta.json` 還原**
（`skillKey` 以 slug 為前綴）。例如 `generic-content-processor` 的舊名
`absurd-reality-video-director` 一旦覆寫即永久消失。

### 2.3 交付物

- 工具：`tools/skl04_align_names.py`（dry-run 預設；既有 `legacy_name` 內容不同即跳過回報）
- 映射表：`docs/audit/skl04a_name_map.json`（28 筆含前後 sha256）
- 測試：`tests/test_skl04a_name_alignment.py`（8 例）

### 2.4 順帶解決

`painting-film-director` 原被 `famous-painting-animator-prompter` 與 `fpv-painting-voyager`
兩個目錄共用（名稱碰撞），對齊後消除。

---

## 3. 測試記錄

### 3.1 修改前基準（共用工作樹，origin/main）

```
TEST_DATABASE_URL=…reach_iam_test .venv/bin/python -m pytest tests/ -q
2 failed, 681 passed, 2 skipped, 16 subtests passed in 201.26s
```

失敗 2 筆（與 skill 無關，基準即失敗）：

- `tests/test_iam.py::IamTest::test_production_cookie_is_secure_by_default`
  — `Set-Cookie` 缺 `Secure`（`APP_ENV` 未設 production）
- `tests/test_iam.py::IamTest::test_register_disabled_by_default`
  — 期望 403，實得 202

### 3.2 SKL-04A 後（隔離 worktree）

```
TEST_DATABASE_URL=…reach_iam_test .venv/bin/python -m pytest tests/ -q
691 passed, 2 skipped, 16 subtests passed in 190.53s
```

**⚠ 此數字不可解讀為「SKL-04A 消除 2 筆失敗」。** 原因見 §3.4。

### 3.3 失敗數對照（相同環境條件下）

| 環境 | 結果 | 失敗數 |
|---|---|---|
| 共用工作樹（有 `.env`），origin/main 基準 | 681 passed, 2 failed, 2 skipped | 2 |
| 共用工作樹（有 `.env`），SKL-04A | 687 passed, 2 failed, 2 skipped | 2 |
| 隔離 worktree（無 `.env`），SKL-04A | 691 passed, 0 failed, 2 skipped | 0 |

**結論：在相同環境條件下，SKL-04A 前後失敗數皆為 2（同一組測試），未新增失敗。**

### 3.4 環境差異根因（已證實）

2 筆失敗源於共用工作樹的 `.env`（gitignored，未追蹤）第 42 行 `APP_ENV=production`：

- `tests/test_iam.py` 的 `setUpClass` 以 `mock.patch.dict(os.environ, {"APP_ENV": "production"})` 設定環境，
  但 `.env` 已被載入的 `REGISTRATION_ENABLED` / `COOKIE_SECURE` 相關預設值受影響
- `reach_video/iam/http.py:181` 的 cookie Secure 判斷與 `tokens.py:28` 的註冊開關皆讀 `APP_ENV`

**驗證方式**：將共用工作樹的 `.env` 複製進隔離 worktree 後重跑該 2 筆測試，
失敗立即重現（`2 failed`）；移除 `.env` 後恢復通過。暫時複製的檔案已刪除。

→ 這 2 筆失敗屬**既有環境問題**，與 SKL-04A（僅改 `skill/**/SKILL.md` 與 3 個新增檔）
無因果關係。未列入本輪修復範圍。

### 3.5 DB 相關 skipped 如實記錄

2 筆 skipped 在三種環境下一致，未新增。基準與本輪相同。

---

## 4. 待續：SKL-04B / C / D

| 項 | 內容 | 狀態 |
|---|---|---|
| SKL-04B1 | 修復 15 筆壞 YAML（僅修語法，不改 name） | 待執行 |
| SKL-04B2 | 為 40 筆補上標準 frontmatter `name` | 待執行 |
| SKL-04C | 11 筆頂層 `namespace`/`title`/`version`/`author`/`category` 相容性確認後遷移至 `metadata` | 待執行 |
| SKL-04D | 重複 Skill 唯讀稽核（`oriental-celestial-palace-*`、`painting-film-director` 碰撞、全域 name/slug/skillKey 碰撞） | 待執行 |
| 回歸測試 | 全庫 frontmatter 必須可解析（297 檔全掃） | 待執行 |

### 4.1 SKL-04C 已知範圍（11 筆）

`midjourney-cinematic-prompt`（author）、`cinematic-storyboard-creator`（namespace/title/version）、
`wong-kar-wai-storyboard`（version）、`image-prompt-optimizer-reverse`（category/author）、
`talking-head-script-writer`、`image-prompt-polisher`、`storyboard-script-generator`、
`boarding-pass-travel-transition`（namespace/title/version）、
`viral-cover-replicator`、`industrial-furniture-designer`、`intense-combat-choreographer`（version）。

`tests/test_skl01_topdown.py` 將頂層 `version`/`title`/`namespace` 視為違反官方 Skill 規格
（應置於 `metadata` 下）。遷移前須先確認所有 Parser、UI、Registry、MCP CLI 未依賴原欄位。

### 4.2 SKL-04D 初步發現（唯讀）

- `分鏡前期/oriental-celestial-palace-xieyi`（fm name 原為 `tiangonxieyi`）與
  `自媒體口播/oriental-celestial-palace-designer`：同一 `skillKey` hash 前綴
  （`c6c2e10b3efe4fd881c52b3eb403b2fa`），內文同源僅措辭差異。SKL-04A 對齊後兩者
  name 已各自成為 slug，**掩蓋了這組重複**——SKL-04D 須明確記錄。
- 依 `skillKey`（去 32hex 尾碼）比對：28 筆中無其他共用前綴者。
- 依 `fm.name` 比對：對齊前唯一碰撞為 `painting-film-director`（2 目錄），已由 SKL-04A 消除。

---

## 5. VERDICT

**PASS**（事故修復與 SKL-04A 範圍）

- 事故已修復：M4-1 還原至 `e07f018` 且與遠端同步；SKL-04A 正確落於
  `feat/skl-04-normalization`；遠端未受任何影響；無其他 Agent 工作受損。
- SKL-04A 六項驗收全數通過；相同環境條件下未新增測試失敗。
- 待 Codex 獨立審查後，方得進入 SKL-04B/C/D。

### 5.1 已知限制（非本輪範圍）

1. `tests/test_iam.py` 的 2 筆失敗源於 `.env` 的 `APP_ENV=production`，屬既有環境問題。
2. 隔離 worktree 無 `.env`（gitignored），測試環境與正式環境不完全一致。
   後續建議：以 `REACH_ENV_FILE` 或測試專用 fixture 明確控制，避免依賴工作樹是否含 `.env`。
3. `docs/audit/skl04a_name_map.json` 記錄的 sha256 為 SKL-04A 修改後的值；
   若日後 SKL-04B/C 再改同一批檔案，映射表需重新產生。
