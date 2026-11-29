---
audit: s2-design-r2（S2 設計審 第 2 輪；統一編號）
date: 2026-11-30
reviewer: codex（gpt-6.1-sol, effort high, read-only sandbox）
sent_by: 前 OMP（S2 原負責 agent）；社長 2026-11-30 指示併入統一編號
source: /tmp/s2_design_focus2.md（送審焦點）+ /tmp/codex_s2_design2.log（raw log）
verdict: 退回（12 項中 3 項未關閉：reset 例外、初建 ownership 路徑、D16b 音色索引例外；另 2 項新 findings）
---

## 送審焦點（/tmp/s2_design_focus2.md）

```
# S2 設計審第二輪（plan review）

第一輪 10 P1＋2 P2 全部回應於 docs/design/s2-workspace-ownership.md v2（各段標注對應審查點）：
1. FK 型別 → §2.1 全部改 BIGINT（users.id 為 BIGSERIAL）。
2. GET 寫入副作用 → §6 稽核唯讀改走「唯讀檢視路徑」（不觸發 save_job/report 落盤/惰性遷移落盤），驗證基準改為 REACH_DATA_DIR 全目錄 hash/mtime 不變。
3. admin reset 繞道 → §6 受控例外 II：建議 A（reset 照舊＋password_reset audit log＋揭露），替代案 B（S3）；請社長追認。
4. 整份寫回撤銷移轉 → §3.1：save_project 統一鎖內重讀合併、caller 的 workspace_id 一律忽略；唯一改 ownership 入口＝move（ownership=True）。
5. move 競態 → §5：鎖內重讀目前 workspace_id、鎖內重驗來源 owner＋目標 editor。
6. job resolver → §2.3/§3：授權一律解析專案現值；job 欄位僅衍生資料＋「取消自己發起」判定。
7. voice_clones 違 D16b → §2.3：索引只記 created_by（不記 workspace_id），音色綁建立者（personal 由 PG 推導）；列為 D16b 第一個明文例外請追認。
8. 音色使用入口 → §6.1：resolve_voice 套用所有 voice_id 入口（目錄/clone/PUT roles/preview/tts/compose/audio-plan），他人 voice ID 一律 404；本輪僅建立者本人可用。
9. legacy 承接歧義 → §9：--legacy-owner 必填、多候選未指定即停止。
10. rollback 邊界 → §9：--from 備份、data/ 整體覆回、六張 PG 表 dump/回存、schema_migrations 同步、停機窗口宣告。
11. 矩陣政策分類 → §7c：list/own、team-resource、system、account 四類各有 fixture/請求工廠/期望值＋每案例重置。
12. created_by 來源 → §2.3/§4：受理時 g.user.id（實際發起者）。

請對 12 項逐一判定關閉／未關閉（段落引用）；無新 blocker 時最後一行 `VERDICT: 放行`，否則 `VERDICT: 退回`。
```

## Raw log（/tmp/codex_s2_design2.log）

```
OpenAI Codex v0.169.0
--------
workdir: /Users/sky/REACH-AI-Video-Studio
model: gpt-6.1-sol
provider: openai
approval: never
sandbox: read-only
reasoning effort: high
reasoning summaries: none
session id: 01a228ae-d671-7343-88a0-c1e314149724
--------
user
# S2 設計審第二輪（plan review）

第一輪 10 P1＋2 P2 全部回應於 docs/design/s2-workspace-ownership.md v2（各段標注對應審查點）：
1. FK 型別 → §2.1 全部改 BIGINT（users.id 為 BIGSERIAL）。
2. GET 寫入副作用 → §6 稽核唯讀改走「唯讀檢視路徑」（不觸發 save_job/report 落盤/惰性遷移落盤），驗證基準改為 REACH_DATA_DIR 全目錄 hash/mtime 不變。
3. admin reset 繞道 → §6 受控例外 II：建議 A（reset 照舊＋password_reset audit log＋揭露），替代案 B（S3）；請社長追認。
4. 整份寫回撤銷移轉 → §3.1：save_project 統一鎖內重讀合併、caller 的 workspace_id 一律忽略；唯一改 ownership 入口＝move（ownership=True）。
5. move 競態 → §5：鎖內重讀目前 workspace_id、鎖內重驗來源 owner＋目標 editor。
6. job resolver → §2.3/§3：授權一律解析專案現值；job 欄位僅衍生資料＋「取消自己發起」判定。
7. voice_clones 違 D16b → §2.3：索引只記 created_by（不記 workspace_id），音色綁建立者（personal 由 PG 推導）；列為 D16b 第一個明文例外請追認。
8. 音色使用入口 → §6.1：resolve_voice 套用所有 voice_id 入口（目錄/clone/PUT roles/preview/tts/compose/audio-plan），他人 voice ID 一律 404；本輪僅建立者本人可用。
9. legacy 承接歧義 → §9：--legacy-owner 必填、多候選未指定即停止。
10. rollback 邊界 → §9：--from 備份、data/ 整體覆回、六張 PG 表 dump/回存、schema_migrations 同步、停機窗口宣告。
11. 矩陣政策分類 → §7c：list/own、team-resource、system、account 四類各有 fixture/請求工廠/期望值＋每案例重置。
12. created_by 來源 → §2.3/§4：受理時 g.user.id（實際發起者）。

請對 12 項逐一判定關閉／未關閉（段落引用）；無新 blocker 時最後一行 `VERDICT: 放行`，否則 `VERDICT: 退回`。
warning: Combined user instructions use 59203 bytes, above the 32768-byte `project_doc_max_bytes` setting. The total includes global and thread instructions. The limit applies only to project files.
warning: Combined user instructions use 59203 bytes, above the 32768-byte `project_doc_max_bytes` setting. The total includes global and thread instructions. The limit applies only to project files.
exec
/bin/zsh -lc 'pwd; git status --short; ls -la AGENTS*; cat /Users/sky/.codex/skills/code-review/SKILL.md' in /Users/sky/REACH-AI-Video-Studio
 succeeded in 5532ms:
/Users/sky/REACH-AI-Video-Studio
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-Me3Zs1cT' (errno=Operation not permitted)
2026-11-30 03:01:27.092 xcodebuild[22208:13659567]  DVTFilePathFSEvents: Failed to start fs event stream.
2026-11-30 03:01:27.562 xcodebuild[22208:13659561] [MT] DVTDeveloperPaths: Failed to get length of DARWIN_USER_CACHE_DIR from confstr(3), error = Error Domain=NSPOSIXErrorDomain Code=5 "Input/output error". Using NSCachesDirectory instead.
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-pmcopD7q' (errno=Operation not permitted)
2026-11-30 03:01:28.772 xcodebuild[22287:13659836]  DVTFilePathFSEvents: Failed to start fs event stream.
2026-11-30 03:01:29.091 xcodebuild[22287:13659804] [MT] DVTDeveloperPaths: Failed to get length of DARWIN_USER_CACHE_DIR from confstr(3), error = Error Domain=NSPOSIXErrorDomain Code=5 "Input/output error". Using NSCachesDirectory instead.
?? .ctxk/
?? .scratch/
?? docs/design/s2-workspace-ownership.md
?? "skill/\345\260\210\346\245\255\345\275\261\350\246\226/reach-compute-pool"
?? skills/compute-pool/
zsh:1: no matches found: AGENTS*
---
name: code-review
description: "[OMX] Run a comprehensive code review"
---

# Code Review Skill

Conduct a thorough code review for quality, security, and maintainability with severity-rated feedback.

## When to Use

This skill activates when:
- User requests "review this code", "code review"
- Before merging a pull request
- After implementing a major feature
- User wants quality assessment

## GPT-5.5 Guidance Alignment

- Default to outcome-first progress and completion reporting: state the target result, evidence, validation status, and stop condition before adding process detail.
- Treat newer user task updates as local overrides for the active workflow branch while preserving earlier non-conflicting constraints.
- If correctness depends on additional inspection, retrieval, execution, or verification, keep using the relevant tools until the review is grounded; stop once enough evidence exists.
- Continue through clear, low-risk, reversible next steps automatically; ask only when the next step is materially branching, destructive, credentialed, external-production, or preference-dependent.

Delegates to the `code-reviewer` and `architect` agents in parallel for a two-lane review:

1. **Identify Changes**
   - Run `git diff` to find changed files
   - Determine scope of review (specific files or entire PR)

2. **Launch Parallel Review Lanes**
   - **`code-reviewer` lane** - owns spec compliance, security, code quality, performance, and maintainability findings
   - **`architect` lane** - owns the devil's-advocate / design-tradeoff perspective
   - Both lanes run in parallel and produce distinct outputs before final synthesis

3. **Review Categories**
   - **Security** - Hardcoded secrets, injection risks, XSS, CSRF
   - **Code Quality** - Function size, complexity, nesting depth
   - **Performance** - Algorithm efficiency, N+1 queries, caching
   - **Best Practices** - Naming, documentation, error handling
   - **Maintainability** - Duplication, coupling, testability

4. **Severity Rating**
   - **CRITICAL** - Security vulnerability (must fix before merge)
   - **HIGH** - Bug or major code smell (should fix before merge)
   - **MEDIUM** - Minor issue (fix when possible)
   - **LOW** - Style/suggestion (consider fixing)

5. **Architectural Status Contract**
   - **CLEAR** - No unresolved architectural blocker was found
   - **WATCH** - Non-blocking design/tradeoff concern that must appear in the final synthesis
   - **BLOCK** - Unresolved design concern that prevents a merge-ready verdict

6. **Specific Recommendations**
   - File:line locations for each issue
   - Concrete fix suggestions
   - Code examples where applicable

7. **Final Synthesis**
   - Combine the `code-reviewer` recommendation and the architect status into one final verdict
   - Deterministic merge gating rules:
     - If architect status is **BLOCK**, final recommendation is **REQUEST CHANGES**
     - Else if `code-reviewer` recommendation is **REQUEST CHANGES**, final recommendation is **REQUEST CHANGES**
     - Else if architect status is **WATCH**, final recommendation is **COMMENT**
     - Else final recommendation follows the `code-reviewer` lane
   - The final report must make architect blockers impossible to miss

## Agent Delegation

```
delegate(
  role="code-reviewer",
  tier="THOROUGH",
  prompt="CODE REVIEW TASK

Review code changes for quality, security, and maintainability.

This is the code/spec/security lane. Do not absorb architectural ownership.

Scope: [git diff or specific files]

Review Checklist:
- Security vulnerabilities (OWASP Top 10)
- Code quality (complexity, duplication)
- Performance issues (N+1, inefficient algorithms)
- Best practices (naming, documentation, error handling)
- Maintainability (coupling, testability)

Output: Code review report with:
- Files reviewed count
- Issues by severity (CRITICAL, HIGH, MEDIUM, LOW)
- Specific file:line locations
- Fix recommendations
- Approval recommendation (APPROVE / REQUEST CHANGES / COMMENT)"
)

delegate(
  role="architect",
  tier="THOROUGH",
  prompt="ARCHITECTURE / DEVIL'S-ADVOCATE REVIEW TASK

Review the same code changes from the architecture/tradeoff perspective.

Scope: [git diff or specific files]

Focus:
- System boundaries and interfaces
- Hidden coupling or long-term maintainability risks
- Tradeoff tension the main reviewer might miss
- Strongest counterargument against approving as-is

Output:
- Architectural Status: CLEAR / WATCH / BLOCK
- File:line evidence for each concern
- Concrete tradeoff or design recommendation"
)

Run both lanes in parallel, then synthesize them with the deterministic rules above.
```

## External Model Consultation (Preferred)

The code-reviewer agent SHOULD consult Codex for cross-validation.

### Protocol
1. **Form your OWN review FIRST** - Complete the review independently
2. **Consult for validation** - Cross-check findings with Codex
3. **Critically evaluate** - Never blindly adopt external findings
4. **Graceful fallback** - Never block if tools unavailable

### When to Consult
- Security-sensitive code changes
- Complex architectural patterns
- Unfamiliar codebases or languages
- High-stakes production code

### When to Skip
- Simple refactoring
- Well-understood patterns
- Time-critical reviews
- Small, isolated changes

### Tool Usage
Prefer native `code-reviewer` agent consultation or CLI-backed `ask_codex` surfaces when available. Optional MCP compatibility ask tools may be used only when already enabled. If consultation tools are unavailable, fall back to the `code-reviewer` agent.

**Note:** Codex calls can take up to 1 hour. Consider the review timeline before consulting.

## Output Format

```
CODE REVIEW REPORT
==================

Files Reviewed: 8
Total Issues: 12
Architectural Status: WATCH

CRITICAL (0)
-----------
(none)

HIGH (0)
--------
(none)

MEDIUM (7)
----------
1. src/api/auth.ts:42
   Issue: Email normalization logic is duplicated instead of reusing the shared helper
   Risk: Validation rules can drift between authentication paths
   Fix: Route both paths through the shared normalization helper

2. src/components/UserProfile.tsx:89
   Issue: Derived permissions are recalculated on every render
   Risk: Avoidable work during profile refreshes
   Fix: Memoize the derived permissions list or compute it upstream

3. src/utils/validation.ts:15
   Issue: Form-layer and server-layer validation messages are defined separately
   Risk: User-facing validation guidance can become inconsistent
   Fix: Share one validation message helper across both call sites

LOW (5)
-------
...

ARCHITECTURE WATCHLIST
----------------------
- src/review/orchestrator.ts:88
  Concern: Review result synthesis relies on implicit ordering rather than an explicit blocker contract
  Status: WATCH
  Recommendation: Define deterministic merge gating before expanding reviewers

SYNTHESIS
---------
- code-reviewer recommendation: COMMENT
- architect status: WATCH
- final recommendation: COMMENT

RECOMMENDATION: COMMENT

