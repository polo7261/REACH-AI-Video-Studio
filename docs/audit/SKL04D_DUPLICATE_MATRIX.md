# SKL-04D：重複能力稽核（Duplicate Capability Matrix）

- **日期**：2026-12-05
- **分支**：`feat/skl-04-normalization`
- **範圍**：全部 297 個 Skill
- **性質**：**唯讀稽核**。不得刪除、合併或停用任何 Skill。
- **方法**：12 項碰撞檢查 + 5-gram shingle Jaccard 相似度

---

## 0. 檢查方法

| # | 檢查項 | 方法 |
|---|---|---|
| 1 | 目錄 slug 碰撞 | 掃 `skill/*/*/` 目錄名 |
| 2 | frontmatter name 碰撞 | 解析 SKILL.md frontmatter `name` |
| 3 | metadata.legacy_name 碰撞 | 解析 `metadata.legacy_name` |
| 4 | 完整 skillKey 碰撞 | 讀 `meta.json` `skillKey` 全字串 |
| 5 | skillKey hash 前綴碰撞 | 取 `skillKey` 中的 32-hex 段 |
| 6 | SKILL.md 完整 SHA256 重複 | 全檔 sha256 |
| 7 | 正文 SHA256 重複 | frontmatter 閉欄後內容 sha256 |
| 8 | 正規化文字相似度 | 去空白＋小寫後 5-gram shingle Jaccard |
| 9 | 語意及能力重複 | 逐組比對 description 與正文能力段 |
| 10 | Trigger 條件衝突 | 比對「適用／使用時機／輸入」段落 |
| 11 | 來源相同但分類不同 | 結合 5 與目錄分類 |
| 12 | Skill References 與既有依賴 | 掃 `data*/**/*.json` 的 skill_references |

**相似度計算方式**：正規化（移除所有空白、轉小寫）→ 5-gram shingle 集合 → Jaccard = |A∩B| / |A∪B|。
先以反向索引篩出共同 shingle ≥ 30% 的候選，再精算 Jaccard（避免 O(n²) 全量比對）。

**重要限制**：
- SHA256 不同**不代表**能力不重複（DUP-001、DUP-003 皆 SHA256 不同但內容同源）。
- 完整 skillKey 無碰撞**不代表** hash 前綴或來源無關聯（31 組前綴碰撞即為例證）。
- 相似度僅為輔助訊號，最終分類需人工判讀能力與觸發條件。

---

## 1. 碰撞檢查結果

| # | 檢查項 | 結果 |
|---|---|---|
| 1 | 目錄 slug 碰撞 | **0** |
| 2 | frontmatter name 碰撞 | **0**（SKL-04A 已消除原 `painting-film-director` 碰撞） |
| 3 | metadata.legacy_name 碰撞 | **1** → DUP-002 |
| 4 | 完整 skillKey 碰撞 | **0** |
| 5 | skillKey hash 前綴碰撞 | **31 組**（見 §3） |
| 6 | SKILL.md 完整 SHA256 重複 | **0** |
| 7 | 正文 SHA256 重複 | **0** |
| 8 | 正規化文字相似度 ≥ 0.35 | **6 組**（見 §2） |
| 12 | Skill References 帶 sha256 | **0 筆**（全庫 `data*/**/*.json` 掃描；無既有引用受影響） |

---

## 2. 重複能力矩陣

### DUP-001：oriental-celestial-palace-xieyi ↔ oriental-celestial-palace-designer

