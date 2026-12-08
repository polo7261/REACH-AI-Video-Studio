# M4 — 雲端額度不足偵測與提醒規格

- 狀態：**IMPLEMENTED**（2026-12-07 實作；r1：對照表讀範例檔、voices.clone 額度測試；測試 `tests/test_m4_quota.py`）
- 裁決：Q1 顯示層區分／Q2 可設定錯誤碼對照表＋關鍵字後備／Q3 手動解除＋手動「重新測試」／Q4 備援切換不納入
- 設定：錯誤碼對照表讀取順序 `data/quota_codes.json` → `config/quota_codes.example.json`（版控內）→ 內建預設；`data/` 版本只做覆寫，不需複製即有效
- 裁決：社長 2026-12-07——REACH 目前是單機版，使用者自行向 Provider 購買額度；
  預授權／token allowance／plan budget／approval／scope 綁定／shadow／bypass **全部延後**至多使用者／Agent 全自動階段。
- 基準：盤點時 main `a87431a`；工作樹 `REACH-AI-Video-Studio-M4P`、分支 `feat/m4-preauth`
- 取代：[M4_PREAUTH_SPEC.md](M4_PREAUTH_SPEC.md)（已標「延後，不實作」）
- 上游：[IMPLEMENTATION_ROADMAP.md](IMPLEMENTATION_ROADMAP.md) M4

---

## 1. 唯讀盤點：各 Provider 的餘額／額度錯誤格式

**方法**：只讀程式碼路徑與 Registry 既有 `status`／`note` 記載（實測結果），
**未呼叫任何真實 API**。表中「已知回應格式」若標「未確認」表示程式碼未見、Registry 也無記載。

### 1.1 錯誤流經的程式路徑

| 位置 | 行為 | 傳出的訊息內容 |
|---|---|---|
| `providers._post`／`_post_url`／`_get`／`_get_url`（`providers.py:128/141/154/169`） | HTTP ≥ 400 → `ProviderError(provider, _err_text(r), r.status_code)` | `_err_text`：`error.message` → `error.code` → `error`（字串）→ `base_resp.status_msg (code N)` → 原始 body 前 240 字 | 
| `providers._err_text`（`providers.py:179-194`） | 解析錯誤 body | 同上；**沒有**解析 OpenAI 的 `error.type`／`error.code = insufficient_quota` |
| `providers._minimax_ok`（`providers.py:196-202`） | 200 但 `base_resp.status_code ≠ 0` → `ProviderError(..., status_msg, status_code)` | MiniMax 的錯誤走這裡（HTTP 可能是 200） |
| `providers.video_create` MiniMax v1（`providers.py:423-425`） | `base_resp.status_code ≠ 0` → `ProviderError(..., base_resp.status_msg, base_resp.status_code)` | 同上 |
| `providers.video_poll`（`providers.py:473-478` / `494-498` / `503-517` / `521-533` / `536-544`） | 任務失敗 → `{"state":"failed","message":...}`，並在 `475`／`497`／`529` 對 `_quota_like(msg)` 回寫 `quota` | 各家的 `error`／`status` 字串 |
| `providers._tts_bluemagpie`（`providers.py:316-338`） | `HTTP N {error}` | 地端，無計費 |
| `providers._libtv_rpc`／`_libtv_call`（`providers.py:46/53/82/88`） | HTTP ≥ 400 → `_err_text`；JSON-RPC `error` → `initialize 失敗`／`{tool} 失敗` | `error.message`／`str(error)` |
| `providers._comfy` → `comfyui.ComfyError`（`comfyui.py:57-65`） | `HTTP N：{text[:300]}` | 地端，無計費 |
| `providers._mark_gen`（`providers.py:29-40`） | `chat`／`image`／`tts` 失敗時 `_quota_like(str(exc))` → `mark_model(..., "quota", note="實測額度上限：…")` | 只涵蓋這三個裝飾的函式 |
| `providers.video_create` | **沒有** `_quota_like`／`mark_model` | 送件失敗的額度錯誤**不會**記 quota |
| `providers.local_wan_generate` | **沒有** `_quota_like`（地端，不需） | — |
| `providers.probe` | 回 `{"ok": False, "error": ...}`，**不**判額度、**不**寫 `mark_model`（除內部 `chat`／`image` 有 `_mark_gen`） | — |
| `voices.clone`／`voices.catalog`（`voices.py:133/57/138/147`） | `VoiceError`；**沒有** `_quota_like`／`mark_model` | 克隆可能計費，但不記 quota |
| `config.mark_model`（`config.py:329-343`） | 寫 `PROVIDERS[pid].models[i].status/note` ＋ `data/model_status.json` 的 `"<provider>/<model>": {"status": "ok"|"quota", "note": ...}` | 只有 `ok`／`quota` 兩種 |
| `config.apply_status`（`config.py:345-359`） | 啟動時把 `model_status.json` 的 `ok`／`quota` 套回 `PROVIDERS` | — |