Address any WATCH concerns before treating the change as merge-ready.
```

## Review Checklist

The `code-reviewer` lane checks:

### Security
- [ ] No hardcoded secrets (API keys, passwords, tokens)
- [ ] All user inputs sanitized
- [ ] SQL/NoSQL injection prevention
- [ ] XSS prevention (escaped outputs)
- [ ] CSRF protection on state-changing operations
- [ ] Authentication/authorization properly enforced

### Code Quality
- [ ] Functions < 50 lines (guideline)
- [ ] Cyclomatic complexity < 10
- [ ] No deeply nested code (> 4 levels)
- [ ] No duplicate logic (DRY principle)
- [ ] Clear, descriptive naming

### Performance
- [ ] No N+1 query patterns
- [ ] Appropriate caching where applicable
- [ ] Efficient algorithms (avoid O(n²) when O(n) possible)
- [ ] No unnecessary re-renders (React/Vue)

### Best Practices
- [ ] Error handling present and appropriate
- [ ] Logging at appropriate levels
- [ ] Documentation for public APIs
- [ ] Tests for critical paths
- [ ] No commented-out code

## Architect Lane Checklist

The `architect` lane checks:

- [ ] Boundary or interface changes are explicit
- [ ] New coupling/tradeoff risks are surfaced
- [ ] Long-horizon maintainability concerns are evidence-backed
- [ ] Architectural status is one of `CLEAR`, `WATCH`, or `BLOCK`
- [ ] Any `BLOCK` concern cites the reason merge-ready status should be withheld

## Approval Criteria

**APPROVE** - `code-reviewer` returns APPROVE and architect status is `CLEAR`
**REQUEST CHANGES** - `code-reviewer` returns REQUEST CHANGES or architect status is `BLOCK`
**COMMENT** - `code-reviewer` returns COMMENT with architect status `CLEAR`, architect status is `WATCH`, or only LOW/MEDIUM improvements remain


## Scenario Examples

**Good:** The user says `continue` after the workflow already has a clear next step. Continue the current branch of work instead of restarting or re-asking the same question.

**Good:** The user changes only the output shape or downstream delivery step (for example `make a PR`). Preserve earlier non-conflicting workflow constraints and apply the update locally.

**Bad:** The user says `continue`, and the workflow restarts discovery or stops before the missing verification/evidence is gathered.

## Use with Other Skills

**With Team:**
```
/team "review recent auth changes and report findings"
```
Includes coordinated review execution across specialized agents.

**With Ralph:**
```
/ralph code-review then fix all issues
```
On the explicit Ralph path, review findings should flow into automatic fix follow-up without another permission prompt. Plain `code-review` itself remains read-only and does **not** promise auto-fix.

**With Ultrawork:**
```
/ultrawork review all files in src/
```
Parallel code review across multiple files.

## Best Practices

- **Review early** - Catch issues before they compound
- **Review often** - Small, frequent reviews better than huge ones
- **Address CRITICAL/HIGH first** - Fix security and bugs immediately
- **Consider context** - Some "issues" may be intentional trade-offs
- **Learn from reviews** - Use feedback to improve coding practices

exec
/bin/zsh -lc 'for d in / /Users /Users/sky /Users/sky/REACH-AI-Video-Studio /Users/sky/REACH-AI-Video-Studio/docs /Users/sky/REACH-AI-Video-Studio/docs/design; do for f in AGENTS.override.md AGENTS.md; do if [ -f "$d/$f" ]; then echo "=== $d/$f"; nl -ba "$d/$f"; fi; done; done; wc -l docs/design/s2-workspace-ownership.md; nl -ba docs/design/s2-workspace-ownership.md' in /Users/sky/REACH-AI-Video-Studio
 succeeded in 101ms:
     292 docs/design/s2-workspace-ownership.md
     1	# S2 設計：工作區擁有權（個人隔離 + 團隊工作區）
     2	
     3	日期：2026-11-30 ｜ 狀態：**設計送審（Codex:plan）** ｜ 上游決議：D12–D16
     4	前置：commit D `5a3af51`（S1.1）、commit E `736a6e9`（REACH_DATA_DIR）已提交；S1 gate／CSRF／RBAC 不降級。
     5	
     6	## 0. 決議對照
     7	
     8	| 決議 | 本設計落點 |
     9	|---|---|
    10	| D12 作品嚴格隔離 | `authorize()` 逐請求查 PG；非成員一律 404（§3） |
    11	| D13 admin 預設看不到他人作品 | admin 無 bypass；稽核唯讀開關關閉時 admin 也 404（§6） |
    12	| D14 擁有者是 workspace | personal workspace 自動建立、不可刪、不可加成員（§2、§9） |
    13	| D15 團隊工作區本輪做 | S2b：team + 成員角色 + 邀請 + 移轉 + audit log |
    14	| D16a 預設拒絕 | `@requires()` 裝飾器＋啟動時掃 `app.url_map` 驗證（§7） |
    15	| D16b 單一事實來源 | 成員/角色只在 PG；workspace_id 只在專案檔；`scripts/check_workspace_consistency.py`（§7） |
    16	| D16c 自動矩陣測試 | `tests/test_authz_matrix.py` 從 `app.url_map`×角色生成（§7） |
    17	
    18	## 1. 範圍與不變式
    19	
    20	- 儲存路徑**先不搬**：專案檔仍在 `DATA/projects/<pid>.json`、媒體在 `DATA/media/<pid>/`（commit E 後 DATA 由 `REACH_DATA_DIR` 決定）。
    21	- 不變式（全程遵守）：
    22	  - I1 `workspace_members` 與角色**只存 PostgreSQL**；`workspace_id` **只存專案檔**（`plan["workspace_id"]`）與衍生檔（jobs）。
    23	  - I2 所有入口統一經 `authorize()`；路由**不得**自行判斷成員資格。
    24	  - I3 每請求即時查 PG，**不快取**成員關係（被移出→下一 request 404）。
    25	  - I4 沒有權限與資源不存在一律 **404**（同 body、同格式）；是成員但角色不足 **403**。
    26	  - I5 admin 沒有 bypass `authorize()` 的路徑（唯一例外：§6 稽核唯讀，有開關＋逐次 log）。
    27	  - I6 系統層（模型設定、Provider 金鑰、GPU、Skill 庫）不歸 workspace。
    28	
    29	## 2. 資料模型
    30	
    31	### 2.1 PostgreSQL（`reach_video/iam/migrations/003_workspaces.sql`）
    32	
    33	```sql
    34	CREATE TABLE IF NOT EXISTS workspaces (
    35	  id          TEXT PRIMARY KEY,          -- 'w_<hex10>'
    36	  type        TEXT NOT NULL CHECK (type IN ('personal','team')),
    37	  name        TEXT NOT NULL,
    38	  created_by  BIGINT NOT NULL REFERENCES users(id),  -- users.id 為 BIGSERIAL（001_init.sql），外鍵型別必須一致
    39	  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    40	  archived_at TIMESTAMPTZ
    41	);
    42	CREATE TABLE IF NOT EXISTS workspace_members (
    43	  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    44	  user_id      BIGINT NOT NULL REFERENCES users(id)    ON DELETE CASCADE,
    45	  role         TEXT NOT NULL CHECK (role IN ('owner','editor','viewer')),
    46	  added_by     BIGINT REFERENCES users(id),
    47	  added_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    48	  PRIMARY KEY (workspace_id, user_id)
    49	);
    50	CREATE TABLE IF NOT EXISTS workspace_invitations (
    51	  id          TEXT PRIMARY KEY,
    52	  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    53	  email       TEXT NOT NULL,             -- 邀請對象（接受時綁定該 email 的帳號）
    54	  role        TEXT NOT NULL CHECK (role IN ('editor','viewer')),
    55	  token_hash  TEXT NOT NULL UNIQUE,      -- sha256(token)；token 本身只出現一次
    56	  expires_at  TIMESTAMPTZ NOT NULL,
    57	  accepted_at TIMESTAMPTZ,
    58	  invited_by  BIGINT NOT NULL REFERENCES users(id)
    59	);
    60	CREATE TABLE IF NOT EXISTS system_settings (
    61	  key   TEXT PRIMARY KEY,
    62	  value JSONB NOT NULL
    63	);
    64	CREATE TABLE IF NOT EXISTS audit_log (
    65	  id            BIGSERIAL PRIMARY KEY,
    66	  at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    67	  actor_id      BIGINT,
    68	  action        TEXT NOT NULL,           -- 'audit_read' | 'project_move' | 'password_reset' | 'denied'
    69	  resource_type TEXT NOT NULL,
    70	  resource_id   TEXT NOT NULL,
    71	  meta          JSONB NOT NULL DEFAULT '{}'
    72	);
    73	CREATE INDEX IF NOT EXISTS idx_wm_user   ON workspace_members(user_id);
    74	CREATE INDEX IF NOT EXISTS idx_inv_email ON workspace_invitations(email);
    75	```
    76	
    77	- 個人 workspace 不用 invitations（不可加成員）→ role 檢查僅 `owner`。
    78	- team 邀請角色僅 editor/viewer（owner 只能是建立者；owner 轉讓本輪不做）。
    79	
    80	### 2.2 專案檔（`store.py`）
    81	
    82	- `plan["workspace_id"]`：**workspace_id 的唯一事實來源**（D16b）。缺欄＝未遷移（migration 補）。
    83	- canvas、workbench sessions、director 對話、生成歷史、cloned voices 綁定、assets：**都存在專案檔或專案 media 目錄內** → 授權**繼承**專案的 workspace_id，不另存欄位（盤點結論，§13 附錄）。
    84	
    85	### 2.3 獨立衍生檔
    86	
    87	- **jobs**（`DATA/jobs/<jid>.json`）：新 job 寫入時帶 `workspace_id` 與 `created_by`；**`workspace_id` 衍生自專案檔（受理當下的專案現值），`created_by` 取自受理時已驗證的 `g.user.id`（實際發起者，非專案建立者）**。兩者皆為**衍生資料，不作授權依據**（§3）；舊 job 無欄亦同樣以專案現值授權。
    88	- **cloned voices 索引**（`DATA/voice_clones.json`）：`{voice_id: {created_by, created_at}}`——**只記建立者 user_id，不記 workspace_id**（符合 D16b：workspace_id 只存專案檔；音色擁有權以「建立者」表達，其 personal workspace 由 PG 推導）。clone 成功時寫入；使用規則見 §6.1（本輪僅建立者本人可用）。`check_workspace_consistency.py` 補檢：`created_by` 必存在於 `users`。**此為 D16b 的第一個明文例外（人→personal workspace 的映射由 PG 唯一決定，非第二份 workspace_id 事實），請社長追認。**
    89	
    90	## 3. 授權實作（`reach_video/workspace.py`）
    91	
    92	```python
    93	ROLE_ACTIONS = {
    94	    "viewer": {"read"},
    95	    "editor": {"read", "write"},
    96	    "owner":  {"read", "write", "delete", "manage"},
    97	}
    98	
    99	def authorize(user, resource: Resource, action: str) -> None:
   100	    """resource 提供 workspace_id；查 PG workspace_members 即時判斷。"""
   101	    if user is None:                       # gate 保證已登入；此為 fail-closed 防禦
   102	        raise NotFound()
   103	    membership = db.query(
   104	        "SELECT role FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
   105	        (resource.workspace_id, user["id"]))
   106	    if not membership:
   107	        raise NotFound()                   # I4：非成員＝不存在（同 body/格式）
   108	    if action not in ROLE_ACTIONS[membership[0]["role"]]:
   109	        raise Forbidden()                  # I4：成員但角色不足
   110	```
   111	
   112	- `Resource` 型別：`project(pid)`（讀專案檔取 workspace_id；檔案不存在 → 404）、`job(jid)`（**一律解析 `project(job["project_id"])` 的目前 workspace**——job 檔內的 `workspace_id`/`created_by` 僅供顯示與「取消自己發起」判定，不作成員授權依據；專案不存在 → 404）、`personal()`（本人 personal workspace）、`workspace(wid)`。
   113	- 404 防洩漏：`NotFound` 由統一 handler 輸出與「資源不存在」完全相同的 JSON／頁面；兩分支（檔案不存在／非成員）執行相同的 PG 查詢數（非成員分支**仍先載入資源**再查成員），時間差侷限於檔案 IO（揭露為既有限制）。
   114	- 列表（`/api/projects`、`/api/assets`、jobs 相關）：先取使用者全部 workspace 集合（一次 PG 查詢），再過濾 `plan["workspace_id"] ∈ 集合`（jobs 經其 project 解析後同樣過濾）；支援 `?workspace_id=` 篩選（僅接受自己所屬的 wid，否則 404）。
   115	
   116	### 3.1 ownership 防覆寫（對應 Codex 設計審 P1：整份寫回撤銷移轉）
   117	
   118	- `save_project(plan)` 統一改為**鎖內重讀、合併後原子寫**：caller 傳入的 plan 的 `workspace_id` **一律被忽略**，以鎖內重讀的現檔值為準（沿用 D4 於 router doc 的「鎖內重讀合併」模式；值未變不寫）。
   119	- **唯一**允許改寫 `workspace_id` 的入口：`POST /api/projects/<pid>/move`（§5），以 `save_project(plan, ownership=True)` 明示。
   120	- `load_project()` 的惰性遷移（`_migrate_plan`）落盤照舊（自身結構欄位，非 ownership）。
   121	
   122	## 4. 權限矩陣（team workspace，實作即 `ROLE_ACTIONS`）
   123	
   124	| 動作 | action | owner | editor | viewer |
   125	|---|---|---|---|---|
   126	| 看專案、媒體、產出 | `read` | ✓ | ✓ | ✓ |
   127	| 建立、修改、生成、取消**自己發起**的 Job | `write` | ✓ | ✓ | ✗ |
   128	| 刪除專案 | `delete` | ✓ | ✗ | ✗ |
   129	| 邀請、移除成員、改角色 | `manage` | ✓ | ✗ | ✗ |
   130	| 改名、封存 workspace | `manage` | ✓ | ✗ | ✗ |
   131	
   132	補充規則：
   133	- **write 的「自己發起」**：生成／取消 Job 時檢查 `job["created_by"] == user["id"]`（受理時記錄的實際發起者）；editor 取消他人 job → 403（owner 同理，無特權）。
   134	- **最後一位 owner**：`DELETE /api/workspaces/<wid>/members/<uid>` 與改角色 API 在動作前 `SELECT count(*) FROM workspace_members WHERE workspace_id=%s AND role='owner'`；=1 且目標是該 owner → 403。最後一位 owner 也**不能退出**（主動退出的 API 若非本輪範圍則由同一保護覆蓋）。
   135	- **個人 → 團隊移轉**：使用者對來源（personal）是 owner（必然）＋對目標 team 是 editor 以上即可，與「來源 owner＋目標 editor 以上」規則一致。
   136	
   137	## 5. 專案移轉
   138	
   139	`POST /api/projects/<pid>/move` body `{target_workspace_id}`（**預設移動，不複製**）：
   140	1. `project_lock(pid)` **取得鎖後**才做授權（消滅鎖外授權的競態）。
   141	2. 鎖內**重讀**專案檔取得**目前** `workspace_id` → 驗證：使用者對目前 workspace 有 `delete`（來源 owner）；對 `target_workspace_id` 有 `write`（editor 以上）——任一不成立 → **404**（不洩漏目標 workspace 存在）。
   142	3. 鎖內以 `save_project(plan, ownership=True)` 原子改寫 `workspace_id`（§3.1）；**不搬** `media/`；既有 jobs 的授權自此一律隨專案現值（§2.3）。
   143	4. 寫 `audit_log`（actor、action='project_move'、from/to、pid）。
   144	
   145	## 6. 系統層與 D13 稽核唯讀
   146	
   147	- 系統層路由維持 `ADMIN_ONLY`（providers、routing、config/local、config/test）＋新增同級：`/api/comfy/workflows`（import）與 `/api/projects/<pid>/models` 改為「專案 `write` ＋ 系統模型清單讀取不受限」。
   148	- **稽核唯讀開關**：`system_settings` 表（§2.1）存 `audit_readonly_enabled`（預設 **false**）。僅 `/api/admin/settings`（admin）可改。
   149	  - 關閉（預設）：admin 存取他人 workspace 資源 → 與非成員相同 **404**。
   150	  - 開啟：admin 對**純讀子集**放行並逐次寫 `audit_log(actor, action='audit_read', resource)`；**一切寫入（含隱性寫入）一律拒**（403＋`denied` log）。
   151	- **純讀子集與隱性寫入的隔離**（對應 Codex 設計審 P1：現有 GET 有寫入副作用）：
   152	  - 現制會寫檔的 GET：`GET /api/jobs/<jid>`（回寫 job state、下載媒體、回寫專案）、`GET /api/projects/<pid>/report`（落盤 markdown）、`load_project()` 的惰性遷移落盤。
   153	  - 稽核唯讀模式：**不重用現有 handler**——admin 稽核走**唯讀檢視路徑**（直接讀專案檔/canvas/workbench/director 的 JSON 與 media 位元組、job 狀態的**唯讀視圖**），**不觸發** save_job／report 落盤／惰性遷移落盤（遷移結果僅在記憶體套用）。
   154	  - 驗證基準：以「`REACH_DATA_DIR` 下檔案 mtime＋hash 全目錄不變」驗證唯讀，而非只驗 API 回 403（§11）。
   155	- **受控例外 II（break-glass，需社長決議）**：`POST /api/admin/users/<uid>/reset` 現制會把 member 的 reset token 直接回傳給 admin——admin 可自行 redeem 登入該帳號、以成員身分讀寫作品，**完全不經稽核開關**。設計對策（建議 A，採用）：reset 照舊＋**每次 reset 寫 `audit_log(action='password_reset', actor, target, meta)`**，並在成員下次登入後的第一次 API 呼叫帶 `X-Reach-Assumed` 提示？（不強制）——揭露「admin 可取得成員身分」為既有救援能力；D13 的「看不到他人作品」契約**在 admin 未使用 reset 時成立**。替代案 B（較緊）：reset token 不回 admin，改由被重設者在登入頁以「忘記密碼＋admin 核可」流程取得（工程較大，建議 S3）。**本設計採 A＋揭露，請社長追認。**
   156	
   157	### 6.1 音色授權（對應 Codex 設計審 P1：不只過濾目錄）
   158	
   159	- `resolve_voice(voice_id, user)`：builtin → 放行；cloned → **必須 `voice_clones[voice_id]["created_by"] == user["id"]`**，否則 **404**（不洩漏音色存在）。
   160	- 套用於**所有**接受/使用 `voice_id` 的入口：`/api/voices`（目錄過濾）、`/api/voices/clone`、`/api/projects/<pid>/voices` PUT（綁定 roles）、`…/voices/preview`、`…/tts`、compose／audio-plan 等合成入口——知道他人 voice ID 也無法借用（共用 Provider 金鑰合成亦不外流）。
   161	- 本輪限制（明列）：音色僅建立者本人可用；team 共享音色（owner 用 editor 的音色等）列為 S3 議題。
   162	
   163	## 7. D16：防呆三件套
   164	
   165	### a) `@requires(action, resource_kind)` 預設拒絕
   166	- 裝飾器註冊 `(rule, method) → (action, resource_kind)` 到模組級 `REQUIREMENTS`。
   167	- **啟動檢查**（`init_app` 後、`app.run` 前）：比對 `app.url_map` 全部規則與 `REQUIREMENTS`＋`PUBLIC_ROUTES` 白名單常數（集中於 `reach_video/iam/http.py`，現 `PUBLIC_PATHS`/`PUBLIC_PREFIXES` 併入並擴充）——**缺宣告的路由直接 raise**（測試環境則讓測試失敗）。
   168	- 頁面路由（`/`、`/docs`、`/plugins*` 等）與資源無關 → `@requires("page", None)` 或列入白名單；`PRIVATE_PAGES` 維持登入門檻（不做 workspace 判斷）。
   169	
   170	### b) `scripts/check_workspace_consistency.py`（只讀）
   171	- 檢查：①孤兒專案——專案檔缺 `workspace_id` 欄；②無效 `workspace_id`——不存在於 PG `workspaces`；③PG workspace 無任何 owner（personal 除外——personal 建立時必帶 owner，同樣檢查）；④`workspace_members` 引用不存在的 user（FK 應擋，仍列出）。
   172	- 輸出逐筆清單＋總結；**任一發現 → 結束碼 1**；無發現 → 0。CI／部署前檢查用。
   173	
   174	### c) `tests/test_authz_matrix.py` 自動矩陣
   175	- 從 `app.url_map` 列出所有路由；對每條非白名單路由：
   176	  1. 查 `REQUIREMENTS` 有宣告 → 缺 → **fail**（新路由沒宣告就失敗）。
   177	  2. 依路由的**政策類型**（不只 resource_kind——對應 Codex 設計審 P2）分組，各有獨立 fixture、請求工廠（method 對應合法 payload）與期望值：
   178	     - **list/own**（`/api/projects` GET、`/api/assets`、`/api/auth/me`…）：D→200（取得**自己的**清單／身分，斷言不含他人資源）；A/B/C→200。
   179	     - **team-resource**（`/api/projects/<pid>/...`、`/media/<pid>/*`、job／voice 入口）：D→404、C 寫→403、B 寫→✓、B 刪→403、A→✓。
   180	     - **system**（providers/routing/comfy import…）：非 admin（含 A/B/C/D 任何 workspace 身分）→**403**；admin→✓。
   181	     - **account**（`/api/admin/*`、admin settings）：admin→✓、member→403。
   182	  3. 每案例**獨立重置** fixture（workspace/專案/jobs 由 setup 重建），避免案例間狀態污染。
   183	  4. 無請求工廠或 fixture 的路由 → **fail**（新路由沒對應測試資料就失敗）。
   184	- 環境：隔離 PG（reach_iam_test）＋`REACH_DATA_DIR` 指向暫存資料夾；不啟真 server、不碰 35350。
   185	
   186	## 8. UI（最小可用，S2c）
   187	
   188	- 頂部 workspace 切換器（shell.js）：「個人」＋「我加入的團隊」下拉；選擇存 localStorage（`reach.lastWorkspace`），下次進站預選（個人為 fallback）。
   189	- 建立團隊、成員管理頁（邀請 email＋選角色＋移除＋改角色）、接受邀請頁（`/invite/<token>`：顯示 workspace/角色、登入後接受）。
   190	- 專案卡片顯示所屬 workspace 名稱；專案選單加「移到…」（列出自己是 editor 以上的團隊 workspace）。
   191	- 繁中 i18n、暗色主題；沿用既有 shell.js／app.css 風格，不改動 workbench.js／workbench.html 既有行為。
   192	
   193	## 9. Migration（`scripts/migrate_workspace_ownership.py`）
   194	
   195	1. `--dry-run`：列出將建的 workspace、將改的專案檔（pid → workspace_id）、jobs/voice_clones 補欄數量；**不改任何資料**。
   196	2. **承接帳號明確化**（對應 Codex 設計審 P1：legacy 承接歧義）：`--legacy-owner <user_id>` **必填**；腳本啟動時驗證該 user 存在且為 owner／admin。偵測到 repo 內有**多個** owner/admin 候選而未以參數指定時**直接停止**（不猜）；dry-run 顯示將承接者。既有專案與資源（jobs 逐檔、voice_clones）全部歸到該帳號的 personal workspace。
   197	3. 實跑（**宣告停機窗口**——單機產品，執行期間要求 server 停止寫入）：
   198	   - 備份：`data/`（受 `REACH_DATA_DIR` 邊界）→ `data.bak-<ts>/` **整目錄**；PG `pg_dump` `workspaces`、`workspace_members`、`workspace_invitations`、`audit_log`、`system_settings`、`schema_migrations` 相關列到同一備份層。
   199	   - PG 003 建表（冪等 IF NOT EXISTS）；為**每個既有使用者**建 personal workspace（type='personal'，name=顯示名，owner=本人，**不可刪除/加成員**——API 層擋，非 DB 約束）；既有專案檔原子寫入補 `workspace_id`（＝legacy-owner 的 personal）。
   200	4. `--rollback`（**完整且邊界明確**——對應 Codex 設計審 P1）：指定 `--from data.bak-<ts>/`：①還原 `data/` 受影響資料（專案檔、jobs、voice_clones——以備份目錄**整體覆回**）；②PG：還原備份的六張表（DROP 後重建／回存 dump；**若表在 003 之前已存在**，回存原始內容而非 DROP）；③同步 `schema_migrations`：移除 003 的記錄（使重跑 003 可行）、保留既有記錄。
   201	5. 執行驗證僅在測試 DB（reach_iam_test）＋`REACH_DATA_DIR` 暫存資料夾；正式 data/ 不碰。
   202	6. 完成後跑 `check_workspace_consistency.py` 應為 0。
   203	
   204	## 10. 威脅模型
   205	
   206	| # | 威脅 | 對策 | 殘餘風險 |
   207	|---|---|---|---|
   208	| T1 | 越權讀（非成員讀專案／媒體） | 404 語義（I4）；`/media/<pid>/*` 接 authorize(`read`)；404 body 統一 | 檔案 IO 時間差可探測存在性（揭露） |
   209	| T2 | 越權寫（viewer 寫專案） | `write` action 檢查 → 403 | — |
   210	| T3 | 列表洩漏 | 列表過濾 `workspace_id ∈ 本人集合`；`?workspace_id=` 只收自己所屬 | 專案數量不回露（僅回本人可見集合） |
   211	| T4 | Job 越權（查進度／取消／取結果） | **授權一律隨專案現值**（解析 `project(job["project_id"])`）；取消限 `created_by`（受理時的實際發起者）；查／取結果過 `read`；D 查 T1 job → 404、C 取消 → 403 | 專案被刪後 job 檔仍在 → 一併 404 |
   212	| T5 | 移轉越權 | 鎖內重讀＋重驗（來源 owner＋目標 editor；目標非成員 404）；`save_project` 防一般寫回覆寫 ownership（§3.1）；逐次 audit log | — |
   213	| T6 | 被移除成員殘留權限 | I3 每請求查 PG；無快取；worker 內長任務**不**重查（任務已受理，結果寫回專案目錄）——文件化為設計選擇 | 進行中任務的結果仍會寫入（受理時合法） |
   214	| T7 | 邀請 token 重放 | token_hash 唯一；接受時 `UPDATE ... SET accepted_at=now() WHERE id=%s AND accepted_at IS NULL AND expires_at>now()`，0 列更新 → 404（token 無效／過期／已用同訊息）；token 只顯示一次 | email 收件箱安全不在系統範圍 |
   215	| T8 | admin 越權 | 無 bypass；稽核唯讀預設關；開啟後走**唯讀檢視路徑**（不觸發隱性寫入）＋逐次 log（§6）；reset 繞道以 `password_reset` audit log 揭露（§6 受控例外 II） | admin 可經 reset 取得成員身分（既有救援能力，揭露） |
   216	
   217	## 11. 測試計畫
   218	
   219	- **隔離矩陣**（D16c + 任務書）：A/B/C/D 四帳號、T1 團隊（A=owner、B=editor、C=viewer）、D 非成員；盤點表（附錄）每條專案層路由：D→404、C 寫→403、B 寫→✓、B 刪→403、A→✓。
   220	- **個人隔離**：A personal 對 B、C、D 全 404；`/api/projects` 互不可見；`/api/voices` 的 cloned 互不可見（用 voice_clones 索引過濾）。
   221	- **成員生命週期**：B 被移出後**下一個 request** 404；最後一位 owner 移除／降級 → 403；邀請過期、重放 → 404。
   222	- **Job**：D 查不到也取消不了 T1 的 job；C 取消 → 403；B 取消自己的 → ✓、取消 A 的 → 403。
   223	- **稽核唯讀**：關閉時 admin 對他人資源 404；開啟時可讀＋audit log 有紀錄＋寫入 403；**唯讀驗證＝稽核期間 `REACH_DATA_DIR` 全目錄檔案 hash/mtime 不變**（涵蓋隱性寫入，§6）。
   224	- **Migration**：dry-run 前後專案檔 hash 不變；實跑後所有舊專案原擁有者可開啟；rollback 後專案檔與備份一致；`check_workspace_consistency.py` 結束碼符合。
   225	- **回歸**：IAM 與全庫 unittest 數字 ≥ commit E 基準（IAM 56、全庫 181）；E2E 僅對隔離 server（`REACH_DATA_DIR` 暫存、port ≠ 35350）。
   226	
   227	## 12. 分段實作與驗收
   228	
   229	| 段 | 內容 | 驗收 |
   230	|---|---|---|
   231	| S2a | 003 SQL＋migration 腳本＋personal workspace（註冊/登入時自動建立）＋`workspace.py` authorize＋**全部路由接上**（僅 personal 也要完整隔離）＋D16 a/b/c＋job/voice_clones 欄位 | 矩陣測試全綠；A/B personal 互不可見；migration dry-run/rollback 通過；回歸數字不減 |
   232	| S2b | team workspace＋成員角色＋邀請＋專案移轉＋audit log＋D13 稽核唯讀 | 矩陣（team 視角）全綠；最後 owner 保護；重放/過期拒；移轉有 log |
   233	| S2c | UI：切換器、建立團隊、成員管理、邀請接受、移轉「移到…」 | 手動驗收＋既有測試不減；i18n/暗色完整 |
   234	
   235	每段各自送 Codex 程式碼複審（最多 2 輪），放行才 commit；**全程不 push**。
   236	
   237	## 13. 附錄：盤點表（78 路由，commit E 後 `app.url_map`）
   238	
   239	現制授權三類：**public**（gate 白名單）、**admin**（ADMIN_ONLY）、**login**（登入即可，無資源級檢查——`/media/` 僅登入門檻）。S2 action 對照 §4。
   240	
   241	### 13.1 公開／白名單（S2 不變）
   242	| 路由 | 資源 | 現制 | S2 |
   243	|---|---|---|---|
   244	| GET / 、/docs(/)、/plugins*×4、/plugin、/libtv、/api-page、/download/*×2 | 靜態/文件 | public | 白名單（頁面） |
   245	| POST /api/auth/login、/register、/redeem | auth | public | 白名單 |
   246	| GET /api/config | 系統設定（遮蔽） | public | 白名單 |
   247	| GET /api/skills、/api/skills/<slug>[…cover] ×4 | Skill 庫（讀） | public | 白名單（系統層，僅讀；管理不開放） |
   248	| GET /api/docs、/api/docs/<slug> | 文件 | public | 白名單 |
   249	
   250	### 13.2 系統層（admin，不歸 workspace）
   251	| 路由 | 資源 | 現制 | S2 |
   252	|---|---|---|---|
   253	| POST /api/providers、DELETE /api/providers/<pid> | Provider 金鑰 | admin | `system:admin`（維持） |
   254	| GET /api/routing、PUT /api/routing | 模型路由 | admin（PUT 亦 admin） | `system:admin` |
   255	| GET /api/config/local、POST /api/config/test | 本機設定／測試 | admin | `system:admin` |
   256	| GET /api/comfy/models | 本機 ComfyUI 模型 | public | 白名單（唯讀系統清單） |
   257	| POST /api/comfy/workflows | workflow 匯入 | login | `system:admin`（寫入系統層） |
   258	
   259	### 13.3 個人資源（workspace 化）
   260	| 路由 | 資源 | 現制 | S2 |
   261	|---|---|---|---|
   262	| GET /api/voices | 系統音色＋cloned | public＋登入剝除 | 白名單（builtin）；cloned 過濾「本人所屬 workspace」（§2.3 索引） |
   263	| POST /api/voices/clone | clone 音色 | login | `voice:clone` → 個人 workspace 記錄（索引） |
   264	| GET /api/assets | 全系統素材彙整 | login | `read` 過濾：僅本人所屬 workspace 專案的 media |
   265	| 頁面 /studio /assets /canvas /workbench /director | 頁面殼 | login | 維持登入（資料在 API 層隔離） |
   266	
   267	### 13.4 專案層（`authorize(pid, action)`；resource_kind='project'）
   268	| 路由 | action | 現制 |
   269	|---|---|---|
   270	| GET /api/projects | `list`（本人 workspace 集合過濾） | login |
   271	| POST /api/projects | `create`（→ 個人 workspace；或 body 指定自己是 editor 的 team） | login |
   272	| GET /api/projects/<pid>、/report | `read` | login |
   273	| DELETE /api/projects/<pid>（如存在） | `delete` | login |
   274	| PUT /api/projects/<pid>/script | `write` | login |
   275	| POST …/script/expand | `write`（生成） | login |
   276	| POST …/characters、…/characters/<cid>/approve、…/regenerate | `write` | login |
   277	| POST …/shots/<sid>/image、…/video（生成） | `write`＋job 記 `created_by` | login |
   278	| GET /api/jobs/<jid> | `read`（job） | login |
   279	| POST …/tts、…/narration | `write` | login |
   280	| PUT/GET …/uploads、GET /api/projects/<pid>/uploads | `write`/`read` | login |
   281	| GET/PUT …/canvas | `read`/`write` | login |
   282	| POST …/canvas/run | `write`（生成） | login |
   283	| POST …/canvas/<nid>/adopt、/bind | `write` | login |
   284	| POST …/canvas/<nid>/audio-plan | `write` | login |
   285	| GET/POST …/director、GET/DELETE …/director/<conv_id>、POST …/director/<conv_id>/chat、…/to-workbench | `read`/`write`（對話存專案檔，繼承） | login |
   286	| GET/POST …/workbench、GET/PUT/DELETE …/workbench/<sid>、…/shots/<i>/image、…/chat | `read`/`write`（session 存專案檔） | login |
   287	| POST …/workbench/<sid>/to-project(/preview) | `write`（新專案→個人 workspace；跨專案複製目標須 `write`） | login |
   288	| GET …/models（專案模型選擇） | `read`＋系統清單 | login |
   289	| GET /media/<pid>/<name> | `read`（依專案 workspace） | login-only（僅登入門檻） |
   290	| POST /api/projects/<pid>/move（新增，S2b） | 來源 `delete`＋目標 editor 以上＋audit | — |
   291	
   292	> 未來新增路由：忘記 `@requires` → 啟動即錯（D16a）；無矩陣測試資料 → 測試失敗（D16c）。

exec
/bin/zsh -lc "command -v omx; printf 'USE_OMX_EXPLORE_CMD=%s\\n' \""'$USE_OMX_EXPLORE_CMD"; ls -a; ls docs/design; rg -n '"'project_doc_fallback|project_doc_max|AGENTS|CLAUDE' /Users/sky/.codex/config.toml; find docs reach_video scripts tests -name AGENTS.md -o -name AGENTS.override.md -o -name CLAUDE.md; rg -n 'D1[2-6]|workspace|ownership' docs/design docs/decisions* 2>/dev/null | head -100" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 258ms:
/usr/local/bin/omx
USE_OMX_EXPLORE_CMD=
.
..
.DS_Store
.claude
.ctxk
.env
.env.example
.git
.gitignore
.ignore
.scratch
.venv
INSTALL.md
README.md
SKILLS-INDEX.md
SKILLS.html
__pycache__
app.py
artifacts
codex-audits
data
deploy
dist
docs
graft
install.command
logs
node_modules
package-lock.json
package.json
playwright.config.js
reach-video
reach_cli
reach_mcp.py
reach_video
relative-data-dir
requirements.txt
scripts
skill
skills
start.command
static
templates
test-results
tests
workflows
s2-workspace-ownership.md
smart-project-router.md
zsh:1: no matches found: docs/decisions*

exec
/bin/zsh -lc "rg -n 'D12|D13|D14|D15|D16|工作區|workspace' docs codex-audits .claude --glob '*.md' | head -140; rg -n '"'^def (save_project|load_project|create_project|save_job|load_job|project_lock)|workspace_id|def .*voice|voice_id|reset|schema_migrations'"' reach_video/store.py reach_video/iam reach_video/server.py app.py | head -180; nl -ba docs/design/smart-project-router.md | head -100; cat /Users/sky/.codex/config.toml | head -75" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 242ms:
docs/audit/2026-11-30_s1_codex_submission.md:233:## 上輪退回的風險點審查（last_workspace 設計約束）——仍未實作，維持設計審請求
docs/audit/2026-11-30_s1_codex_submission.md:236:a) 只在值改變時才寫；b) 原子寫入（tmp + `os.replace`）；c) 只更新 `last_workspace`/`last_session_id`/`last_conversation_id` 三欄、不重寫其他欄位（避免併發覆蓋）；d) 寫入失敗不影響 handler 回應（log 即可）。另請確認與 R3 失效條件（對應內容已刪 → 視為無效 → 下探後續規則）自洽。
docs/audit/2026-11-30_s1_codex_submission.md:259:## 額外審查請求（風險點：`last_workspace` 寫入與 R8 純讀原則的張力）
docs/audit/2026-11-30_s1_codex_submission.md:261:Smart Project Router 設計（`docs/design/smart-project-router.md` §3 後端 3）將在 S2 於各 workspace handler 寫入 `last_workspace`／`last_session_id`／`last_conversation_id`，屬「開啟即寫入」，與 R8「`GET` 純讀不 mutate 專案檔」存在張力。請 Codex 就下述**設計約束**審查可行性與遺漏（S2 未開始，僅設計審）：
docs/audit/2026-11-30_s1_codex_submission.md:263:- a) 只在**值改變時**才寫入（重複開啟同 workspace 不得產生寫入）；
docs/audit/2026-11-30_s1_codex_submission.md:265:- c) 只更新 `last_workspace`／`last_session_id`／`last_conversation_id` 三欄，**不得重寫**其他欄位（避免併發覆蓋其他 mutation 的寫入）；
docs/audit/2026-11-30_s1_codex_submission.md:268:另請確認：此寫入與 R3「last_workspace 需對應內容仍存在才採納」的失效處理是否自洽（例如 canvas 檔被刪後 `last_workspace=canvas` 應視為無效、路由下探 R4/R5）。
docs/audit/2026-11-30_s1_codex_submission.md:273:- 對 last_workspace 約束 a–d 的意見（採納/補充/反對）。
docs/design/smart-project-router.md:4:- 範圍：REACH-AI-Video-Studio 的 Project Hub 入口路由（Studio／Workbench／Director／Canvas 四工作區）
docs/design/smart-project-router.md:18:3. `pipeline.make_plan()`（`reach_video/pipeline.py:40`）產生的傳統一句話專案**沒有** `creation_source`／`primary_workspace`／`last_workspace` 欄位。
docs/design/smart-project-router.md:36:| `primary_workspace` | enum | `plan.primary_workspace`；缺則相容推斷 |
docs/design/smart-project-router.md:37:| `last_workspace` | enum | `plan.last_workspace`（內容仍有效才採納，見 §2）；缺則推斷 |
docs/design/smart-project-router.md:48:**enum**：`workspace ∈ { studio, workbench, director, canvas }`；`creation_source ∈ { studio, workbench, director }`（來源 = 建立路徑）。
docs/design/smart-project-router.md:60:決策為**純讀、無副作用**；產出 `workspace`（目標工作區）與 `restore`（要恢復的 session／conversation id）。前置訊號：
docs/design/smart-project-router.md:62:- `last_ws` = `plan.last_workspace` 且對應內容仍存在（session／conv／canvas 內容在）；
docs/design/smart-project-router.md:68:| # | 條件（由上而下，先中先回） | 目標 `workspace` | `restore` | 對應需求 |
docs/design/smart-project-router.md:75:| 6 | `primary_workspace=canvas` | `canvas` | — | R1 |
docs/design/smart-project-router.md:76:| 7 | 其他無法判定 | `studio` + 前端顯示「選擇工作區」提示 | — | R6 |
docs/design/smart-project-router.md:78:**舊專案相容推斷（缺欄位時，`creation_source`／`primary_workspace` 由訊號推導，不寫回）**：
docs/design/smart-project-router.md:79:- `has_skill` → `creation_source=workbench`、`primary_workspace=workbench`；
docs/design/smart-project-router.md:80:- `has_top_shots`（且無 skill）→ `creation_source=studio`、`primary_workspace=studio`；
docs/design/smart-project-router.md:81:- `has_conv`（且無 top shots、無 skill）→ `creation_source=director`、`primary_workspace=director`；
docs/design/smart-project-router.md:82:- 全空 → `creation_source=unknown`、`primary_workspace=null`（落 #7，不猜）。
docs/design/smart-project-router.md:84:**R6 保障**：推斷只產生「建議 workspace」，不寫入 JSON、不搬移資料；「無法判定」時落在 #7，由使用者手動選工作區，杜絕自動破壞。
docs/design/smart-project-router.md:91:   - `list_projects()`：改用 §1 統一摘要；新增純函式 `_summary(plan, mtime)` 與 `_routing(plan) -> {workspace, restore}`（純讀、無副作用）。
docs/design/smart-project-router.md:95:   - `make_plan()`：加入 `creation_source="studio"`、`primary_workspace="studio"`、`last_workspace="studio"`（R2，傳統入口）。
docs/design/smart-project-router.md:98:   - `api_wb_to_project`（約 3085 建新專案處）：`new["creation_source"]="workbench"`、`new["primary_workspace"]="canvas"`、`new["last_workspace"]="canvas"`（R2/R4，製作階段）。
docs/design/smart-project-router.md:99:   - `api_wb_new_session`／`api_wb_chat`／`api_director_to_workbench`：寫 `last_workspace="workbench"`＋`last_session_id`（R3）。
docs/design/smart-project-router.md:100:   - `api_director_get`／`POST`／`chat`：寫 `last_workspace="director"`＋`last_conversation_id`（R3）。
docs/design/smart-project-router.md:101:   - `api_canvas_get`／`PUT`／`run`／`adopt`：寫 `last_workspace="canvas"`（R3）。
docs/design/smart-project-router.md:103:   - 摘要回應附 `workspace`（由 `_routing` 產出），前端免二次請求。
docs/design/smart-project-router.md:107:4. `static/home.js`：`renderRecent`（53）與 hero 成功跳轉（33）依 `p.workspace` 導到 `/studio|/workbench|/director|/canvas?pid=…&sid=…`。
docs/design/smart-project-router.md:108:5. `static/studio.js`：`openProject`（165/176）與卡片點擊依 `workspace` 導航；`workspace=unknown` 時顯示「選擇工作區」選單（R6）。
docs/design/smart-project-router.md:120:| 案例 | 輸入 | 期望 `workspace`／restore |
docs/design/smart-project-router.md:125:| last_workspace 有效 | `last_workspace=director` 且 conv 在 | `director`＋`last_conversation_id` |
docs/design/smart-project-router.md:126:| last_workspace 失效 | `last_workspace=workbench` 但 session 已刪 | 回退到相容推斷 |
docs/design/smart-project-router.md:134:- `GET /api/projects` 回傳 §1 全欄位（含 `workspace`）。
docs/design/smart-project-router.md:135:- `workbench→to-project` 建立的新專案帶 `creation_source=workbench`、`primary_workspace=canvas`、`last_workspace=canvas`。
docs/design/smart-project-router.md:142:- `unknown` 專案 → 顯示「選擇工作區」，選後正確進入。
docs/design/smart-project-router.md:159:- **a) 值變更才寫**：採納；須比較 `last_workspace`／`last_session_id`／`last_conversation_id` **三欄**的值，而非僅比對 workspace 名。
docs/design/smart-project-router.md:163:- **R8 張力的建議解法**：若維持「GET 純讀」，`last_workspace` 的更新應改由**明確的 POST**（記錄「開啟事件」）承擔，而非夾帶在 GET handler 中。
docs/design/smart-project-router.md:166:**社長決議（2026-11-30，D4）**：採 Codex 建議——`last_workspace` 改由**明確的 `POST /api/projects/<pid>/open`** 記錄，GET 保持純讀；寫入須在鎖內重讀最新檔案並**只合併** `last_workspace`／`last_session_id`／`last_conversation_id` 三欄（與所有寫入者共用同步機制），原子寫入（同目錄唯一 tmp + `os.replace`），值未變不寫，失敗僅記錄。
docs/design/s2-workspace-ownership.md:1:# S2 設計：工作區擁有權（個人隔離 + 團隊工作區）
docs/design/s2-workspace-ownership.md:3:日期：2026-11-30 ｜ 狀態：**設計送審（Codex:plan）** ｜ 上游決議：D12–D16
docs/design/s2-workspace-ownership.md:10:| D12 作品嚴格隔離 | `authorize()` 逐請求查 PG；非成員一律 404（§3） |
docs/design/s2-workspace-ownership.md:11:| D13 admin 預設看不到他人作品 | admin 無 bypass；稽核唯讀開關關閉時 admin 也 404（§6） |
docs/design/s2-workspace-ownership.md:12:| D14 擁有者是 workspace | personal workspace 自動建立、不可刪、不可加成員（§2、§9） |
docs/design/s2-workspace-ownership.md:13:| D15 團隊工作區本輪做 | S2b：team + 成員角色 + 邀請 + 移轉 + audit log |
docs/design/s2-workspace-ownership.md:14:| D16a 預設拒絕 | `@requires()` 裝飾器＋啟動時掃 `app.url_map` 驗證（§7） |
docs/design/s2-workspace-ownership.md:15:| D16b 單一事實來源 | 成員/角色只在 PG；workspace_id 只在專案檔；`scripts/check_workspace_consistency.py`（§7） |
docs/design/s2-workspace-ownership.md:16:| D16c 自動矩陣測試 | `tests/test_authz_matrix.py` 從 `app.url_map`×角色生成（§7） |
docs/design/s2-workspace-ownership.md:22:  - I1 `workspace_members` 與角色**只存 PostgreSQL**；`workspace_id` **只存專案檔**（`plan["workspace_id"]`）與衍生檔（jobs）。
docs/design/s2-workspace-ownership.md:27:  - I6 系統層（模型設定、Provider 金鑰、GPU、Skill 庫）不歸 workspace。
docs/design/s2-workspace-ownership.md:31:### 2.1 PostgreSQL（`reach_video/iam/migrations/003_workspaces.sql`）
docs/design/s2-workspace-ownership.md:34:CREATE TABLE IF NOT EXISTS workspaces (
docs/design/s2-workspace-ownership.md:42:CREATE TABLE IF NOT EXISTS workspace_members (
docs/design/s2-workspace-ownership.md:43:  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
docs/design/s2-workspace-ownership.md:48:  PRIMARY KEY (workspace_id, user_id)
docs/design/s2-workspace-ownership.md:50:CREATE TABLE IF NOT EXISTS workspace_invitations (
docs/design/s2-workspace-ownership.md:52:  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
docs/design/s2-workspace-ownership.md:73:CREATE INDEX IF NOT EXISTS idx_wm_user   ON workspace_members(user_id);
docs/design/s2-workspace-ownership.md:74:CREATE INDEX IF NOT EXISTS idx_inv_email ON workspace_invitations(email);
docs/design/s2-workspace-ownership.md:77:- 個人 workspace 不用 invitations（不可加成員）→ role 檢查僅 `owner`。
docs/design/s2-workspace-ownership.md:82:- `plan["workspace_id"]`：**workspace_id 的唯一事實來源**（D16b）。缺欄＝未遷移（migration 補）。
docs/design/s2-workspace-ownership.md:83:- canvas、workbench sessions、director 對話、生成歷史、cloned voices 綁定、assets：**都存在專案檔或專案 media 目錄內** → 授權**繼承**專案的 workspace_id，不另存欄位（盤點結論，§13 附錄）。
docs/design/s2-workspace-ownership.md:87:- **jobs**（`DATA/jobs/<jid>.json`）：新 job 寫入時帶 `workspace_id` 與 `created_by`；**`workspace_id` 衍生自專案檔（受理當下的專案現值），`created_by` 取自受理時已驗證的 `g.user.id`（實際發起者，非專案建立者）**。兩者皆為**衍生資料，不作授權依據**（§3）；舊 job 無欄亦同樣以專案現值授權。
docs/design/s2-workspace-ownership.md:88:- **cloned voices 索引**（`DATA/voice_clones.json`）：`{voice_id: {created_by, created_at}}`——**只記建立者 user_id，不記 workspace_id**（符合 D16b：workspace_id 只存專案檔；音色擁有權以「建立者」表達，其 personal workspace 由 PG 推導）。clone 成功時寫入；使用規則見 §6.1（本輪僅建立者本人可用）。`check_workspace_consistency.py` 補檢：`created_by` 必存在於 `users`。**此為 D16b 的第一個明文例外（人→personal workspace 的映射由 PG 唯一決定，非第二份 workspace_id 事實），請社長追認。**
docs/design/s2-workspace-ownership.md:90:## 3. 授權實作（`reach_video/workspace.py`）
docs/design/s2-workspace-ownership.md:100:    """resource 提供 workspace_id；查 PG workspace_members 即時判斷。"""
docs/design/s2-workspace-ownership.md:104:        "SELECT role FROM workspace_members WHERE workspace_id=%s AND user_id=%s",
docs/design/s2-workspace-ownership.md:105:        (resource.workspace_id, user["id"]))
docs/design/s2-workspace-ownership.md:112:- `Resource` 型別：`project(pid)`（讀專案檔取 workspace_id；檔案不存在 → 404）、`job(jid)`（**一律解析 `project(job["project_id"])` 的目前 workspace**——job 檔內的 `workspace_id`/`created_by` 僅供顯示與「取消自己發起」判定，不作成員授權依據；專案不存在 → 404）、`personal()`（本人 personal workspace）、`workspace(wid)`。
docs/design/s2-workspace-ownership.md:114:- 列表（`/api/projects`、`/api/assets`、jobs 相關）：先取使用者全部 workspace 集合（一次 PG 查詢），再過濾 `plan["workspace_id"] ∈ 集合`（jobs 經其 project 解析後同樣過濾）；支援 `?workspace_id=` 篩選（僅接受自己所屬的 wid，否則 404）。
docs/design/s2-workspace-ownership.md:118:- `save_project(plan)` 統一改為**鎖內重讀、合併後原子寫**：caller 傳入的 plan 的 `workspace_id` **一律被忽略**，以鎖內重讀的現檔值為準（沿用 D4 於 router doc 的「鎖內重讀合併」模式；值未變不寫）。
docs/design/s2-workspace-ownership.md:119:- **唯一**允許改寫 `workspace_id` 的入口：`POST /api/projects/<pid>/move`（§5），以 `save_project(plan, ownership=True)` 明示。
docs/design/s2-workspace-ownership.md:122:## 4. 權限矩陣（team workspace，實作即 `ROLE_ACTIONS`）
docs/design/s2-workspace-ownership.md:130:| 改名、封存 workspace | `manage` | ✓ | ✗ | ✗ |
docs/design/s2-workspace-ownership.md:134:- **最後一位 owner**：`DELETE /api/workspaces/<wid>/members/<uid>` 與改角色 API 在動作前 `SELECT count(*) FROM workspace_members WHERE workspace_id=%s AND role='owner'`；=1 且目標是該 owner → 403。最後一位 owner 也**不能退出**（主動退出的 API 若非本輪範圍則由同一保護覆蓋）。
docs/design/s2-workspace-ownership.md:139:`POST /api/projects/<pid>/move` body `{target_workspace_id}`（**預設移動，不複製**）：
docs/design/s2-workspace-ownership.md:141:2. 鎖內**重讀**專案檔取得**目前** `workspace_id` → 驗證：使用者對目前 workspace 有 `delete`（來源 owner）；對 `target_workspace_id` 有 `write`（editor 以上）——任一不成立 → **404**（不洩漏目標 workspace 存在）。
docs/design/s2-workspace-ownership.md:142:3. 鎖內以 `save_project(plan, ownership=True)` 原子改寫 `workspace_id`（§3.1）；**不搬** `media/`；既有 jobs 的授權自此一律隨專案現值（§2.3）。
docs/design/s2-workspace-ownership.md:145:## 6. 系統層與 D13 稽核唯讀
docs/design/s2-workspace-ownership.md:149:  - 關閉（預設）：admin 存取他人 workspace 資源 → 與非成員相同 **404**。
docs/design/s2-workspace-ownership.md:155:- **受控例外 II（break-glass，需社長決議）**：`POST /api/admin/users/<uid>/reset` 現制會把 member 的 reset token 直接回傳給 admin——admin 可自行 redeem 登入該帳號、以成員身分讀寫作品，**完全不經稽核開關**。設計對策（建議 A，採用）：reset 照舊＋**每次 reset 寫 `audit_log(action='password_reset', actor, target, meta)`**，並在成員下次登入後的第一次 API 呼叫帶 `X-Reach-Assumed` 提示？（不強制）——揭露「admin 可取得成員身分」為既有救援能力；D13 的「看不到他人作品」契約**在 admin 未使用 reset 時成立**。替代案 B（較緊）：reset token 不回 admin，改由被重設者在登入頁以「忘記密碼＋admin 核可」流程取得（工程較大，建議 S3）。**本設計採 A＋揭露，請社長追認。**
docs/design/s2-workspace-ownership.md:163:## 7. D16：防呆三件套
docs/design/s2-workspace-ownership.md:168:- 頁面路由（`/`、`/docs`、`/plugins*` 等）與資源無關 → `@requires("page", None)` 或列入白名單；`PRIVATE_PAGES` 維持登入門檻（不做 workspace 判斷）。
docs/design/s2-workspace-ownership.md:170:### b) `scripts/check_workspace_consistency.py`（只讀）
docs/design/s2-workspace-ownership.md:171:- 檢查：①孤兒專案——專案檔缺 `workspace_id` 欄；②無效 `workspace_id`——不存在於 PG `workspaces`；③PG workspace 無任何 owner（personal 除外——personal 建立時必帶 owner，同樣檢查）；④`workspace_members` 引用不存在的 user（FK 應擋，仍列出）。
docs/design/s2-workspace-ownership.md:180:     - **system**（providers/routing/comfy import…）：非 admin（含 A/B/C/D 任何 workspace 身分）→**403**；admin→✓。
docs/design/s2-workspace-ownership.md:182:  3. 每案例**獨立重置** fixture（workspace/專案/jobs 由 setup 重建），避免案例間狀態污染。
docs/design/s2-workspace-ownership.md:188:- 頂部 workspace 切換器（shell.js）：「個人」＋「我加入的團隊」下拉；選擇存 localStorage（`reach.lastWorkspace`），下次進站預選（個人為 fallback）。
docs/design/s2-workspace-ownership.md:189:- 建立團隊、成員管理頁（邀請 email＋選角色＋移除＋改角色）、接受邀請頁（`/invite/<token>`：顯示 workspace/角色、登入後接受）。
docs/design/s2-workspace-ownership.md:190:- 專案卡片顯示所屬 workspace 名稱；專案選單加「移到…」（列出自己是 editor 以上的團隊 workspace）。
docs/design/s2-workspace-ownership.md:193:## 9. Migration（`scripts/migrate_workspace_ownership.py`）
docs/design/s2-workspace-ownership.md:195:1. `--dry-run`：列出將建的 workspace、將改的專案檔（pid → workspace_id）、jobs/voice_clones 補欄數量；**不改任何資料**。
docs/design/s2-workspace-ownership.md:196:2. **承接帳號明確化**（對應 Codex 設計審 P1：legacy 承接歧義）：`--legacy-owner <user_id>` **必填**；腳本啟動時驗證該 user 存在且為 owner／admin。偵測到 repo 內有**多個** owner/admin 候選而未以參數指定時**直接停止**（不猜）；dry-run 顯示將承接者。既有專案與資源（jobs 逐檔、voice_clones）全部歸到該帳號的 personal workspace。
docs/design/s2-workspace-ownership.md:198:   - 備份：`data/`（受 `REACH_DATA_DIR` 邊界）→ `data.bak-<ts>/` **整目錄**；PG `pg_dump` `workspaces`、`workspace_members`、`workspace_invitations`、`audit_log`、`system_settings`、`schema_migrations` 相關列到同一備份層。
docs/design/s2-workspace-ownership.md:199:   - PG 003 建表（冪等 IF NOT EXISTS）；為**每個既有使用者**建 personal workspace（type='personal'，name=顯示名，owner=本人，**不可刪除/加成員**——API 層擋，非 DB 約束）；既有專案檔原子寫入補 `workspace_id`（＝legacy-owner 的 personal）。
docs/design/s2-workspace-ownership.md:202:6. 完成後跑 `check_workspace_consistency.py` 應為 0。
docs/design/s2-workspace-ownership.md:210:| T3 | 列表洩漏 | 列表過濾 `workspace_id ∈ 本人集合`；`?workspace_id=` 只收自己所屬 | 專案數量不回露（僅回本人可見集合） |
docs/design/s2-workspace-ownership.md:219:- **隔離矩陣**（D16c + 任務書）：A/B/C/D 四帳號、T1 團隊（A=owner、B=editor、C=viewer）、D 非成員；盤點表（附錄）每條專案層路由：D→404、C 寫→403、B 寫→✓、B 刪→403、A→✓。
docs/design/s2-workspace-ownership.md:224:- **Migration**：dry-run 前後專案檔 hash 不變；實跑後所有舊專案原擁有者可開啟；rollback 後專案檔與備份一致；`check_workspace_consistency.py` 結束碼符合。
docs/design/s2-workspace-ownership.md:231:| S2a | 003 SQL＋migration 腳本＋personal workspace（註冊/登入時自動建立）＋`workspace.py` authorize＋**全部路由接上**（僅 personal 也要完整隔離）＋D16 a/b/c＋job/voice_clones 欄位 | 矩陣測試全綠；A/B personal 互不可見；migration dry-run/rollback 通過；回歸數字不減 |
docs/design/s2-workspace-ownership.md:232:| S2b | team workspace＋成員角色＋邀請＋專案移轉＋audit log＋D13 稽核唯讀 | 矩陣（team 視角）全綠；最後 owner 保護；重放/過期拒；移轉有 log |
docs/design/s2-workspace-ownership.md:250:### 13.2 系統層（admin，不歸 workspace）
docs/design/s2-workspace-ownership.md:259:### 13.3 個人資源（workspace 化）
docs/design/s2-workspace-ownership.md:262:| GET /api/voices | 系統音色＋cloned | public＋登入剝除 | 白名單（builtin）；cloned 過濾「本人所屬 workspace」（§2.3 索引） |
docs/design/s2-workspace-ownership.md:263:| POST /api/voices/clone | clone 音色 | login | `voice:clone` → 個人 workspace 記錄（索引） |
docs/design/s2-workspace-ownership.md:264:| GET /api/assets | 全系統素材彙整 | login | `read` 過濾：僅本人所屬 workspace 專案的 media |
docs/design/s2-workspace-ownership.md:270:| GET /api/projects | `list`（本人 workspace 集合過濾） | login |
docs/design/s2-workspace-ownership.md:271:| POST /api/projects | `create`（→ 個人 workspace；或 body 指定自己是 editor 的 team） | login |
docs/design/s2-workspace-ownership.md:287:| POST …/workbench/<sid>/to-project(/preview) | `write`（新專案→個人 workspace；跨專案複製目標須 `write`） | login |
docs/design/s2-workspace-ownership.md:289:| GET /media/<pid>/<name> | `read`（依專案 workspace） | login-only（僅登入門檻） |
docs/design/s2-workspace-ownership.md:292:> 未來新增路由：忘記 `@requires` → 啟動即錯（D16a）；無矩陣測試資料 → 測試失敗（D16c）。
docs/audit/2026-11-30_s1_codex_verdict.md:2:放行目前工作樹的 S1 修補：B4 已消除二次查詢，實測 session 解析失敗仍回 200、cloned=[] 且僅解析一次；3 項 Python 定向回歸、2 項 JS 測試及 JS 語法檢查通過，但未重跑隔離 DB 全庫測試，封存 s1.diff 亦尚未同步最新修復。S2 設計：a 採納，須比較三欄而非僅 workspace；b 採納，使用同目錄唯一 tmp＋os.replace；c 補充，原子替換不防併發覆蓋，須與所有寫入者共用同步機制，在鎖內重讀最新資料並僅合併三欄；d 採納，失敗僅記錄、不影響回應，而 R8 若維持 GET 純讀，應改由明確 POST 記錄開啟事件。R3 可自洽，但須驗證指定 session／conversation 仍存在、canvas 有實質內容而非佔位節點，失效時純讀下探後續規則、不自動清除欄位，並補上併發、寫入失敗及刪除後回退測試。
docs/audit/2026-11-30_s1_codex_verdict.md:3:放行目前工作樹的 S1 修補：B4 已消除二次查詢，實測 session 解析失敗仍回 200、cloned=[] 且僅解析一次；3 項 Python 定向回歸、2 項 JS 測試及 JS 語法檢查通過，但未重跑隔離 DB 全庫測試，封存 s1.diff 亦尚未同步最新修復。S2 設計：a 採納，須比較三欄而非僅 workspace；b 採納，使用同目錄唯一 tmp＋os.replace；c 補充，原子替換不防併發覆蓋，須與所有寫入者共用同步機制，在鎖內重讀最新資料並僅合併三欄；d 採納，失敗僅記錄、不影響回應，而 R8 若維持 GET 純讀，應改由明確 POST 記錄開啟事件。R3 可自洽，但須驗證指定 session／conversation 仍存在、canvas 有實質內容而非佔位節點，失效時純讀下探後續規則、不自動清除欄位，並補上併發、寫入失敗及刪除後回退測試。
docs/audit/2026-11-29_canvas_adopt_B1_C1a_review.md:44:5cc8b7a feat(studio): 專案總覽＋工作區重構、新專案 Modal、深連結
rg: reach_video/server.py: No such file or directory (os error 2)
app.py:416:def api_voices():
app.py:432:def api_voice_clone():
app.py:440:        res = voices.clone(data, f.filename or "voice.mp3", str(request.form.get("voice_id") or "").strip(),
app.py:448:def api_project_voices(pid: str):
app.py:457:def api_project_voices_put(pid: str):
app.py:474:def api_project_voice_preview(pid: str):
app.py:492:{"roles":[{"id":"英文小寫id","name":"中文角色名","desc":"年齡性別個性","voice_id":"從音色清單挑","speed":1.0,"emotion":"","reason":"為何選這個音色"}],
app.py:496:2. voice_id 只能從【音色清單】中挑；標記「鎖定」的角色維持原音色不要改。
app.py:531:            f"【鎖定角色】{json.dumps([{k: r[k] for k in ('id', 'name', 'voice_id')} for r in locked], ensure_ascii=False)}\n\n"
app.py:549:        if r["voice_id"] not in valid_ids and cat["source"] == "api":
app.py:550:            r["voice_id"] = (old or {}).get("voice_id") or voices.DEFAULT_ROLE["voice_id"]
app.py:1440:             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
app.py:1454:    key = json.dumps([provider, model, text, role.get("voice_id"), role.get("speed"), role.get("pitch"),
app.py:1459:        path.write_bytes(providers.tts(provider, model, text, role.get("voice_id") or "male-qn-qingse",
reach_video/store.py:38:def project_lock(pid: str) -> Iterator[None]:
reach_video/store.py:114:def save_project(plan: dict) -> dict:
reach_video/store.py:121:def load_project(pid: str) -> dict:
reach_video/store.py:173:def save_job(job: dict) -> dict:
reach_video/store.py:178:def load_job(jid: str) -> dict:
reach_video/iam/__main__.py:18:    u = sub.add_parser("unlock", help="解除帳號鎖定；加 --reset-password 一併重設密碼（救援用，僅主機存取）")
reach_video/iam/__main__.py:20:    u.add_argument("--reset-password", action="store_true")
reach_video/iam/__main__.py:27:            pw = getpass.getpass("新密碼：") if args.reset_password else ""
reach_video/iam/http.py:318:@bp.post("/api/admin/users/<int:uid>/reset")
reach_video/iam/http.py:319:def admin_reset(uid: int):
reach_video/iam/http.py:320:    return _need_admin() or (jsonify(service.create_reset(g.user, uid, _ip())), 201)
reach_video/iam/db.py:41:        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
reach_video/iam/db.py:42:        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
reach_video/iam/db.py:47:            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
reach_video/iam/migrations/001_init.sql:36:    purpose     TEXT NOT NULL CHECK (purpose IN ('invite', 'reset')),
reach_video/iam/service.py:169:            cur.execute("DELETE FROM invitations WHERE user_id = %s AND purpose = 'reset' AND used_at IS NULL", (user_id,))
reach_video/iam/service.py:294:    # 密碼已更新：其餘未使用的 reset token 一併失效，避免舊 token 再次接管帳號
reach_video/iam/service.py:295:    cur.execute("UPDATE invitations SET used_at = now() WHERE user_id = %s AND purpose = 'reset' AND used_at IS NULL", (user_id,))
reach_video/iam/service.py:298:# ------------------------------------------------------------------ invitations / reset
reach_video/iam/service.py:318:def create_reset(actor: dict, user_id: int, ip: str = "") -> dict:
reach_video/iam/service.py:328:            "INSERT INTO invitations (purpose, token_hash, email, user_id, created_by, expires_at) VALUES ('reset', %s, %s, %s, %s, %s)",
reach_video/iam/service.py:331:        audit(cur, "reset_create", actor["id"], target["email"], ip)
reach_video/iam/service.py:336:    """invite → 建立帳號；reset → 設定新密碼。Token 單次使用且有期限。"""
reach_video/iam/service.py:380:        audit(cur, "cli_unlock", None, email, "", {"password_reset": bool(new_password)})
     1	# Smart Project Router — 唯讀分析與設計
     2	
     3	- 日期：2026-11-29
     4	- 範圍：REACH-AI-Video-Studio 的 Project Hub 入口路由（Studio／Workbench／Director／Canvas 四工作區）
     5	- 狀態：**唯讀設計，暫不實作**。待 Security P0（S1→S2→S3）驗收完成後再安排。
     6	- 硬約束：不改 IAM S1/S2、ACL、CSRF/RBAC、其他 WIP；不建立假 Shot；不覆寫既有 Canvas；不刪改真實專案資料。
     7	
     8	## 0. 現況問題（證據）
     9	
    10	1. 入口一律硬編碼 `/studio?pid=…`：
    11	   - `static/home.js:33`（hero 建立成功）、`static/home.js:53`（recent 卡片）
    12	   - `static/studio.js:176`（`openProject` pushState）、`static/studio.js:71/113`（卡片點擊 → `openProject`）
    13	   - 於是 Skill 專案、Director 專案也被送進傳統 Studio，而不是其真正的資料所在。
    14	2. `list_projects()`（`reach_video/store.py:136-164`）的摘要**只看頂層 `shots`**：
    15	   - `cover` = 頂層 shots 第一張 `image`，否則 cast sheet；
    16	   - `shots/images/videos/cover_video` 全數由頂層 shots 計。
    17	   - Skill 專案的真正分鏡在 `workbench.sessions[*].shots`，畫布成果在 `canvas.nodes[*].output`；頂層 shots 為空 → 首頁顯示「0 鏡、0 圖、0 片」、封面失真、進度 0/N。
    18	3. `pipeline.make_plan()`（`reach_video/pipeline.py:40`）產生的傳統一句話專案**沒有** `creation_source`／`primary_workspace`／`last_workspace` 欄位。
    19	4. Workbench→Project 建立的新專案已設 `stage="storyboard"`、`script.source="workbench"`（`app.py:3091-3092`），是可用的相容信號，但目前沒被路由利用。
    20	
    21	## 1. 資料契約（統一摘要 Summary Contract）
    22	
    23	`GET /api/projects` 每個專案回傳下列欄位。**加欄位、不改語意、不 mutate 專案檔**（R7／R8）。
    24	
    25	| 欄位 | 型別 | 來源與規則 |
    26	|---|---|---|
    27	| `id` | str | `plan.id` |
    28	| `title` | str | `plan.title` |
    29	| `style` | str | `plan.style` |
    30	| `ratio` | str | `plan.ratio` |
    31	| `duration_seconds` | num | `plan.duration_seconds` |
    32	| `created_at` | str | `plan.created_at` |
    33	| `updated_at` | str | 檔 mtime（保留現狀） |
    34	| `stage` | str | `plan.stage`（既存） |
    35	| `creation_source` | enum | `plan.creation_source`；缺則相容推斷（見 §2） |
    36	| `primary_workspace` | enum | `plan.primary_workspace`；缺則相容推斷 |
    37	| `last_workspace` | enum | `plan.last_workspace`（內容仍有效才採納，見 §2）；缺則推斷 |
    38	| `last_session_id` | str? | 最新 workbench session（by `updated`） |
    39	| `last_conversation_id` | str? | `director.active_conversation_id`，否則最新 conversation（by `updated_at`） |
    40	| `shots` | int | **統一鏡數**：若存在含分鏡的 workbench session，取最新該 session 的 `len(shots)`；否則 `len(top-level shots)` |
    41	| `images` | int | 跨來源去重計數（檔名去重）：頂層 shots 有 `image` ＋ workbench shots 有 `image` ＋ canvas nodes 有影像輸出 |
    42	| `videos` | int | 同上，取 `video`／影片輸出 |
    43	| `cover` | str? | 優先序見下 |
    44	| `cover_video` | str? | 優先序見下 |
    45	| `progress` | obj | `{ "done": videos, "total": shots }`（與 `studio.js` 現行 `p.videos`/`p.shots` 語意一致） |
    46	| `wb` | int | 保留：workbench session 數 |
    47	
    48	**enum**：`workspace ∈ { studio, workbench, director, canvas }`；`creation_source ∈ { studio, workbench, director }`（來源 = 建立路徑）。
    49	
    50	**cover 優先序（只讀既有素材，不造假，R8）**：
    51	1. Canvas 最新帶輸出（`output.file`/影像）的 node；
    52	2. 最新 workbench session 的 shots 第一張 `image`（Skill 分鏡圖）；
    53	3. 頂層 shots 第一張 `image`（傳統 Studio）；
    54	4. cast sheet（既存 fallback）。
    55	
    56	**統一計數（images/videos）只做「讀取 + 檔名去重」**，不新增 Shot、不寫入 Canvas（R8）。同檔名跨來源只計一次。
    57	
    58	## 2. 路由決策表（Routing Decision Table）
    59	
    60	決策為**純讀、無副作用**；產出 `workspace`（目標工作區）與 `restore`（要恢復的 session／conversation id）。前置訊號：
    61	
    62	- `last_ws` = `plan.last_workspace` 且對應內容仍存在（session／conv／canvas 內容在）；
    63	- `has_skill` = 任一 workbench session `skill` 非空；
    64	- `has_canvas` = `canvas.nodes` 非空且至少一 node 有 `output` 或非空 `prompt`（`_default_canvas` 的佔位 N1 不算，見 R8）；
    65	- `has_top_shots` = 頂層 `shots` 非空；
    66	- `has_conv` = `director.conversations` 非空。
    67	
    68	| # | 條件（由上而下，先中先回） | 目標 `workspace` | `restore` | 對應需求 |
    69	|---|---|---|---|---|
    70	| 1 | `last_ws` 有效 | `last_ws` | workbench→`last_session_id`；director→`last_conversation_id`；其餘無 | R3 |
    71	| 2 | `creation_source=studio` 或 `has_top_shots`（傳統） | `studio` | — | R5 |
    72	| 3 | `has_skill` 且 **非** `has_canvas` | `workbench` | 最新 skill session | R4 劇本階段 |
    73	| 4 | `has_skill` 且 `has_canvas` | `canvas` | — | R4 製作階段 |
    74	| 5 | `creation_source=director` 或（`has_conv` 且無 top shots 且無 skill） | `director` | `last_conversation_id` | R1 |
    75	| 6 | `primary_workspace=canvas` | `canvas` | — | R1 |
    76	| 7 | 其他無法判定 | `studio` + 前端顯示「選擇工作區」提示 | — | R6 |
    77	
    78	**舊專案相容推斷（缺欄位時，`creation_source`／`primary_workspace` 由訊號推導，不寫回）**：
    79	- `has_skill` → `creation_source=workbench`、`primary_workspace=workbench`；
    80	- `has_top_shots`（且無 skill）→ `creation_source=studio`、`primary_workspace=studio`；
    81	- `has_conv`（且無 top shots、無 skill）→ `creation_source=director`、`primary_workspace=director`；
    82	- 全空 → `creation_source=unknown`、`primary_workspace=null`（落 #7，不猜）。
    83	
    84	**R6 保障**：推斷只產生「建議 workspace」，不寫入 JSON、不搬移資料；「無法判定」時落在 #7，由使用者手動選工作區，杜絕自動破壞。
    85	
    86	## 3. 最小修改清單（Minimal Change List）
    87	
    88	### 後端
    89	
    90	1. `reach_video/store.py`
    91	   - `list_projects()`：改用 §1 統一摘要；新增純函式 `_summary(plan, mtime)` 與 `_routing(plan) -> {workspace, restore}`（純讀、無副作用）。
    92	   - 不碰 `_migrate_plan`（或僅選擇性加 `creation_source` 惰性欄位，**本設計不要求寫入**）。
    93	
    94	2. `reach_video/pipeline.py`
    95	   - `make_plan()`：加入 `creation_source="studio"`、`primary_workspace="studio"`、`last_workspace="studio"`（R2，傳統入口）。
    96	
    97	3. `app.py`
    98	   - `api_wb_to_project`（約 3085 建新專案處）：`new["creation_source"]="workbench"`、`new["primary_workspace"]="canvas"`、`new["last_workspace"]="canvas"`（R2/R4，製作階段）。
    99	   - `api_wb_new_session`／`api_wb_chat`／`api_director_to_workbench`：寫 `last_workspace="workbench"`＋`last_session_id`（R3）。
   100	   - `api_director_get`／`POST`／`chat`：寫 `last_workspace="director"`＋`last_conversation_id`（R3）。
model = "gpt-6.1-sol"
model_reasoning_effort = "high"

























notify = ["/Users/sky/.codex/computer-use/Codex Computer Use.app/Contents/SharedSupport/SkyComputerUseClient.app/Contents/MacOS/SkyComputerUseClient", "turn-ended"]

[model_providers.custom]
name = "custom"
base_url = "http://127.0.0.1:15721/v1"
wire_api = "responses"
experimental_bearer_token = "PROXY_MANAGED"

[features]
goals = true
[projects."/Users/sky"]
trust_level = "trusted"

[projects."/Users/sky/.openclaw"]
trust_level = "trusted"

[projects."/Applications/Claude.app"]
trust_level = "trusted"

[projects."/Users/sky/huashu-design"]
trust_level = "trusted"

[projects."/Users/sky/REACH AI Music"]
trust_level = "trusted"

[projects."/Users/sky/Documents/Obsidian Vault"]
trust_level = "trusted"

[projects."/Users/sky/REACH-AI-BOX"]
trust_level = "trusted"

[projects."/Users/sky/REACH-AI-Motion-Studio"]
trust_level = "trusted"

[tui]
screen_reader_detection_done = true

[tui.model_availability_nux]
"gpt-5.5" = 1
"gpt-6.1-sol" = 4

[marketplaces.openai-bundled]
source_type = "local"
source = "/Users/sky/.codex/.tmp/bundled-marketplaces/openai-bundled"

[marketplaces.openai-primary-runtime]
source_type = "local"
source = "/Users/sky/.cache/codex-runtimes/codex-primary-runtime/plugins/openai-primary-runtime"

exec
/bin/zsh -lc "nl -ba reach_video/store.py | sed -n '1,210p'; nl -ba reach_video/iam/migrations/001_init.sql | sed -n '1,130p'; nl -ba reach_video/iam/migrations/002_hardening.sql 2>/dev/null; nl -ba reach_video/iam/db.py | sed -n '1,100p'; nl -ba reach_video/voices.py | sed -n '1,270p'; nl -ba app.py | sed -n '390,560p'" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 323ms:
     1	"""JSON 檔案儲存（專案、任務）。原子寫入，不覆寫他人專案目錄。"""
     2	
     3	from __future__ import annotations
     4	
     5	import contextlib
     6	import json
     7	import os
     8	import re
     9	import threading
    10	import uuid
    11	from datetime import datetime, timezone
    12	from pathlib import Path
    13	from typing import Any, Iterator
    14	
    15	from .config import JOBS, MEDIA, PROJECTS
    16	
    17	
    18	def _safe(pid: str) -> str:
    19	    if not re.fullmatch(r"[a-f0-9]{10}", pid or ""):
    20	        raise ValueError("invalid project id")
    21	    return pid
    22	
    23	
    24	def _atomic_write(path: Path, obj: Any) -> None:
    25	    tmp = path.with_suffix(path.suffix + ".tmp")
    26	    tmp.parent.mkdir(parents=True, exist_ok=True)
    27	    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    28	    os.replace(tmp, path)
    29	
    30	
    31	# per-project 寫入鎖：讓「rev 檢查 → mutate → save」落在同一原子操作範圍。
    32	# 用 RLock（可重入），load_project 的惰性遷移與 caller 的顯式持鎖可安全疊加。
    33	_LOCKS: dict[str, threading.RLock] = {}
    34	_LOCKS_GUARD = threading.Lock()
    35	
    36	
    37	@contextlib.contextmanager
    38	def project_lock(pid: str) -> Iterator[None]:
    39	    pid = _safe(pid)
    40	    with _LOCKS_GUARD:
    41	        lock = _LOCKS.setdefault(pid, threading.RLock())
    42	    with lock:
    43	        yield
    44	
    45	
    46	def _legacy_version(shot: dict, kind: str, file: str) -> dict:
    47	    """既有素材的穩定 legacy 版本紀錄：identity 確定性、metadata 留空不捏造 generation。"""
    48	    return {
    49	        "asset_version_id": f"av_legacy_{shot.get('shot_id', '')}",
    50	        "generation_id": "",  # 未知，不捏造
    51	        "asset_type": kind,
    52	        "shot_id": shot.get("shot_id"),
    53	        "file": file,
    54	        "source_node_id": None,
    55	        "source_job_id": None,
    56	        "source_asset_version_ids": [],
    57	        "provider": "",
    58	        "model": "",
    59	        "prompt": "",
    60	        "negative": "",
    61	        "params": {},
    62	        "created_at": "",
    63	        "adopted_at": None,
    64	        "adopted_by": None,
    65	    }
    66	
    67	
    68	def _migrate_plan(plan: dict) -> bool:
    69	    """加法式惰性升級：只補「缺的欄位」，不搬動/不刪任何既有資料。回傳是否變更。
    70	
    71	    本階段（B1＋C1a）針對工作台分鏡補 shot_id / video / audio / *_versions、
    72	    active_*_version_id（F09：active 唯一指標，保留 file 為相容 alias），以及既有 active
    73	    素材的 legacy 版本（F13：可穩定回復，不捏造 generation metadata）。"""
    74	    changed = False
    75	    if not isinstance(plan.get("rev"), int) or isinstance(plan.get("rev"), bool):
    76	        plan["rev"] = 0
    77	        changed = True
    78	    sessions = ((plan.get("workbench") or {}).get("sessions")) or {}
    79	    for ss in sessions.values():
    80	        if not isinstance(ss, dict):
    81	            continue
    82	        for shot in (ss.get("shots") or []):
    83	            if not isinstance(shot, dict):
    84	                continue
    85	            if not shot.get("shot_id"):
    86	                shot["shot_id"] = f"sh_{uuid.uuid4().hex[:12]}"
    87	                changed = True
    88	            for kind in ("image", "video", "audio"):
    89	                versions_key = f"{kind}_versions"
    90	                active_key = f"active_{kind}_version_id"
    91	                if kind in ("video", "audio") and kind not in shot:
    92	                    shot[kind] = None
    93	                    changed = True
    94	                if versions_key not in shot:
    95	                    shot[versions_key] = []
    96	                    changed = True
    97	                if not shot.get(active_key):
    98	                    file = shot.get(kind)
    99	                    if isinstance(file, str) and file and not shot.get(versions_key):
   100	                        # 既有 active 素材沒有版本紀錄 → 建立穩定 legacy 版本
   101	                        shot[versions_key] = [_legacy_version(shot, kind, file)]
   102	                        shot[active_key] = shot[versions_key][0]["asset_version_id"]
   103	                        changed = True
   104	                    elif shot.get(versions_key):
   105	                        # 有版本但沒 active 指標 → 由 file 對應；多筆同檔取最後（最新）
   106	                        matches = [v for v in shot[versions_key]
   107	                                   if isinstance(v, dict) and v.get("file") == file]
   108	                        if matches:
   109	                            shot[active_key] = matches[-1].get("asset_version_id")
   110	                            changed = True
   111	    return changed
   112	
   113	
   114	def save_project(plan: dict) -> dict:
   115	    pid = _safe(plan["id"])
   116	    plan["rev"] = int(plan.get("rev") or 0) + 1
   117	    _atomic_write(PROJECTS / f"{pid}.json", plan)
   118	    return plan
   119	
   120	
   121	def load_project(pid: str) -> dict:
   122	    path = PROJECTS / f"{_safe(pid)}.json"
   123	    if not path.is_file():
   124	        raise FileNotFoundError(pid)
   125	    plan = json.loads(path.read_text(encoding="utf-8"))
   126	    if _migrate_plan(plan):
   127	        # 需要遷移：在寫入鎖內重新讀取再遷移，避免並發遷移互相覆寫、shot_id 漂移。
   128	        with project_lock(plan.get("id") or pid):
   129	            fresh = json.loads(path.read_text(encoding="utf-8"))
   130	            if _migrate_plan(fresh):
   131	                _atomic_write(path, fresh)
   132	            return fresh
   133	    return plan
   134	
   135	
   136	def list_projects() -> list[dict]:
   137	    out = []
   138	    paths = sorted(PROJECTS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
   139	    for path in paths:
   140	        try:
   141	            plan = json.loads(path.read_text(encoding="utf-8"))
   142	        except (OSError, ValueError):
   143	            continue
   144	        shots = plan.get("shots") or []
   145	        cover = next((s["image"] for s in shots if s.get("image")), None) \
   146	            or next((c["sheet"] for c in plan.get("cast") or [] if c.get("sheet")), None)
   147	        out.append(
   148	            {
   149	                "id": plan.get("id"),
   150	                "title": plan.get("title"),
   151	                "style": plan.get("style"),
   152	                "ratio": plan.get("ratio"),
   153	                "duration_seconds": plan.get("duration_seconds"),
   154	                "created_at": plan.get("created_at"),
   155	                "updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
   156	                "shots": len(shots),
   157	                "wb": len(((plan.get("workbench") or {}).get("sessions")) or {}),
   158	                "images": sum(1 for s in shots if s.get("image")),
   159	                "videos": sum(1 for s in shots if s.get("video")),
   160	                "cover": cover,
   161	                "cover_video": next((s["video"] for s in shots if s.get("video")), None),
   162	            }
   163	        )
   164	    return out
   165	
   166	
   167	def media_dir(pid: str) -> Path:
   168	    d = MEDIA / _safe(pid)
   169	    d.mkdir(parents=True, exist_ok=True)
   170	    return d
   171	
   172	
   173	def save_job(job: dict) -> dict:
   174	    _atomic_write(JOBS / f"{job['id']}.json", job)
   175	    return job
   176	
   177	
   178	def load_job(jid: str) -> dict:
   179	    if not re.fullmatch(r"[a-f0-9]{12}", jid or ""):
   180	        raise ValueError("invalid job id")
   181	    path = JOBS / f"{jid}.json"
   182	    if not path.is_file():
   183	        raise FileNotFoundError(jid)
   184	    return json.loads(path.read_text(encoding="utf-8"))
   185	
   186	
   187	def list_jobs() -> list[dict]:
   188	    out = []
   189	    for path in sorted(JOBS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
   190	        try:
   191	            out.append(json.loads(path.read_text(encoding="utf-8")))
   192	        except (OSError, ValueError):
   193	            continue
   194	    return out
     1	-- IAM Phase 1：本地帳號、Session、邀請/重設、稽核。
     2	CREATE TABLE users (
     3	    id            BIGSERIAL PRIMARY KEY,
     4	    email         TEXT NOT NULL,
     5	    display_name  TEXT NOT NULL DEFAULT '',
     6	    system_role   TEXT NOT NULL DEFAULT 'member'
     7	                  CHECK (system_role IN ('owner', 'admin', 'member', 'service')),
     8	    status        TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
     9	    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    10	    CONSTRAINT users_email_lower CHECK (email = lower(email))
    11	);
    12	CREATE UNIQUE INDEX users_email_key ON users (email);
    13	
    14	CREATE TABLE password_credentials (
    15	    user_id       BIGINT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    16	    password_hash TEXT NOT NULL,
    17	    failed_count  INTEGER NOT NULL DEFAULT 0,
    18	    locked_until  TIMESTAMPTZ,
    19	    changed_at    TIMESTAMPTZ NOT NULL DEFAULT now()
    20	);
    21	
    22	CREATE TABLE sessions (
    23	    id          BIGSERIAL PRIMARY KEY,
    24	    token_hash  TEXT NOT NULL UNIQUE,
    25	    user_id     BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    26	    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    27	    expires_at  TIMESTAMPTZ NOT NULL,
    28	    user_agent  TEXT NOT NULL DEFAULT '',
    29	    ip          TEXT NOT NULL DEFAULT ''
    30	);
    31	CREATE INDEX sessions_user_idx ON sessions (user_id);
    32	
    33	-- 邀請（新帳號）與密碼重設（既有帳號）共用：一次性、有期限、只存 hash
    34	CREATE TABLE invitations (
    35	    id          BIGSERIAL PRIMARY KEY,
    36	    purpose     TEXT NOT NULL CHECK (purpose IN ('invite', 'reset')),
    37	    token_hash  TEXT NOT NULL UNIQUE,
    38	    email       TEXT NOT NULL,
    39	    system_role TEXT NOT NULL DEFAULT 'member' CHECK (system_role IN ('admin', 'member')),
    40	    user_id     BIGINT REFERENCES users (id) ON DELETE CASCADE,
    41	    created_by  BIGINT REFERENCES users (id) ON DELETE SET NULL,
    42	    expires_at  TIMESTAMPTZ NOT NULL,
    43	    used_at     TIMESTAMPTZ,
    44	    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    45	);
    46	
    47	CREATE TABLE audit_logs (
    48	    id         BIGSERIAL PRIMARY KEY,
    49	    at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    50	    actor_id   BIGINT REFERENCES users (id) ON DELETE SET NULL,
    51	    action     TEXT NOT NULL,
    52	    target     TEXT NOT NULL DEFAULT '',
    53	    ip         TEXT NOT NULL DEFAULT '',
    54	    detail     JSONB NOT NULL DEFAULT '{}'
    55	);
    56	CREATE INDEX audit_logs_at_idx ON audit_logs (at DESC);
     1	"""PostgreSQL 連線與 migration（每次呼叫短連線；單機規模足夠，無連線池相依）。"""
     2	from __future__ import annotations
     3	
     4	import os
     5	from contextlib import contextmanager
     6	from pathlib import Path
     7	
     8	import psycopg
     9	from psycopg.rows import dict_row
    10	
    11	MIGRATIONS = Path(__file__).parent / "migrations"
    12	
    13	
    14	class DbNotConfigured(RuntimeError):
    15	    pass
    16	
    17	
    18	def url() -> str:
    19	    value = os.environ.get("DATABASE_URL", "").strip()
    20	    if not value:
    21	        raise DbNotConfigured("DATABASE_URL 未設定")
    22	    return value
    23	
    24	
    25	def configured() -> bool:
    26	    return bool(os.environ.get("DATABASE_URL", "").strip())
    27	
    28	
    29	@contextmanager
    30	def tx():
    31	    """交易：正常結束 commit，例外 rollback。"""
    32	    with psycopg.connect(url(), row_factory=dict_row) as conn:
    33	        with conn.cursor() as cur:
    34	            yield cur
    35	
    36	
    37	def migrate() -> list[str]:
    38	    """依檔名順序套用尚未執行的 migration，回傳本次套用清單。"""
    39	    applied: list[str] = []
    40	    with psycopg.connect(url(), row_factory=dict_row) as conn:
    41	        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
    42	        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
    43	        for path in sorted(MIGRATIONS.glob("*.sql")):
    44	            if path.name in done:
    45	                continue
    46	            conn.execute(path.read_text(encoding="utf-8"))
    47	            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
    48	            applied.append(path.name)
    49	    return applied
     1	"""聲音：MiniMax 內建音色目錄、聲音克隆、專案角色聲音表。"""
     2	
     3	from __future__ import annotations
     4	
     5	import re
     6	import time
     7	
     8	import requests
     9	
    10	from .config import PROVIDERS, key_for
    11	
    12	# 取不到 /get_voice 時的備用清單（MiniMax 常用系統音色）
    13	FALLBACK = [
    14	    ("male-qn-qingse", "青澀青年"), ("male-qn-jingying", "精英青年"), ("male-qn-badao", "霸道青年"),
    15	    ("male-qn-daxuesheng", "青年大學生"), ("female-shaonv", "少女"), ("female-yujie", "御姐"),
    16	    ("female-chengshu", "成熟女性"), ("female-tianmei", "甜美女性"), ("presenter_male", "男性主持人"),
    17	    ("presenter_female", "女性主持人"), ("audiobook_male_1", "男性有聲書 1"), ("audiobook_male_2", "男性有聲書 2"),
    18	    ("audiobook_female_1", "女性有聲書 1"), ("audiobook_female_2", "女性有聲書 2"),
    19	    ("clever_boy", "聰明男童"), ("cute_boy", "可愛男童"), ("lovely_girl", "萌萌女童"), ("cartoon_pig", "卡通豬小琪"),
    20	]
    21	EMOTIONS = ["", "neutral", "happy", "sad", "angry", "fearful", "disgusted", "surprised"]
    22	_CACHE: dict = {"at": 0.0, "data": None}
    23	VOICE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{7,255}$")
    24	
    25	
    26	class VoiceError(RuntimeError):
    27	    pass
    28	
    29	
    30	def _base() -> str:
    31	    return PROVIDERS["minimax"]["base_url"].rstrip("/")
    32	
    33	
    34	def _auth() -> dict:
    35	    key = key_for("minimax")
    36	    if not key:
    37	        raise VoiceError("MiniMax API key 未設定")
    38	    return {"Authorization": f"Bearer {key}"}
    39	
    40	
    41	def _ok(body: dict) -> dict:
    42	    base = body.get("base_resp") or {}
    43	    if base.get("status_code") not in (0, None):
    44	        raise VoiceError(f"{base.get('status_msg') or '失敗'}（{base.get('status_code')}）")
    45	    return body
    46	
    47	
    48	def catalog(refresh: bool = False) -> dict:
    49	    """{builtin:[{id,name,desc}], cloned:[{id,name,desc}], source:'api'|'fallback'}"""
    50	    if not refresh and _CACHE["data"] and time.time() - _CACHE["at"] < 3600:
    51	        return _CACHE["data"]
    52	    data = {"builtin": [{"id": i, "name": n, "desc": ""} for i, n in FALLBACK], "cloned": [], "source": "fallback"}
    53	    try:
    54	        r = requests.post(_base() + "/get_voice", headers=_auth() | {"Content-Type": "application/json"},
    55	                          json={"voice_type": "all"}, timeout=20)
    56	        body = _ok(r.json())
    57	        sys_v = body.get("system_voice") or []
    58	        if sys_v:
    59	            data["builtin"] = [{"id": v.get("voice_id"), "name": v.get("voice_name") or v.get("voice_id"),
    60	                                "desc": "、".join(v.get("description") or []) if isinstance(v.get("description"), list)
    61	                                else str(v.get("description") or "")} for v in sys_v if v.get("voice_id")]
    62	        data["cloned"] = [{"id": v.get("voice_id"), "name": v.get("voice_id"),
    63	                           "desc": "、".join(v.get("description") or []) if isinstance(v.get("description"), list)
    64	                           else str(v.get("description") or "")}
    65	                          for v in (body.get("voice_cloning") or []) + (body.get("voice_generation") or []) if v.get("voice_id")]
    66	        data["source"] = "api"
    67	    except (requests.RequestException, ValueError, VoiceError) as exc:
    68	        data["error"] = str(exc)[:200]
    69	    _CACHE.update(at=time.time(), data=data)
    70	    return data
    71	
    72	
    73	def clone(data: bytes, filename: str, voice_id: str, preview_text: str = "", model: str = "speech-2.5-hd-preview") -> dict:
    74	    """上傳音檔 → 建立克隆音色。MiniMax：音檔 10 秒～5 分鐘、mp3/m4a/wav；首次使用該音色時計費。"""
    75	    if not VOICE_ID.fullmatch(voice_id or ""):
    76	        raise VoiceError("音色 ID 需英文字母開頭、至少 8 碼，只能含英數、- 或 _")
    77	    try:
    78	        up = requests.post(_base() + "/files/upload", headers=_auth(), data={"purpose": "voice_clone"},
    79	                           files={"file": (filename, data)}, timeout=120)
    80	        body = _ok(up.json())
    81	        fid = (body.get("file") or {}).get("file_id")
    82	        if not fid:
    83	            raise VoiceError(f"上傳失敗：{str(body)[:160]}")
    84	        payload = {"file_id": fid, "voice_id": voice_id, "need_noise_reduction": True, "need_volume_normalization": True}
    85	        if preview_text:
    86	            payload |= {"text": preview_text[:300], "model": model}
    87	        r = requests.post(_base() + "/voice_clone", headers=_auth() | {"Content-Type": "application/json"},
    88	                          json=payload, timeout=180)
    89	        res = _ok(r.json())
    90	    except requests.RequestException as exc:
    91	        raise VoiceError(f"連線失敗：{exc.__class__.__name__}") from exc
    92	    except ValueError as exc:
    93	        raise VoiceError("回應不是 JSON") from exc
    94	    _CACHE["at"] = 0  # 讓目錄重新整理
    95	    return {"voice_id": voice_id, "demo_audio": res.get("demo_audio") or "", "input_sensitive": res.get("input_sensitive")}
    96	
    97	
    98	# ---------------------------------------------------------------- 專案角色聲音表
    99	DEFAULT_ROLE = {"voice_id": "male-qn-qingse", "speed": 1.0, "pitch": 0, "vol": 1.0, "emotion": "", "locked": False}
   100	
   101	
   102	def clean_role(r: dict) -> dict | None:
   103	    rid = re.sub(r"[^\w-]", "", str(r.get("id") or ""))[:40]
   104	    if not rid:
   105	        return None
   106	
   107	    def num(k, lo, hi, d):
   108	        try:
   109	            return max(lo, min(hi, float(r.get(k, d))))
   110	        except (TypeError, ValueError):
   111	            return d
   112	    vid = str(r.get("voice_id") or DEFAULT_ROLE["voice_id"])[:120]
   113	    return {"id": rid, "name": str(r.get("name") or rid)[:40], "desc": str(r.get("desc") or "")[:200],
   114	            "voice_id": vid, "speed": num("speed", 0.5, 2.0, 1.0), "pitch": int(num("pitch", -12, 12, 0)),
   115	            "vol": num("vol", 0.1, 3.0, 1.0),
   116	            "emotion": r.get("emotion") if r.get("emotion") in EMOTIONS else "",
   117	            "locked": bool(r.get("locked")), "reason": str(r.get("reason") or "")[:200]}
   118	
   119	
   120	def roles(plan: dict) -> list[dict]:
   121	    cast = (plan.get("voices") or {}).get("roles")
   122	    if cast:
   123	        return cast
   124	    return [clean_role({"id": "narrator", "name": "旁白", "desc": "畫外音／口白", "voice_id": "presenter_male"})]
   125	
   126	
   127	def role_map(plan: dict) -> dict:
   128	    return {r["id"]: r for r in roles(plan)}
   390	@app.post("/api/comfy/workflows")
   391	def api_comfy_import():
   392	    """上傳 ComfyUI「Export (API)」JSON → workflows/comfyui/<id>.json。"""
   393	    import importlib.util
   394	
   395	    f = request.files.get("file")
   396	    wid = re.sub(r"[^\w.\-]", "-", (request.form.get("id") or "").strip())[:60]
   397	    kind = request.form.get("kind", "image")
   398	    if not f or not wid or kind not in ("image", "video"):
   399	        return jsonify(error="需要 file、id、kind(image|video)"), 400
   400	    try:
   401	        graph = json.loads(f.read().decode("utf-8"))
   402	        spec_mod = importlib.util.spec_from_file_location("comfy_import", Path(__file__).parent / "scripts" / "comfy_import.py")
   403	        mod = importlib.util.module_from_spec(spec_mod)
   404	        spec_mod.loader.exec_module(mod)
   405	        spec, log = mod.build_spec(graph, wid, kind, request.form.get("note", ""))
   406	    except (ValueError, UnicodeDecodeError) as exc:
   407	        return jsonify(error=str(exc)[:300]), 400
   408	    out = Path(__file__).parent / "workflows" / "comfyui" / f"{wid}.json"
   409	    out.parent.mkdir(parents=True, exist_ok=True)
   410	    out.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
   411	    return jsonify(ok=True, id=wid, log=log)
   412	
   413	
   414	# --------------------------------------------------------------------- voices
   415	@app.get("/api/voices")
   416	def api_voices():
   417	    data = voices.catalog(refresh=request.args.get("refresh") == "1")
   418	    # 公開端點不洩漏私人克隆音色：僅「已登入者」可見 cloned。fail-closed——DB 未設定或登入態無法驗證時一律剝除。
   419	    # 登入態沿用 gate 已解析的 g.user（gate 內已 try-catch），不得在此二次查詢：
   420	    # PG 暫時不可用時二次查詢會拋例外使公開端點 500（Codex R2 複審 blocker B4）。
   421	    if not getattr(g, "user", None):
   422	        data = {**data, "cloned": []}
   423	    resp = jsonify(**data, emotions=voices.EMOTIONS)
   424	    # 快取隔離：登入者回應含 cloned，若上游代理/CDN 依 URL 快取 GET，匿名請求可能直接命中該回應而繞過剝除。
   425	    # no-store 禁止共用快取；Vary: Cookie 讓快取層依身分分桶。
   426	    resp.headers["Cache-Control"] = "private, no-store"
   427	    resp.headers["Vary"] = "Cookie"
   428	    return resp
   429	
   430	
   431	@app.post("/api/voices/clone")
   432	def api_voice_clone():
   433	    f = request.files.get("file")
   434	    if not f:
   435	        return jsonify(error="請選擇音檔（10 秒～5 分鐘，mp3/m4a/wav）"), 400
   436	    data = f.read()
   437	    if len(data) > 20 * 1024 * 1024:
   438	        return jsonify(error="音檔超過 20MB"), 400
   439	    try:
   440	        res = voices.clone(data, f.filename or "voice.mp3", str(request.form.get("voice_id") or "").strip(),
   441	                           str(request.form.get("preview_text") or ""))
   442	    except voices.VoiceError as exc:
   443	        return jsonify(error=str(exc)), 400
   444	    return jsonify(ok=True, **res)
   445	
   446	
   447	@app.get("/api/projects/<pid>/voices")
   448	def api_project_voices(pid: str):
   449	    try:
   450	        plan = load_project(pid)
   451	    except (FileNotFoundError, ValueError):
   452	        return jsonify(error="找不到專案"), 404
   453	    return jsonify(roles=voices.roles(plan))
   454	
   455	
   456	@app.put("/api/projects/<pid>/voices")
   457	def api_project_voices_put(pid: str):
   458	    body = request.get_json(silent=True) or {}
   459	    try:
   460	        plan = load_project(pid)
   461	    except (FileNotFoundError, ValueError):
   462	        return jsonify(error="找不到專案"), 404
   463	    roles = [r for r in (voices.clean_role(x) for x in (body.get("roles") or [])[:30] if isinstance(x, dict)) if r]
   464	    seen, uniq = set(), []
   465	    for r in roles:
   466	        if r["id"] not in seen:
   467	            seen.add(r["id"]); uniq.append(r)
   468	    plan["voices"] = {"roles": uniq}
   469	    save_project(plan)
   470	    return jsonify(roles=uniq)
   471	
   472	
   473	@app.post("/api/projects/<pid>/voices/preview")
   474	def api_project_voice_preview(pid: str):
   475	    body = request.get_json(silent=True) or {}
   476	    try:
   477	        plan = load_project(pid)
   478	    except (FileNotFoundError, ValueError):
   479	        return jsonify(error="找不到專案"), 404
   480	    role = voices.clean_role(body.get("role") or {}) or voices.clean_role({"id": "narrator"})
   481	    text = str(body.get("text") or "").strip()[:200] or f"你好，我是{role['name']}。這是我在這部片裡的聲音。"
   482	    prov, model = resolve("tts", plan)
   483	    try:
   484	        name = _tts_cached(pid, prov, model, text, role)
   485	    except ProviderError as exc:
   486	        return jsonify(error=str(exc)[:300]), 502
   487	    return jsonify(url=f"/media/{pid}/{name}")
   488	
   489	
   490	AUDIO_PLAN_PROMPT = """你是影片的聲音導演。依劇本與每段畫面，決定「角色聲音表」與「每段台詞／口白」。
   491	只輸出 JSON（不要其他文字）：
   492	{"roles":[{"id":"英文小寫id","name":"中文角色名","desc":"年齡性別個性","voice_id":"從音色清單挑","speed":1.0,"emotion":"","reason":"為何選這個音色"}],
   493	 "clips":[{"node_id":"N3","orig":"keep|duck|mute","lines":[{"role":"角色id","text":"台詞"}]}]}
   494	規則：
   495	1. 一定要有 id 為 narrator 的旁白角色；主角、配角各一個 id。同一角色整部片只用一個音色，音色需符合年齡、性別、個性。
   496	2. voice_id 只能從【音色清單】中挑；標記「鎖定」的角色維持原音色不要改。
   497	3. 台詞要符合劇本與該段畫面，中文約每秒 4 字，總長不可超過該段秒數減 0.5 秒；不需要台詞的段落 lines 給空陣列。
   498	4. 有台詞或口白的段落 orig 用 duck（原聲壓低）；畫面原聲是重點（環境音、音樂）時用 keep；原聲雜亂時用 mute。
   499	5. emotion 只能是：""、neutral、happy、sad、angry、fearful、disgusted、surprised。"""
   500	
   501	
   502	@app.post("/api/projects/<pid>/canvas/<nid>/audio-plan")
   503	def api_audio_plan(pid: str, nid: str):
   504	    """AI 依劇本＋場景：配角色音色、寫每段台詞／口白，寫回專案聲音表與合成節點。"""
   505	    try:
   506	        plan = load_project(pid)
   507	    except (FileNotFoundError, ValueError):
   508	        return jsonify(error="找不到專案"), 404
   509	    canvas = plan.get("canvas") or {}
   510	    node = next((n for n in canvas.get("nodes") or [] if n["id"] == nid and n["kind"] == "compose"), None)
   511	    if not node:
   512	        return jsonify(error="找不到合成節點"), 404
   513	    clips = _compose_clips(canvas, node)
   514	    if not clips:
   515	        return jsonify(error="請先把影片節點連到合成節點"), 400
   516	    seg = []
   517	    for c in clips:
   518	        n = c["node"]
   519	        f = (n.get("output") or {}).get("file") or ""
   520	        dur = _ffprobe(media_dir(pid) / f)[0] if f and (media_dir(pid) / f).is_file() else float((n.get("params") or {}).get("duration") or 5)
   521	        dur = max(0.5, dur - c["cut_in"] - c["cut_out"])
   522	        seg.append({"node_id": n["id"], "title": n.get("title"), "seconds": round(dur, 1), "畫面": (n.get("prompt") or "")[:600]})
   523	    sessions = ((plan.get("workbench") or {}).get("sessions") or {}).values()
   524	    script = next((x.get("script") for x in sessions if x.get("script")), "") or json.dumps(plan.get("script") or {}, ensure_ascii=False)
   525	    cat = voices.catalog()
   526	    vlist = "\n".join(f"- {v['id']}：{v['name']} {v['desc']}"[:120] for v in cat["builtin"][:80])
   527	    vlist += "".join(f"\n- {v['id']}：（克隆音色）{v['desc']}"[:120] for v in cat["cloned"][:30])
   528	    current = voices.roles(plan)
   529	    locked = [r for r in current if r.get("locked")]
   530	    user = (f"【劇本】\n{script[:8000]}\n\n【專案】{plan.get('title')}；角色設定：{json.dumps(plan.get('cast') or [], ensure_ascii=False)[:1500]}\n\n"
   531	            f"【鎖定角色】{json.dumps([{k: r[k] for k in ('id', 'name', 'voice_id')} for r in locked], ensure_ascii=False)}\n\n"
   532	            f"【音色清單】\n{vlist}\n\n【段落】\n{json.dumps(seg, ensure_ascii=False)}")
   533	    prov, model = resolve("script", plan)
   534	    try:
   535	        raw = providers.chat(prov, model, [{"role": "system", "content": AUDIO_PLAN_PROMPT}, {"role": "user", "content": user}],
   536	                             max_tokens=3000, timeout=180)
   537	    except ProviderError as exc:
   538	        return jsonify(error=str(exc)[:300]), 502
   539	    data = _wb_json(raw) or {}
   540	    valid_ids = {v["id"] for v in cat["builtin"] + cat["cloned"]}
   541	    roles = {r["id"]: r for r in current}
   542	    for x in data.get("roles") or []:
   543	        r = voices.clean_role(x if isinstance(x, dict) else {})
   544	        if not r:
   545	            continue
   546	        old = roles.get(r["id"])
   547	        if old and old.get("locked"):
   548	            continue
   549	        if r["voice_id"] not in valid_ids and cat["source"] == "api":
   550	            r["voice_id"] = (old or {}).get("voice_id") or voices.DEFAULT_ROLE["voice_id"]
   551	        roles[r["id"]] = r
   552	    if "narrator" not in roles:
   553	        roles["narrator"] = voices.roles({})[0]
   554	    plan["voices"] = {"roles": list(roles.values())}
   555	    by_node = {x.get("node_id"): x for x in data.get("clips") or [] if isinstance(x, dict)}
   556	    pc = node.setdefault("params", {}).setdefault("clips", [])
   557	    for c in clips:
   558	        x = by_node.get(c["node"]["id"]) or {}
   559	        ent = next((e for e in pc if e["id"] == c["node"]["id"]), None)
   560	        if ent is None:

exec
/bin/zsh -lc "rg -n '"'^@app|def api_job|job'"\\[|job.get|save_job\\(|save_project\\(|make_plan\\(' app.py reach_video/pipeline.py | head -220; ls reach_video/iam/migrations; nl -ba reach_video/iam/http.py | sed -n '1,245p'; nl -ba reach_video/iam/service.py | sed -n '310,370p'; rg -n 'save_job\\(|\"project_id\"|\"pid\"|created_by' reach_video --glob '*.py' | head -160; ls codex-audits; ls .claude" in /Users/sky/REACH-AI-Video-Studio
 succeeded in 344ms:
reach_video/pipeline.py:40:def make_plan(
app.py:50:@app.context_processor
app.py:68:@app.get("/download/blender")
app.py:79:@app.get("/download/skill/<slug>")
app.py:98:@app.get("/")
app.py:103:@app.get("/studio")
app.py:108:@app.get("/assets")
app.py:113:@app.get("/canvas")
app.py:118:@app.get("/workbench")
app.py:123:@app.get("/director")
app.py:128:@app.get("/plugins")
app.py:133:@app.get("/plugins/blender")
app.py:138:@app.get("/plugins/each-cli")
app.py:144:@app.get("/plugin")
app.py:155:@app.get("/libtv")
app.py:160:@app.get("/api-page")
app.py:165:@app.get("/docs/")
app.py:166:@app.get("/docs")
app.py:171:@app.get("/skills/")
app.py:172:@app.get("/skills")
app.py:196:@app.get("/api/skills")
app.py:244:@app.get("/api/skills/<slug>")
app.py:265:@app.get("/api/skills/<slug>/<name>")
app.py:289:@app.get("/api/skills/<slug>/cover")
app.py:302:@app.get("/api/config")
app.py:307:@app.post("/api/providers")
app.py:320:@app.delete("/api/providers/<pid>")
app.py:332:@app.get("/api/routing")
app.py:337:@app.put("/api/routing")
app.py:347:@app.put("/api/projects/<pid>/models")
app.py:363:    save_project(plan)
app.py:367:@app.put("/api/config/local")
app.py:382:@app.get("/api/comfy/models")
app.py:390:@app.post("/api/comfy/workflows")
app.py:415:@app.get("/api/voices")
app.py:431:@app.post("/api/voices/clone")
app.py:447:@app.get("/api/projects/<pid>/voices")
app.py:456:@app.put("/api/projects/<pid>/voices")
app.py:469:    save_project(plan)
app.py:473:@app.post("/api/projects/<pid>/voices/preview")
app.py:502:@app.post("/api/projects/<pid>/canvas/<nid>/audio-plan")
app.py:566:    save_project(plan)
app.py:570:@app.post("/api/config/test")
app.py:580:@app.get("/api/projects")
app.py:585:@app.post("/api/projects")
app.py:605:    plan = pipeline.make_plan(
app.py:614:    save_project(plan)
app.py:618:@app.get("/api/projects/<pid>")
app.py:627:@app.patch("/api/projects/<pid>/shots/<sid>")
app.py:652:    save_project(plan)
app.py:674:@app.post("/api/projects/<pid>/characters")
app.py:703:    save_project(plan)
app.py:707:@app.post("/api/projects/<pid>/characters/<cid>/approve")
app.py:716:            save_project(plan)
app.py:721:@app.post("/api/projects/<pid>/characters/<cid>/regenerate")
app.py:742:    save_project(plan)
app.py:746:@app.post("/api/projects/<pid>/script/expand")
app.py:802:    save_project(plan)
app.py:806:@app.post("/api/projects/<pid>/script")
app.py:853:        save_project(plan)
app.py:871:@app.post("/api/projects/<pid>/shots/<sid>/image")
app.py:952:    save_project(plan)
app.py:985:            save_project(plan)
app.py:988:    save_job(job)
app.py:991:@app.post("/api/projects/<pid>/shots/<sid>/video")
app.py:1033:        save_job(job)
app.py:1034:        shot["video_job"] = job["id"]
app.py:1036:        save_project(plan)
app.py:1090:    save_job(job)
app.py:1091:    shot["video_job"] = job["id"]
app.py:1093:    save_project(plan)
app.py:1097:@app.get("/api/jobs/<jid>")
app.py:1098:def api_job_status(jid: str):
app.py:1103:    if job.get("provider") in ("local-wan", "local-ltx"):
app.py:1107:        state = providers.video_poll(job["provider"], job["task_id"], job.get("model"))
app.py:1109:        job["state"] = "error"
app.py:1110:        job["message"] = str(exc)[:300]
app.py:1111:        save_job(job)
app.py:1112:        if job.get("node_id"):
app.py:1120:            save_job(job)
app.py:1121:            if job.get("node_id"):
app.py:1128:            save_job(job)
app.py:1129:            if job.get("node_id"):
app.py:1133:        name = f"{job['shot_id']}-{uuid.uuid4().hex[:6]}{vext}"
app.py:1134:        (media_dir(job["project_id"]) / name).write_bytes(data)
app.py:1135:        job.update(state="succeeded", video=name, video_url=f"/media/{job['project_id']}/{name}")
app.py:1137:            plan = load_project(job["project_id"])
app.py:1138:            shot = next((s for s in plan["shots"] if s["id"] == job["shot_id"]), None)
app.py:1143:                    "provider": job["provider"],
app.py:1144:                    "model": job.get("model"),
app.py:1145:                    "task_id": job.get("task_id"),
app.py:1146:                    "requested_seconds": job.get("duration"),
app.py:1153:                    "size_bytes": (media_dir(job["project_id"]) / name).stat().st_size,
app.py:1155:                save_project(plan)
app.py:1159:        job["state"] = state["state"]
app.py:1161:            job["message"] = str(state["message"])[:300]
app.py:1162:    save_job(job)
app.py:1163:    if job.get("node_id"):
app.py:1168:@app.post("/api/projects/<pid>/tts")
app.py:1188:    save_project(plan)
app.py:1192:@app.post("/api/projects/<pid>/narration")
app.py:1200:    save_project(plan)
app.py:1208:@app.post("/api/projects/<pid>/uploads")
app.py:1231:@app.get("/api/projects/<pid>/uploads")
app.py:1248:@app.get("/api/assets")
app.py:1513:@app.get("/api/projects/<pid>/canvas")
app.py:1548:@app.put("/api/projects/<pid>/canvas")
app.py:1560:        save_project(plan)
app.py:1760:@app.post("/api/projects/<pid>/canvas/run")
app.py:1788:            save_project(p)
app.py:1898:    gen["source_job_id"] = job["id"]
app.py:1899:    job["generation"] = gen
app.py:1900:    save_job(job)
app.py:1901:    _p, n = commit(lambda n: n.update(status="running", message=None, job_id=job["id"],
app.py:1911:    pid = job["project_id"]
app.py:1917:        node = next((n for n in (plan.get("canvas") or {}).get("nodes") or [] if n["id"] == job.get("node_id")), None)
app.py:1920:        if node.get("job_id") != job.get("id"):
app.py:1922:        if job.get("generation_id") and (node.get("ran") or {}).get("generation_id") != job["generation_id"]:
app.py:1924:        if job.get("state") == "succeeded":
app.py:1925:            gid = job.get("generation_id") or f"g_{uuid.uuid4().hex[:12]}"
app.py:1927:                        output={"type": "video", "file": job["video"], "url": job["video_url"],
app.py:1929:                                "source_asset_version_ids": list(job.get("source_asset_version_ids") or []),
app.py:1930:                                "generation": job.get("generation")},
app.py:1931:                        ran={"provider": job.get("provider"), "model": job.get("model"),
app.py:1933:        elif job.get("state") in ("error", "failed"):
app.py:1934:            node.update(status="error", message=job.get("message"))
app.py:1937:        save_project(plan)
app.py:1952:@app.post("/api/projects/<pid>/canvas/<nid>/adopt")
app.py:1990:            save_project(plan)
app.py:2023:        save_project(plan)
app.py:2027:@app.post("/api/projects/<pid>/canvas/<nid>/bind")
app.py:2045:        save_project(plan)
app.py:2204:@app.get("/api/projects/<pid>/director")
app.py:2218:@app.post("/api/projects/<pid>/director")
app.py:2229:    save_project(plan)
app.py:2233:@app.get("/api/projects/<pid>/director/<conv_id>")
app.py:2245:@app.patch("/api/projects/<pid>/director/<conv_id>")
app.py:2263:    save_project(plan)
app.py:2267:@app.delete("/api/projects/<pid>/director/<conv_id>")
app.py:2280:    save_project(plan)
app.py:2284:@app.post("/api/projects/<pid>/director/<conv_id>/chat")
app.py:2344:    save_project(plan)
app.py:2348:@app.post("/api/projects/<pid>/director/<conv_id>/to-workbench")
app.py:2395:    save_project(plan)
app.py:2585:@app.get("/api/projects/<pid>/workbench")
app.py:2612:@app.post("/api/projects/<pid>/workbench")
app.py:2621:    save_project(plan)
app.py:2625:@app.get("/api/projects/<pid>/workbench/<sid>")
app.py:2637:@app.put("/api/projects/<pid>/workbench/<sid>")
app.py:2681:        save_project(plan)
app.py:2685:@app.post("/api/projects/<pid>/workbench/<sid>/shots/<int:index>/image")
app.py:2752:        save_project(plan2)
app.py:3009:@app.post("/api/projects/<pid>/workbench/<sid>/to-project/preview")
app.py:3029:@app.post("/api/projects/<pid>/workbench/<sid>/to-project")
app.py:3061:            save_project(tplan)
app.py:3066:        save_project(plan)
app.py:3071:        save_project(tplan)
app.py:3083:            save_project(plan)
app.py:3090:        save_project(plan)
app.py:3098:    new = pipeline.make_plan(title=title, idea=first or title, style=str(body.get("style") or "電影感寫實"),
app.py:3122:    save_project(new)
app.py:3125:        save_project(plan)
app.py:3130:@app.delete("/api/projects/<pid>/workbench/<sid>")
app.py:3137:    save_project(plan)
app.py:3141:@app.post("/api/projects/<pid>/workbench/<sid>/chat")
app.py:3222:    save_project(plan)
app.py:3226:@app.get("/api/projects/<pid>/report")
app.py:3267:@app.get("/media/<pid>/<name>")
app.py:3281:@app.get("/api/docs")
app.py:3286:@app.get("/api/docs/<slug>")
001_init.sql
002_registration.sql
     1	"""IAM 的 HTTP 層：Default-deny gate、登入/登出/個人 API、管理 API。"""
     2	from __future__ import annotations
     3	
     4	import json
     5	import os
     6	import re
     7	import time
     8	from collections import defaultdict, deque
     9	from urllib.parse import quote, urlsplit
    10	
    11	from flask import Blueprint, Flask, g, jsonify, redirect, render_template, request
    12	
    13	from . import db, service
    14	from .service import IamError
    15	
    16	COOKIE = "reach_session"
    17	# 匿名可存取的「公開」端點（Public Allowlist）：登入／註冊／兌換，以及服務行銷／文件／設定頁需要的唯讀資料。
    18	# 其餘 /api/* 一律 default-deny（需登入）。
    19	PUBLIC_PATHS = {
    20	    "/login",
    21	    "/favicon.ico",
    22	    "/api/auth/login",
    23	    "/api/auth/register",
    24	    "/api/auth/redeem",
    25	    "/api/config",           # 公開設定（key_mask 由 redact 移除）
    26	    "/api/voices",           # 公開聲音目錄
    27	    "/api/comfy/models",     # 本機 ComfyUI 模型清單
    28	    "/api/skills",
    29	    "/api/docs",
    30	}
    31	PUBLIC_PREFIXES = ("/static/", "/api/skills/", "/api/docs/")
    32	# 僅 admin 以上：供應商金鑰與路由設定
    33	ADMIN_ONLY = ("/api/providers", "/api/routing", "/api/config/local", "/api/config/test")
    34	ADMIN_ONLY_METHODS = {"/api/routing": {"PUT"}}
    35	SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
    36	# 需登入的應用頁面（匿名 → 302 /login）。其餘頁面（首頁／文件／插件／下載）公開。
    37	PRIVATE_PAGES = ("/studio", "/assets", "/canvas", "/workbench", "/director")
    38	# 需登入的資源前綴：專案素材媒體檔依 THREAT_MODEL 僅登入者可讀（專案級授權於 S2 再補）。
    39	LOGIN_PREFIXES = ("/media/",)
    40	LOGIN_WINDOW, LOGIN_MAX = 60.0, 20  # 每 IP 每分鐘最多 20 次登入／兌換嘗試
    41	REGISTER_MAX = 5  # 每 IP 每分鐘最多 5 次註冊
    42	
    43	bp = Blueprint("iam", __name__)
    44	_attempts: dict[str, deque] = defaultdict(deque)
    45	
    46	
    47	def _dev_anonymous() -> bool:
    48	    return not db.configured() and os.environ.get("APP_ENV", "production") == "development"
    49	
    50	
    51	def _ip() -> str:
    52	    return request.remote_addr or ""
    53	
    54	
    55	def _is_admin(user: dict | None) -> bool:
    56	    return bool(user) and service.ROLE_RANK.get(user["system_role"], 0) >= service.ROLE_RANK["admin"]
    57	
    58	
    59	def _admin_only(path: str, method: str) -> bool:
    60	    for prefix in ADMIN_ONLY:
    61	        if path == prefix or path.startswith(prefix + "/"):
    62	            allowed = ADMIN_ONLY_METHODS.get(prefix)
    63	            return allowed is None or method in allowed
    64	    return False
    65	
    66	
    67	def _rate_limited(key: str, limit: int = LOGIN_MAX) -> bool:
    68	    now = time.monotonic()
    69	    if len(_attempts) > 10000:  # 避免大量來源位址緩慢吃記憶體
    70	        for k in [k for k, v in _attempts.items() if not v or now - v[-1] > LOGIN_WINDOW]:
    71	            del _attempts[k]
    72	    q = _attempts[key]
    73	    while q and now - q[0] > LOGIN_WINDOW:
    74	        q.popleft()
    75	    if len(q) >= limit:
    76	        return True
    77	    q.append(now)
    78	    return False
    79	
    80	
    81	def _csrf_ok() -> bool:
    82	    origin = request.headers.get("Origin")
    83	    if origin:
    84	        return urlsplit(origin).netloc == request.host
    85	    return bool(request.headers.get("X-Requested-With"))
    86	
    87	
    88	_SAFE_NEXT = re.compile(r"/(?!/)[^\\\x00-\x20\x7f]*")  # 拒絕控制字元／空白（瀏覽器會剝除 Tab 而變成 //host）
    89	
    90	
    91	def _safe_next(raw: str) -> str:
    92	    return raw if _SAFE_NEXT.fullmatch(raw) else "/"
    93	
    94	
    95	def _deny(status: int, message: str):
    96	    if request.path.startswith("/api/"):
    97	        return jsonify({"error": message}), status
    98	    if status == 401:
    99	        # next 必須做 query encoding：來源路徑含 query（?pid=…&tab=…）時未編碼會被瀏覽器截斷成只剩第一個參數。
   100	        # 目標以「原始編碼形式」重組：request.path 是 WSGI 解碼後的路徑，須重新編碼，否則路徑中的 %23、%3F
   101	        # 會在往返後變成 fragment／query 分隔符（Codex S1 複審 r2 finding 4）；query_string 本身即原始位元組，直接保留。
   102	        # 不可用 rstrip("?")：query 值本身可能以「?」結尾（/studio?idea=why?）會被誤刪，改以 query_string 有無判斷。
   103	        # quote 後由 login_page 的 request.args 自動解碼一次得到原始編碼形式，再過 _safe_next，open redirect 防護不放寬。
   104	        # 已知限制：WSGI PATH_INFO 已解碼，路徑中編碼的「/」（%2F）無法與真實斜線區分，往返後會成為路徑分段。
   105	        path = quote(request.path, safe="/")
   106	        target = path + "?" + request.query_string.decode("latin-1") if request.query_string else path
   107	        return redirect("/login?next=" + quote(_safe_next(target), safe="/"))
   108	    return message, status
   109	
   110	
   111	def _secure_cookie() -> bool:
   112	    if request.is_secure or os.environ.get("PUBLIC_BASE_URL", "").startswith("https://"):
   113	        return True
   114	    return os.environ.get("APP_ENV", "production") != "development" and os.environ.get("COOKIE_SECURE", "true").lower() != "false"
   115	
   116	
   117	def _private_page(path: str) -> bool:
   118	    return any(path == p or path.startswith(p + "/") for p in PRIVATE_PAGES)
   119	
   120	
   121	def gate():
   122	    """Default-deny gate：所有 /api/* 預設要求登入，只有 Public Allowlist 例外。
   123	
   124	    非 API 頁面：首頁／文件／插件／下載公開可瀏覽；studio/assets/canvas/workbench/director
   125	    等應用頁面需登入（匿名 → 302 /login）。"""
   126	    g.user = None
   127	    g.session_id = None
   128	    path = request.path
   129	    if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
   130	        # 公開端點仍解析有效 Session（僅在 DB 已設定時），讓 redact() 能對 owner/admin 保留 key_mask；
   131	        # DB 未設定或解析失敗時一律按匿名處理（fail-closed：遮蔽，公開頁不得 500）。
   132	        if db.configured():
   133	            try:
   134	                g.user = service.session_user(request.cookies.get(COOKIE, ""))
   135	            except Exception:
   136	                g.user = None
   137	        return None
   138	    if _dev_anonymous():
   139	        return None
   140	    if not db.configured():
   141	        return _deny(503, "尚未設定 DATABASE_URL，IAM 未啟用；正式環境不允許匿名存取")
   142	    user = service.session_user(request.cookies.get(COOKIE, ""))
   143	    g.user = user
   144	    g.session_id = user["session_id"] if user else None
   145	    if request.method not in SAFE_METHODS and not _csrf_ok():
   146	        return _deny(403, "CSRF 檢查失敗")
   147	    if _admin_only(path, request.method):
   148	        if not _is_admin(user):
   149	            return _deny(403, "權限不足：需要管理員")
   150	        return None
   151	    if not user:
   152	        if path.startswith("/api/"):
   153	            return _deny(401, "請先登入")
   154	        if path.startswith(LOGIN_PREFIXES) or _private_page(path):
   155	            return _deny(401, "請先登入")
   156	    return None
   157	
   158	
   159	def _strip_key_mask(value):
   160	    if isinstance(value, dict):
   161	        return {k: _strip_key_mask(v) for k, v in value.items() if k != "key_mask"}
   162	    if isinstance(value, list):
   163	        return [_strip_key_mask(v) for v in value]
   164	    return value
   165	
   166	
   167	def redact(resp):
   168	    """非管理員看不到金鑰片段（key_mask）。"""
   169	    if (
   170	        not _is_admin(getattr(g, "user", None))
   171	        and not _dev_anonymous()
   172	        and request.path.startswith(("/api/config", "/api/providers"))
   173	        and resp.mimetype == "application/json"
   174	        and resp.status_code == 200
   175	    ):
   176	        resp.set_data(json.dumps(_strip_key_mask(resp.get_json()), ensure_ascii=False))
   177	    return resp
   178	
   179	
   180	def harden(resp):
   181	    """防 clickjacking；認證相關回應不得被快取。"""
   182	    resp.headers.setdefault("X-Frame-Options", "DENY")
   183	    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
   184	    if request.path == "/login" or request.path.startswith("/api/auth/"):
   185	        resp.headers["Cache-Control"] = "no-store"
   186	    return resp
   187	
   188	
   189	@bp.errorhandler(IamError)
   190	def _iam_error(exc: IamError):
   191	    return jsonify({"error": exc.message}), exc.status
   192	
   193	
   194	def _body() -> dict:
   195	    """只保留字串欄位，型別錯誤的值一律視為空字串（避免下游 500）。"""
   196	    data = request.get_json(silent=True)
   197	    if not isinstance(data, dict):
   198	        return {}
   199	    return {k: (v if isinstance(v, str) else "") for k, v in data.items()}
   200	
   201	
   202	@bp.get("/login")
   203	def login_page():
   204	    """未登入 → 顯示首頁（內含登入彈窗）；已登入 → 回 next。"""
   205	    user = getattr(g, "user", None)
   206	    if user is None and db.configured():
   207	        try:
   208	            user = service.session_user(request.cookies.get(COOKIE, ""))
   209	        except Exception:
   210	            user = None  # DB 異常時按未登入處理；公開頁不得因殘留 cookie 而 500
   211	    if user:
   212	        return redirect(_safe_next(request.args.get("next", "/")))
   213	    return render_template("home.html")
   214	
   215	
   216	@bp.post("/api/auth/login")
   217	def login():
   218	    if _rate_limited("login:" + _ip()):
   219	        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
   220	    if not _csrf_ok():
   221	        return jsonify({"error": "CSRF 檢查失敗"}), 403
   222	    body = _body()
   223	    token, user = service.login(body.get("email", ""), body.get("password", ""), _ip(), request.headers.get("User-Agent", ""))
   224	    resp = jsonify({"user": user})
   225	    resp.set_cookie(COOKIE, token, max_age=service.SESSION_DAYS * 86400, httponly=True, samesite="Lax", secure=_secure_cookie(), path="/")
   226	    return resp
   227	
   228	
   229	@bp.post("/api/auth/register")
   230	def register():
   231	    if _rate_limited("register:" + _ip(), REGISTER_MAX):
   232	        return jsonify({"error": "嘗試次數過多，請稍後再試"}), 429
   233	    if not _csrf_ok():
   234	        return jsonify({"error": "CSRF 檢查失敗"}), 403
   235	    b = _body()
   236	    service.register(b.get("email", ""), b.get("password", ""), b.get("display_name", ""), _ip())
   237	    return jsonify({"ok": True, "message": "已送出申請，管理員核准後即可登入"}), 202
   238	
   239	
   240	@bp.post("/api/auth/logout")
   241	def logout():
   242	    service.logout(request.cookies.get(COOKIE, ""), g.user, _ip())
   243	    resp = jsonify({"ok": True})
   244	    resp.delete_cookie(COOKIE, path="/")
   245	    return resp
   310	        cur.execute(
   311	            "INSERT INTO invitations (purpose, token_hash, email, system_role, created_by, expires_at) VALUES ('invite', %s, %s, %s, %s, %s)",
   312	            (digest(token), email, role, actor["id"], _now() + timedelta(days=INVITE_DAYS)),
   313	        )
   314	        audit(cur, "invite_create", actor["id"], email, ip, {"role": role})
   315	    return {"email": email, "token": token, "expires_in_days": INVITE_DAYS}
   316	
   317	
   318	def create_reset(actor: dict, user_id: int, ip: str = "") -> dict:
   319	    with db.tx() as cur:
   320	        cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (user_id,))
   321	        target = cur.fetchone()
   322	        if not target:
   323	            raise IamError("找不到使用者", 404)
   324	        if ROLE_RANK[target["system_role"]] >= ROLE_RANK[actor["system_role"]] and target["id"] != actor["id"]:
   325	            raise IamError("權限不足：不可重設同級或更高角色", 403)
   326	        token = secrets.token_urlsafe(32)
   327	        cur.execute(
   328	            "INSERT INTO invitations (purpose, token_hash, email, user_id, created_by, expires_at) VALUES ('reset', %s, %s, %s, %s, %s)",
   329	            (digest(token), target["email"], user_id, actor["id"], _now() + timedelta(hours=1)),
   330	        )
   331	        audit(cur, "reset_create", actor["id"], target["email"], ip)
   332	    return {"email": target["email"], "token": token, "expires_in_minutes": 60}
   333	
   334	
   335	def redeem(token: str, password: str, display_name: str = "", ip: str = "") -> dict:
   336	    """invite → 建立帳號；reset → 設定新密碼。Token 單次使用且有期限。"""
   337	    bad = IamError("連結無效或已過期", 400)
   338	    if not isinstance(token, str) or not token:
   339	        raise bad
   340	    with db.tx() as cur:
   341	        cur.execute("SELECT * FROM invitations WHERE token_hash = %s FOR UPDATE", (digest(token),))
   342	        inv = cur.fetchone()
   343	        if not inv or inv["used_at"] or inv["expires_at"] <= _now():
   344	            raise bad
   345	        if inv["purpose"] == "invite":
   346	            user = _create_user(cur, inv["email"], password, inv["system_role"], display_name)
   347	        else:
   348	            check_password_policy(password)
   349	            cur.execute("SELECT * FROM users WHERE id = %s FOR UPDATE", (inv["user_id"],))
   350	            user = cur.fetchone()
   351	            _set_password(cur, user["id"], password, None)
   352	        cur.execute("UPDATE invitations SET used_at = now() WHERE id = %s", (inv["id"],))
   353	        audit(cur, f"{inv['purpose']}_redeem", user["id"], user["email"], ip)
   354	        return public_user(user)
   355	
   356	
   357	def list_audit(limit: int = 100) -> list[dict]:
   358	    with db.tx() as cur:
   359	        cur.execute("SELECT id, at, actor_id, action, target, ip, detail FROM audit_logs ORDER BY id DESC LIMIT %s", (max(1, min(limit, 500)),))
   360	        return cur.fetchall()
   361	
   362	
   363	def constant_eq(a: str, b: str) -> bool:
   364	    return hmac.compare_digest(a.encode(), b.encode())
   365	
   366	
   367	def unlock_account(email: str, new_password: str = "") -> dict:
   368	    """Owner 救援（僅供 CLI／主機存取）：解除鎖定，可選擇同時重設密碼並撤銷所有 Session。"""
   369	    email = normalize_email(email)
   370	    with db.tx() as cur:
reach_video/iam/service.py:311:            "INSERT INTO invitations (purpose, token_hash, email, system_role, created_by, expires_at) VALUES ('invite', %s, %s, %s, %s, %s)",
reach_video/iam/service.py:328:            "INSERT INTO invitations (purpose, token_hash, email, user_id, created_by, expires_at) VALUES ('reset', %s, %s, %s, %s, %s)",
reach_video/providers.py:629:    return {"pid": pid, "models": models, "probe_err": probe_err, "probe": test}
reach_video/store.py:173:def save_job(job: dict) -> dict:
r2-e2e-isolation-2026-11-29.md
r2-e2e-isolation-2026-11-30.md
s1-gate-2026-11-29.md
s1-gate-2026-11-30-r2-2026-11-30.md
s1-gate-2026-11-30-r3-2026-11-30.md
s1-gate-2026-11-30-r4-2026-11-30.md
s1-gate-2026-11-30-r5-2026-11-30.md
s1-gate-2026-11-30-r6-2026-11-30.md
s1-gate-2026-11-30-r7-2026-11-30.md
s1-gate-2026-11-30-r8-2026-11-30.md
s1-gate-2026-11-30.md
settings.local.json

exec
/bin/zsh -lc "nl -ba app.py | sed -n '580,622p;950,990p;1014,1043p;3078,3127p'; nl -ba reach_video/pipeline.py | sed -n '35,85p'; nl -ba reach_video/config.py | sed -n '1,75p'; rg -n '003|S2|D13|D16' docs/THREAT_MODEL.md docs --glob '*security*' --glob '*iam*'; find /Users/sky/REACH-AI-Video-Studio/docs -maxdepth 2 -type f | head -65; nl -ba deploy/THREAT_MODEL.md 2>/dev/null | head -80; nl -ba reach_video/iam/migrations/002_registration.sql | head -80; command -v pg_dump" in /Users/sky/REACH-AI-Video-Studio
 exited 1 in 349ms:
   580	@app.get("/api/projects")
   581	def api_projects():
   582	    return jsonify(projects=list_projects(), jobs=list_jobs())
   583	
   584	
   585	@app.post("/api/projects")
   586	def api_project_create():
   587	    # 登入後原地重送的身分比對（D23，關閉 Codex S1.1 r7 finding 的跨分頁登入競態）：
   588	    # 重送請求帶 X-Expected-User；與目前 session 使用者不符（含空值／非數字）→ 409、
   589	    # 不建立任何東西。沒帶 header → 行為不變。CSRF 維持 _csrf_ok（X-Requested-With），
   590	    # 本 header 不放寬任何檢查、不新增儲存。
   591	    expected = request.headers.get("X-Expected-User")
   592	    if expected is not None:
   593	        current_uid = str(g.user["id"]) if g.user and g.user.get("id") is not None else None
   594	        if current_uid is None or expected != current_uid:
   595	            return jsonify(error="identity_changed"), 409
   596	    body = request.get_json(silent=True) or {}
   597	    idea = str(body.get("idea", "")).strip()
   598	    if not idea:
   599	        return jsonify(error="請輸入一句話故事"), 400
   600	    try:
   601	        duration = float(body.get("duration", 24) or 24)
   602	    except (TypeError, ValueError):
   603	        return jsonify(error="duration 必須是數字"), 400
   604	    duration = max(6.0, min(180.0, duration))
   605	    plan = pipeline.make_plan(
   606	        title=str(body.get("title", "")).strip() or idea[:16],
   607	        idea=idea,
   608	        style=str(body.get("style", "電影感寫實")).strip() or "電影感寫實",
   609	        duration=duration,
   610	        ratio=str(body.get("ratio", "16:9")),
   611	        character=str(body.get("character", "")).strip(),
   612	        location=str(body.get("location", "")).strip(),
   613	    )
   614	    save_project(plan)
   615	    return jsonify(plan=plan)
   616	
   617	
   618	@app.get("/api/projects/<pid>")
   619	def api_project_get(pid: str):
   620	    try:
   621	        plan = load_project(pid)
   622	    except (FileNotFoundError, ValueError):
   950	    shot["image"] = name
   951	    shot["status"] = "image_ready"
   952	    save_project(plan)
   953	    return jsonify(shot=shot, image_url=f"/media/{pid}/{name}", provider=provider, model=model)
   954	
   955	
   956	def _local_wan_worker(job: dict, plan_id: str, sid: str, prompt: str, duration: int, ratio: str, provider: str, steps: int | None = None) -> None:
   957	    """地端服務是同步端點（數分鐘），用背景執行緒跑並更新 job/shot。"""
   958	    try:
   959	        if provider == "local-ltx":
   960	            # LTX 對英文短 prompt 明顯較好；用 LLM 轉譯/濃縮，失敗就用原文
   961	            try:
   962	                prompt = providers.chat(
   963	                    "aliyun", "qwen3.7-plus",
   964	                    [{"role": "user", "content": (
   965	                        "Convert this shot description into ONE concise English cinematic video prompt, "
   966	                        "max 60 words, describe only what is visible on screen, no quotes, no explanations:\n" + prompt
   967	                    )}],
   968	                    max_tokens=160,
   969	                ) or prompt
   970	            except ProviderError:
   971	                pass
   972	        result = providers.local_wan_generate(
   973	            prompt, provider=provider, duration=duration, ratio=ratio,
   974	            resolution="720P" if provider == "local-wan" else "720p", steps=steps,
   975	        )
   976	        data = providers.download(result["url"], timeout=900)
   977	        name = f"{sid}-{uuid.uuid4().hex[:6]}.mp4"
   978	        (media_dir(plan_id) / name).write_bytes(data)
   979	        job.update(state="succeeded", video=name, video_url=f"/media/{plan_id}/{name}", meta=result.get("meta"))
   980	        plan = load_project(plan_id)
   981	        shot = next((s for s in plan["shots"] if s["id"] == sid), None)
   982	        if shot:
   983	            shot["video"] = name
   984	            shot["status"] = "video_ready"
   985	            save_project(plan)
   986	    except Exception as exc:  # noqa: BLE001 — 任何失敗都要落成 job.error
   987	        job.update(state="error", message=str(exc)[:300])
   988	    save_job(job)
   989	
   990	
  1014	    duration = int(body.get("duration") or min(30, max(3, round(shot["duration_seconds"]))))
  1015	    duration = max(1, min(30, duration))
  1016	    steps = body.get("steps")
  1017	
  1018	    if provider in ("local-wan", "local-ltx"):
  1019	        job = {
  1020	            "id": uuid.uuid4().hex[:12],
  1021	            "kind": "video",
  1022	            "provider": provider,
  1023	            "model": "ltxv-2b-0.9.x" if provider == "local-ltx" else "wan2.2-ti2v-5b",
  1024	            "project_id": pid,
  1025	            "shot_id": sid,
  1026	            "task_id": f"local-{uuid.uuid4().hex[:8]}",
  1027	            "state": "running",
  1028	            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  1029	            "duration": duration,
  1030	            "source_asset_version_ids": _shot_image_version_ids(shot),
  1031	            "note": "地端同步生成，5s 約 2–4 分鐘",
  1032	        }
  1033	        save_job(job)
  1034	        shot["video_job"] = job["id"]
  1035	        shot["status"] = "video_queued"
  1036	        save_project(plan)
  1037	        threading.Thread(
  1038	            target=_local_wan_worker,
  1039	            args=(job, pid, sid, prompt, duration, plan.get("ratio", "16:9"), provider, steps),
  1040	            daemon=True,
  1041	        ).start()
  1042	        return jsonify(job=job)
  1043	
  3078	            if hit.get("content_hash") == _wb_content_hash(ss):
  3079	                return jsonify(ok=True, pid=pid, shots=0, created=False, already=True,
  3080	                               message="此工作階段已送過此畫布（同一版本），已略過重複節點。")
  3081	            n = _wb_sync_existing(plan, hit, ss)
  3082	            hit["content_hash"] = _wb_content_hash(ss)
  3083	            save_project(plan)
  3084	            return jsonify(ok=True, pid=pid, shots=n, created=False, updated=True,
  3085	                           message=f"分鏡已更新：同步了 {n} 鏡的提示詞到既有節點（不新增節點、保留已生成素材）。")
  3086	        canvas = plan.get("canvas") or _empty_canvas()
  3087	        res = _wb_canvas_nodes(ss, canvas, pid)
  3088	        plan["canvas"] = canvas
  3089	        _record_source(plan, source_pid=pid, sid=sid, doc=doc, target_pid=pid, node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
  3090	        save_project(plan)
  3091	        return jsonify(ok=True, pid=pid, shots=res["pairs"], created=False,
  3092	                       node_ids=res["node_ids"], compose_id=res["compose_id"])
  3093	
  3094	    vm = (ss.get("models") or {}).get("video") or ""
  3095	    vprov = vm.split("|")[0] if "|" in vm else "minimax"
  3096	    title = (str(body.get("title") or "") or ss.get("title") or "Skill 專案")[:60]
  3097	    first = (ss["shots"][0].get("desc") or "")[:200]
  3098	    new = pipeline.make_plan(title=title, idea=first or title, style=str(body.get("style") or "電影感寫實"),
  3099	                             duration=sum(float(x.get("seconds") or 5) for x in ss["shots"]), ratio="16:9")
  3100	    new["shots"] = _wb_plan_shots(ss, vprov)
  3101	    new["script"] = {"beats": [{"beat": x.get("title") or f"分鏡 {i + 1}", "description": x.get("desc", "")}
  3102	                               for i, x in enumerate(ss["shots"])],
  3103	                     "synopsis": (ss.get("script") or first)[:2000], "text": ss.get("script", ""),
  3104	                     "source": "workbench", "skill": ss.get("skill", "")}
  3105	    new["stage"] = "storyboard"
  3106	    canvas = {"nodes": [], "edges": [], "viewport": {"x": 0, "y": 0, "k": 0.6}}
  3107	    res = _wb_canvas_nodes(ss, canvas, new["id"])
  3108	    new["canvas"] = canvas
  3109	    # 安全複製優先：預設不搬移；僅明確 move=true（或舊 copy=false）才把來源 Session 搬走。
  3110	    moved = bool(body.get("move")) or (body.get("copy") is False)
  3111	    copy_ss = json.loads(json.dumps(ss))  # 新專案持有獨立副本，避免共享可變結構
  3112	    if moved:
  3113	        copy_ss["document"]["project_id"] = new["id"]
  3114	    else:
  3115	        copy_ss["document"] = {"document_id": uuid.uuid4().hex[:12], "project_id": new["id"],
  3116	                               "source_session_id": sid, "revision": 1,
  3117	                               "status": doc.get("status", "DRAFT"),
  3118	                               "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
  3119	                               "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}
  3120	    _wb(new)["sessions"][sid] = copy_ss
  3121	    _record_source(new, source_pid=pid, sid=sid, doc=doc, target_pid=new["id"], node_ids=res["node_ids"], content_hash=_wb_content_hash(ss))
  3122	    save_project(new)
  3123	    if moved:
  3124	        _wb(plan)["sessions"].pop(sid, None)
  3125	        save_project(plan)
  3126	    return jsonify(ok=True, pid=new["id"], sid=sid, title=new["title"], shots=res["pairs"],
  3127	                   created=True, moved=moved, node_ids=res["node_ids"], compose_id=res["compose_id"])
    35	
    36	def _slug(text: str) -> str:
    37	    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
    38	
    39	
    40	def make_plan(
    41	    *,
    42	    title: str,
    43	    idea: str,
    44	    style: str = "電影感寫實",
    45	    duration: float = 24.0,
    46	    ratio: str = "16:9",
    47	    character: str = "",
    48	    location: str = "",
    49	) -> dict[str, Any]:
    50	    shots = []
    51	    n = len(TEMPLATE)
    52	    per = round(duration / n, 2)
    53	    for i, (beat, framing, cam, light) in enumerate(TEMPLATE):
    54	        start = round(i * per, 2)
    55	        cam_zh = CAMERAS[cam]["zh"]
    56	        parts = [
    57	            f"{style}",
    58	            location or "依故事設定的主場景",
    59	            character or "主角",
    60	            idea.strip(),
    61	            f"{framing}，{cam_zh}",
    62	            light,
    63	            "cinematic lighting, film grain",
    64	        ]
    65	        positive = "，".join(p for p in parts if p)
    66	        shots.append(
    67	            {
    68	                "id": f"S{i + 1:02d}",
    69	                "beat": beat,
    70	                "start_seconds": start,
    71	                "duration_seconds": per,
    72	                "framing": framing,
    73	                "camera": cam,
    74	                "camera_zh": cam_zh,
    75	                "action": idea.strip(),
    76	                "lighting": light,
    77	                "positive_prompt": positive,
    78	                "negative_prompt": "blurry, distorted hands, extra limbs, watermark, text overlay, low quality",
    79	                "image": None,
    80	                "video": None,
    81	                "video_job": None,
    82	                "video_provider": "minimax",
    83	                "status": "planned",
    84	            }
    85	        )
     1	"""設定與 Provider 註冊表（金鑰只從 .env 讀，對外一律遮蔽）。"""
     2	
     3	from __future__ import annotations
     4	
     5	import json
     6	import os
     7	import time
     8	from pathlib import Path
     9	
    10	ROOT = Path(__file__).resolve().parents[1]
    11	ENV_PATH = ROOT / ".env"
    12	DATA = Path(os.environ.get("REACH_DATA_DIR") or ROOT / "data").expanduser().resolve()  # E2E 隔離 server 以 REACH_DATA_DIR 指定獨立 data 目錄
    13	PROJECTS = DATA / "projects"
    14	JOBS = DATA / "jobs"
    15	MEDIA = DATA / "media"
    16	for p in (DATA, PROJECTS, JOBS, MEDIA):
    17	    p.mkdir(parents=True, exist_ok=True)
    18	
    19	
    20	def load_env() -> None:
    21	    if ENV_PATH.is_file():
    22	        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
    23	            line = line.strip()
    24	            if not line or line.startswith("#") or "=" not in line:
    25	                continue
    26	            k, v = line.split("=", 1)
    27	            os.environ.setdefault(k.strip(), v.strip())
    28	
    29	
    30	load_env()
    31	
    32	
    33	def env(key: str, default: str = "") -> str:
    34	    return os.environ.get(key, default).strip()
    35	
    36	
    37	def mask(secret: str, tail: int = 6) -> str:
    38	    if not secret:
    39	        return "(未設定)"
    40	    if len(secret) <= tail + 8:
    41	        return "•" * max(0, len(secret) - 4) + secret[-4:]
    42	    return f"{secret[:6]}…{secret[-tail:]}"
    43	
    44	
    45	# 實測結果（2026-11-21）標記在每個模型的 status：
    46	#   ok        = 真實呼叫成功
    47	#   quota     = 認證/路由正常，但方案用量上限
    48	#   untested  = 尚未打通（需 endpoint id 或正確路由）
    49	PROVIDERS: dict[str, dict] = {
    50	    "aliyun": {
    51	        "scope": "cloud",
    52	        "name": "阿里雲 MaaS（token-plan 閘道）",
    53	        "base_url": env("ALIYUN_BASE_URL", "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"),
    54	        "base_env": "ALIYUN_BASE_URL",
    55	        "extra": {"anthropic": env("ALIYUN_ANTHROPIC_URL")},
    56	        "kind": "openai-compatible",
    57	        "key_env": "ALIYUN_API_KEY",
    58	        "models": [
    59	            {"id": "qwen3.7-plus", "kind": "text", "status": "ok", "note": "實測回覆正常"},
    60	            {"id": "glm-5.2", "kind": "text", "status": "ok", "note": "實測回覆 READY"},
    61	            {"id": "qwen3.6-flash", "kind": "text", "status": "ok", "note": "快速寫稿"},
    62	            {"id": "qwen3.8-max", "kind": "text", "status": "untested", "note": "未實測"},
    63	            {"id": "wan2.7-image", "kind": "image", "status": "untested", "note": "閘道 /images/generations 回 url error，路由待確認"},
    64	            {"id": "wan3.0-video", "kind": "video", "status": "untested", "note": "閘道 video 路由待確認"},
    65	            {"id": "qwen-audio-3.0-tts-plus", "kind": "tts", "status": "untested", "note": "TTS 路由待確認"},
    66	            {"id": "qwen-image-3.0-pro", "kind": "image", "status": "untested", "note": "未實測"},
    67	        ],
    68	    },
    69	    "minimax": {
    70	        "scope": "cloud",
    71	        "name": "MiniMax（中國站）",
    72	        "base_url": env("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1"),
    73	        "base_env": "MINIMAX_BASE_URL",
    74	        "kind": "minimax",
    75	        "key_env": "MINIMAX_API_KEY",
rg: docs/THREAT_MODEL.md: No such file or directory (os error 2)
/Users/sky/REACH-AI-Video-Studio/docs/00-overview.md
/Users/sky/REACH-AI-Video-Studio/docs/design/smart-project-router.md
/Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md
/Users/sky/REACH-AI-Video-Studio/docs/01-production-flow.md
/Users/sky/REACH-AI-Video-Studio/docs/security/THREAT_MODEL.md
/Users/sky/REACH-AI-Video-Studio/docs/04-architecture.md
/Users/sky/REACH-AI-Video-Studio/docs/06-workflow-stages.md
/Users/sky/REACH-AI-Video-Studio/docs/testing/AUTH_ACCEPTANCE_TESTS.md
/Users/sky/REACH-AI-Video-Studio/docs/02-model-matrix.md
/Users/sky/REACH-AI-Video-Studio/docs/architecture/IAM_ARCHITECTURE.md
/Users/sky/REACH-AI-Video-Studio/docs/07-dgx-deploy.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/2026-11-30_s1_codex_submission.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/2026-11-30_s1_1.diff
/Users/sky/REACH-AI-Video-Studio/docs/audit/director_workflow_test.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/canvas_adopt_writeback.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/director_workflow_review.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/unified_data_architecture.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/2026-11-30_s1.diff
/Users/sky/REACH-AI-Video-Studio/docs/audit/workbench_project_canvas_test.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/2026-11-30_s1_codex_verdict.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/2026-11-29_s1_remediation.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/rea_workbench_analysis.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/workbench_project_canvas_review.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/2026-11-29_canvas_adopt_B1_C1a_rework.md
/Users/sky/REACH-AI-Video-Studio/docs/audit/2026-11-29_canvas_adopt_B1_C1a_review.md
/Users/sky/REACH-AI-Video-Studio/docs/03-api-integration.md
/Users/sky/REACH-AI-Video-Studio/docs/05-roadmap.md
     1	-- 自助註冊：新帳號為 pending，須由 Owner/Admin 核准後才能登入。
     2	ALTER TABLE users DROP CONSTRAINT users_status_check;
     3	ALTER TABLE users ADD CONSTRAINT users_status_check CHECK (status IN ('active', 'disabled', 'pending'));

codex
逐項判定：1 關閉（§2.1）；2 關閉（§6、§11）；3 未關閉（§6，reset 例外待追認）；4 未關閉（§3.1，缺初建 ownership 路徑）；5 關閉（§5）；6 關閉（§2.3、§3）；7 未關閉（§2.3，D16b 例外待追認）；8 關閉（§6.1）；9 關閉（§9.2）；10 關閉（§9.3–4）；11 未關閉（§7c，缺建立者關係維度）；12 關閉（§2.3、§4）。本次為唯讀設計審查，未執行 DB／HTTP 測試。
VERDICT: 退回

Full review comments:

- [P1] 保留經授權的新專案 ownership 初始化入口 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:118-119
  新建專案時尚無現檔可供重讀；依此處「caller 的 workspace_id 一律忽略、唯一設定入口為 move」的規則，`api_project_create()` 與 `api_wb_to_project()` 的首次 `save_project()` 將無法保存 ownership，導致建立失敗或產生無法授權的孤兒專案。請區分首次建立與既有專案更新：首次建立須接受經伺服器授權確認的 workspace，既有檔案才強制保留鎖內重讀的 ownership。

- [P2] 為 job 與音色矩陣加入建立者關係維度 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:177-179
  將 job／voice 入口統一套用「B 寫成功、A 全成功」仍不足以表達已定義的政策：B 使用 A 的 cloned voice 應依 §6.1 回 404，A 取消 B 的 job 也應依 §4 回 403。若依此通用期望產生案例，正確實作會失敗，或測試僅使用本人資源而漏掉越權情境。請增加建立者／非建立者子政策與對應 fixture、期望值，不要只依 workspace 角色生成。
逐項判定：1 關閉（§2.1）；2 關閉（§6、§11）；3 未關閉（§6，reset 例外待追認）；4 未關閉（§3.1，缺初建 ownership 路徑）；5 關閉（§5）；6 關閉（§2.3、§3）；7 未關閉（§2.3，D16b 例外待追認）；8 關閉（§6.1）；9 關閉（§9.2）；10 關閉（§9.3–4）；11 未關閉（§7c，缺建立者關係維度）；12 關閉（§2.3、§4）。本次為唯讀設計審查，未執行 DB／HTTP 測試。
VERDICT: 退回

Full review comments:

- [P1] 保留經授權的新專案 ownership 初始化入口 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:118-119
  新建專案時尚無現檔可供重讀；依此處「caller 的 workspace_id 一律忽略、唯一設定入口為 move」的規則，`api_project_create()` 與 `api_wb_to_project()` 的首次 `save_project()` 將無法保存 ownership，導致建立失敗或產生無法授權的孤兒專案。請區分首次建立與既有專案更新：首次建立須接受經伺服器授權確認的 workspace，既有檔案才強制保留鎖內重讀的 ownership。

- [P2] 為 job 與音色矩陣加入建立者關係維度 — /Users/sky/REACH-AI-Video-Studio/docs/design/s2-workspace-ownership.md:177-179
  將 job／voice 入口統一套用「B 寫成功、A 全成功」仍不足以表達已定義的政策：B 使用 A 的 cloned voice 應依 §6.1 回 404，A 取消 B 的 job 也應依 §4 回 403。若依此通用期望產生案例，正確實作會失敗，或測試僅使用本人資源而漏掉越權情境。請增加建立者／非建立者子政策與對應 fixture、期望值，不要只依 workspace 角色生成。
```
