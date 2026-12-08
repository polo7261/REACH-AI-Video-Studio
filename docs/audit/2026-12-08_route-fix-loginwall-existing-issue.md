# CASE：route-fix／loginwall e2e 既有失敗（測試環境問題，非產品回歸）

> 建立日期：2026-12-08（R4 基線驗證期間發現，社長裁示列案）
> 性質：**測試環境問題（spec 硬編碼過時 workspace id）**；非 DIRRENDER R1–R4 回歸；對正式站 35350 風險低。
> 狀態：**ROOT_CAUSE_FOUND（route-fix）**／loginwall 待乾淨重現。

## 1. 症狀

| 項目 | 觀察 |
|---|---|
| `route-fix` project（5 tests） | 2026-12-08 於 35392（R4 代碼＋`reach_iam_e2e_r2` DB）重跑＝**5 failed**；同日稍早全套 run 即有 3 項失敗 |
| `route-fix` @ main `3096bc9` | MAINCHK 乾淨 detached worktree＋全新 DB `reach_iam_e2e_mainchk`＋port 35393＝**5/5 failed**（`a.rcard[href*="e2e0a1b2c3"]` not visible） |
| `loginwall`「未登入點生成→彈窗→登入→自動重送」 | MAINCHK 上失敗；35392 本日 run 通過 |

## 2. route-fix 根因（已驗證）

- spec `tests/e2e_route_fix.spec.js:41` 的 `basePlan()` 硬編碼 `workspace_id: "w_52a5c55416"`，註解稱「測試 DB 固定」。
- 該 id 在**任何現行測試 DB 都不存在**（唯讀查詢確認）：
  - `reach_iam_e2e_r2`：個人工作區＝`w_c6404d3865`（E2E Owner）
  - `reach_iam_e2e_mainchk`：`w_c2a8dc575f`
- 個人工作區 id 由 `reach_video/iam/service.py:111` `secrets.token_hex(5)` **隨機產生**——DB 重建後 id 必變，spec 註解假設已失效。
- 決定性探測（e2e session cookie 打 `GET /api/projects` @35392）：HTTP 200、22 筆專案，**`e2e0a1b2c3`／`e2e0a1b2c5` 不在清單**——S2a fail-closed 過濾掉未知 workspace 的專案 → 首頁無卡片 → 5 個測試全掛（每個都從首頁卡片出發）。
- 即「main 也失敗」的 Q2 結論，機制與此相同：**不是 main 的回歸，是 spec 與 DB 狀態脫節**。

## 3. loginwall（待乾淨重現）

- MAINCHK 失敗一次；35392 本日通過。機制涉及登入後自動重送（home.js D17/D23），main 與 R4 的 home.js 相同（`3096bc9..3edc753` 只有 director 相關 commit），初步判斷與 DB 新建狀態或時序有關。
- 待辦：乾淨環境各跑一次 route-fix＋loginwall（兩分支）留存證據，再決定是否需改 spec。

## 4. 35350 唯讀探測（不改任何狀態）

- `GET /` → 200（公開 shell，含 `#recent`、`hero-idea`）；卡片由 JS 依 `/api/projects` 渲染。
- 匿名 `GET /api/projects`（帶 `X-Requested-With`）→ **200 `{"jobs":[],"projects":[]}`**——匿名無卡片＝PUB-01 設計行為，非故障。
- 登入態的卡片渲染無法唯讀驗證（需 session；如需可由社長開 35350 首頁供唯讀檢視）。
- 代碼層判斷：正式站專案一律經 API 建立、掛真實 workspace id；fail-closed 只會影響「工作區已被刪除」的專案（保護行為）。**測試種子機制（直接寫 JSON 檔＋硬編碼 workspace）在正式站不可能發生 → 正式站風險低。**

## 5. 建議修法（未實作，待派工）

1. spec 改為動態取得 e2e 使用者的個人工作區 id（登入後 `GET /api/auth/me` 或 DB lookup），移除硬編碼。
2. 或 seed 時呼叫 API 建立專案（走正常 workspace 指派）。
3. loginwall 於乾淨環境複驗；若復現，另開子案。
