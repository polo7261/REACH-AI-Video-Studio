# 廠商 logo 來源（F5：官方原圖、符號版 icon，不改色、不變形；有官方 SVG 者不用 PNG）

下載日期：2026-12-08。顯示規則：Registry `model_vendor`（模型層逐一標記，provider 層備用）；前端不依名稱猜測。

| vendor（開發商） | 位置 | 格式 | 官方來源 | 備註 |
|---|---|---|---|---|
| MiniMax | inline（`composer.js` `VENDOR_SVG.minimax`，viewBox 已裁至圖形 bbox） | SVG（官方 path，`currentColor` 單色） | https://www.minimax.io（官方圖形收錄於 simple-icons） | 聲波符號版；wordmark 棄用 |
| DeepSeek | inline（`VENDOR_SVG.deepseek`） | SVG（官方 path，`currentColor` 單色） | https://www.deepseek.com（收錄於 simple-icons） | 鯨魚符號版；wordmark 棄用 |
| 字節跳動（豆包） | inline（`VENDOR_SVG.bytedance`） | SVG（官方 path，`currentColor` 單色） | https://www.bytedance.com（收錄於 simple-icons） | 四豎條符號版 |
| 阿里通義萬相 | `static/brand/tongyi.png`（64×64，官方 favicon 原圖） | PNG（彩色）→ 前端 CSS 單色化（grayscale；Dark 反轉） | https://tongyi.aliyun.com（g.alicdn.com CDN favicon） | 官網未提供 SVG；找到官方 SVG 即替換 |
| Lightricks（LTX） | `static/brand/lightricks.png`（32×32，官方 favicon 原圖） | PNG（彩色）→ 前端 CSS 單色化 | https://www.lightricks.com（cdn.prod.website-files.com） | 官網未提供 SVG |
| 智譜 zhipu | — | — | — | 官方 SVG 未取得 → 通用圖示（glm 系列） |
| OpenFormosa | — | — | — | 官方 SVG 未取得 → 通用圖示（bluemagpie TTS） |

已移除：`liblib.png`（liblib 為供應商 LibTV，非開發商；其模型依 catalog_note 歸 bytedance）。
