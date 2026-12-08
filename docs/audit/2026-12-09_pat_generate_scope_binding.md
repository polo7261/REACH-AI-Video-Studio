# CASE：PAT 生成 scope 綁定（generate:* ＋ canvas:execute）

> 建立日期：2026-12-09（M4 P1b 驗收期間由 Q2-r 改列，社長裁示）
> 性質：**測試／授權語意案**——非 enforce 前提，非 P1b 回歸。
> 狀態：**OPEN**（本輪不做；日後開放時一次綁定）

## 1. 現況

| scope | KNOWN_SCOPES | 路由 token_scopes 宣告 | PAT 可透過 REST 生成？ |
|---|---|---|---|
| `generate:image` | ✓ | 無任何路由宣告 | ✗（`_ws_enforce` 403） |
| `generate:video` | ✓ | 無 | ✗ |
| `generate:audio` | ✓ | 無 | ✗ |
| `generate:text` | ✗（P1b 分支本頃未新增） | 無 | ✗ |
| `canvas:execute` | ✓ | 無（`/api/projects/<pid>/canvas/run` 僅 project:write） | ✗ |
| `director:write` | ✓ | `api_director_turn_start` 已宣告 | ✓（director turn 走此路） |

- 行為：Bearer 呼叫生成路由 → `_ws_enforce`（before_request）在 `_preauth` 之前 403——
  **不產生 would-deny 列**（2026-12-09 驗證：`generation_requests` 0 筆新增）。
- 此為既有 fail-closed 行為，**維持**；P1a/P1b 的 shadow 觀察不受影響。

## 2. 社長裁示（2026-12-09）

- Q2-r（單獨新增 `generate:text`）改列本案：**本輪不做**。
- 日後若要開放 PAT 經 REST 生成：**四類（image／video／audio／text）＋`canvas:execute` 一次綁定**，
  另開分支與 PR；`director_turn` 需說明與 `director:write` 的關係（同一張票或並存）。

## 3. 已備材料（未推送，供日後使用）

- 本地分支 `feat/m4-generate-text-scope`（commit `c09078c452`，疊在 `feat/m4-preauth-p1b` 之上）：
  `KNOWN_SCOPES`／`SCOPE_LABELS` 新增 `generate:text`＋5 條文字生成路由補宣告
  （script、script/expand、director chat、workbench chat、canvas audio-plan）。
  驗證：wiring＋矩陣＋preauth 54 passed（隔離 fresh DB）。
  **注意**：此分支僅覆蓋 `generate:text` 部分；完整本案需再補 image／video／audio／canvas 綁定。

## 4. 影響

- enforce 切換**不以本案為前提**（社長裁示）。
- PAT 使用者現行生成路徑：MCP 工具（`reach_mcp/tools.py`）與 CLI 走 token allowance；
  REST 生成僅 cookie。
