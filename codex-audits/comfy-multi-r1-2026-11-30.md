---
source: codex exec（直接送審；read-only sandbox）
date: 2026-11-30
round: 1/2
base: ce15374
branch: feat/comfy-multi
targets: reach_video/config.py reach_video/comfyui.py reach_video/providers.py app.py .env.example tests/test_comfy_multi.py
raw_log: /tmp/codex-comfy-multi-r1.log
prompt: /tmp/codex-comfy-multi-r1-prompt.md
---

# codex second-opinion raw output — comfy-multi-r1

**規格實作**

- 通過／低 — `reach_video/config.py:123`：`local-comfy-240` 的 name、scope、kind、base_env、預設位址、key_env、key_optional 全部符合規格；既有 `local-comfy` 仍在 `reach_video/config.py:134` 且保留 `COMFYUI_BASE_URL`。
- 通過／低 — `reach_video/comfyui.py:46`、`reach_video/comfyui.py:51`：`base()`／`_headers()` 依 `PROVIDERS[provider_id]` 的 `base_env`／`key_env` 讀值；預設 `DEFAULT_PROVIDER = "local-comfy"` 在 `reach_video/comfyui.py:28`。
- 通過／低 — `reach_video/comfyui.py:70`、`reach_video/comfyui.py:73`：installed model 快取已由單一 entry 改為 provider_id 分 key。實作上 provider_id 與端點一對一時符合要求；若日後允許同 provider_id 動態改址，建議改址時同步清 cache。
- 通過／低 — `reach_video/providers.py:110`、`reach_video/providers.py:225`、`reach_video/providers.py:347`、`reach_video/providers.py:438`、`reach_video/providers.py:508`：image／video create／poll／probe 都改用 `kind == "comfyui"` 並把 provider_id 傳入。
- 通過／低 — `app.py:571`、`app.py:640`、`app.py:1005`、`app.py:1066`、`app.py:1839`、`app.py:1876`、`app.py:2813`、`app.py:2942`：指定位置與前綴判斷已不再寫死 `local-comfy`；搜尋結果沒有殘留 `provider == "local-comfy"` 或 `local-comfy|` 判斷。
- 通過／低 — `app.py:1080`、`app.py:1110`：video job 儲存 `provider`，poll 使用 `job["provider"]` 回到送出端點；測試也覆蓋 240 與 local-comfy 兩方向。
- 通過／低 — `reach_video/config.py:360`、`reach_video/config.py:367`：`refresh_comfy()` 迴圈所有 comfyui kind，兩個 Provider 各自更新自己的 models。
- 通過／低 — `.env.example:41`：新增 `COMFYUI_LOCAL_BASE_URL` 與 `COMFYUI_LOCAL_API_KEY` 說明，且預設為 `http://192.168.0.240:8188`。

**相容性／金鑰**

- 通過／低 — `tests/test_comfy_multi.py:387`、`tests/test_comfy_multi.py:394`：只設定其中一個位址時，另一個不受影響。
- 通過／低 — `tests/test_comfy_multi.py:185`、`tests/test_comfy_multi.py:402`：240 金鑰不會漏到既有 local-comfy；實際送件測試在 `tests/test_comfy_multi.py:243` 與 `tests/test_comfy_multi.py:251` 也檢查各自 Authorization。
- 建議／低 — `tests/test_comfy_multi.py:185`：金鑰隔離主要測「240 key 不漏到 Colab」。可再補反向案例：未設 `COMFYUI_LOCAL_API_KEY`、只設 `COMFYUI_API_KEY` 時，240 不應帶既有 key。
- 建議／低 — `reach_video/providers.py:110`：`_is_comfy()` 與 `reach_video/config.py:355` 的 `is_comfy()` 重複。可讓 providers 直接使用 config helper，降低日後邏輯分歧風險。

**測試**

- 通過／低 — `tests/test_comfy_multi.py:130`、`tests/test_comfy_multi.py:221`：使用 mock HTTP 與 tmp/`REACH_DATA_DIR`；指定斷言涵蓋 public_config、image/video、poll、單邊設定、金鑰隔離。
- 通過／低 — `tests/test_comfy_multi.py:275`、`tests/test_comfy_multi.py:316`、`tests/test_comfy_multi.py:348`：provider 與 app job poll 均驗證只打到對應 mock server。
- 通過／低 — 我在審查沙箱重跑可離線的 3 個隔離測試：3 passed。`node --check static/*.js` 全部通過；`git diff --check ce15374` 無 whitespace 錯誤。
- 建議／資訊 — 審查沙箱禁止建立本機 socket／tmp 目錄，因此無法在此重跑完整 20 個 mock HTTP 測試與全庫 201 個測試；你提供的 20 OK／201 OK 證據與程式碼核對一致。

**使用面**

- 建議／低 — `static/studio.js:290`：專案分鏡的影片 provider 下拉選單仍只有 `local-comfy`，沒有 `local-comfy-240`；API 已支援，但 UI 不能直接選到新 Provider。
- 建議／低 — `static/api.js:250`：每個 ComfyUI provider 卡片的「已安裝模型」仍呼叫 `/api/comfy/models` 不帶 `provider`，會顯示預設 `local-comfy` 的清單；建議改帶當前 provider id。

VERDICT: PASS