| 欄位 | 內容 |
|---|---|
| **Skill A** | `分鏡前期/oriental-celestial-palace-xieyi`（425 行） |
| **Skill B** | `自媒體口播/oriental-celestial-palace-designer`（283 行） |
| **原始來源** | 同源。skillKey hash 前綴皆為 `c6c2e10b3efe4fd881c52b3eb403b2fa` |
| **歷史名稱** | A 的 frontmatter name 原為 `tiangonxieyi`（SKL-04A 已對齊並存 `metadata.legacy_name`）；B 原名即 slug |
| **識別鍵** | A: `oriental-celestial-palace-xieyi-c6c2e10b…`；B: `oriental-celestial-palace-designer-c6c2e10b…` |
| **相似度** | Jaccard **0.501**（5-gram shingle，正規化後）；SHA256 不同 |
| **能力差異** | A 為「東方天宮、雲海宮闕與仙境建築」（最佳化版，內容較長 425 行）；B 為「東方神域天宮」（283 行，含 `openai.yaml.md` 額外檔）。核心流程、配色氣候選擇、6-8 組提示詞產出皆相同 |
| **觸發條件** | 兩者觸發段幾乎逐字相同：「當使用者要圖片、圖片提示詞、圖生影片提示詞或一組成片方向時，在配色已知後輸出成組提示詞」 |
| **既有引用** | 無（全庫 skill_references 為空） |
| **分類** | **NEAR_DUPLICATE** + **SHARED_SOURCE** + **TRIGGER_CONFLICT** |
| **建議保留方式** | 兩者皆保留（本輪不得合併）。建議 SKL-05 決定：是否合併為單一 Skill 並以 `metadata.variant` 區分「最佳化版」與「原版」 |
| **Cangjie 重新蒸餾** | **適合**。兩者為同一能力的兩個版本，蒸餾時應合併為一個 Capability Bundle，並保留版本差異記錄 |
| **名稱標準化影響** | SKL-04A 對齊後兩者 name 各自成為 slug，**舊名稱關係（`tiangonxieyi`）不再直接可見**——本 Finding 保留該歷史證據 |

---

### DUP-002：famous-painting-animator-prompter ↔ fpv-painting-voyager

| 欄位 | 內容 |
|---|---|
| **Skill A** | `動畫動漫/famous-painting-animator-prompter`（138 行） |
| **Skill B** | `動畫動漫/fpv-painting-voyager`（163 行） |
| **原始來源** | 同源。SKL-04A 前兩者 frontmatter `name` **皆為 `painting-film-director`**（名稱碰撞） |
| **歷史名稱** | `painting-film-director`（兩者共用；SKL-04A 後皆存於 `metadata.legacy_name`） |
| **識別鍵** | A: `famous-painting-animator-prompter-95e64063a8554776b2038eae7d0e3f4d`；B: `fpv-painting-voyager-aacc3f470d8b4177900495733c7b74a5`（hash 前綴不同，但 name 曾碰撞） |
| **相似度** | Jaccard **0.792**（5-gram shingle）；SHA256 不同 |
| **能力差異** | **description 幾乎逐字相同**（僅「迴歸」vs「回歸」、一個空格差異）。A 為「穿越世界名畫Skill」；B 為「FPV視角穿越名畫」。B 行數較多（163 vs 138），A 有 `user-invocable: true` |
| **觸發條件** | 核心設定逐字相同：「原畫是一段真實電影在某個瞬間被凍結的一幀。影片從真人現實世界開始，反向演繹名畫定格前的故事…」 |
| **既有引用** | 無 |
| **分類** | **NEAR_DUPLICATE** + **TRIGGER_CONFLICT** |
| **建議保留方式** | 兩者皆保留。**這是同一份內容的兩個副本**（非僅名稱碰撞）。建議 SKL-05 合併為單一 Skill |
| **Cangjie 重新蒸餾** | **適合**。應合併為一個 Capability Bundle |
| **Git 歷史證據** | `d1633b8`（SKL-04A 前）：<br>A sha256 `08d17709f04d28a3…`<br>B sha256 `444d0b979e7032e4…`<br>兩者 frontmatter `name` 皆 `painting-film-director` |

---

### DUP-003：lighting-time-weather-skill-v1-00 ↔ lighting-weather-conditions

> **本 Finding 為 SKL-04D 新發現**。SKL-04B2 處理 `lighting-weather-conditions` 的 frontmatter
> 殘骸時，未察覺其舊名 `lighting-time-weather-skill` 正是另一個目錄的 slug 前綴。

