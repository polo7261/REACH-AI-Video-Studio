# SKL-05 前置 4 — Skill 近鄰矩陣（NEIGHBOR_MATRIX）

- 產出日：2026-12-06
- 依據：`docs/audit/SKL05_TRIGGER_EVAL_SPEC.md` 六類案例第 3 類「近鄰 Trigger」
- 性質：**唯讀盤點**。未修改任何 Skill、未改 `app.py`、未實作 Router
- 規模：`skill/` 全量 **297** 個 SKILL.md、14 分類（spec 所述 297 相符）

## 方法

1. 全量抽取 `name` / `description` / L3 邊界句 / 規則句 → `skl05_skills.json`（206 個有邊界句、219 個有規則句）
2. **同分類內**兩兩比對（跨分類組合語意稀薄，易假陽性）
3. 相似度＝slug+description 詞集合的 Jaccard
4. 門檻 `≥0.30` → **31 對**，再依共同詞根併群 → **23 叢集**
5. 人工逐群審核：讀 description 與 L3 邊界句，判定「真近鄰（需 Router 區分）」或「同一管線不同階段（不需區分）」

## spec 指定群組驗證

| 群組 | 存在 | 同分類 | 判定 | 區分依據（取自正文） |
|---|---|---|---|---|
| `image-hd-remaster` ↔ `image-hd-restorer` | ✅ 兩者 | ✅ 視覺風格 | **真近鄰** | 重繪（保留構圖但重新生成）vs 修復放大（不改風格） |
| `amano-90s-ethereal-stylizer` ↔ `amano-style-kimono-yokai` | ✅ 兩者 | ✅ 視覺風格 | **真近鄰** | 黑底金線／白底墨線 vs 和服妖異題材 |
| `cinematic-storyboard-upgrader` ↔ `cinema-storyboard-grid-creator` | ✅ 兩者 | ✅ 分鏡前期 | **真近鄰** | 升級既有分鏡 vs 產出九宮格 |
| `character-headless-three-view-builder` ↔ `character-consistency-assets` | ✅ 兩者 | ✅ 分鏡前期 | **真近鄰（部分重疊）** | 無頭三視圖專用 vs 含 Mode 2 無頭三格的資產總管 |

**結論**：spec 的四組全部成立，且**沒有一組是靠名稱相似誤認**，區分依據都能在正文找到。

## 真近鄰（Router 必須區分）— 14 對

| # | A | B | 分類 | 區分要點 |
|---|---|---|---|---|
| N1 | `image-hd-remaster` | `image-hd-restorer` | 視覺風格 | 重繪／生成 vs 修復／放大 |
| N2 | `amano-90s-ethereal-stylizer` | `amano-style-kimono-yokai` | 視覺風格 | 畫線風格 vs 題材（和服妖異） |
| N3 | `cinematic-storyboard-upgrader` | `cinema-storyboard-grid-creator` | 分鏡前期 | 升級 vs 九宮格產出 |
| N4 | `character-headless-three-view-builder` | `character-consistency-assets` | 分鏡前期 | 三視圖專用 vs 資產總管（含三視圖 Mode） |
| N5 | `image-prompt-builder` | `seedream-image-prompt-builder` | 動畫動漫 | 通用提示詞 vs Seedream 專用 |
| N6 | `famous-painting-animator-prompter` | `fpv-painting-voyager` | 動畫動漫 | 名畫動畫化 vs 第一人稱畫中遊 |
| N7 | `viral-script-architect` | `viral-script-reformer` | 廣告TVC | 從零架構 vs 改寫既有腳本 |
| N8 | `viral-cover-replicator` | `viral-video-replicator` | 視覺風格 | 封面復刻 vs 影片復刻 |
| N9 | `brand-commercial-director` | `pocari-commercial-director-0` | 廣告TVC | 通用品牌片 vs 寶礦力風格專用 |
| N10 | `apple-style` | `apple-style-ad-tvc` | 廣告TVC | 風格指引 vs 完整 TVC 流程 |
| N11 | `feature-film-writer` | `short-film-writer` | 劇本喜劇 | 90 分鐘長片 vs 單一事件短片 |
| N12 | `nanpin-duanju-bianju` | `nvpin-duanju-bianju` | 短劇漫劇 | 男頻 vs 女頻短劇編劇 |
| N13 | `short-drama-image-prompts` | `short-drama-video-prompts` | 短劇漫劇 | 靜態圖提示詞 vs 動態影片提示詞 |
| N14 | `female-drama-character-visual-developer` | `short-drama-assets` | 短劇漫劇/專業影視 | 女頻角色視覺資產（分階段產出）vs 通用資產設定拆解 |

> N13/N14 屬「同管線不同產物」邊界；若 Router 只會選一個，需明確提醒使用者**兩者都要**（前者屬組合 Trigger 第 4 類）。

## 非近鄰（同管線不同階段，Router 不該當成替代品）

以下 17 對屬同一專案流程的**階段分工**，不是「兩選一」關係——Router 遇到「把這本小說做成短劇」時應**串成鏈**，而非擇一：

| 管線 | 成員（依階段） | 對數 |
|---|---|---|
| **short-drama 主鏈** | `short-drama-novel-analyze` → `short-drama-develop` → `short-drama-write` → `short-drama-storyboard` → `short-drama-image-prompts` → `short-drama-video-prompts` → `short-drama-produce` → `short-drama-edit` → `short-drama-review`；側翼 `short-drama-assets`、`short-drama-knowhow`（維護者專用）、`short-drama`（專案入口/路由） | 12 |
| **dongtai-man 動態漫鏈** | `dongtai-man-character` / `dongtai-man-rhythm` / `dongtai-man-storyboard` / `dongtai-man-writing`（互補的寫作階段） | 5 |
| **female-drama** | `female-drama-short-0`（甜寵鉤子→分鏡成片）、`female-drama-filming-workflow`（實拍工序）與主鏈並行 | — |

**注意**：`short-drama` 本身是 creator-first 五文件路由入口，L3 已寫「提出『建立/繼續短劇專案』」——它是**路由型 Skill**，與 Router 職責重疊，SKL-05 實作時必須先裁決「Router 與 `short-drama` 入口誰先觸發」。

## 對 Router 的設計含義

1. **近鄰需「區分依據」輸出**，不能只丟 slug；spec 第 3 類要求「選正確者，且能說明區分依據」。
2. **組合 Trigger 優先於近鄰衝突**：主鏈成員不該被視為競爭者。
3. **`short-drama` 入口型 Skill 與 Router 的職責邊界**未定 → 列為 SKL-05 設計前置裁決項。
4. 本矩陣僅覆蓋**同分類**近鄰；**跨分類近鄰**（如「視覺風格」與「動畫動漫」的風格類 Skill）未納入，需以能力標籤（前置 1/2）補齊。

## 限制

- 相似度為詞袋 Jaccard，屬**召回工具**而非判定工具；命中的 31 對已全數人工審核，未命中的對**不保證不近鄰**（中文描述詞袋重疊低）。
- 未做語意 embedding 比對（無網路/無模型授權）。
- 未檢查描述與正文是否一致（屬 SKL-04B2 已完成的範疇）。