### 1.2 `_quota_like` 目前涵蓋什麼

```python
def _quota_like(msg: str) -> bool:          # providers.py:24-26
    low = str(msg).lower()
    return any(t in low for t in ("429", "quota", "額度", "balance", "餘額", "insufficient"))
```

**只比對自由文字子字串**：`"429"`、`"quota"`、`"額度"`、`"balance"`、`"餘額"`、`"insufficient"`。
不看 HTTP status code 欄位、不看結構化 `error.code`／`error.type`、不看 `base_resp.status_code`。

誤判風險（現況）：

| 誤判 | 例 |
|---|---|
| 假陽性 | 訊息中出現 `429` 但其實是限流（`rate_limit`）；`balance` 出現在模型名或 prompt 回顯 |
| 假陰性 | 火山 Ark 的 `ModelNotOpen`、`UnsupportedModel`（需開通／套餐）目前靠 Registry 手寫 `quota`，不是自動偵測 |
| 假陰性 | OpenAI 相容的 `error.code = "insufficient_quota"` 只含 `insufficient` → **會命中**；但 `error.type = "insufficient_quota"` 若被 `_err_text` 丟掉（只取 `message`）→ 依訊息內容而定 |

### 1.3 各 Provider 已知錯誤格式（依程式碼與 Registry 記載）

| Provider | `kind` | 錯誤通道 | Registry 已知 `quota` 記載 | 結構化辨識 | 狀態 |
|---|---|---|---|---|---|
| `aliyun`（阿里 MaaS token-plan 閘道） | `openai-compatible` | HTTP ≥ 400 → `_err_text`；`error.message`／`error.code` | 無模型標 `quota` | 建議認 `error.code in {insufficient_quota, allocation_quota_exhausted}`、HTTP 402 | **未確認**（此閘道的實際錯誤碼未見於程式碼或 Registry） |
| `minimax`（中國站） | `minimax` | **200 但 `base_resp.status_code ≠ 0`** → `_minimax_ok`；影片同理 | 無 | 建議認 `base_resp.status_code` 在 MiniMax 的文件值（買方自購時常見為「餘額不足」代碼）＋`status_msg` 含「余额/額度/balance/insufficient」 | **未確認**（具體 `status_code` 值未知；MiniMax 文件標示需查證） |
| `minimax` 聲音克隆 | `minimax` | `voices._ok` → `VoiceError` | 無 | 同上 `base_resp.status_code` | **未確認** |
| `volcano`（火山 Ark `/api/v3`） | `ark` | HTTP ≥ 400 → `_err_text`；Registry 記載 `ModelNotOpen`、`UnsupportedModel` | 多個影片／文字模型標 `quota`，note「ModelNotOpen：需開通」 | `ModelNotOpen`＝**未開通**（不是餘額不足）；`error.type`／`error.code` 需認 | **部分已記載**；「餘額不足」與「未開通」需分開 |
| `volcano-plan`（火山 Agent Plan） | `ark-plan` | 同上 | 影片模型 `quota`（`UnsupportedModel`：需 Large/Max 套餐） | `UnsupportedModel`＝**套餐不含**；另有「額度用盡」可能 | **部分已記載** |
| `libtv` | `libtv` | JSON-RPC `error` → `{tool} 失敗：str(error)`；HTTP ≥ 400 | `star-video2.5` `quota`：`COMMERCIAL_BLOCKED: member_only_model`（需會員） | `COMMERCIAL_BLOCKED`＝**會員限制**，不是餘額 | **部分已記載** |
| 自訂 `custom-*` | `openai-compatible` | `_err_text` | 無 | OpenAI 慣例 `error.code = insufficient_quota`、`error.type = insufficient_quota` | 建議一律認（最常見格式） |
| `local-wan`／`local-ltx`／`local-bluemagpie`／`local-comfy*` | 地端 | `ProviderError`／`ComfyError` | — | **不屬雲端額度**，不納入 | 明確排除 |