| 欄位 | 內容 |
|---|---|
| **Skill A** | `視覺風格/lighting-time-weather-skill-v1-00`（131 行，**無 skillKey**） |
| **Skill B** | `專業影視/lighting-weather-conditions`（131 行） |
| **原始來源** | 同源。A 由 SKL-03（`39a801f`「自 Skills 整理版匯入 38 個 Skill」）匯入；B 為既有 Skill |
| **歷史名稱** | B 的 frontmatter 殘骸含 `name: lighting-time-weather-skill`（SKL-04B2 已存為 `metadata.legacy_name`）；A 的 slug 為 `lighting-time-weather-skill-v1-00` |
| **識別鍵** | A: **無 skillKey**（meta.json 缺此欄）；B: `lighting-weather-conditions-ef40fcd188c64418aa1c460553cc87b0` |
| **相似度** | Jaccard **0.912**（**全庫最高**）；SHA256 不同；行數相同（131）；`cn_tc` 皆為「光影時刻與天氣」 |
| **能力差異** | **簡繁雙版本**：A 用「通過」「畫素」「觀看優先級」「更高清/局部參考」；B 用「透過」「像素」「觀看優先順序」「更高畫質/區域性參考」。其餘內容相同（含作者署名「抖音-六萬的旅行」） |
| **觸發條件** | 逐字相同：「對已有場景底圖先做可行性分析…適用於日出、白天、黃金時刻、日落、藍調時刻、夜晚、晴天、陰天、雨、霧、雪…不用於從零建立場景…」 |
| **既有引用** | 無 |
| **分類** | **NEAR_DUPLICATE** + **SHARED_SOURCE** + **TRIGGER_CONFLICT** |
| **建議保留方式** | 兩者皆保留。A 為簡中原文、B 為繁中化版本，**分類不同**（視覺風格 vs 專業影視）會造成使用者在兩個分類看到同一 Skill。建議 SKL-05 決定：以繁中版為主、簡中版改為語言變體（`SKILL.zh-Hans.md`），或合併 |
| **Cangjie 重新蒸餾** | **適合**。應合併為一個 Capability Bundle，並以語言變體機制處理簡繁差異 |
| **額外發現** | A **無 skillKey**（39 筆無 skillKey 的 Skill 之一，見 §4） |

---

### DUP-004：nanpin-duanju-bianju ↔ nvpin-duanju-bianju

| 欄位 | 內容 |
|---|---|
| **Skill A** | `短劇漫劇/nanpin-duanju-bianju`（84 行，**無 skillKey**） |
| **Skill B** | `短劇漫劇/nvpin-duanju-bianju`（82 行，**無 skillKey**） |
| **原始來源** | 同源（同為短劇編劇模板，無 skillKey 故無法由 hash 判定） |
| **歷史名稱** | 無 legacy_name（兩者 name 皆等於 slug） |
| **識別鍵** | 皆無 skillKey |
| **相似度** | Jaccard **0.405**；SHA256 不同 |
| **能力差異** | A 為「男頻短劇編劇」；B 為「女頻短劇編劇」。流程相同（輸入需求 → 型判定 → 皮膚對映 → 賽道定位 → 讀 references → 套結構生成大綱 → 過審稿清單）。B 另有「女頻尤其注意：不要被『爽點密集』帶偏成空洞打臉」；A 有「不要用本 skill 硬寫長文正文」 |
| **觸發條件** | 輸入條件逐字相同：「一個原創需求，或一部待判定的小說/設定」。**觸發條件無法區分男女頻** |
| **既有引用** | 無 |
| **分類** | **CAPABILITY_OVERLAP** + **TRIGGER_CONFLICT** |
| **建議保留方式** | 兩者皆保留（男頻／女頻為不同受眾，能力有別）。但**觸發條件重疊**——使用者說「寫短劇大綱」時無法判斷該選哪個。建議 SKL-05 為兩者補上明確的受眾觸發條件 |
| **Cangjie 重新蒸餾** | **部分適合**。可合併為「短劇編劇」Capability Bundle 並以參數區分男女頻，但須保留各自的賽道定位與審稿清單差異 |

