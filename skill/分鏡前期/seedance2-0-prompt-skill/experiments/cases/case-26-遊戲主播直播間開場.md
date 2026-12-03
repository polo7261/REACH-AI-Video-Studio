# Case-26：Neon Heart Streamer 遊戲主播·直播間開場（真人版 + 臺詞）

> 工作流：角色卡驅動 · 無 prompt → Agent 設計場景
> **路徑歸屬**：模板 D 直播間第一人稱 + 真人化 + 直播口播
> **2026-05-29 主理人反饋**：v1 默片不知所云 → v2 真人化 + 直播開場口播 + 網紅鉤子

---

## 0. 基礎資訊

- **簡稱**：Neon Heart Streamer 遊戲主播·直播間開場
- **範式**：模板 D 直播間第一人稱 · 真人化 · 直播開場口播
- **時長 / 比例**：15s 9:16 豎屏（手機直播原生豎屏）
- **參考圖**：@圖片1 Neon Heart Streamer 角色卡（僅作服裝/造型參考，渲染成真人）
- **迭代版本**：**v2·真人化 + 直播口播臺詞 + 網紅鉤子**

---

## 1. v1 → v2 改動

| 維度 | v1 | **v2** |
|------|-----|------|
| 真人化 | 未強調 | **強力聲明 photorealistic real human, NOT anime/cartoon** |
| 視角 | 16:9 webcam | **改 9:16 豎屏**（手機直播原生）|
| 臺詞 | 無（默片）| **加完整直播開場口播**（最自然的口播場景）|
| 時長 | 10s | **15s**（直播口播資訊量最大，撐滿）|

---

## 2. 完整 Seedance Prompt（v2·真人版 + 臺詞）

```
Photorealistic vertical 9:16 live-stream opening, ~15s, from the viewer's view of a game streamer's phone camera. The subject must be a REAL photorealistic human woman with natural skin texture, visible pores and realistic hair — documentary realism, like real streaming footage. Use the character card ONLY for outfit, hairstyle and proportions; COMPLETELY re-render in real-life photographic style, IGNORE its art style. Absolutely NOT anime, NOT cartoon, NOT 2D, NOT 2.5D, NOT cel-shaded, NOT manga, NOT illustration, NOT 3D CG, NOT a game character.

Subject: an adult Asian woman with long black hair with pink highlights and a heart hair clip, wearing a black leather bomber jacket with a pink LIVE heart emblem and a pink crop top, with a streamer headset. Setting: cute home streaming room, pink-purple RGB lighting, LED keyboard and monitor behind her, plushies, pink LIVE neon sign, ring-light glow. Vertical phone-front-camera framing. A home gaming room, NOT a nightclub.

Timeline:
0-2s: She leans in with a bright excited smile, waves: "家人們晚上好呀！終於等到你們啦～"
2-5s: She adjusts her earpiece, points playfully: "今天直播間有大驚喜哦，記得雙擊點亮小紅心！"
5-8s: A cute finger-heart near her cheek, a wink: "新來的寶子先點個關注，別走丟啦～"
8-11s: She tilts her head, sends a blowing kiss, laughs brightly. Cute youthful energy, not erotic.
11-13.5s: Both hands into a heart gesture, pink LIVE neon brighter: "愛你們喲～"
13.5-15s: She settles back with a cheerful wink, hands on the keyboard: "好啦，我們準備開黑！" Freeze on her smile.

Audio: clear cheerful young female Mandarin voice, lively warm streamer tone, soft upbeat music, a subtle keyboard click.

Style: photorealistic, consistent realistic face, stable outfit, heart hair clip visible, a wholesome young adult streamer at home. No face morphing, extra fingers, distorted hands, extreme body focus, sexualized pose, minors, nudity, real brand logos or real game branding.
```

---

## 3. 設計意圖

**臺詞設計**（直播開場口播，最完整的網紅話術）：
- 開場 hook："家人們晚上好呀！終於等到你們啦～"（親切招呼）
- 互動引導："今天直播間有大驚喜哦，記得雙擊點亮小紅心！"（引導互動）
- 漲粉鉤子："新來的寶子先點個關注，別走丟啦～"（明確 CTA）
- 情緒收尾："愛你們喲～" + "好啦，我們準備開黑！"（拉近距離 + 引出正片）

**網紅鉤子**：直播間開場是抖音/直播平臺最經典的高互動場景——完整復刻"招呼 → 引導互動 → 漲粉 CTA → 情緒 → 引出正片"話術結構。15s 撐滿資訊量。

---

## 4. 五關掃描結果

| 關 | 項 | 結果 |
|---|----|------|
| 1 | 字符數 | **1893**（含超強真人化前綴，<2000）|
| 2 | 品牌詞 | ✓ 無 |
| 3 | 涉灰場景詞 | ✓ 無 |
| 4 | 夜場 BGM 詞 | ✓ 無 |
| 5 | 真人化聲明 | ✓ 已加（開頭+中段+結尾負面三重）|

---

**報告完成時間**：2026-05-29 21:46
**等待主理人**：跑 v2 驗證（預期爆款率最高：直播題材 + 完整口播）
