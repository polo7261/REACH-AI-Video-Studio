# SKL-05 關係矩陣（自動生成）

> 本檔由 `tools/skl05_build_registry.py` 自動生成，請勿手改。

## 唯一邊清單

| # | 型別 | 子型別 | from | to | 證據 |
| ---: | --- | --- | --- | --- | --- |
| 1 | sequential |  | short-drama-novel-analyze | short-drama-develop | `skill/短劇漫劇/short-drama/SKILL.md:21` |
| 2 | sequential |  | short-drama-develop | short-drama-write | `skill/短劇漫劇/short-drama/SKILL.md:24` |
| 3 | sequential |  | short-drama-write | short-drama-assets | `skill/短劇漫劇/short-drama/SKILL.md:25` |
| 4 | sequential |  | short-drama-assets | short-drama-image-prompts | `skill/短劇漫劇/short-drama/SKILL.md:26` |
| 5 | sequential |  | short-drama-image-prompts | short-drama-storyboard | `skill/短劇漫劇/short-drama/SKILL.md:27` |
| 6 | sequential |  | short-drama-storyboard | short-drama-video-prompts | `skill/短劇漫劇/short-drama/SKILL.md:28` |
| 7 | sequential |  | short-drama-video-prompts | short-drama-produce | `skill/短劇漫劇/short-drama/SKILL.md:29` |
| 8 | sequential |  | short-drama-produce | short-drama-edit | `skill/短劇漫劇/short-drama/SKILL.md:30` |
| 9 | sequential |  | short-drama-edit | short-drama-review | `skill/短劇漫劇/short-drama/SKILL.md:31` |
| 10 | delegates_to |  | short-drama | short-drama-develop | `skill/短劇漫劇/short-drama/SKILL.md:21` |
| 11 | delegates_to |  | short-drama | short-drama-novel-analyze | `skill/短劇漫劇/short-drama/SKILL.md:23` |
| 12 | prerequisite |  | short-drama-novel-analyze | short-drama-develop | `skill/短劇漫劇/short-drama-novel-analyze/SKILL.md:185` |
| 13 | prerequisite |  | short-drama-novel-analyze | short-drama-write | `skill/短劇漫劇/short-drama-novel-analyze/SKILL.md:185` |
| 14 | prerequisite |  | short-drama-novel-analyze | short-drama-assets | `skill/短劇漫劇/short-drama-novel-analyze/SKILL.md:186` |
| 15 | delegates_to |  | short-drama-develop | short-drama-write | `skill/短劇漫劇/short-drama-develop/SKILL.md:34` |
| 16 | delegates_to |  | short-drama-image-prompts | short-drama-produce | `skill/短劇漫劇/short-drama-image-prompts/SKILL.md:68` |
| 17 | prerequisite |  | short-drama-produce | short-drama-edit | `skill/短劇漫劇/short-drama-produce/SKILL.md:104` |
| 18 | prerequisite |  | short-drama-produce | short-drama-review | `skill/短劇漫劇/short-drama-produce/SKILL.md:173` |
| 19 | delegates_to |  | short-drama-storyboard | short-drama-produce | `skill/短劇漫劇/short-drama-storyboard/SKILL.md:128` |
| 20 | prerequisite |  | short-drama-video-prompts | short-drama-produce | `skill/短劇漫劇/short-drama-video-prompts/SKILL.md:32` |
| 21 | delegates_to |  | short-drama-write | short-drama | `skill/短劇漫劇/short-drama-write/SKILL.md:95` |
| 22 | delegates_to |  | short-drama-image-prompts | short-drama | `skill/短劇漫劇/short-drama-image-prompts/SKILL.md:69` |
| 23 | delegates_to |  | short-drama-storyboard | short-drama | `skill/短劇漫劇/short-drama-storyboard/SKILL.md:171` |
| 24 | delegates_to |  | short-drama-assets | short-drama | `skill/短劇漫劇/short-drama-assets/SKILL.md:72` |
| 25 | delegates_to |  | short-drama-video-prompts | short-drama | `skill/短劇漫劇/short-drama-video-prompts/SKILL.md:38` |
| 26 | sequential | rework | short-drama-edit | short-drama-produce | `skill/短劇漫劇/short-drama-edit/SKILL.md:86` |
| 27 | sequential | rework | short-drama-edit | short-drama-video-prompts | `skill/短劇漫劇/short-drama-edit/SKILL.md:87` |
| 28 | sequential | rework | short-drama-edit | short-drama-image-prompts | `skill/短劇漫劇/short-drama-edit/SKILL.md:87` |
| 29 | sequential | rework | short-drama-edit | short-drama-write | `skill/短劇漫劇/short-drama-edit/SKILL.md:89` |
| 30 | sequential | rework | short-drama-storyboard | short-drama-assets | `skill/短劇漫劇/short-drama-storyboard/SKILL.md:119` |
| 31 | alternative |  | image-prompt-builder | seedream-image-prompt-builder | `skill/動畫動漫/image-prompt-builder/SKILL.md:10` |
| 32 | alternative |  | nanpin-duanju-bianju | nvpin-duanju-bianju | `skill/短劇漫劇/nanpin-duanju-bianju/SKILL.md:10` |

## 衝突判定

| ID | A | B | 判定 | 理由 |
| --- | --- | --- | --- | --- |
| X1 | toy-figure-animator | y2k-jelly-aesthetic-director | conditional | A 作用於手辦實物圖前置問答（且有原文例外），B 作用於 4.4『使用者給參考圖』的分析步驟；同一輸入不會同時觸發，僅在雙輸入時需裁決順序。 |
| X2 | surrealist-visual-intro | y2k-jelly-aesthetic-director | retracted_scoped | A 限『3.3 分鏡圖提示詞結構』（片頭字效），B 限『8.1 人物資產』（身份/髮型/妝容/服裝）；約束的文字內容不相交，不構成衝突。 |
| X3 | surrealist-visual-intro | realistic-beauty-product-review | retracted_scoped | 與 X2 同模式：A 限片頭字效、B 限實拍測評畫面；作用於不同輸出物。 |

