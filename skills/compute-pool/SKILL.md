---
name: reach-compute-pool
description: 把多個 Gmail 帳號的 Google Colab GPU 變成 REACH 的可切換「算力池」：每個帳號一個節點，全自動部署 ComfyUI、拉模型、起隧道、接線 REACH、登記狀態；支援 T4/G4 機型、VM 回收後一分鐘重部署、/api-page 卡片即時顯示線上／離線。觸發詞：算力池、新增 Colab 節點、加開帳號、算力不夠、G4 切換、T4 斷線、重部署 ComfyUI、compute pool。
---

# REACH 算力池（Compute Pool）Skill

**一句話**：一個 Gmail = 一個 Colab 節點 = 一台雲端 ComfyUI；本 skill 負責把節點造出來、接進 REACH、記在池狀態檔裡，壞了快速重造。

## 架構與定位

```
                ┌─ 240（RTX PRO 6000 96GB）────── 主力：零 CU、檔案齊、常駐
REACH (Mac) ────┼─ Colab 節點池（本 skill 管）─── 機動：T4 出圖/草稿影片、G4 重影片
                └─ 雲端 API（Aliyun/Ark/MiniMax）── 文字/TTS/音樂（不走 ComfyUI）
```

- REACH 目前是**單 ComfyUI 端點**架構（`.env` 的 `COMFYUI_BASE_URL`）。
- 所以「池」＝**登記表 + 快速切換 + 狀態總覽**，不是同時多節點分載。
- 切換 = 改 `.env` 一行 + 重啟 REACH（本 skill 的 `scripts/reach_wire.sh`）。
- 池節點在 REACH 的 `/api-page`（API 與網址頁）「Colab 雲端算力」卡片區即時顯示線上／離線。

## 池狀態檔（資料契約）

`data/pool_state.json`——所有節點的唯一事實來源，任何操作先讀它、完事更新它：

```json
{
  "nodes": [
    {
      "id": "node-t4-1",
      "gmail": "mycoolbb@gmail.com",
      "gpu": "T4",
      "notebook": "haha123.ipynb",
      "shared": true,
      "status": "online",
      "tunnel": "https://xxxx.trycloudflare.com",
      "models": ["z_image_turbo_bf16", "qwen_3_4b", "ae", "wan2.2_ti2v_5B_fp16"],
      "presets": ["z-image-turbo", "wan22-5b-fast"],
      "cu_rate": "1.1-1.6 CU/hr",
      "wired": true,
      "last_deploy": "2026-11-28T19:30+08:00",
      "notes": "無法儲存變更→cell 不持久；重部署用 scripts/payloads/"
    }
  ]
}
```

欄位規則：`status ∈ online|offline|provisioning|dead`；`shared: true` 表示 cell 不持久（回收即重部署）；`wired` 表示目前 REACH 正接著這節點（全池同一時間最多一個 `true`）。

## 總流程（Phase 0 → 5）

### Phase 0 盤點
1. 讀 `data/pool_state.json`。
2. 對每個節點 `curl -m 8 <tunnel>/system_stats` 做活性檢查，更新 `status`（隧道 502/超時 → 節點標 `offline`，VM 可能已回收）。
3. 向用戶報盤點結果＋建議（例如：全池離線→問要不要重部署；要重活→建議 G4）。

### Phase 1 開機（新增或重啟節點）
- **已有帳號**：請用戶在瀏覽器把該 Gmail 的 Colab 連上執行階段（T4 或 G4），或由 agent 用 ego-browser 開 `https://colab.research.google.com/?hl=zh-TW` 代操作（選型見下表）。
- **新帳號**：一次性人工登入（OAuth），之後全自動。
- 機型對照：**T4** 15GB Turing，1.1–1.6 CU/hr，適合 Z-Image-Turbo 出圖＋Wan2.2 5B 草稿影片；**G4** RTX PRO 6000 96GB Blackwell（與 240 同級），6.7–10.05 CU/hr，全引擎開得動（Wan 14B／MiniMax H3／LTX 2.5 含原生音訊）。
- 費率提醒：連線即計時（不是只幹活時），用完斷線。