**盤點結論**

1. `_quota_like` 只涵蓋以「自由文字」出現 `429／quota／額度／balance／餘額／insufficient` 的情形；
   實際能命中：OpenAI 相容的 `insufficient_quota`（訊息含 insufficient）、部分 `429`。
2. **漏掉**：
   - MiniMax 的 `base_resp.status_code` 結構化錯誤（`_mark_gen` 只拿 `str(exc)`，若 `status_msg` 是中文「余额不足」會命中「餘額」但若是英文／數字代碼就漏）；
   - `video_create` 送件失敗（**完全沒有** `_quota_like`）；
   - `voices.clone`；
   - `probe` 的失敗不寫 `mark_model`；
   - `error.code`／`error.type` 結構化欄位（`_err_text` 丟掉 `type`）。
3. 既有 Registry 把「**未開通**」（`ModelNotOpen`）、「**套餐不含**」（`UnsupportedModel`）、「**會員限制**」（`COMMERCIAL_BLOCKED`）都記成 `status="quota"`，與「**額度用盡**」混在一起。
   本規格建議拆分（§2），同時**保留舊 `quota` 的讀取相容**。

---

## 2. 設計目標與關鍵決策

| 決策 | 內容 |
|---|---|
| 不新增 PG 表 | 重用 `data/model_status.json` ＋ `config.mark_model`／`apply_status`（裁決 2） |
| 統一錯誤分類 | 新增 `QUOTA_EXHAUSTED`（額度用盡）與一般錯誤分離；另區分 `NOT_PROVISIONED`（未開通／套餐不含）與 `RATE_LIMITED`（限流） |
| UI 文案 | 「〇〇模型額度不足，請儲值」；**不顯示**一般錯誤訊息給使用者（技術細節留 log／note） |
| 不建殘缺 job | 額度類錯誤在 job 建立**之前**就短路（現有流程已如此：`video_create` 失敗即 return 502，未建 job；§3.3 逐一確認） |
| Model Center | 顯示額度狀態＋發生時間；可手動解除、可定時試探 |
| 選配：備援切換 | 依 `routing.json` 切到同步驟的備援模型（需社長另案裁決，本規格只列設計） |
| 選配：剩餘額度 | 有餘額 API 的 Provider 顯示（本規格只列要點，實作待確認 API 形狀） |

---

## 3. 錯誤分類器

### 3.1 新函式

```
reach_video/quota.py（新）
  QUOTA_EXHAUSTED = "quota_exhausted"        # 額度用盡（需儲值）
  NOT_PROVISIONED = "not_provisioned"        # 未開通／套餐不含（需開通，不是儲值）
  RATE_LIMITED    = "rate_limited"           # 限流（稍後重試）
  OTHER           = "other"

  classify(exc: ProviderError) -> str        # 依 http_status / code / message 判斷
  classify_message(msg: str, status: int|None, code) -> str
```

判斷順序（**結構化優先、文字最後**）：

1. `exc.code`（`ProviderError.code` 目前保留 HTTP status 或 MiniMax `status_code`）：
   - `402` → `QUOTA_EXHAUSTED`
   - `429` → 若 body 結構化碼是額度（如 `insufficient_quota`）→ `QUOTA_EXHAUSTED`，否則 `RATE_LIMITED`
2. 結構化 `error.type`／`error.code`（**需先讓 `_err_text` 不再丟掉**）：`insufficient_quota`、`allocation_quota_exhausted` → `QUOTA_EXHAUSTED`
3. MiniMax `base_resp.status_code`：需查證的額度代碼 → `QUOTA_EXHAUSTED`（**未確認**，見 §8 R1）
4. 文字後備（沿用 `_quota_like` 的字串集合，但**只作最後手段**）：`quota`、`額度`、`余额`、`餘額`、`balance`、`insufficient` → `QUOTA_EXHAUSTED`
5. `ModelNotOpen`、`UnsupportedModel`、`COMMERCIAL_BLOCKED`、`member_only_model` → `NOT_PROVISIONED`
6. 其餘 → `OTHER`

