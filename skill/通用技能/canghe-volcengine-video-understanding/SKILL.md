---
name: canghe-volcengine-video-understanding
description: 火山影片理解 - 使用火山方舟影片理解 API 分析影片內容。通過 Files API 上傳影片（推薦），支援大文件（最大512MB），可用於影片內容分析、物體識別、動作理解等。當使用者需要分析影片、理解影片內容、提取影片資訊時啟用此技能。
---

# 火山影片理解

使用字節跳動火山方舟影片理解 API（doubao-seed-2-0-pro-260215 等模型）對影片進行深度理解和分析。

**推薦方式**：Files API 上傳 + Responses API 分析
- 支援最大 **512MB** 影片文件
- 自動影片預處理（FPS採樣）
- 文件可重複使用（存儲7天）

## 功能

- **影片上傳**：通過 Files API 上傳本地影片（推薦，最大512MB）
- **內容理解**：分析影片場景、人物、動作、情感
- **影片問答**：基於影片內容回答使用者問題
- **影片描述**：自動生成影片描述和摘要

## 前置要求

需要設定 `ARK_API_KEY` 環境變量。

### 配置方式（推薦）

1. 複製配置模板：
```bash
cp .canghe-skills/.env.example .canghe-skills/.env
```

2. 編輯 `.canghe-skills/.env` 文件，填寫你的 API Key：
```
ARK_API_KEY=your-actual-api-key-here
```

### 或使用環境變量

```bash
export ARK_API_KEY="your-api-key"
```

### 載入優先級

1. 系統環境變量 (`process.env`)
2. 當前目錄 `.canghe-skills/.env`
3. 使用者主目錄 `~/.canghe-skills/.env`

## 使用方法

### 1. 基礎影片分析（Files API 方式 - 推薦）

```bash
cd ~/.openclaw/workspace/skills/volcengine-video-understanding
python3 scripts/video_understand.py /path/to/video.mp4 "描述這個影片的內容"
```

### 2. 影片問答

```bash
python3 scripts/video_understand.py /path/to/video.mp4 "影片中出現了哪些人物？"
```

### 3. 情感分析

```bash
python3 scripts/video_understand.py /path/to/video.mp4 "分析影片中人物的情感變化"
```

### 4. 指定模型和幀率

```bash
python3 scripts/video_understand.py /path/to/video.mp4 "總結影片要點" \
  --model doubao-seed-2-0-pro-260215 \
  --fps 2
```

### 5. 保存結果到文件

```bash
python3 scripts/video_understand.py /path/to/video.mp4 "描述影片" --output result.json
```

## 參數說明

| 參數 | 預設值 | 說明 |
|------|--------|------|
| `video_path` | 必填 | 影片文件路徑 |
| `instruction` | 必填 | 分析指令/問題 |
| `--model` | doubao-seed-2-0-pro-260215 | 模型 ID |
| `--fps` | 1 | 影片採樣幀率（預處理） |
| `--output` | - | 結果輸出文件路徑 |

## 支援的模型

- `doubao-seed-2-0-pro-260215` (預設)
- `doubao-seed-2-0-lite-250728`
- `doubao-seed-1-6-251015`
- 其他 Seed 系列影片理解模型

## 分析示例

### 示例 1：影片內容描述
```bash
python3 scripts/video_understand.py ~/Desktop/video.mp4 "詳細描述這個影片的內容，包括場景、人物和動作"
```

### 示例 2：影片摘要
```bash
python3 scripts/video_understand.py ~/Desktop/video.mp4 "用3句話總結這個影片的要點"
```

### 示例 3：動作識別
```bash
python3 scripts/video_understand.py ~/Desktop/video.mp4 "影片中的人物在做什麼動作？按時間順序描述"
```

### 示例 4：場景分析
```bash
python3 scripts/video_understand.py ~/Desktop/video.mp4 "分析影片中的場景變化和環境特徵"
```

## 技術細節

### 呼叫流程

1. **上傳影片**：通過 Files API 上傳本地影片文件，指定 FPS 預處理配置
2. **等待處理**：等待影片預處理完成（狀態變為 processed）
3. **建立任務**：呼叫 Responses API 進行影片理解
4. **獲取結果**：返回分析結果

### API 格式

**Files API 上傳**：
```bash
curl https://ark.cn-beijing.volces.com/api/v3/files \
  -H "Authorization: Bearer $ARK_API_KEY" \
  -F 'purpose=user_data' \
  -F 'file=@video.mp4' \
  -F 'preprocess_configs[video][fps]=1'
```

**Responses API 分析**：
```json
{
  "model": "doubao-seed-2-0-pro-260215",
  "input": [
    {
      "role": "user",
      "content": [
        {
          "type": "input_video",
          "file_id": "file-xxxx"
        },
        {
          "type": "input_text",
          "text": "使用者指令"
        }
      ]
    }
  ]
}
```

### FPS 設定建議

| FPS | 適用場景 |
|-----|----------|
| 0.3-0.5 | 慢節奏影片、靜態場景、節省token |
| 1 | 一般影片分析（預設） |
| 2-3 | 快速動作、細節分析 |

## 限制

- **影片格式**：MP4（推薦）、MOV、AVI
- **文件大小**：最大 512MB（Files API 方式）
- **存儲時間**：上傳的文件預設存儲 7 天
- **處理時間**：根據影片長度和複雜度，通常 10-60 秒

## Python API 使用

```python
from scripts.video_understand import analyze_video

result = analyze_video(
    file_path="/path/to/video.mp4",
    instruction="描述影片內容",
    model="doubao-seed-2-0-pro-260215",
    fps=1
)

# 提取回答
text = ""
for item in result.get("output", []):
    if item.get("type") == "message":
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                text = content.get("text", "")
                break

print(text)
```

## 錯誤處理

常見錯誤及解決方案：

| 錯誤 | 原因 | 解決方案 |
|------|------|----------|
| API Key 錯誤 | 未設定或錯誤 | 檢查 ARK_API_KEY 環境變量 |
| 文件不存在 | 路徑錯誤 | 檢查文件路徑 |
| 上傳失敗 | 文件過大或格式不支援 | 檢查文件大小（<512MB）和格式 |
| 處理超時 | 影片過長或複雜 | 縮短影片或降低 FPS |

## 參考文檔

- [火山方舟影片理解文檔](https://www.volcengine.com/docs/82379/1895586)
- [Files API 文檔](https://www.volcengine.com/docs/82379/xxxx)
- [Responses API 文檔](https://www.volcengine.com/docs/82379/xxxx)