---

### DUP-005：semi-realistic-female-3d-modeler ↔ semi-realistic-male-character-modeler

| 欄位 | 內容 |
|---|---|
| **Skill A** | `動畫動漫/semi-realistic-female-3d-modeler`（19 行） |
| **Skill B** | `短劇漫劇/semi-realistic-male-character-modeler`（19 行） |
| **原始來源** | 同源。skillKey hash 前綴皆為 `672ccad9a90c404ea17ab867843f43ce` |
| **歷史名稱** | 無 legacy_name |
| **識別鍵** | A: `semi-realistic-female-3d-modeler-672ccad9…`；B: `semi-realistic-male-character-modeler-672ccad9…` |
| **相似度** | Jaccard **0.405**；SHA256 不同；行數相同（19） |
| **能力差異** | A 為「半寫實國漫 BJD 精緻感女角色四視圖」；B 為「高精度 BJD 人偶感男角色四檢視」。模板結構相同，僅性別與描述詞不同 |
| **觸發條件** | 逐字相同：「此 skill 為畫布平台的 composer 模板：在平臺畫布選取此 skill 後，輸入主題或素材即可照其流程生成」——**無性別觸發條件** |
| **既有引用** | 無 |
| **分類** | **CAPABILITY_OVERLAP** + **TRIGGER_CONFLICT** + **SHARED_SOURCE** |
| **建議保留方式** | 兩者皆保留（女角／男角為不同需求）。**分類不同**（動畫動漫 vs 短劇漫劇）但內容同源。建議 SKL-05 補上性別觸發條件 |
| **Cangjie 重新蒸餾** | **適合**。可合併為「BJD 半寫實角色四視圖」Capability Bundle 並以性別參數區分 |

---

### DUP-006：werewolf-vampire-short-drama ↔ xingrannvpin

| 欄位 | 內容 |
|---|---|
| **Skill A** | `短劇漫劇/werewolf-vampire-short-drama`（252 行） |
| **Skill B** | `短劇漫劇/xingrannvpin`（306 行） |
| **原始來源** | 同源。skillKey hash 前綴皆為 `0bfcda928d704e8da3d20977029a31b8`（該前綴共 9 個 Skill） |
| **歷史名稱** | 無 legacy_name |
| **識別鍵** | A: `werewolf-vampire-short-drama-0bfcda92…`；B: `xingrannvpin-0bfcda92…` |
| **相似度** | Jaccard **0.404**；SHA256 不同 |
| **能力差異** | A 為「一鍵海外狼人吸血鬼短劇」；B 為「精品女頻短劇一鍵成片」。**題材不同**（狼人吸血鬼 vs 女頻精品），但同屬「短劇全流程一鍵成片」框架 |
| **觸發條件** | 兩者正文前 40 行內**均無明確觸發條件段落** |
| **既有引用** | 無 |
| **分類** | **CAPABILITY_OVERLAP**（框架重疊，題材不同） |
| **建議保留方式** | 兩者皆保留。題材差異明確，屬同一框架的不同應用 |
| **Cangjie 重新蒸餾** | **部分適合**。可共用「短劇全流程」骨架，但題材邏輯（狼人吸血鬼設定 vs 女頻情感線）差異大，須分別蒸餾 |

---

## 3. skillKey hash 前綴碰撞（31 組）

hash 前綴相同代表**同一來源帳號或匯入批次**，但**不代表能力重複**。

