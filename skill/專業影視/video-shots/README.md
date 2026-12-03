[![中文](https://img.shields.io/badge/%E4%B8%AD%E6%96%87-285444?style=for-the-badge)](README.md)
[![English](https://img.shields.io/badge/English-e2e6df?style=for-the-badge&labelColor=e2e6df&color=8b938a)](README.en.md)

# video-shots

給成片**拉片**：把一條影片拆成逐鏡頭的分析表——**時長、景別、類別、運鏡、畫面、節奏**。

前提刻在骨子裡：**鏡頭邊界是量出來的，不是看出來的。** 模型看影片最不可靠的就是報時間，
所以這裡劃一條死線，兩邊各幹各的：

```
代碼量：切點（ffmpeg 場景檢測）→ 時長（切點相減，兩位小數）→ 實測運動（逐幀差分中位數）
模型判：景別 → 類別 → 運鏡 → 畫面 → 節奏  ← 只有這幾件事是模型的活
代碼查：15 道品質門逐條對賬              ← 判錯的當場攔下
```

![shots-report.html](assets/report.png)

**報告是一個單文件交互頁**：內嵌播放器（播放時同步高亮鏡頭、點鏡頭跳轉、時間軸按進度填充）、
鏡頭節奏帶、可搜尋可篩選可排序的鏡頭表（列表 / 卡片兩種視圖、首尾關鍵幀並排、點圖開大圖）、
統計分佈、出場人物、品質檢查。零外部依賴，離線雙擊能開。

樣式和交互是 `scripts/report.css` 與 `report.js` 兩份**可以直接編輯的資產**，
render 時整段內聯——改報告的長相不用碰生成器，頁面上的每個數字都從 `shots.json` 算：

<img src="assets/report-mobile.png" width="380" alt="窄屏下的鏡頭表">

## 最硬的一道門：運鏡對賬像素

攝影機真動了，像素不可能不變。所以「聲稱推/拉/搖/移/跟，**實測幀間變化接近 0**」這一向
**直接攔**——這是模型拉片最常見的幻覺，一攔一個準。

反過來（聲稱固定、實測很動）**不攔**，只出提示：固定機位前面有人跳舞，幀間差一樣會爆。
**誤攔的門比沒有門更糟**，所以這道門只守它守得住的那一向。

```
✅ 運鏡實測對賬
提示（不攔）：
   · S46：寫的是「固定」，實測幀間變化 12.3 偏高——若是主體在動就對，若是機位在動要改運鏡
```

## 看片靠聯繫表，不是一張張翻

每鏡抽兩張關鍵幀——**起手幀 a**（進入 15% 處）和**收尾幀 b**（85% 處），各拼成一張聯繫表：

- **a 表看內容**：一屏二十幾個鏡頭，這一段在講什麼一眼就有數
- **b 表看運鏡**：同一格前後對照，取景變了是推拉搖移，取景沒變只有人動了是固定機位

只在判不準的那幾個鏡頭上回去看單幀。一張張翻完整部片是浪費額度。

## 檢測漏刀多刀，用 recut 修，不用手改

場景檢測必然在兩個地方出錯：**疊化和暗場對暗場漏刀**，**手持晃動和閃光多刀**。

```bash
node scripts/video-shots.mjs recut shots.json --track track.json \
  --split 63.5 --split 127.37 --merge 45.97 > shots.new.json
```

自動重編號、重算時長與實測運動，補的刀記進 `manualCuts`。**邊界沒動過的鏡頭標註原樣保留；
被拆被並的清空標註並在 note 裡寫明出身**——這兩半是不是一回事，得重新看畫面。

手改 `start` / `end` 挪刀過不了 `boundary` 門：**自己加的刀必須聲明**。

## 品質門：15 道，全是代碼

與被學習的那套主張一致：**checklist 交給模型自覺是靠不住的**。

| 門 | 規則 |
| --- | --- |
| **時間軸連續** | 按時間排序、首尾相接、從 0.00 開始、收在片尾（容差可配） |
| 時長自洽 | `seconds` = `end − start`；短於 0.3 秒的鏡頭必須在 note 裡說明是閃切還是檢測碎片 |
| 鏡號紀律 | `S01` 起、兩位補零、連號——鏡號就是關鍵幀文件名 |
| 景別 / 類別 / 運鏡 | 三張詞表逐個對賬，空著不填也攔 |
| 轉場枚舉 | 可省略；寫了就得在表裡 |
| **畫面描述可核對** | 夠長（中文 ≥12 字 / 英文 ≥8 詞）+ 空話詞表（「氛圍感」/ "visually stunning"）+ 不許「這個鏡頭…」/ "This shot…" 開頭 |
| **畫面描述不重複** | 兩鏡一字不差 = 沒看第二眼 |
| 主體對賬 | `subjects` 的編號必須在 `cast` 裡；沒建 cast **明說跳過** |
| **類別要有證據** | 對話必須有臺詞、字卡必須有畫面文字、反應必須寫是誰在反應、空鏡裡不許有人 |
| **運鏡實測對賬** | 聲稱大幅運鏡卻實測幾乎不動 → 攔（只守這一向）。沒給 `--track` **明說跳過** |
| **邊界來自檢測** | 每個邊界要麼來自 `seedCuts`，要麼寫進 `manualCuts`。憑空挪刀過不去 |
| 關鍵幀齊全 | 報告要嵌圖，缺圖**明說缺**，不猜不騙 |
| **節奏分析可核對** | `rhythm` 是可選字段，但**整片標或整片不標**；標了就得寫清觀眾這一刻看到什麼，空話照攔 |

自測裡每道門都有**擊穿用例**——證明它真的會攔：

```bash
node scripts/selftest.mjs
# ✅ 449 項斷言全部通過（15 道門每道都有擊穿用例）
```

## 用法

```bash
# 1. 切點與時長（看一眼 stderr 的鏡頭數，不對就調 --threshold 重跑）
node scripts/video-shots.mjs seed video.mp4 --track track.json --title "片名" > shots.json

# 2. 關鍵幀與聯繫表
node scripts/video-shots.mjs frames shots.json --video video.mp4
node scripts/video-shots.mjs sheet  shots.json --cols 4 --rows 6
node scripts/video-shots.mjs sheet  shots.json --cols 4 --rows 6 --pick b

# 3. 看聯繫表，逐批填 景別 / 類別 / 運鏡 / 畫面（模型的活）

# 4. 漏刀補刀、多刀並刀
node scripts/video-shots.mjs recut shots.json --track track.json --split 63.5 > shots.new.json

# 5. 校驗（有違規退出碼 1）
node scripts/video-shots.mjs validate shots.json --track track.json --frames frames

# 6. 出表與報告（--video 給報告裡的播放器指原片）
node scripts/video-shots.mjs render shots.json --md   --track track.json > shots.md
node scripts/video-shots.mjs render shots.json --html --track track.json \
  --video ../video.mp4 > shots-report.html
```

所有命令都認 `--lang zh|en`：門的名字、違規資訊、命令行輸出、報告界面、四張詞表全跟著切。
`seed --lang en` 會把 `lang: "en"` 寫進底稿，後面的命令不帶 `--lang` 也跟著走英文——
連 `recut` 補刀寫的 `note`、英文表格里的標點都是半角的。
**畫面描述的判據跟著描述本身的語言走**——中文數字數（≥12 字），英文數詞數（≥8 詞），
空話詞表（「氛圍感」/ "visually stunning"）和廢話開頭（「這個鏡頭…」/ "This shot…"）各一套。

依賴：`node` >= 18（只用標準庫）+ `ffmpeg` / `ffprobe`。**零 npm 依賴、零 API key。**

## 自帶樣例

`examples/demo-shots.json`：一條 202.9 秒 AI 短片的完整拉片。

| | |
| --- | --- |
| 鏡頭數 | 53 |
| 平均 / 中位鏡長 | 3.83 秒 / 3.16 秒 |
| 最短 / 最長 | 0.33 秒（雪地奔跑的閃切） / 16.06 秒（結尾光柱下的長鏡頭） |
| 每分鐘切次 | 15.7 |
| 類別大頭 | 對話 58%、反應 10%、插入特寫 9% |
| 節奏大頭 | 遞進 13 鏡、收口 6 鏡、重音 6 鏡；鉤子落在開篇三鏡與「染上 AI」那句臺詞上 |
| 運鏡大頭 | 固定 55%、手持微晃 42% |
| 補刀 | 10 刀（疊化與片尾字卡各佔一半），全部記在 `manualCuts` 裡 |
| 品質門 | 15 道全綠，留著兩條提示當範例（運鏡實測偏高、片尾連著六鏡節奏發平） |

它是品質基準，也是自測夾具。

## 自己跑一遍

倉庫根目錄的 `demo-report/` 就是這條樣例的**完整產物**（報告 + 106 張關鍵幀 + 主資料），
雙擊 `shots-report.html` 就能看。想從零復現：

```bash
node scripts/video-shots.mjs seed ../../demo-video.mp4 --threshold 0.15 --track track.json > shots.json
```

## 來源

skill 的寫法、報告的界面語言、「品質門全部由代碼確定性檢查」的主張，
學自 [eternityspring/shuohao-skills](https://github.com/eternityspring/shuohao-skills)（Apache-2.0）。
方法論已內化成本目錄自己的 `references/`——**本 skill 自包含，不依賴任何外部 skill**。

那套 skill 做的是「小說 → 分鏡 → 影片」的正向管線；這一個是反向：**成片 → 鏡頭表**。
兩邊的 `size` / `camera` 詞表可以對得上，拉片的產物能直接當仿寫的參考。
