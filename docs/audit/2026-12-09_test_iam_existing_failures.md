# CASE：test_iam 2 支既有失敗（非 M4 P1b 回歸）

> 建立日期：2026-12-09（M4 P1b 驗收期間發現，社長裁示列案追蹤）
> 性質：**測試與現行環境預設脫節**；基線對照確認非回歸。
> 狀態：**OPEN**（待派工修正）

## 1. 症狀

| 測試 | 失敗 |
|---|---|
| `tests/test_iam.py::IamTest::test_production_cookie_is_secure_by_default` | `Set-Cookie` 無 `Secure` 屬性 |
| `tests/test_iam.py::IamTest::test_register_disabled_by_default` | register 回 `202`（預期 403 未開放） |

## 2. 基線對照（非回歸的證據）

- main `9735ae1`（P1b 分支的基底）＋同一隔離環境（fresh DB＋`REACH_DATA_DIR` 暫存＋`APP_ENV=test`）
  跑同批測試檔：**同樣 2 failed**（147 passed）——失敗在 P1b 改動之前即存在。
- M4 P1b 分支最終迴歸：81 passed＋同 2 failed（test_iam 兩支）。

## 3. 初步根因方向（未驗證）

兩支測試都斷言「**production 預設**」行為，但測試進程環境為 `APP_ENV=test`：

- cookie `Secure` 由 `SESSION_COOKIE_SECURE`（或等價邏輯）依 `APP_ENV`／`REACH_ENV` 分流——
  `test` 環境走非 Secure 分支，測試未 patch 回 production 預設。
- register 開關（`registration_enabled()`）在 test/development 環境允許自助註冊（`202`），
  production 才 default-off——測試同樣未 pin 環境。

即：測試假設「未明確設定＝production」，與 `APP_ENV=test` 的實際分流脫節；
與 Q4-r（`REACH_ENV` 未設視為 prod）裁示的環境語意相關，修正時宜一併對齊。

## 4. 影響

- 無正式站風險證據（正式站 `APP_ENV=production`，Secure/register 行為由環境決定）。
- CI/全綠基準受干擾：全 pytest 恆有 2 red。

## 5. 建議修法（未實作，待派工）

1. 兩支測試明確 patch `APP_ENV=production`（或 `REACH_ENV=prod`）再斷言預設行為。
2. 或改為參數化：對 production／development 各斷言一次預期值。
3. 修正後把本文件標 CLOSED（附證據）。