| hash 前綴 | 數量 | Skill | 分類判定 |
|---|---|---|---|
| `71a5fc5f…` | 24 | ai-song-composer, idol-mv, action-previs, cinematic-motion-realism, grid-cutsheet-film, micro-expression-analyst, episodic-series-writer, feature-film-writer, short-film-writer, ultrashort-concept-writer, cartoon-flow, ghibli-anime-style, mahou-shoujo-90s, high-md-flow, life-observed-doc, ai-short-drama-flow, avatar-script-studio, cooking-tutorial-video, aspect-reframe, gatsby-artdeco-style, shortvideo-diagnostics, style-repaint, eastwood-western-style, shaw-comedy-style | **SHARED_SOURCE**（能力各異） |
| `020b92eb…` | 16 | b-roll-coverage-planner, ink-wash-wuxia-animator, tilt-shift-miniature-animator, narrative-tvc-creator, premium-marketing-poster, cinematic-travel-video-producer, old-town-documentary-narrator, anthropomorphic-animal-vlogger, vertical-talking-video, aesthetic-tone-consistency, celebrity-award-moment, time-stop-cinematic-vfx, gameplay-pv-builder, influencer-fashion-try-on, product-short-drama-generator, step-by-step-tutorial-video | **SHARED_SOURCE** |
| `a015ad06…` | 13 | silent-comedy-director, felted-doll-video-director, paper-art-stop-motion-director, ps1-low-poly-retro-3d, ukiyo-e-animation-director, retro-film-ad-director, cthulhu-horror-titan-director, dark-doll-horror-director, fugugejudaoyan, glass-crystal-dream-video, japanese-blues-aesthetic-director, y2k-jelly-aesthetic-director, hujinquanwuxia | **SHARED_SOURCE**（多為導演型） |
| `5e17f63c…` | 10 | skincare-tvc-producer, wander-fashion-lookbook-ad, wander-high-energy-fashion-ad, y2k-retro-electronics-tvc, ai-model-talkshow-producer, boarding-pass-travel-transition, soccer-action-cinematic, beauty-blogger-reviewer, fashion-commerce-video-workflow, realistic-beauty-product-review | **SHARED_SOURCE**（多為 UGC/TVC） |
| `0bfcda92…` | 9 | character-worldview-locking, script-structural-decomposer, video-to-real-life-converter-audit, werewolf-vampire-short-drama, xingran-nanpintongyongban, xingrannvpin, video-to-real-life-converter, gothic-hollywood-cinema, james-cameron-cinematic-style-builder | **SHARED_SOURCE**（含 DUP-006） |
| `82029321…` | 8 | cinematic-video-prompt-builder, reverse-prompt-engineer, cinematic-film-director, director-storyboard-planner, viral-script-architect, viral-script-reformer, video-aspect-reframer, cinematic-visual-asset-decomposer | **SHARED_SOURCE**（提示詞/分鏡類，**潛在 CAPABILITY_OVERLAP**，待 SKL-05 細查） |
| `ad7396f8…` | 6 | casting-director, shinkai-aesthetic-styler, a24-cinematic-aesthetic, koreeda-film-aesthetic, shunji-iwai-cinematic-aesthetic, taiwan-new-wave-aesthetic | **SHARED_SOURCE**（導演美學類，**潛在 CAPABILITY_OVERLAP**：皆為「特定導演風格」） |
| `beda8103…` | 7 | pop-music-video, neo-chinese-aesthetic-tvc, xianxia-drama-planner, dreamcore-generator, oriental-aesthetic-film, wes-anderson-aesthetics, wong-kar-wai-film-aesthetic | **SHARED_SOURCE**（美學類） |
| `8db3e80e…` | 5 | absurdist-comedy-maker, sitcom-script-writer, apple-style, luxury-brand-tvc-creator, ugc-video-sales-script | **SHARED_SOURCE** |
| `8f1dabac…` | 3 | fashion-visual-mv-creator, cinematic-shot-scheduler, ecommerce-ugc-ad-planner | **SHARED_SOURCE** |
| `aacc3f47…` | 2 | absurd-urban-mockumentary-creative, **fpv-painting-voyager**（DUP-002 成員） | **SHARED_SOURCE** |
| `c6c2e10b…` | 2 | **oriental-celestial-palace-xieyi**, **oriental-celestial-palace-designer** | **DUP-001** |
| `672ccad9…` | 2 | **semi-realistic-female-3d-modeler**, **semi-realistic-male-character-modeler**（+ ancient-absurd-drama-marketer, douyin-sales-hook-designer 共 4 個） | **DUP-005** + SHARED_SOURCE |
| `d711f42f…` | 3 | talking-head-script-writer, image-prompt-polisher, storyboard-script-generator | **SHARED_SOURCE**（同為「生成器」類） |
| `a73e48da…` | 2 | amano-90s-ethereal-stylizer, amano-style-kimono-yokai | **CAPABILITY_OVERLAP**（同作者風格，題材不同） |
| `0a88962a…` | 3 | image-prompt-builder, midjourney-cinematic-prompt, seedream-image-prompt-builder | **CAPABILITY_OVERLAP**（生圖提示詞，**待 SKL-05 細查**） |
| `8d012fbe…` | 3 | character-costume-extractor-and-realistic-orthographic-generator, drama-character-visual-generator, script-character-portrait-builder | **CAPABILITY_OVERLAP**（角色立繪，**待 SKL-05 細查**） |
| 其餘 14 組（各 2-3 個） | — | 見附錄 | 多為 **SHARED_SOURCE** |

