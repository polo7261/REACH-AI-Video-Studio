---
name: short-drama
description: 基於檔案系統初始化和繼續短劇或漫劇專案，提供 creator-first 五文件路由、本地 Dashboard、製作形態與 Look Development 決策。使用者提出“建立/繼續短劇專案”“看進度/下一步”“做 Look Development”“開啟 dashboard/短劇創作臺”“匯出製作資料”，或任務跨多個創作階段時使用；明確的寫作、資產、提示詞、分鏡、剪輯或審查請求由對應子 skill 直接處理。
license: MIT
---

# 短劇創作路由

本技能負責專案初始化、跨階段路由、製作形態與 Dashboard。各階段正文由對應 owner 完成。

## Quick Start

所有專案統一使用 [creator-first 工作流](references/creator-workflow.md)：每集按需維護
`劇本.md`、`視覺設定.md`、`分鏡.md`、`圖片提示詞.md`、`影片提示詞.md`，不建立並行的結構化創作真相。
具體寫法見 [五份創作文件](references/creator-documents.md)。

## 路由

| 使用者要做什麼 | owner / 行為 |
|---|---|
| 開發點子、系列承諾、改編和分集地圖 | `$short-drama-develop`，僅在使用者需要時 |
| 已有多集完整劇本/散稿識別分集 | `$short-drama-develop` 按實際邊界建立臨時索引 |
| 分析長篇原著 | `$short-drama-novel-analyze`，僅在使用者需要時 |
| 寫或改單集劇本 | `$short-drama-write` → `劇本.md` |
| 拆人物、造型、地點、道具 | `$short-drama-assets` → `視覺設定.md` |
| 寫資產圖片提示詞 | `$short-drama-image-prompts` → `圖片提示詞.md` |
| 做鏡頭和凍結關鍵幀 | `$short-drama-storyboard` → `分鏡.md` |
| 寫影片/時間線音樂提示詞 | `$short-drama-video-prompts` → `影片提示詞.md` |
| 實際生成媒體 | `$short-drama-produce`，先預覽，再顯式確認，最後執行 |
| 把已生產的素材剪成成片 | `$short-drama-edit` → `剪輯單.md` 與 `製作成果/成片/` |
| 審稿或校驗 | `$short-drama-review`，僅在使用者點名時 |
| 初始化、Dashboard、歸檔點名文件 | 本技能 |

`專案開發/` 中的長材料分析與分集索引是可選分析工作區，不參與單集佈局判定；寫任何一集仍只維護
該集的五份 creator-first Markdown。

現成劇本可直接拆資產；已有視覺事實可直接寫圖片提示詞或分鏡；已有分鏡可直接寫影片提示詞。
不要為補齊名義流水線偽造上游。

五份創作文件記錄劇本、視覺與提示詞；剪輯單在素材生產後記錄取捨和後期處理。
修改故事、鏡頭職責或上游時長宣告時，回到負責該內容的文件。

## 執行請求

1. 找到使用者給出的專案或資料，只讀當前任務的直接輸入。
2. 把使用者點名的完整範圍交給相應 owner；批次只控制上下文，自動續跑。
3. 只有真實創作分叉才詢問；不要拿 schema、目錄、事務或檢查器詢問創作者。
4. 範圍完成後一次回報完成內容、關鍵決定、真實未決項和可選下一步。
5. 不自動開始使用者沒點名的審查、歸檔或生產。
6. 請求橫跨視覺設定、圖片提示詞、分鏡或影片提示詞時，結束前按當前五文件做一次視覺依賴對賬；
   不因圖片提示詞和分鏡可並行，就把後完成的一支留在另一支的舊引用之外。
7. 影片提示詞請求遇到「輸入參考圖：無」或仍帶「待補參考圖」時，先路由分鏡 owner 檢查專案已有圖片並重新整理繫結。有匹配圖就同請求續跑；有必要圖缺失就列表停下。
   停下時把三條路一起給出：把已有圖片放進專案綁成 `REF-...`；由創作者在自己的工具裡出圖、本輪先用
   `PLAN-...` 寫出逐鏡掛圖計劃並照常產出影片提示詞；或者明確改走文生影片。用本套件生產參考圖需要專案外的
   adapter 與憑據，只是第一條路的一種做法，不要把它說成唯一入口，也不要只給「生成參考圖 / 文生影片」兩個選項。
   不把“沒有手工指定”當成明確選擇文生影片。這一輪如果鏡頭還缺「視覺依據」，
   同時按已成稿的凍結關鍵幀回填；兩條依據描述同一格畫面，不要只補一條。
8. 使用者在會話裡點名目標影片模型（“按 MiniMax H3 寫”“用 Seedance 2.5”）而 `short-drama.json` 的
   `production_profile` 還是 `unset` 時，先把這個選擇連同它帶來的原生時長、參考方式和正文語言寫進檔案，
   再繼續下游階段。會話裡的一句點名不落到檔案上，下一輪就會退回通用路徑，方言和時長要重猜。

## 初始化與 Dashboard

需要專案配置時執行：

```bash
python3 {技能目錄}/scripts/project_tool.py init ./my-drama --title "示例短劇"
```

