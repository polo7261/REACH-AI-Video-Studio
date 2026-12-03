# Case-30：時尚快剪服裝廣告 · 真人 · 中/英/韓三語臺詞版

> 工作流：使用者提供一份日語 fashion ad prompt → Agent 分析運鏡 + 合規降敏 + 出三語臺詞版
> **路徑歸屬**：路徑 A 概念驅動（真人參考圖 + 快剪時尚廣告範式）+ 多語言臺詞變體
> **執行日期**：2026-06-03
> **新範式**：**時尚快剪能量運鏡（Fashion Fast-Cut）**——路徑 D 三範式（vlog/電影預告/體育解說）之外的第 4 種

---

## 0. 基礎資訊

- **簡稱**：時尚快剪服裝廣告·三語版
- **範式**：Fashion Fast-Cut 時尚快剪（快切+甩鏡+頻閃+glitch+freeze-frame）
- **時長 / 比例**：10s · 9:16 豎屏（時尚廣告豎屏原生）
- **參考圖**：@圖片1 真人模特（作唯一人臉/身份 + 服裝參考）
- **臺詞**：3 個版本——中文 / 英文 / 韓文
- **字符數**：三版均 ≤1900（精簡後實測，見第 5 節）

---

## 1. 原日語 prompt 分析

### 1.1 ✅ 運鏡亮點（值得保留並沉澱進 skill）

原 prompt 的**運鏡設計確實出色**，這套"時尚快剪能量運鏡組"可作為 skill 新增範式：

| 運鏡技巧 | 作用 |
|---------|------|
| **fast cuts synced to drums**（鼓點卡切） | 節奏能量，時尚廣告核心 |
| **whip pans**（甩鏡橫掃） | 段間高速轉場，凌厲感 |
| **snap zooms**（急推變焦到服裝細節） | 強調面料/造型，廣告賣點 |
| **white strobe flash frames**（白色頻閃過渡幀） | 節拍重音的視覺錘擊 |
| **glitch / frame skips**（故障/跳幀） | 潮流前衛感 |
| **low-angle hero shot**（低角度英雄鏡） | 氣場、剪影張力 |
| **wide-angle lean-in distortion**（廣角湊近畸變） | 打破第四面牆的親密衝擊 |
| **slow-mo hair brush**（慢動作甩髮） | 節奏對沖，柔化收尾 |
| **freeze-frame ending**（定格收尾） | 封面感、二刷鉤子 |

**剪輯公式**：本質是 `editing-rhythm.md` 的**脈衝式（噠噠噠—轟！）**——快切堆疊 + 頻閃重音 + 定格收束。

### 1.2 ⚠️ 合規問題（必須降敏，否則即夢 post-TNS 高風險）

原 prompt 有多處擦邊，按 `image-to-prompt.md` 合規清單屬**中-高風險**：

