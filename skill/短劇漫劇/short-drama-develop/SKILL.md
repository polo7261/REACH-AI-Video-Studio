---
name: short-drama-develop
description: 將中文小說、短劇或漫劇想法、梗概、改編材料、已有系列筆記或多集完整劇本發展成可追溯的改編方案、戲劇方向、創作簡報、導演闡述、故事引擎與分集地圖，並按題材與製作形態（畫風）選擇寫法。使用者提出“匯入小說做短劇”“從多集整稿生成/補分集地圖”“開發短劇/漫劇”“做故事設定/系列大綱/分集規劃”“寫導演闡述”“這個題材怎麼寫”“定畫風/製作形態”“把這個點子變成短劇”或需要梳理人物衝突與集間交接時使用；已有單集劇本可直接進入寫作、資產或審查流程，不強制補開發檔案。
license: MIT
---

# 短劇開發

把創作者的意圖變成能持續製造**選擇、代價與狀態變化**的故事系統。保留創作者的題材、結局和尺度選擇；不要把流行套路當成劇情答案。

## Quick Start

離線驗證多集整稿的精確索引、切片和原始檔變更檢測：

```bash
python3 {技能目錄}/scripts/selftest.py
python3 {技能目錄}/scripts/episode_intake.py index <多集整稿> --out <episode-intake-index.json>
```

## 開始前

本技能可獨立安裝和執行。先讀取使用者明確提供的材料與本任務直接輸入；若當前目錄是
`short-drama` 專案且專案工具可用，可以讀取 `status` 並使用其釋出生命週期，但缺少 core
或任何其他技能都不是開發工作的阻斷條件。[階段契約](references/stage-contract.md) 給出
本階段邊界、製作形態輸入與規則表，無需讀取其他技能的檔案。

## 先判斷入口

1. **只有想法、題材或情緒目標**：完成方向探索，再建立創作簡報與故事引擎。
2. **已有梗概、小說、改編材料或系列筆記**：儲存來源並先列出已承諾事實、可改範圍、
   來源片段與待確認項。長材料先做語義分段、功能賬本和候選分集，不用正則人名/名詞命中
   直接釋出劇集或資產；不要偷換原意。
3. **方向已定，只需規劃分集**：讀取既有簡報與引擎，直接製作或修訂分集地圖。
4. **已有單集劇本**：不要為了流程完整而虛構開發材料。寫/改劇本交給 `$short-drama-write`；拆資產或後續製作可從相應技能直接進入。
5. **已有多集整稿，要生成或補分集地圖**：保留原檔案，只載入
   [多集整稿接入與斷點續跑](references/multi-episode-intake.md)。讓 Agent 按檔案實際結構決定
   邊界與本輪批次；工具只做精確索引、單集切片、校驗和續跑，不代寫創作判斷。

資訊足夠時直接工作。只有會改變主角、衝突引擎、結局承諾或改編邊界的缺口才需要提問。

## 每次執行

### 1. 鎖定創作者契約

讀取創作者輸入和已接受檔案，區分：

- 不可改的事實、主題、角色與結局承諾；
- 可探索的空白；
- 形式約束與製作邊界；
- 目標觀眾反覆能獲得的情緒、資訊或權力回報。

新專案複製 [creative-brief.md](assets/creative-brief.md)。若改動已接受事實，先展示語義差異與下游影響，不直接覆蓋。

### 2. 探索真正不同的方向

方向未定時，提出少量**機制不同**的候選：改變主角策略、對抗來源、代價或持續衝突方式，而不只是換標題、職業和措辭。方向明確時直接深化，不為湊選項製造偽差異。

每個候選都說明：戲劇承諾、主角追求、對抗機制、反覆回報、可升級的狀態、長線終止條件、主要製作負擔。讓創作者選擇或組合，並記錄取捨理由；未選方案不進入既定事實。

需要完整方法時讀取 [story-craft.md](references/story-craft.md)。題材已經確定時，可從
[genre-cards.md](references/genre-cards.md) 按索引取**一張**題材卡，用來校準該題材更常用的
壓力來源、場面顆粒與製作負擔；它是可被創作者一句話覆蓋的參考，不替代方向選擇，也不進入交付物。

若設定裡主角帶著一段已經發生過的經歷，或獲得了一套外部授權的能力，那是疊加在題材之上的
**前提裝置**，另讀 [premise-devices.md](references/premise-devices.md)——裝置取消阻力，
必須先給它邊界與代價。裝置不替代題材卡，也不為它單獨建題材。

### 3. 建立故事引擎

複製 [story-engine.md](assets/story-engine.md)，寫清：

- 壓力如何出現，主角通常如何應對；
- 對手或系統如何反制，主角為何不能輕易退出；
- 每輪衝突改變什麼，而不是怎樣重複得更響；
- 人物各自的目標、籌碼、底線和關係壓力；
- 哪種人物轉變或事實揭開會終結這個引擎；
- 視覺、聲音、場景規模和內容邊界。

連續劇、長篇改編或人物縱向變化較重時，再讀取
[serial-character-and-memory.md](references/serial-character-and-memory.md)：先建立只供
作者決策的前史儲備，選擇舊策略開始付出代價的敘事切入視窗，再記錄人物被捍衛的
信念、壓力測試、資訊許可權和跨集記憶。不要把前史儲備直接倒進首集對白。

