# Remotion 字幕疊層

`$short-drama-edit` 的**可選**字幕渲染路線。預設路線是 ffmpeg + libass，零依賴；這一條排版
更好，但要裝 Node 依賴，而且慢得多、吃記憶體——先看下面的「代價」。

## 為什麼會有第二條路

ASS 的字號是相對 `PlayRes` 的單位，渲染時再縮放一次，這層間接每次都要重推一遍，推錯了
在數字上看不出來（見[聲音、字幕與音樂](../../references/sound-and-subtitles.md)）。這裡字號、
描邊、行距、安全區、折行都是 CSS，寫的是畫面畫素，改完在 `npx remotion studio` 當場能看。

## 裝一次

工作區在**專案之外**（預設 `~/.cache/short-drama-edit/remotion`）。`edit_tool.py` 每次執行都會
把本目錄的原始碼同步過去，所以要改排版就改這裡的 `src/`，不要改工作區裡的副本——它會被覆蓋。

```bash
cd ~/.cache/short-drama-edit/remotion && npm install
```

`node_modules` 不進專案也不進本倉庫。

## 用

```bash
python3 <本技能目錄>/scripts/edit_tool.py render <劇集/EP001> --project-root <project> --subtitles remotion
```

它渲染出一段**透明**的字幕層（VP8 + alpha），再由 ffmpeg 疊到未經改動的畫面上。畫面本身
不經過瀏覽器重繪，所以不多一次畫質損失。

## 代價

疊層**逐幀**渲，長度等於整部成片：一分鐘豎屏片一千多幀 1080×1920，每幀一次無頭瀏覽器
截圖，沒字幕的幀照渲。透明還要求 PNG 抓幀加 VP8 編碼，Remotion 的效能文件把這兩樣都列為
慢環節。預設路線是一次濾鏡的事，這條是分鐘級。

記憶體才是會出事的地方。Remotion 預設按 CPU 核數開瀏覽器例項，每個各持一整幀——10 核 8 GB
的機器上記憶體打滿，整機停止響應，本套件就這麼卡死過一次。所以 `edit_tool.py` 固定傳
`--concurrency`，預設 2。要提高先量本機，別憑核數拍：

```bash
cd ~/.cache/short-drama-edit/remotion && npx remotion benchmark
```

## 許可證

Remotion 個人與小團隊免費，超出規模需商業授權，條款以 [remotion.dev](https://www.remotion.dev/)
為準。本套件是 MIT，不包含也不代理這項授權，也不會替你安裝它——缺依賴時只報錯並給出命令。
預設路線不涉及這件事。

## 檔案

| 檔案 | 作用 |
|---|---|
| `src/schema.ts` | 疊層的輸入形狀：cues、畫幅、fps、字號與安全區比例 |
| `src/Subtitles.tsx` | 排版本身。所有尺寸都是畫面高度的比例，同一組數值對 768×1344 和 1080×1920 都成立 |
| `src/Root.tsx` | 合成註冊；畫幅、幀率、時長由呼叫方透過 `--props` 傳入 |
| `src/font.ts` | 渲染前等字型就緒，並驗證字型族真的存在——裝不上時報錯，而不是悄悄換一款字型出片 |
| `remotion.config.ts` | 固定成帶 alpha 的輸出，疊層必須透明 |
