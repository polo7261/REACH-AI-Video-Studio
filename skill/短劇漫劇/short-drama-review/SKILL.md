---
name: short-drama-review
description: 審查短劇專案中的原著分析、故事、劇本、視覺設定、圖片提示詞、分鏡、凍結關鍵幀、影片提示詞和已有媒體。使用者提出“審稿/檢查劇本”“檢查資產或連續性”“檢查圖片/影片提示詞”“檢查原著分析”“審查模板感”“根據生產觀察做專案校準”時使用；只寫審查問題、結論和修訂要求，不代替 owner 修改來原始檔。
license: MIT
---

# 短劇審查

優先由未參與當前版本創作的 reviewer 執行；條件不允許時可以自檢並如實說明。審查與修改是兩個工作
單元：本技能只定位問題、影響和必須達到的修訂結果，不在同一輪替 owner 改來源。

## Quick Start

直接讀取使用者點名的當前檔案。單集審查需要落盤時寫 `審查/EP001-審查.md`；獨立檔案審查使用
`審查/<主題>-審查.md`。使用者只要口頭結論時直接回復，不為“完整”建立審查檔案。

審查 Markdown 建議結構：

```markdown
# EP001 審查

- 範圍：劇本、分鏡、影片提示詞
- 結論：REVISE
- 複核方式：獨立 reviewer / 自檢

## Blocker · REV-001 · 畫面文字未被鏡頭承載
- 位置：劇本.md / EP001-SC002；分鏡.md / SHOT-EP001-004
- 證據：……
- 影響：……
- 修訂結果：由 short-drama-storyboard 補入準確文字及可讀條件。
- 規則：SHT-01 · reviewed_invariant
```

引用只使用檔名、標題 ID、行號或短引文；不建立 sources 宣告、雜湊、record ID 或第二套狀態。

## 選擇審查範圍

- `source_analysis`
- `story_script`
- `assets_continuity`
- `image_prompts`
- `storyboard_keyframes`
- `video_prompts`
- `production_outputs`
- `full_episode`
- `delivery_privacy`
- `project_calibration`

只讀對應資料，不預載入整個專案：

- 原著分析：[原著分析審查表](references/rubric-source-analysis.md)
- 故事、場景、行動與對白：[故事劇本審查表](references/rubric-story-script.md)
- 身份、變體、連續性與圖片提示詞：[資產提示詞審查表](references/rubric-assets-prompts.md)
- 原文落實、鏡頭、關鍵幀與影片運動：[視覺運動審查表](references/rubric-visual-motion.md)
- 完整審查方法：[審查方法](references/review-method.md)
- 製作端常見缺陷：[生產品質門](references/production-quality-gates.md)
- 授權生產觀察的專案內校準：[專案校準](references/project-calibration.md)
- 模板感、重複手法或 AI 味：[反模板修訂](references/anti-template-repair.md)
- 階段邊界、參考媒體與規則表：[階段契約](references/stage-contract.md)

## 工作流

### 1. 凍結範圍

寫清當前要審哪些檔案、章節、鏡頭或提示詞，以及創作者已經明確的限制。目標在審查中發生變化時，
重新讀取再下結論。

### 2. 先查可證明事實

- 五文件的可見 ID、引用和時長是否一致；
- 劇本對白、動作、聲音、畫面文字是否都有畫面/聲音承載；
- 人物、地點、道具狀態和鏡頭起止是否連續；
- 提示詞是否從準確起點到準確終點；
- 目標模型畫音同軌時，聲音內容、時序和發聲邊界是否與來源一致；無對白鏡是否交代底聲或靜默
  （`VID-22`、`VID-23`，見 [視覺運動審查表](references/rubric-visual-motion.md)）；
- 私有輸入、憑據、絕對路徑或內部流程文字是否洩漏。

缺少必要輸入時只停止依賴它的判斷，其他問題可以繼續彙總。

### 3. 帶證據審內容

每個 finding 包含：位置、必要短引文或衝突事實、觀眾/製作影響、必須達到的修訂結果、owner、嚴重
程度和規則等級。不能只說“AI 味”“不夠電影感”或給無證據分數。

### 4. 跨文件綜合

```text
劇本事實 -> 視覺設定 -> 鏡頭職責與邊界 -> 凍結關鍵幀 -> 影片運動 -> 下一狀態
```

優先守住原意、知情時機與連續性，不獎勵脫離來源的華麗提示詞。

### 5. 結論與分派

- `APPROVE`：沒有阻斷問題；
- `APPROVE_WITH_NOTES`：只有不阻斷的改進；
- `REVISE`：存在結構、內容或限制衝突；
- `PROVISIONAL`：關鍵輸入不足，暫時無法完成判斷。

按 owner 分組修訂要求。本輪完成後交還控制權；修改和複審只有使用者明確請求時開始。

## 嚴重程度

- `blocker`：不安全、不可交付或會讓流程走錯；
- `major`：明顯破壞劇情理解、連續性或製作結果；
- `minor`：有具體影響但不阻斷；
- `note`：創作選擇或可選潤色。

## 邊界

- 不提交圖片、影片、TTS 或音樂任務，不配置 adapter，不把 Dashboard 操作當生產授權。
- 無法讀取媒體時明確限制，不從文字或 adapter 狀態推斷臉部一致、表演、口型、混音或市場表現。
- 生產觀察必須繫結準確輸入、提示詞、參考、配置和結果版本；不能泛化成通用規則。
- 審查檔案只保留修訂所需的最小證據，不復制完整私有輸入。

## 安裝維護

只有安裝、升級或排障時執行 `python3 scripts/selftest.py`。
