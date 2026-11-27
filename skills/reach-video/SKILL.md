---
name: reach-video
description: 透過 reach-video CLI 操作 REACH AI Video Studio（單機版 127.0.0.1 或公司 Server 版），從自然語言 brief 規劃劇本、分鏡、角色、運鏡與特效 prompt（Plan Only），並以 CLI 讀寫專案、查詢模型與 Job；影片生成指令待後續 Phase 提供。任何 Agent CLI（Claude Code、OMP、Cline、Codex、DeepSeek Codex）皆可使用。凡涉及 REACH 專案／模型／工作 Job 一律走 CLI，不自行捏造 HTTP 請求。
---

# reach-video

REACH 的 Agent 操作手冊。命令權威以 `reach-video --help` 為準；本 Skill 只放流程與判斷，細節放 `references/`（用到才讀）。

## 0. 連線（每次任務第一步）

```bash
reach-video doctor
```

看 `mode`（連線失敗時 exit 3，stderr 的 `mode` 與 `hint` 亦會給出）：
- `local`（單機版）：連線失敗 → 請使用者執行 `start.command`，不要自行啟動。
- `server`（公司 Server 版）：連線失敗 → 檢查 `reach-video profile list`；未設定則請使用者提供 Server 位址，`reach-video profile add <name> --url http://<ip>:<port> --token-env REACH_TOKEN`。

**金鑰規則**：token 只存在環境變數，`--token-env` 只接受變數「名稱」。絕不把 key 寫進 Skill、Prompt、Git、輸出或 log。上傳素材到雲端 Provider 前，先確認 `model list` 的 `scope`（cloud/local）與使用者的資料外送政策。

## 1. 輸出與錯誤

成功 stdout `{"ok":true,"data":...}`；失敗 stderr `{"ok":false,"error":...}`。Exit code：0 成功、1 其他錯誤（如 4xx）、2 參數、3 連線（含連線中斷）、4 找不到、5 Server 錯誤、6 逾時。連線中斷的 POST 可能已被處理，重送前先查詢。

## 2. 工作模式

- **Plan Only（預設）**：只產生劇本／分鏡／prompt 與 `--dry-run`，不呼叫任何生成。使用者明確授權才進入執行。
- **Execute**（目前 CLI 尚無送出生成 Job 的指令，見 cli-reference.md「規劃中」；現階段只能建專案與查 Job，其餘請使用者於 Web UI 執行）：會消耗 GPU 或雲端額度。先列出將執行的 Job 與供應商，取得同意才送出。逾時不要重送（避免重複扣額度），先 `job get` 查狀態。

## 3. 創作流程（16 步，逐步推進）

1. 確認需求（時長、比例、風格、受眾）→ 2. 故事／劇本 → 3. 角色設定 → 4. 場景設定 → 5. 分鏡 → 6. Unit 切分（長度須符合所選模型實際能力）→ 7. 鏡頭與運鏡 → 8. 特效選型 → 9. 模型能力檢核 → 10. image prompt → 11. video prompt → 12. negative prompt → 13. 音效設計 → 14. 品質檢查 → 15. 送出 Job（Execute 才做）→ 16. 驗收與修正。

每步讀對應 reference，不要一次全讀。

## 4. References（progressive disclosure）

| 需要時 | 讀 |
|---|---|
| 劇本結構 | references/screenplay.md |
| 分鏡 / Unit 欄位 | references/storyboard.md |
| 運鏡語言 | references/cinematography.md |
| 角色一致性 | references/character-consistency.md |
| 圖像 / 影片 / 負向 prompt | references/image-prompt.md、video-prompt.md、negative-prompt.md |
| 特效（18 種預設） | references/visual-effects.md ＋ data/vfx_presets.json |
| 音效 | references/sound-design.md |
| 品質檢查 / 錯誤復原 | references/quality-control.md、error-recovery.md |
| 模型能力 | references/model-capabilities.md ＋ data/capabilities.json |
| CLI 指令清單與狀態 | references/cli-reference.md |

更完整的電影語言（原則、vfx-library、storytelling）可參考本機另有的 `reach-ai-motion-studio` Skill（若已安裝）；本 Skill 不重複其內容。

## 5. 硬性規則

- 只用 `cli-reference.md` 標示「已實作」的指令；標示「規劃中」者不得假裝可用，應回報給使用者。
- Server 版多人共用：修改專案前先 `project get` 取最新狀態，避免覆蓋他人修改（樂觀鎖於 Phase 3 提供後改用 revision）。
- 不假設每個模型都支援每種特效；能力未知（`unknown`）就先小成本實測或改用替代。
- 不修改測試標準來通過；失敗如實回報。