> **相容**：`_quota_like()` 保留，但改為 `classify(...) == QUOTA_EXHAUSTED` 的薄包裝；
> 既有呼叫點（`providers.py:36/475/497/529`）不需要改簽名。

### 3.2 `_err_text` 的調整

`_err_text`（`providers.py:179-194`）目前只回字串。建議 **不改變回傳型別**（避免影響所有呼叫點），
另新增 `_err_meta(r) -> dict`（`type`、`code`、`status`），在 `_post`／`_post_url`／`_get`／`_get_url` 建立
`ProviderError` 時一併帶入 `exc.meta`。最小改動：`ProviderError.__init__` 加 `meta: dict | None = None`（向後相容，既有呼叫不受影響）。

### 3.3 「不建立殘缺 job」的驗證（現況逐一確認）

| 呼叫點 | 額度失敗時的現況 | 結論 |
|---|---|---|
| `app.py:1749` `api_shot_video` → `video_create` | `except ProviderError: return 502`（`app.py:1754-1755`），**job 在其後（`1757`）才建立** | 已符合；只需把 502 改成 QUOTA 專屬回應 |
| `app.py:2634` `api_canvas_run` → `video_create` | `except ProviderError`（`app.py:2637-2639`）只把節點標 `status=error`，**job 在其後（`2650`）才建立** → 節點留下「error」但不建 job | 已符合；需改為不寫節點 `status=error`、回 QUOTA 專屬回應（避免 UI 顯示一般錯誤） |
| `app.py:1620` `_local_wan_worker`（地端） | 不屬雲端額度 | 不適用 |
| `app.py:1607/1812` `chat`／`video_poll` | 同步回 502；輪詢時 job 已存在 | 不牽涉新建 job |
| `app.py:1533/3613/2593` `image` | 502，無 job | 已符合 |
| `app.py:1904/2206/790` `tts` | 502，無 job | 已符合 |

**需注意**：`api_canvas_run` 的錯誤分支會 `commit(lambda n: n.update(status="error", message=...))`——
額度錯誤若走這條會把節點標成一般錯誤；新規格要求**額度類錯誤不寫節點、另回 `code`**。

### 3.4 對外錯誤格式

所有生成端點在 `QUOTA_EXHAUSTED` 時回：

```json
HTTP 402
{
  "error": "doubao-seedream-5.5 模型額度不足，請儲值",
  "code": "quota_exhausted",
  "provider": "volcano",
  "model": "doubao-seedream-5.5",
  "quota": { "since": "2026-12-07 10:33:21", "kind": "quota_exhausted" }
}
```

- 一般錯誤維持現有 `502 {"error": ...}`，但**額度類不得**走一般錯誤分支。
- `NOT_PROVISIONED` → 422 `{"code":"model_not_provisioned","error":"…未開通（請在控制台開通或改用其他模型）"}`。
- `RATE_LIMITED` → 429 `{"code":"rate_limited","error":"…請求過於頻繁，請稍後重試"}`。

---

## 4. 狀態儲存（重用 model_status.json）

### 4.1 結構向後相容

現有 `data/model_status.json`：

```json
{ "volcano/doubao-seedream-5-5-261028": { "status": "ok", "note": "實際生成成功" },
  "libtv/star-video2.5": { "status": "quota", "note": "實測 COMMERCIAL_BLOCKED: member_only_model（需會員）" } }
```

新結構（同一 key，新增欄位；舊資料照讀）：

```json
{ "volcano/doubao-seedream-5-5-261028": {
    "status": "quota",
    "kind": "quota_exhausted",
    "at": "2026-12-07T10:33:21+08:00",
    "note": "額度不足（HTTP 402 / insufficient_quota）",
    "raw": "insufficient_quota",            // 遮蔽後的原始錯誤碼，不含金鑰
    "cleared_at": null,                      // 手動解除或試探成功時寫入
    "cleared_by": null                       // "manual" | "probe"
  } }
```

- `status` 仍只用 `ok`／`quota`／`untested`／`license`（**`valid_choice` 與前端依賴**；`config.py:407` 只看 `license`）。
- 新欄位 `kind`／`at`／`raw`／`cleared_*` 由 `mark_model` 擴充寫入；舊讀者忽略。
- **不新增 PG 表**（裁決 2）。