**判定原則**：hash 前綴相同僅證明來源相同，**不直接判定為重複**。需搭配相似度與能力分析。
上表中標記 **CAPABILITY_OVERLAP** 者為相似度未達 0.35 但語意明顯相近者，建議 SKL-05 深入比對。

---

## 4. 附帶發現：39 筆 Skill 無 skillKey

`meta.json` 缺 `skillKey` 欄位者共 39 筆，含 DUP-003 的 `lighting-time-weather-skill-v1-00`
與 DUP-004 的兩筆。

**影響**：
- 無法由 skillKey 追溯來源。
- 無法參與 hash 前綴碰撞分析（§3 僅涵蓋 258 筆有 skillKey 者）。

**分類**：**NEEDS_REVIEW**（本輪不修改 meta.json）

**建議**：SKL-05 或 Cangjie 蒸餾時補齊 skillKey，或明確標記為「無來源鍵」。

---

## 5. 分類統計

| 分類 | 數量 | Finding |
|---|---|---|
| EXACT_DUPLICATE | 0 | — |
| NEAR_DUPLICATE | 3 | DUP-001, DUP-002, DUP-003 |
| CAPABILITY_OVERLAP | 3 | DUP-004, DUP-005, DUP-006 |
| TRIGGER_CONFLICT | 4 | DUP-001, DUP-003, DUP-004, DUP-005 |
| SHARED_SOURCE | 31 組 | §3 |
| DISTINCT | 其餘 | — |
| NEEDS_REVIEW | 39 筆無 skillKey + §3 標記 CAPABILITY_OVERLAP 待查者 | §4 |

---

## 6. Cangjie 重新蒸餾建議彙整

| Finding | 適合蒸餾合併 | 建議 |
|---|---|---|
| DUP-001 | ✅ 適合 | 合併為單一 Capability Bundle，保留「最佳化版／原版」差異 |
| DUP-002 | ✅ 適合 | 合併（同一內容的兩個副本） |
| DUP-003 | ✅ 適合 | 合併，簡繁以語言變體處理 |
| DUP-004 | ⚠ 部分 | 可共用骨架，但須保留男女頻賽道差異 |
| DUP-005 | ✅ 適合 | 合併，以性別參數區分 |
| DUP-006 | ⚠ 部分 | 可共用「短劇全流程」骨架，題材邏輯須分別蒸餾 |
| §3 CAPABILITY_OVERLAP 群組 | 待查 | 建議蒸餾前先做能力矩陣細查 |

---

## 7. 本輪處置

- **未刪除、未合併、未停用**任何 Skill（297 個全保留）
- 未修改任何 Skill 內容（唯讀稽核）
- 歷史證據（`tiangonxieyi`、`painting-film-director`、`lighting-time-weather-skill`）
  已由 SKL-04A/B2 保存於 `metadata.legacy_name`
- 待 SKL-05 或 Cangjie 蒸餾階段處理合併決策