| 原 prompt 元素 | 風險 | 降敏處理 |
|---------------|------|---------|
| Extreme close-up of lips + ASMR whisper | 性暗示/ASMR 擦邊 | 改"看向鏡頭的自信特寫"，去 ASMR/去嘴唇極近 |
| 「バカみたいでしょ？」「でも、好きでしょ。」 | 挑逗臺詞（"但你喜歡吧"） | 改自信時尚臺詞，去挑逗 |
| fingers sliding into pocket/seam/**waistband** | 身體部位暗示 | 改"手整理衣領/袖口造型細節" |
| emphasize **silhouette / waist** | 身體凝視 | 改"服裝造型/面料/態度"，加護欄 |
| **air kissing** 收尾 | 性暗示 | 改"自信定格 pose" |

**降敏總策略**：保留全部運鏡能量，只把"性感挑逗"換成"時尚自信（fashion editorial）"，末尾加 `NOT a body-part closeup, no sexualized framing` 護欄。

---

## 2. 統一英文運鏡框架（三版共用）

> **為什麼用英文框架**：真人 fashion 廣告 + 強運鏡術語，英文表達更精準且利於真人化鎖定（沿用 case-23 驗證過的"真人場景英文框架"例外）。**僅臺詞三版切換語言**。

三版的臺詞和 voice 語言不同，其餘完全一致。

---

## 3. 三語版本 Prompt（精簡版 ≤1900）

### 3.1 中文臺詞版

```
Hyper-realistic 10s high-fashion commercial, vertical 9:16. Fast cuts synced to drums, handheld camera, high contrast, natural lighting, shallow depth of field, energetic rock beat with heavy drums and electric guitar. Whip pans, snap zooms, white strobe flash transition frames, subtle glitch effects.

REAL photorealistic human woman, natural skin texture and visible pores, NOT anime, NOT cartoon, NOT CG. Use @圖片1 as the ONLY face and outfit reference; keep her facial likeness, hairstyle and exact outfit consistent in every shot.

0-2s HOOK: medium-close shot, she looks confidently into the lens, slightly shaky handheld, a small confident smile. She says in Chinese: 「嘿，看這裡。」 Cut hard on a guitar drop.
2-4s BURST: rapid cuts on the drums, full-body confident stance, smash cut to a low-angle hero shot, white strobe flash, quick crouch as the camera drops with her, snap zoom to an outfit detail, hair moving, confident smirk.
4-7s PLAYFUL: erratic handheld, she leans toward the lens with slight wide-angle distortion, a quick spin with frame skips and glitch, a playful confident shrug. She says in Chinese: 「跟上我的節奏。」 Cut sharp on the beat.
7-10s ENDING: rhythm slows but stays intense, close-up of her hand adjusting a collar/sleeve detail, side-profile with a soft smile, hair brushing across her face in slow motion, she looks into the camera: 「這，就是我的風格。」 End on a white flash frame and a snap-zoom freeze-frame pose.

Audio: confident female Mandarin voice, energetic rock, punchy drums, electric guitar.
Style: high-fashion editorial, tasteful and confident, focus on outfit styling and attitude, NOT a body-part closeup, no sexualized framing. No text, subtitles, logos or watermark.
```

### 3.2 英文臺詞版

```
Hyper-realistic 10s high-fashion commercial, vertical 9:16. Fast cuts synced to drums, handheld camera, high contrast, natural lighting, shallow depth of field, energetic rock beat with heavy drums and electric guitar. Whip pans, snap zooms, white strobe flash transition frames, subtle glitch effects.

REAL photorealistic human woman, natural skin texture and visible pores, NOT anime, NOT cartoon, NOT CG. Use @圖片1 as the ONLY face and outfit reference; keep her facial likeness, hairstyle and exact outfit consistent in every shot.

0-2s HOOK: medium-close shot, she looks confidently into the lens, slightly shaky handheld, a small confident smile. She says in English: "Hey, look here." Cut hard on a guitar drop.
2-4s BURST: rapid cuts on the drums, full-body confident stance, smash cut to a low-angle hero shot, white strobe flash, quick crouch as the camera drops with her, snap zoom to an outfit detail, hair moving, confident smirk.
4-7s PLAYFUL: erratic handheld, she leans toward the lens with slight wide-angle distortion, a quick spin with frame skips and glitch, a playful confident shrug. She says in English: "Keep up with me." Cut sharp on the beat.
7-10s ENDING: rhythm slows but stays intense, close-up of her hand adjusting a collar/sleeve detail, side-profile with a soft smile, hair brushing across her face in slow motion, she looks into the camera: "This is my vibe." End on a white flash frame and a snap-zoom freeze-frame pose.

Audio: confident female English voice, energetic rock, punchy drums, electric guitar.
Style: high-fashion editorial, tasteful and confident, focus on outfit styling and attitude, NOT a body-part closeup, no sexualized framing. No text, subtitles, logos or watermark.
```

### 3.3 韓文臺詞版

```
Hyper-realistic 10s high-fashion commercial, vertical 9:16. Fast cuts synced to drums, handheld camera, high contrast, natural lighting, shallow depth of field, energetic rock beat with heavy drums and electric guitar. Whip pans, snap zooms, white strobe flash transition frames, subtle glitch effects.

REAL photorealistic human woman, natural skin texture and visible pores, NOT anime, NOT cartoon, NOT CG. Use @圖片1 as the ONLY face and outfit reference; keep her facial likeness, hairstyle and exact outfit consistent in every shot.

0-2s HOOK: medium-close shot, she looks confidently into the lens, slightly shaky handheld, a small confident smile. She says in Korean: "봐, 여기." Cut hard on a guitar drop.
2-4s BURST: rapid cuts on the drums, full-body confident stance, smash cut to a low-angle hero shot, white strobe flash, quick crouch as the camera drops with her, snap zoom to an outfit detail, hair moving, confident smirk.
4-7s PLAYFUL: erratic handheld, she leans toward the lens with slight wide-angle distortion, a quick spin with frame skips and glitch, a playful confident shrug. She says in Korean: "날 따라와." Cut sharp on the beat.
7-10s ENDING: rhythm slows but stays intense, close-up of her hand adjusting a collar/sleeve detail, side-profile with a soft smile, hair brushing across her face in slow motion, she looks into the camera: "이게 내 스타일이야." End on a white flash frame and a snap-zoom freeze-frame pose.

Audio: confident female Korean voice, energetic rock, punchy drums, electric guitar.
Style: high-fashion editorial, tasteful and confident, focus on outfit styling and attitude, NOT a body-part closeup, no sexualized framing. No text, subtitles, logos or watermark.
```

---

## 4. 三語臺詞對照

| 段落 | 中文 | 英文 | 韓文 |
|------|------|------|------|
| 0-2s Hook | 嘿，看這裡。 | Hey, look here. | 봐, 여기. |
| 4-7s Playful | 跟上我的節奏。 | Keep up with me. | 날 따라와. |
| 7-10s Ending | 這，就是我的風格。 | This is my vibe. | 이게 내 스타일이야. |

> 臺詞已統一降敏：去掉原版「好きでしょ（你喜歡吧）」的挑逗意味，改為**時尚自信**調性，三語保持同一人設。

---

## 5. 設計意圖 + 字符數實測

- **運鏡全保留**：原日語 prompt 的快切/甩鏡/頻閃/glitch/低角度/慢動作甩髮/freeze-frame 一個不少，時尚能量在線。
- **合規降敏**：ASMR 嘴唇特寫→自信鏡頭特寫；挑逗臺詞→自信宣言；waistband 觸摸→整理衣領造型；air kiss→定格 pose；加 fashion editorial 護欄。
- **真人化前綴**：REAL photorealistic + natural skin + NOT anime/CG，防止參考圖被帶成插畫感。
- **精簡說明**：v1 三版均超 2000（2149-2177），刪去重複修飾（documentary realism / 完整面料括號清單 / cinematic-yet-natural 等冗詞）後壓到 ≤1900。
- **前 2 秒生死線**：看鏡頭 + 自信臺詞 + 吉他重音切入，瞬間抓人。
- **二刷鉤子**：freeze-frame 定格收尾 = 封面感。

**字符數實測**（Python `len()`）：見本 case 提交時腳本輸出，三版均 ≤1900。

---

## 6. 執行建議

- **CLI 呼叫**：`image2video`（單圖真人參考，比例自動跟隨豎圖）；若參考圖非豎版，改 `multimodal2video --ratio=9:16`。
- **本 case 未實跑**（使用者暫未提供真人參考圖）——三版為可直接複製模板。
- **合規提醒**：即使已降敏，真人 + fashion + 快剪仍建議先 `seedance2.0fast_vip` 試片，確認 post-TNS 通過再升 1080p。

---

**報告完成時間**：2026-06-03
**報告人**：Claude（執行 Agent）