### 4.2 `mark_model` 擴充

```python
def mark_model(provider_id, model_id, status, note="", *, kind="", raw="", at=None):
    # 既有行為不變；新增 kind/at/raw/cleared_at/cleared_by 寫入 rec
```

- `at` 用 `datetime.now().astimezone().isoformat(timespec="seconds")`（本機時區，UI 直接顯示）。
- 寫入沿用目前的非原子 `write_text`（**既有風險**：多執行緒同時寫可能互相覆蓋；本規格建議加 `fcntl.flock`，見 §8 R2）。

---

## 5. 偵測涵蓋範圍（修正 §1.3 的漏點）

| 呼叫點 | 現在 | 規格要求 |
|---|---|---|
| `chat`／`image`／`tts`（`_mark_gen`） | `_quota_like` → `mark_model("quota")` | `classify()` → `QUOTA_EXHAUSTED` 才記；`NOT_PROVISIONED`／`RATE_LIMITED` 分別記錄 |
| `video_create` | **無** | 外層（`api_shot_video`／`api_canvas_run`）捕捉 `ProviderError` 後 `classify` → 記 `mark_model(provider, model, "quota", kind=...)` |
| `video_poll` | `_quota_like(msg)`（`475/497/529`） | `classify_message(msg, ...)` |
| `voices.clone` | **無** | `clone()` 的 `VoiceError` 轉分類後記 `mark_model("minimax", model, ...)`（需 provider/model；`voices` 目前無此資訊 → 以 `minimax`／`speech-2.5-hd-preview` 為預設，**未確認**） |
| `probe` | 回 `ok=False`，不記錄 | `probe` 失敗若 `QUOTA_EXHAUSTED` → 記 `mark_model` |
| `libtv` | `_quota_like(str(error))` 不涵蓋（`_libtv_call` 無 `_mark_gen`） | `classify` 後記；`COMMERCIAL_BLOCKED` → `NOT_PROVISIONED` |

> **重要**：`NOT_PROVISIONED` 目前 Registry 手寫為 `status="quota"` 的模型（火山 `ModelNotOpen`、`UnsupportedModel`、LibTV 會員限制）
> **不應**顯示「請儲值」——應顯示「未開通／套餐不含」。migration：
> `config.apply_status` 讀到 `status="quota"` 但 `note` 含 `ModelNotOpen／UnsupportedModel／COMMERCIAL_BLOCKED／member_only`
> → UI 顯示「未開通」，不改資料（只改顯示層）。**是否改寫 Registry 手寫 note 需社長裁示（§8 Q1）。**

---

## 6. UI

### 6.1 生成失敗（前端）

- 共用錯誤呈現（`static/api.js` 的 `api()` 已把 body 展平成 `Error(error)`；**會丟掉 `code`**）。
  規格要求：`api()` 的錯誤物件帶 `body`，生成頁面（studio／canvas／workbench）依 `body.code`：
  - `quota_exhausted` → 黃色提示條「**{model} 模型額度不足，請儲值**」＋「前往 Model Center」連結；**不顯示** `body.error` 以外的技術細節。
  - `not_provisioned` → 「{model} 尚未開通」
  - `rate_limited` → 「請求過於頻繁，請稍後重試」
  - 其他 → 現有錯誤呈現。

### 6.2 Model Center（`static/api.js` `renderProviders()`，`:140`）

模型列新增：
- 額度狀態 chip：`ok`（已實測）／`quota`（**額度不足**）／`untested`／`license`；`quota` 若 `kind=not_provisioned` → 顯示「未開通」。
- 發生時間：`note` 旁加 `<span class="muted">{at}</span>`。
- 操作：`清除額度狀態` 按鈕（`POST /api/models/<provider>/<model>/quota-clear`）→ 寫 `cleared_at/cleared_by='manual'`、`status` 改回 `untested`。
- 定時試探：Model Center 開啟時，對 `quota` 模型提供「重新測試」按鈕（即既有 `data-test`）；可選自動每 N 分鐘試探（預設**關閉**，`localStorage` 記偏好）。

---

## 7. API 變更