### 4. 把系列運動落到分集

讀取 [episode-design.md](references/episode-design.md)，再複製 [episode-map.jsonl](assets/episode-map.jsonl)。每一集記錄進入狀態、開場、當集追求、阻力、方向性轉折、當集結果、資訊釋放、出去的壓力以及下一集必須繼承的事實。

先保證每集產生區域性戲劇結果、相鄰集能精確交接，再討論外部壓力/情感負荷的雙軌
節奏。集數、鉤子型別、是否反轉和高潮位置由創作者與專案決定。

### 5. 做所有者檢查並交接

在提交預覽前檢查：

- 引用的集、鋪墊和兌現記錄可找到，未決項被明確標記；
- 候選確實改變機制，選定方向貫穿簡報、引擎與分集地圖；
- 每次升級能指出權力、資訊、關係、暴露、資源、時間或代價的變化；
- 每集先兌現一部分當集承諾，再留下具體的決定、危險或問題；
- 沒有把格式偏好冒充普遍規律。

這些是所有者自檢，不是終審。展示創作者可讀的新增/修改摘要，請創作者接受後再作為下游來源；
需要品質結論時，把 `$short-drama-review` 作為後續單獨請求，優先由未參與當前版本創作的 reviewer 執行。

若專案需要導演闡述，本技能只產出 `專案開發/director-brief.md` 候選，並標明它準備
寫入的 `visual_direction` / `production_profile` 語義差異。創作者接受後，由
`$short-drama` 路由把選擇提升到 creator authority；開發技能不直接改寫該權威配置。

## 規則分級

- **`structural_invariant`**：本地可證明的引用、ID、顯式狀態矛盾；可由校驗器阻斷。
- **`reviewed_invariant`**：升級是否真實、承諾是否兌現等語義義務；由 reviewer 引用證據判斷。
- **`craft_default`**：通常有幫助的做法；創作者說明理由後可覆蓋。
- **`taste_option`**：鉤子、弧線、視角、結局氣質等選擇；不得單獨阻斷。

不要用固定的情節點、轉折時刻、篇幅比例或數量配方替代因果判斷。

## 產物與邊界

本技能只擁有：

- `專案開發/creative-brief.md`
- `專案開發/story-engine.md`
- `專案開發/director-brief.md`（專案需要時；僅為 creator authority 候選）
- `專案開發/adaptation-map.jsonl`（長材料改編時；只保留輸入 locator/span、
  去引用的功能摘要、候選去向與未決項，不復制原文；例見
  [adaptation-map.example.jsonl](assets/adaptation-map.example.jsonl)）
- `專案開發/series-arc.json`（專案需要時）
- `專案開發/episode-intake-index.json`（多集整稿接入時；可重建的機械索引，不是創作事實）
- `專案開發/episode-map.jsonl`

它不寫場景動作與臺詞，不拆資產，不寫圖片/影片提示詞，不生成媒體，也不簽發終審結論。劇本語義由 `$short-drama-write` 接管。

## 按需載入

- **承諾、引擎、人物壓力、升級與鋪墊兌現**：[story-craft.md](references/story-craft.md)
- **分集契約、因果節拍、集間交接與地圖修訂**：[episode-design.md](references/episode-design.md)
- **已有多集完整劇本/散稿，要避免整稿進入上下文並可中斷續跑**：
  [multi-episode-intake.md](references/multi-episode-intake.md)
- **人物驅動力、前史與切入、跨集變化、資訊許可權、雙軌節奏與恢復記憶**：
  [serial-character-and-memory.md](references/serial-character-and-memory.md)
- **有原材料、需要壓縮/合併人物場景/把資訊視覺化**：
  [adaptation-craft.md](references/adaptation-craft.md)
- **創作者提供對標作品、樣例劇本或提示詞，希望學習機制而非仿寫表達**：
  [creative-reference-intake.md](references/creative-reference-intake.md)
- **單元故事裡同一套機制被反覆執行，或中段開始重複、越寫越薄**：
  [mechanism-loop.md](references/mechanism-loop.md)
- **需要區分揭示、反轉、回報和鉤子，或按題材選壓力機制**：
  [reveal-reversal-payoff.md](references/reveal-reversal-payoff.md)
- **按題材選擇衝突推進方式、設計開場或規劃集尾鉤子時的定性案例方法**：
  [genre-and-hook-playbook.md](references/genre-and-hook-playbook.md)
- **已確定題材，需要該題材更常用的壓力、場面顆粒、鉤子取向與製作難點**：
  [genre-cards.md](references/genre-cards.md)（索引與召回規範；一次只讀一張卡）
- **主角帶著已知結果開局，或獲得外部授權的能力**：
  [premise-devices.md](references/premise-devices.md)（裝置層，疊加在題材卡之上）
- **起草專案級視覺方向與生產規則（導演闡述）**：
  [director-brief-craft.md](references/director-brief-craft.md)
- **本階段擁有什麼、繼承什麼、不越權什麼**：[stage-contract.md](references/stage-contract.md)
