[![中文](https://img.shields.io/badge/%E4%B8%AD%E6%96%87-285444?style=for-the-badge)](README.md)
[![English](https://img.shields.io/badge/English-e2e6df?style=for-the-badge&labelColor=e2e6df&color=8b938a)](README.en.md)

# video-sync

把 [video-shots](../video-shots/) 的拉片資料和原片合成一條**能直接看的影片**：
一邊是畫面，一邊是這一鏡的分鏡資訊，**鏡頭切了資訊跟著切**，鏡頭表自動滾動並高亮當前這一鏡。

## 版式只看寬高比

| 原片 | 版式 | |
| --- | --- | --- |
| 橫版（寬 > 高）、方版 | **畫面在上，資訊在下** | `vstack` |
| 豎版（高 > 寬） | **畫面在左，資訊在右** | `hstack` |

豎版的樣子——輸出是 1580×1080 的近似 3:2，不是把豎片硬塞進 16:9 兩邊填黑：

<img src="assets/output-portrait.png" width="620" alt="左右版式">

兩個方向都保證**畫面原樣縮放、不裁不拉**，面板補足剩下的畫布。所有邊長取偶數（h264 的要求），
面板最短邊不低於 260px（再小字就放不下）。

預設**只縮不放**。但面板是跟著畫面區算的，原片太小面板也跟著小——640×360 的片子面板只有
640×288，四列誰也讀不了。這種時候 `--scale 2` 把畫面區放到 1280×720、面板放到 1280×576，
寬高比一分不動。詳見 [`references/layout.md`](references/layout.md)。

## 只截三張圖，動的部分交給 ffmpeg

面板上會變的只有兩樣：**滾到哪**、**哪一行亮**。所以既不逐幀截圖，也不一個鏡頭截一張：

```
量一次  每行的位置、列表視窗、整張表的高（瀏覽器量，腳本推不出來）
截三張  底板（表頭+進度條）、整張表壓暗的長圖、整張表全亮的長圖
合成    暗底長圖裁一個視窗 → 滾動；亮條長圖裁一行 → 高亮
```

53 鏡的片子截圖從 53 次降到 3 次（12 秒），換來的是**真正的連續動畫**。

**當前鏡頭釘在第二行**：第 1、2 鏡列表不動（高亮往下挪一行），**第 3 鏡起每切一次往上滾一行**。
切點處滾 0.45 秒到位就停住——長鏡頭裡一直爬只會晃眼。高亮條和視窗同一段緩動，一起滑過去。

行高**由內容決定**（描述長的行就高）。高亮條因此按行高分層：`crop` 的高度改不動，
所以出現幾種行高就建幾層，沒輪到的挪到畫面外。

四個踩過的坑寫在 [`references/layout.md`](references/layout.md) 裡：
`drawbox` 的表達式只在初始化時算一次（動不了）；把整片拼成一條大表達式，
ffmpeg 的解析器在一百來項上直接配置失敗（所以改用 `sendcmd`，每鏡一條小命令）；
裁窗口的 x 要和蓋回去的 x 是同一個值（不然整張表右移一個縮進、右邊的字被啃掉）；
沒輪到的高亮條要停到**整塊面板**之外（只躲開視窗的話會露在進度條上）。

## 佈局你隨便改

面板是一張 HTML 頁面，**長相全在 [`scripts/panel.css`](scripts/panel.css) 裡**——
改它就能改版式，不用碰腳本，也不用重新想截圖邏輯。改完重跑 `panels` 就是新版面。

| | |
| --- | --- |
| <img src="assets/panel-landscape.png" width="440"> | <img src="assets/panel-portrait.png" width="200"> |
| 橫版面板：表頭 + 四格（鏡號時間景別運鏡 / 畫面 / 畫面描述 / 節奏分析） | 豎版面板：同樣四格，窄而高 |

`panels` 還會順手寫一張 `panels/panel.html`——**瀏覽器打開就能預覽**，地址後加 `#S07` 換鏡頭。
兩種版式共用同一份 DOM，靠 `.panel` 上的 `.landscape` / `.portrait` 切 grid，
不寫第二份模板也就不會改了一邊忘了另一邊。約定見 [`references/panel-style.md`](references/panel-style.md)。

字號跟著面板尺寸走（`base = clamp(12, min(寬/38, 高/26), 26)`），所以 CSS 裡**一律用 rem**——
導出的是影片，螢幕上舒服的 13px 在手機上播就是一團糊。

## 用法

```bash
# 0. 先有 video-shots 的產出：shots.json（+ frames/ 當縮略圖）

# 1. 只算幾何，不動影片（幾秒出結果，先確認尺寸再往下走）
node scripts/video-sync.mjs plan shots.json --video clip.mp4

# 2. 渲面板：三張圖 + 一張可預覽的 panel.html
node scripts/video-sync.mjs panels shots.json --video clip.mp4 --frames frames --lang zh

# 3. 合成（音軌照搬原片）
node scripts/video-sync.mjs compose shots.json --video clip.mp4 -o out.mp4

# 或者一條龍
node scripts/video-sync.mjs export shots.json --video clip.mp4 --frames frames -o out.mp4
```

調版式：`--panel <比例>`（橫版是面板高÷畫面高，預設 0.8；豎版是面板寬÷畫面寬，預設 1.6）、
`--scale <倍數>`（畫面區放大幾倍，預設 1 = 只縮不放；小素材靠它把面板撐開）、
`--width` / `--height`（畫面區上限）、`--crf`（品質）、`--ease`（切點緩動秒數）、
`--anchor`（當前鏡頭釘第幾行，預設 1 = 第二行）、`--lang zh|en`。

依賴：`node` >= 18（只用標準庫）+ `ffmpeg` / `ffprobe` + 一個無頭瀏覽器
（Chrome / Chromium / Edge，`--chrome` 可指路徑）。**零 npm 依賴、零 API key。**

## 驗收不能只看「沒報錯」

合成完至少抽三幀，看**畫面屬於哪一鏡、面板上的鏡號是不是同一個、高亮行有沒有跟著走**：

```bash
for t in 5 30 60; do ffmpeg -v error -y -ss $t -i out.mp4 -frames:v 1 -q:v 3 /tmp/check-$t.jpg; done
```

對不上通常是 shots.json 和原片不是同一條。

## 自測

```bash
node scripts/selftest.mjs
# ✅ 122 項斷言全部通過
```

不碰 ffmpeg、不開瀏覽器，查的是：幾何（橫/方/豎、偶數邊長、上下限、旋鈕、讀不出寬高就報錯）、
面板頁面的資料契約（詞表與節奏角色下發中文名而不是枚舉鍵、縮略圖有才給、`<script>` 轉義）、
動畫命令（每條都必須短、長鏡頭滾完就夾住、`--ease` 生效）、
ffmpeg 參數（vstack/hstack、`setsar=1`、三張靜態圖都要 `-loop`、無聲片不接音軌、原片必須是 0 號輸入）。

## 和 video-shots 的關係

```
video-shots  →  shots.json + frames/  →  video-sync  →  out.mp4
（拉片：鏡頭拆解與標註）                  （合成：畫面 + 資訊）
```

**兩個 skill 各自獨立**：四張詞表在這邊**自帶一份**，不跨目錄 import——skill 要能整個拷走。
代價是 `video-shots` 那邊加了新詞，這邊也要加一次，否則顯示成枚舉鍵。

## 成片長這樣

287.4 秒的英文片段 + 46 鏡分鏡資訊，1280×1296（原片 640×360，`--scale 2` 放大）。
鏡頭切了資訊跟著切，列表往上滾、高亮跟著滑：

<video src="https://github.com/eternityspring/reelbench-skills/raw/main/demo-sync/demo-en-sync.mp4" controls muted playsinline width="760"></video>

播放器沒出來就直接下載：[`demo-sync/demo-en-sync.mp4`](../../demo-sync/demo-en-sync.mp4)
