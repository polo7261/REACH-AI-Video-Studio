# 算力池單節點部署 Playbook（Phase 0-5 操作級）

> 前置：REACH 在 Mac 上運行（127.0.0.1:35350）；ego-browser 可用；Colab 帳號已能開啟筆記本。

## Phase 0 盤點

```bash
# 對池內每個節點做活性檢查（tunnel 取自 pool_state.json）
curl -s -m 8 https://<tunnel>/system_stats | head -c 200
# 200 → status: online；502/timeout → status: offline（VM 可能已回收）
```

更新 `data/pool_state.json` 後向用戶報告：幾節點在線、建議動作。

## Phase 1 開機

1. ego-browser 開 `https://colab.research.google.com/?hl=zh-TW`（`&hl=zh-TW` 強制中文 UI）。
2. 新帳號：由用戶完成一次性 OAuth 登入（agent 停在登入頁等用戶）。
3. 選機型：右上角「執行階段」→「變更執行階段類型」→ T4 或 G4（費率見 SKILL.md）。
4. 開啟或新建筆記本（分享筆記本會顯示「無法儲存變更」——正常，cell 不持久）。

## Phase 2 注入部署 cell（ego-browser 食譜）

生成單行載荷（防 CodeMirror 自動縮排）：

```bash
python3 <SKILL_DIR>/scripts/make_cell.py <SKILL_DIR>/scripts/payloads/comfy_deploy_cell.py > /tmp/cell.txt
```

注入（ego-browser nodejs，座標以實際截圖微調）：

```javascript
const { readFileSync } = await import("node:fs");
const line = readFileSync("/tmp/cell.txt", "utf8").trim();
const task = await taskSpace("check colab notebook connection");
const page = task.page("p1");
await page.mouse.click(400, 800);            // 點進底部 cell 的程式碼區
await new Promise(r => setTimeout(r, 400));
await page.keyboard.down("Meta"); await page.keyboard.press("a"); await page.keyboard.up("Meta");
await new Promise(r => setTimeout(r, 200));
await page.keyboard.insertText(line);         // b64 單行——多行必被 CodeMirror 縮排毀掉
await new Promise(r => setTimeout(r, 400));
await page.keyboard.down("Meta"); await page.keyboard.press("Enter"); await page.keyboard.up("Meta");
await new Promise(r => setTimeout(r, 2500));
// 深走訪 Shadow DOM 點掉「仍要執行」對話框（分享筆記本會跳）
const clicked = await page.evaluate(() => {
  const walk = (root, out) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.shadowRoot) walk(el.shadowRoot, out);
      const t = (el.textContent || "").trim();
      if ((el.tagName === "BUTTON" || el.getAttribute?.("role") === "button") &&
          (t.includes("仍要執行") || t.includes("Run anyway"))) { el.click(); out.push(t); }
    }
    return out;
  };
  return walk(document, []);
});
```

## Phase 3 輪詢結果（掛背景，別傻等）

```bash
ego-browser nodejs <<'EOF'
const task = await taskSpace("check colab notebook connection");
const page = task.page("p1");
for (let i = 0; i < 16; i++) {
  await new Promise(r => setTimeout(r, 30000));
  const r = await page.evaluate(() => {
    const t = document.body.innerText;
    return {
      marks: (t.match(/REQ_TAIL[^\n]{0,150}|UP (True|False)|ALREADY_UP|GOT [^\n]{0,90}/g) || []).slice(-4),
      results: (t.match(/\{"comfyui":[^}]*\}/g) || []).slice(-1),
      done: /DEPLOY_CELL_ALL_DONE|FIX_CELL_DONE|WAN_DL_DONE/.test(t.split("\n").slice(-1)[0] + t)
    };
  });
  console.log(`POLL${i+1}: ` + JSON.stringify(r));
  if (r.done) break;
}
EOF
```

- 部署 cell 約 5-10 分鐘（含模型）；結果 JSON：`{"comfyui": bool, "tunnel": "url"}`。
- `comfyui: false` → 讀 `log_tail`，多為缺依賴 → 跑 `comfy_fix.py` 載荷（見 troubleshooting）。

## Phase 4 模型拉取（要影片才做）

改 `scripts/payloads/wan_pull.py` 的 FILES 陣列（URL + 目標資料夾），make_cell → 注入 → 輪詢 `GOT <檔名> rc=0`。
原則：只拉 REACH preset 需要的檔名（`reach_video/comfy_presets.py` 的 `requires` 是準繩）。

## Phase 5 接線 REACH + 登記

```bash
bash <SKILL_DIR>/scripts/reach_wire.sh https://<tunnel>.trycloudflare.com
```

成功後 agent 手動更新 `data/pool_state.json`：
- 該節點：`status: "online"`、`tunnel: 新URL`、`wired: true`、`last_deploy: 現在`
- 其他節點：`wired: false`
- 增補 `models` / `presets` 清單（`GET /api/comfy/models` + `/api/config` 的 local-comfy models）。

## 維護

- 每次會話開始：Phase 0 盤點。
- 節點 offline + 用戶要用 → 從 Phase 1 重部署（模型重拉；payload 齊全，全程 agent 自動）。
- T4 idle > 90 分鐘或用戶說「先這樣」→ 提醒斷線省 CU。