### Phase 2 部署 ComfyUI（注入 cell）
- 載荷：`scripts/payloads/comfy_deploy_cell.py`（clone→過濾 torch 裝依賴→拉模板模型→detached 啟動→cloudflared 隧道→印 JSON）。
- 生成單行 b64 cell：`python3 scripts/make_cell.py scripts/payloads/comfy_deploy_cell.py > /tmp/cell.txt`。
- 注入 Colab 用 ego-browser 食譜（見 [pool-playbook.md](./references/pool-playbook.md)，鐵律：b64 單行、盲點擊座標、截圖驗證）。

### Phase 3 補依賴＋拉模型
- **必跑** `scripts/payloads/comfy_fix.py`（補裝完整 requirements——首次部署曾漏 `torchsde` 導致 ComfyUI 起不來）。
- 影片模型照 `scripts/payloads/wan_pull.py` 的 aria2c 模式加檔案（HF 直連 GCP CDN，25GB 約 5–15 分鐘）。
- 只拉目標模板宣告的檔案，嚴禁貪多（繼承 colab-comfyui-deployer 鐵律 2）。

### Phase 4 隧道與驗證
- `system_stats` 200 + 隧道 URL 有效（`tunnel_ok: true`）才算部署完成。
- 失敗讀 `log_tail`（啟動器會回傳）定位。

### Phase 5 接線 REACH＋登記
```bash
bash scripts/reach_wire.sh https://<new-tunnel>.trycloudflare.com
```
- 腳本做四件事：寫 `.env` 的 `COMFYUI_BASE_URL` → 重啟 REACH → `GET /api/comfy/models` 驗證 → 提示更新 `pool_state.json`（agent 負責寫回：`status: online`、`wired: true`、新隧道 URL）。

## 維護迴路（每次會話必做）

1. **活性檢查**：`/system_stats` 通不通；不通→標 `offline`。
2. **回收偵測**：節點 offline 且用戶還要用 → Phase 1-5 重部署（payload 都在 `scripts/payloads/`，模型重拉 10-20 分鐘）。
3. **隧道漂移**：cloudflared URL 每次 cloudflared 重啟都會換 → 換了就重跑 `reach_wire.sh`。
4. **CU 勸退**：盤點時若 T4 已連線超過 ~2 小時且沒在幹活，提醒斷線省 CU。

## 池鐵律（繼承 6 條＋實戰新增 7 條）

繼承 colab-comfyui-deployer 六條：①過濾 torch/torchvision/torchaudio；②只拉目標模板；③本地盤直拉+drive 檢視分層；④SSH `-C -L` 優先、trycloudflare 兜底；⑤互動交用戶、長下載 detached；⑥Gated Token 零留存。

實戰新增（2026-11-28 全部踩過）：

7. **ComfyUI 啟動必須 `start_new_session=True`**——Colab 會砍 child process group，普通 Popen 一起就死。
8. **首次部署後必補裝完整 requirements**（torch 過濾）——漏 `torchsde` 會讓 ComfyUI import 即崩。
9. **CodeMirror 貼多行必壞**（自動縮排吃掉縮排）→ 一律 b64 單行 `exec(base64.b64decode(...))`。
10. **Colab UI 在 Shadow DOM＋iframe** → ego-browser 用盲座標點擊＋`Meta+A`/`insertText`/`Meta+Enter`＋深走訪 Shadow DOM 點「仍要執行」對話框＋**截圖驗證**，別只信 innerText。
11. **`&hl=zh-TW` URL 參數強制中文 UI**（瀏覽器語言是英文時）。
12. **分享筆記本「無法儲存變更」**→ cell 與模型都不持久；payload 必須放 agent 側（本 skill `scripts/payloads/`），回收即重部署。
13. **核心一次只跑一個 cell**——用戶自己的 cell 可能佔著；點火前先確認空閒（截圖看狀態列），跑長任務掛背景輪詢。

## 故障排查

見 [troubleshooting.md](./references/troubleshooting.md)（torchsde 崩潰、隧道 502、對話框攔截、b64 縮排、RAM 12.7GB 限制）。

## 池擴充玩法（用戶說「算力不夠」時）

- **加節點**：新 Gmail 走一遍 Phase 1-5，登記進池；T4 出圖 + G4 影片分工。
- **分工建議**：出圖交 T4（快且省），重影片只在 G4/240 上跑；REACH 切哪個節點就吃哪個的 CU。
- **上限意識**：Pro 100 CU/月 ≈ T4 75-90 小時或 G4 12-15 小時；多節點是「切換自由度」，不是「疊加算力」——REACH 一次只打一個端點。
