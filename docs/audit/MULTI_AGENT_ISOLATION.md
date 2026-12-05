# 多 Agent 隔離規則（強制）

> 2026-12-05 事故後建立。起因：SKL-04A 的 commit 誤落在另一個 Agent 的 M4-1 分支上
> （詳見 `docs/audit/2026-12-05_skl04_normalization.md` §事故根因）。
> 本規則適用於**所有**後續開發任務，無例外。

## 1. 一個 Agent、一個 Worktree、一個開發分支

每個 Agent 必須有自己專屬的 worktree 與分支，不得共用。

| Agent | Worktree | 分支 |
|---|---|---|
| SKL-04（Skill 標準化） | `~/REACH-AI-Video-Studio-SKL04` | `feat/skl-04-normalization` |
| M4-1（Registry capabilities） | `~/REACH-AI-Video-Studio` | `feat/m4-1-registry-capabilities` |
| Codex 審查（唯讀） | `~/REACH-AI-Video-Studio-REVIEW` | detached 或唯讀分支 |

新增 Agent 時，先 `git worktree add <路徑> <新分支>` 再開始工作。

## 2. 禁止跨 Worktree 操作

**不得**在其他 Agent 的 worktree 執行：

- `git checkout` / `git switch`
- `git reset` / `git restore`
- `git stash` / `git clean`
- 任何寫入該 worktree 檔案的編輯

**不得**在共用或正式 `main` 工作樹上開發。所有開發都在專屬 worktree 內進行。

## 3. Commit 前必檢（每次都要跑）

```bash
pwd                              # 確認在正確的 worktree
git rev-parse --abbrev-ref HEAD  # 確認分支正確
git rev-parse HEAD               # 記錄基底 SHA
git status --porcelain           # 確認變更範圍符合預期
```

四項全部符合預期才可 commit。分支名不符 → **停止**，不得 commit。

## 4. Commit 後驗證

```bash
git log --format='%h %p %s' -1  # parent 必須是預期的基底
git show --stat --format= HEAD  # 變更範圍不得超出預期
```

## 5. 事故處置

發現 commit 落錯分支時：

1. **立即停止**，不做 reset / force-push / rebase
2. `git branch rescue/<代號>-<sha> <sha>` 建立備份分支
3. 回報使用者，等待裁決
4. 還原他人分支前，逐項確認前置條件（見審查報告 §Phase D）

**禁止** force-push。**禁止** 刪除他 Agent 的合法 commit。**禁止** 影響遠端分支。

## 6. 合併

不得自行 merge `main`。合併一律經 PR 與人工審查。