| 方法 | 路由 | 政策 | 說明 |
|---|---|---|---|
| `POST` | `/api/models/<pid>/<mid>/quota-clear` | `self` | 清除 quota（手動解除）；寫 `cleared_at` |
| `POST` | `/api/config/test`（既有） | `system:admin` | 試探；若回 `QUOTA_EXHAUSTED` → 記 `mark_model(..., at=now)` |
| `GET` | `/api/config`（既有） | 公開 | `providers[].models[]` 新增 `quota_at`／`quota_kind`／`cleared_at`（`public_config()` 回傳） |

- 所有新路由需 `ws.requires(...)` 宣告政策（`verify_route_declarations` 啟動檢查）。
- `quota-clear` 需 CSRF（`X-Requested-With: fetch`，既有 gate）。

---

## 8. 選配（待裁決，不在本 Phase 必做）

### 8.1 備援模型切換（依 routing.json）

- 概念：`resolve(step, plan)` 若選到的模型 `status=quota` → 嘗試 `routing.json` 同步驟的其他可用模型（`status != quota/license`）。
- 需要「每個步驟的備援順序」；目前 `routing.json` 只有單一選擇（`config.py:448` `resolve`）。
- 建議：新增 `data/routing.json` 的 `fallback` 欄位（`{"script": ["aliyun/qwen3.6-flash", ...]}`），`resolve` 不動，另加 `resolve_with_fallback(step, plan)`。
- **風險**：自動切換會在使用者不知情下改變輸出風格與成本；建議先只做「提示可切換」、不自動。

### 8.2 剩餘額度查詢（有餘額 API 的 Provider）

| Provider | 是否有餘額查詢 API | 狀態 |
|---|---|---|
| MiniMax | 未見於程式碼；文件是否有 `/v1/…balance` 需查證 | **未確認** |
| 火山 Ark | 未見；控制台帳務 API 需查證 | **未確認** |
| 阿里 MaaS | 未見 | **未確認** |
| OpenAI 相容自訂 | 標準沒有（`/models` 不給餘額） | 無 |
| LibTV | 未見 | **未確認** |

→ 本 Phase **只做**「額度不足偵測」，剩餘額度查詢列為後續。

---

## 9. 測試計畫

### 9.1 分類器單元測試（無網路）

| 測試 | 輸入 | 期望 |
|---|---|---|
| `test_classify_http_402` | `ProviderError(..., code=402)` | `QUOTA_EXHAUSTED` |
| `test_classify_openai_insufficient_quota` | `code=429`，`meta.error_code="insufficient_quota"` | `QUOTA_EXHAUSTED` |
| `test_classify_rate_limit_not_quota` | `code=429`，`meta.error_code="rate_limit_exceeded"` | `RATE_LIMITED` |
| `test_classify_minimax_base_resp` | `code=<額度代碼>` | `QUOTA_EXHAUSTED`（代碼值 **未確認**，先以可配置表） |
| `test_classify_text_fallback` | 訊息「余额不足」 | `QUOTA_EXHAUSTED` |
| `test_classify_model_not_open` | 訊息 `ModelNotOpen` | `NOT_PROVISIONED` |
| `test_classify_other` | `HTTP 500` | `OTHER` |
| `test_quota_like_compat` | `_quota_like` 舊行為 | 仍回 bool；對應 `classify == QUOTA_EXHAUSTED` |

### 9.2 偵測與記錄（Mock，無網路）

| 測試 | 內容 |
|---|---|
| `test_mark_gen_records_quota_with_time` | mock `_post` 拋 `ProviderError(code=402)` → `image()` 拋錯後 `model_status.json` 有 `kind=quota_exhausted`、`at` |
| `test_video_create_quota_records` | `api_shot_video` 的 `video_create` mock 拋額度 → 402、`model_status` 記錄、**無 job 檔** |
| `test_canvas_video_quota_no_node_error` | `api_canvas_run` 額度失敗 → 402、節點**不**被標 `status=error`、無 job |
| `test_clone_quota_writes_model_status` | `voices.clone`：mock `requests.post` upload＋clone 兩次，clone 回 `base_resp.status_code≠0`＋「余额不足」→ `model_status["minimax/speech-2.5-hd-preview"]` 為 `quota`／`quota_exhausted`＋`at` |
| `test_clone_other_error_not_recorded` | 非額度錯誤（invalid params）不得記成額度不足 |
| `test_example_table_loaded_when_data_missing` | `data/quota_codes.json` 不存在 → 自動讀 `config/quota_codes.example.json` |
| `test_both_tables_missing_falls_back_to_keywords` | 兩檔皆無 → 只剩內建預設，仍可由關鍵字判定 |
| `test_probe_quota_records` | `POST /api/config/test` 回 quota → `model_status` 有 `at` |
| `test_not_provisioned_not_shown_as_recharge` | `ModelNotOpen` → 422 `model_not_provisioned`，UI 顯示「未開通」 |