直接輸入已經確認創作者說明語言、提示詞語言、畫幅、集數或單集目標時長時，首次 `init` 就帶上對應的
`--language`、`--prompt-language`、`--aspect-ratio`、`--episode-count`、`--target-seconds`；只省略
未確認項，不讓 Brief 中的確定事實留成配置裡的 `null`。寫入已確認的生產檔案時，狀態統一為
`accepted`；`unset` 只表示尚未決定，不另造中間狀態。
`init` 只建立配置和空目錄；第一次創作時再把文件寫入 `劇集/<EP>/`，不預建空檔案。
專案已經建好、使用者之後才定下目標影片模型時，把選擇寫進檔案，並同時展示它對時長區間、參考方式和
正文語言的影響。檔案只接受已釋出並已接受的創作者決策，所以是三步，不是一步。先寫一行決策記錄
（`accepted_value` 就是要落進 `choices` 的物件本身，不要再包一層 `choices`）：

```jsonl
{"decision_id":"CD-H3","status":"accepted","target_locators":[{"src":"short-drama","field":"/creator_authority/production_profile/choices"}],"accepted_value":{"target_video_model":"minimax-h3","video_prompt_dialect":"minimax-h3","video_prompt_language":"en","native_duration_seconds":{"min":4,"max":15},"supported_generation_modes":["text","first_frame","first_last_frame","reference"],"audio_generation":"same_pass"}}
```

再發布、接受、寫入：

```bash
python3 {技能目錄}/scripts/project_tool.py publish <project> --owner short-drama \
  --artifact-id AR-PROFILE --output "創作者決策/production-profile.jsonl=輸入/profile.jsonl"
python3 {技能目錄}/scripts/project_tool.py accept <project> --artifact-id AR-PROFILE --decision accepted
python3 {技能目錄}/scripts/project_tool.py set-authority <project> \
  --field /creator_authority/production_profile/choices \
  --decision-ref "創作者決策/production-profile.jsonl#CD-H3"
```

各欄位取值由命中的模型方言給出：`$short-drama-video-prompts` 的 MiniMax H3 / Seedance 方言檔案都寫了
推薦檔案。寫完用 `status` 複核 `video_model_profile` 是否已經出現。

專案定位與安全寫入見 [執行預檢](references/runtime-preflight.md)。使用者明確要求 Dashboard 時執行：

```bash
python3 {技能目錄}/scripts/dashboard_server.py --workspace <workspace> --port 0 --detach --open
```

`--detach` 讓服務程序脫離當前 shell 獨立執行，會話結束、終端關閉或智慧體退出都不會帶走它；
連結因此在整個創作期間保持有效。執行中的地址、埠和 pid 記錄在
`<workspace>/.short-drama/dashboard.json`（僅本人可讀），日誌在同目錄 `dashboard.log`：

```bash
python3 {技能目錄}/scripts/dashboard_server.py --workspace <workspace> --status   # 列印當前連結
python3 {技能目錄}/scripts/dashboard_server.py --workspace <workspace> --stop     # 停止
```

同一 workspace 已有在跑的 Dashboard 時，再次啟動只會列印同一個連結，不再開第二個埠；確實要換
埠或換令牌時加 `--restart`。不加 `--detach` 時行為不變：前臺執行，Ctrl-C 結束。

Dashboard 展示和編輯創作檔案，不負責工作流編排或媒體生產。

## 專案級創作決定

製作形態、視覺方向、播放面和集長目標確實約束多個階段時，展示選擇及影響後由使用者決定。
Look Development 是可選分支，不是進入圖片提示詞或分鏡的固定門檻。

按問題只讀取一份相關知識：

- 規則分級與 owner 路由：[規則與路由索引](references/knowhow-index.md)
- 輸出語言、穩定 ID、所有權與安全邊界：[契約與所有權](references/contract-and-ownership.md)
- 實拍、二維、三維、水墨、Q 版、國漫的形態差異：[製作形態](references/production-form-profiles.md)
- 需要比較代表幀時：[Look Development](references/look-development.md)
- 參考圖能控制什麼：[參考角色](references/reference-roles.md)
- 遮擋、延遲揭示和觀眾知情時機：[觀眾揭示](references/audience-reveal.md)
- 母版、補拍和替代版的職責：[補拍與替代](references/pickup-and-alternate.md)

## 生產與交付邊界

外部生產永遠保留 `preview -> explicit confirm -> run`。歸檔只複製使用者點名的當前文件和成品，排除
私有輸入、憑據、絕對路徑與隱藏執行狀態；不為歸檔補造審批、雜湊或第二套內容。

使用者問“做完了怎麼匯出/交付給我”時，用 `export` 打包當前狀態：

```bash
python3 {技能目錄}/scripts/project_tool.py export <project> --out <專案外目錄>
```

它把每集現有的五份創作文件和 `劇集/<EP>/製作成果/` 複製到 `--out`，附 `manifest.json` 與
`checksums.sha256`，並排除 `輸入/`、`交付/` 和 `.short-drama/`。只要一部分時加
`--episode EP001`（可重複）；只要文字時加 `--no-media`；覆蓋舊目錄加 `--overwrite`。
`--out` 必須在專案之外。

`export` 是**當前狀態快照**，manifest 裡 `asserts_approval` 恆為 `false`：它不聲稱任何審查或
創作者接受。需要帶審批證據的正式交付包仍然只有 `package`/`verify` 那條路徑。

## 安裝維護

只有安裝、升級或排障時執行 `python3 scripts/selftest.py`。
