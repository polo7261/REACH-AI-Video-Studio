<div align="center">

# Seedance Prompt Skill

**一個面向字節跳動「即夢 Seedance 2.0」的影片 / 圖片提示詞生成 Agent Skill**

讓 AI Agent 幫你把「想拍什麼」翻譯成可直接出片的專業中文提示詞。

[![Skill](https://img.shields.io/badge/Type-Agent%20Skill-6E56CF)](SKILL.md)
[![Platform](https://img.shields.io/badge/Platform-即夢%20Seedance%202.0-0EA5E9)](https://jimeng.jianying.com)
[![Prompts](https://img.shields.io/badge/Prompts-中文-22C55E)]()
[![Cases](https://img.shields.io/badge/實測案例-30%2B-F59E0B)](experiments/cases)
[![License](https://img.shields.io/badge/License-MIT-64748B)](LICENSE)

[快速開始](#-快速開始) · [使用示例](#-使用示例) · [文檔](#-文檔) · [方法論](#-方法論亮點) · [作品](#-作品展示)

</div>

---

## 簡介

即夢 **Seedance 2.0** 是字節跳動的多模態 AI 影片生成模型，支援圖片 / 影片 / 音頻混合輸入，可生成 4–15 秒的高品質影片。

但**好提示詞和普通提示詞，出片效果天差地別**。本項目把平臺的完整能力體系、運鏡 / 剪輯 / 美學方法論，以及大量真實踩坑經驗，封裝成一個 **Agent Skill**——接入支援 [Agent Skills](https://docs.claude.com/en/docs/claude-code/skills) 規範的工具（如 Claude Code / Cursor）後，Agent 會在你提到影片生成時自動載入它，引導你產出可直接複製到即夢平臺的方案。

> 本倉庫是 **「Skill 本體 + 創意作品庫 + 研發日誌」三合一**——既能直接用，也完整記錄了方法論從「春節手工踩坑」一路迭代成生產工具的全過程。

## 目錄

- [核心特性](#-核心特性)
- [快速開始](#-快速開始)
- [使用示例](#-使用示例)
- [項目結構](#-項目結構)
- [文檔](#-文檔)
- [方法論亮點](#-方法論亮點)
- [作品展示](#-作品展示)
- [適用場景](#-適用場景)
- [貢獻](#-貢獻)
- [許可](#-許可)

## ✨ 核心特性

| 模塊 | 解決什麼 |
|:---|:---|
| 📷 **相機四維編碼系統**（Z/Y/X/F） | 從「關鍵詞記憶」升級為「座標思維」，精準控制任何鏡頭 |
| 🎨 **深度美學約束** | 對標 Octane / V-Ray 渲染品質 + 6 套冷暖色調系統 + 極簡先鋒構圖 |
| 🎬 **長影片生產流水線** | 角色卡 → 分鏡 → 逐鏡頭的完整前期流程（含 25 格流水線） |
| ✂️ **AI 素材剪輯節奏** | 六套剪輯公式 + AI 素材首尾修剪 / 色彩統一 / 畸變遮掩對策 |
| 🖼️ **圖片生成** | 角色卡片圖、首幀圖、關鍵幀圖的專業提示詞規範 |

**覆蓋 10 大平臺能力**：純文本生成 · 一致性控制 · 運鏡/動作復刻 · 創意/特效復刻 · 劇情補全 · 影片延長 · 聲音控制 · 一鏡到底 · 影片編輯 · 音樂卡點。

**四條生成路徑**：`A` 概念驅動（≤15s）· `B` 長影片流水線（>15s）· `C` 圖生影片 · `D` 分鏡板驅動。

## 🚀 快速開始

### 1. 獲取

```bash
git clone <repository-url> seedance
```

### 2. 安裝為 Agent Skill

將整個目錄放進你所用 Agent 的 Skills 搜尋路徑，例如：

```bash
# Claude Code（使用者級）
cp -r seedance ~/.claude/skills/seedance

# 或項目級（隨倉庫共享）
cp -r seedance <your-project>/.claude/skills/seedance
```

Agent 會讀取 [`SKILL.md`](SKILL.md) 頭部的 `description`，在你提到「即夢 / 影片提示詞 / 圖生影片 / 運鏡 / 剪輯」等場景時**自動載入**，無需手動呼叫。

> 具體的 Skills 目錄因工具而異，請以你使用的 Agent 工具文檔為準。

### 3. 開始使用

用自然語言描述需求即可，Skill 會引導你確認時長、比例、素材，併產出 2–3 個可直接複製到即夢平臺的版本。

```
幫我寫一段 15 秒的賽博朋克暴雨追逐影片提示詞
```

## 💡 使用示例

| 你說 | Skill 做什麼 |
|:---|:---|
| 「幫我寫一段 15 秒的仙俠戰鬥影片提示詞」 | 給出 2–3 個不同風格版本 + 首幀圖建議 |
| 「我有一張產品圖，想做旋轉展示廣告，豎屏 9:16」 | 走圖生影片路徑，先讀圖分析再出提示詞 |
| 「參考這個影片的運鏡風格，生成城市延時攝影」 | 用多模態參考能力復刻運鏡 |
| 「幫我把這段 8 秒影片延長到 15 秒」 | 給出平滑續拍的延長方案 |
| 「做一個 30 秒劇情短片，保持人物/場景不漂移」 | 走長影片流水線 + 一致性鎖定 + 剪輯方案 |
| 「我想要一種壓迫感的鏡頭，主角正面近景」 | 自動查情緒→座標速查表返回鏡頭公式 |
| 「這條影片我生成了 6 條素材，該怎麼剪？」 | 按六套剪輯公式推薦節奏方案 |

## 📁 項目結構

```
seedance-prompt-skill/
├── SKILL.md          # Skill 主文件（Agent 讀取執行的入口）
├── README.md         # 本文件
│
├── references/       # 📚 方法論文檔（Skill 執行依賴）
│   ├── platform-specs.md          # 平臺參數與限制
│   ├── examples.md                # 十大能力提示詞示例庫
│   ├── image-generation.md        # 圖片生成（角色圖/首幀圖）規範
│   ├── image-to-prompt.md         # 圖生影片（路徑 C）方法論 + 版權審查 SOP
│   ├── storyboard-driven.md       # 分鏡板驅動（路徑 D）方法論
│   ├── cli-integration.md         # dreamina CLI 集成（可選增值）
│   ├── creative-strategy.md       # 創意策略（≤15s 爆款模式）
│   ├── camera-codec.md            # 📷 相機四維編碼系統（Z/Y/X/F）
│   ├── aesthetic-constraints.md   # 🎨 深度美學約束（渲染+色調+構圖）
│   ├── production-pipeline.md     # 🎬 長影片流水線（含 25 格）
│   ├── editing-rhythm.md          # ✂️ AI 素材剪輯節奏（六套公式）
│   ├── long-video-strategy.md     # 超長影片分段生成策略
│   └── vocabulary.md              # 運鏡修飾詞 + 畫質/大氣詞庫
│
├── projects/         # 🎬 創意作品庫（用本 Skill 產出的完整項目）
│   ├── 黑神話-封神篇/   # 3A 質感短劇 IP 全案（選角立項片 + 5 個單角色片）
│   ├── 黑神話-其他/     # 潘金蓮 / 外賣員 / 打工人
│   ├── 短劇企劃/        # 城市戀人 / 寵物IP短劇 / 山海戰紀 / 無厘頭反轉段子
│   ├── 穿越萬象/        # 時間 / 空間 / 維度穿越三部曲
│   ├── 概念短片/        # 太極生萬物 / 時間扭曲者 / 一滴水的宇宙
│   └── 爆款實驗/        # 極簡爆款 / 調研爆款 / 延展創意集 / 測試清單 / 反饋延展
│
└── experiments/      # 🧪 研發與實測日誌（方法論是怎麼踩坑迭代出來的）
    ├── summary.md                 # 實測方法論總結（含即夢版權審查 SOP）
    ├── cases/                     # 30+ 個圖生影片實測案例（含完整迭代軌跡）
    └── templates/                 # case / summary 記錄模板
```

## 📚 文檔

| 想做什麼 | 看這裡 |
|:---|:---|
| 瞭解 Skill 完整能力與交互流程 | [`SKILL.md`](SKILL.md) |
| 精準控制鏡頭（景別/角度/運動） | [`references/camera-codec.md`](references/camera-codec.md) |
| 拉到商業級 / 電影級畫質 | [`references/aesthetic-constraints.md`](references/aesthetic-constraints.md) |
| 製作 >15 秒長影片 | [`references/production-pipeline.md`](references/production-pipeline.md) · [`long-video-strategy.md`](references/long-video-strategy.md) |
| 多片段剪輯節奏 | [`references/editing-rhythm.md`](references/editing-rhythm.md) |
| 用一張圖生成影片（路徑 C） | [`references/image-to-prompt.md`](references/image-to-prompt.md) |
| 分鏡板 / 多宮格驅動（路徑 D） | [`references/storyboard-driven.md`](references/storyboard-driven.md) |
| 生成角色圖 / 首幀圖 | [`references/image-generation.md`](references/image-generation.md) |
| 平臺參數與硬限制 | [`references/platform-specs.md`](references/platform-specs.md) |
| 實測方法論怎麼來的 | [`experiments/`](experiments/) |

## 🧠 方法論亮點

這套 Skill 的價值不在「提示詞模板」，而在一批**實測驗證過的方法論**：

- **相機四維編碼（Z/Y/X/F）**：用座標系而非零散關鍵詞描述鏡頭。兩條鐵律——每鏡頭最多雙軸運動；近景（Z1–Z3）+ X 軸大幅旋轉 = 崩臉陷阱。14 種情緒 → 座標速查表直接給公式。
- **史詩級畫質四件套**：品質錨定開頭 + 大氣連貫聲明 + 光影三層結構（光源→光行為→色調）+ 鏡頭汙染增強真實感。
- **六套剪輯公式**：呼吸式 / 心跳式 / 海浪式 / 子彈時間 / 脈衝式 / 靜默錘擊，配 AI 素材專屬五大對策。
- **極簡優先鐵律**：實測發現 300–500 字符的提示詞常比 1800+ 字符出片更好——「過度精細的提示詞反而是噪聲」。
- **即夢平臺內容審核 SOP**：經 8 小時 11 版二分法定位沉澱出的完整規避清單，專治提示詞被平臺誤判。詳見 [`experiments/summary.md`](experiments/summary.md)。

## 🎬 作品展示

`projects/` 收錄了用本 Skill 真實產出的完整項目，例如：

- **黑神話·封神篇** — 用提示詞「造」出一款不存在的 3A 大作的短劇 IP 全案（選角立項片 + 姜子牙/二郎神/妲己/聞仲/紂王 5 個單角色片）。
- **短劇企劃系列** — 城市戀人、寵物 IP 短劇、山海戰紀、無厘頭反轉段子等成片腳本。
- **穿越萬象 / 概念短片** — 時間·空間·維度穿越三部曲，太極生萬物、一滴水的宇宙等概念向短片。

## 🗺️ 適用場景

短劇與對白影片 · 電商產品廣告 · 仙俠/奇幻/科幻大製作 · 自然風光與旅行短片 · MV / 音樂卡點 · 科普教學可視化 · 品牌宣傳片。

## 🤝 貢獻

歡迎提交新的實測案例、方法論改進或平臺能力更新：

1. Fork 本倉庫並建立分支；
2. 新案例請用 [`experiments/templates/case-template.md`](experiments/templates/case-template.md) 模板，放入 `experiments/cases/`；
3. 方法論改動請同步更新對應的 `references/` 文檔；
4. 提交 Pull Request 並簡述改動動機與實測效果。

## 📄 許可

本項目以 [MIT License](LICENSE) 開源。

---

<div align="center">
<sub>提示詞內容與方法論基於即夢 Seedance 2.0 官方能力實測整理 · 不隸屬於字節跳動官方。</sub>
</div>