### 9.3 API／UI

| 測試 | 內容 |
|---|---|
| `test_config_exposes_quota_at` | `GET /api/config` 的模型含 `quota_at`／`quota_kind` |
| `test_quota_clear` | `POST /api/models/<p>/<m>/quota-clear` → `status` 回 `untested`、`cleared_at` 寫入；未登入 401 |
| `test_quota_clear_requires_csrf` | 缺 `X-Requested-With` → 403。**未驗證（需 IAM 環境）**：dev-anon 模式 gate 不檢查 CSRF，無法在此驗 |
| `test_apply_status_backward_compat` | 舊 `model_status.json`（只有 `status/note`）→ 正常載入、不崩 |
| `test_model_center_renders_at` | Playwright：Model Center 顯示「額度不足」＋時間（`REACH_DATA_DIR` 隔離、獨立 port）。**未驗證（需真實瀏覽器）**：本輪未執行 e2e |

### 9.4 隔離

`REACH_DATA_DIR` 暫存、獨立 port、**Mock Provider**（`mock.patch.object(providers, "_post")`／`image`／`video_create`）；
**不得**呼叫真實付費 API。`model_status.json` 以 `mock.patch.object(config, "STATUS_PATH", tmp)` 隔離（沿用 `tests/test_comfy_multi.py:223`）。

---

## 10. 不在本輪範圍

- 預授權、token allowance、plan budget、approval、scope 綁定、shadow／bypass（延後）。
- `reach_mcp.py` 生成工具移除（**另開工單**）。
- 剩餘額度查詢 API（§8.2 待確認）。
- 自動備援切換（§8.1 待裁決）。
- AssetVersion 比較、追溯鏈、ComfyUI 實機驗證。

---

## 11. 風險與未確認

| # | 項目 | 狀態 |
|---|---|---|
| R1 | MiniMax `base_resp.status_code` 的額度代碼值 | **未確認**：需查 MiniMax 文件或由社長提供；先以可配置對照表實作 |
| R2 | `model_status.json` 目前非原子寫入（多執行緒可能互相覆蓋） | 建議加 `fcntl.flock`；需確認是否影響既有 `mark_model` 呼叫 |
| R3 | Registry 手寫 `quota` 混了「未開通／套餐不含／會員限制」 | 顯示層可區分；**是否改寫 Registry note 需裁示（Q1）** |
| R4 | 火山 Ark「餘額不足」的實際錯誤碼未見於程式碼 | **未確認**：需實測或查文件（本輪不呼叫真實 API） |
| R5 | 阿里 MaaS token-plan 閘道的額度錯誤碼 | **未確認** |
| R6 | `voices.clone` 的 provider/model 資訊不足（`voices.py` 無 provider 參數） | **未確認**：需用 `minimax`／預設模型記錄 |
| R7 | `_err_text` 丟掉 `error.type` | 需擴充 `ProviderError.meta`；影響面小（新增欄位） |
| R8 | 前端 `api()` 丟掉 `code` | 需改 `Error` 帶 `body`；影響所有呼叫端（行為相容，只新增屬性） |

### OPEN_QUESTIONS

1. **Q1**：Registry 手寫 `quota` 的「未開通／套餐不含／會員限制」是否改寫為新狀態（如 `not_provisioned`），或只在 UI 顯示層區分？
2. **Q2**：MiniMax／火山／阿里的額度錯誤碼，社長是否有文件或實測紀錄可提供？
3. **Q3**：是否要在本輪就做「手動解除」UI 與「定時試探」的完整流程，或先只做偵測＋顯示？
4. **Q4**：備援切換（§8.1）是否要納入本 Phase（社長原本列為「選配」）。
