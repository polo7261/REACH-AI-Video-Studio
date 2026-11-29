---
source: codex-review.sh
date: 2026-11-30
effort: high
targets: docs/design/s2-workspace-ownership.md
raw_log: /tmp/codex-review-20261130-032237.log
---

# codex second-opinion raw output — s2-design-r6-verify

**Review focus**: TARGETED VERIFICATION (r6-verify) per D36 — NOT a full review. Scope is strictly limited to these 4 items (r5 findings, D36 rulings) plus document-wide terminology consistency; do NOT open new review scope. Design doc: docs/design/s2-workspace-ownership.md v6. Check only: (1) [r5 P1 closed?] audit_log state uses ONLY pending/done/failed — 'requested' is gone everywhere; the move state machine (§5), checker⑥ (§7b) and crash-residue tests (§11) all use 'pending' consistently and satisfy the §2.1 CHECK constraint. (2) [r5 P2-2 closed?] worker terminal-state protocol is now a JSON-file protocol matching the actual storage (DATA/jobs JSON files, store.py): acquire the store job lock → re-read the file → if state is not queued/running (e.g. cancelled) discard results without write-back → else atomic write (tmp + os.replace); no 'UPDATE jobs' SQL wording remains; polling guard and post-hard-delete no-rebuild rules unchanged in meaning. (3) [r5 P2-3 closed?] §13 now lists to-project and to-project/preview in their own policy class labeled read(來源)＋write(目標), using the same wording as §4/§7c; the matrix adds the case 來源 viewer＋目標 editor → allowed. (4) [r5 P2-4 closed?] rollback now explicitly runs ALTER TABLE users DROP COLUMN IF EXISTS reset_notice as the inverse of 003's ALTER, acceptance asserts the column is absent, and does not rely on restoring the whole users table. Plus: document-wide terminology consistency for the changed terms (state values, JSON-file job protocol, to-project policy labels). Verdict format: 通過 (items closed) or 未通過, listing any item still open as 章節 -> 問題 -> 建議.

```
**未通過**：第 3 項仍有一處術語衝突；第 1、2、4 項已關閉。

1. **audit_log 狀態：no finding**。CHECK、移轉狀態機、checker⑥ 與崩潰殘留測試均一致使用 `pending/done/failed`；全文無 `requested`。

2. **worker JSON 檔協定：no finding**。已明定取鎖→重讀→狀態守衛→原子寫入，保留 polling 守衛與刪除後不重建規則；無 `UPDATE jobs` SQL 用語。

3. **to-project 政策一致性：仍有 finding**。
   - **位置**：§4，[docs/design/s2-workspace-ownership.md:156](/Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:156)。
   - **問題**：末句仍稱「§13 盤點表中這兩條的 `write` 僅指 URL 來源專案」，與 §13 已改為 `read(來源)＋write(目標)` 相矛盾。
   - **嚴重度**：low。
   - **原因**：雖然 §13 分類及 §7c「來源 viewer＋目標 editor → 允許」已正確，殘留句仍可能導致實作者誤要求來源 `write`。
   - **建議**：統一 §4 末句與 §7c／§13 的政策語義。
   - **信心**：高。

4. **rollback 逆操作：no finding**。已明定執行 `ALTER TABLE users DROP COLUMN IF EXISTS reset_notice`，驗收要求該欄不存在，schema 還原不依賴整張 users 表回存。```
