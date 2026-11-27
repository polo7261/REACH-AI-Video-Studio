# 分鏡與 Unit

一個 Unit = 一次可生成的鏡頭。時長必須落在所選模型能力內（見 model-capabilities.md；例：wan22-i2v 約 5s）。超過就拆 Unit。

Unit 欄位（22）：
id、序號、標題、時長、畫幅、場景、角色、動作、景別、運鏡、特效（vfx preset id 或空）、首幀來源、尾幀來源、image prompt、video prompt、negative prompt、模型、供應商、音效、轉場、狀態、備註。

規則：
- 先定首幀（image），再 I2V 生成動態；I2V 模型必須有首幀。
- 轉場（cut / match-cut / fade）在剪輯層，不要塞進單一 prompt。
- 總時長＝各 Unit 時長加總（扣除重疊轉場），與 brief 對帳。
