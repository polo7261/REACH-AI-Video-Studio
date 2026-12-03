---
name: canghe-seedance-video
description: 使用字節跳動 Seedance 模型生成影片。支援文生影片和圖生影片功能，通過 volcengine-ark SDK 呼叫 API。當使用者需要生成影片、建立影片內容或基於文字/圖片製作影片時啟用此技能。
---

# Seedance 影片生成

使用字節跳動 Seedance-1.5-pro 模型 (doubao-seedance-1-5-pro-251215) 根據文本或圖片生成影片。

## 前置要求

安裝 SDK:
```bash
pip install 'volcengine-python-sdk[ark]'
```

## 功能

- **文生影片**: 根據文本提示詞生成影片
- **圖生影片**: 根據首幀圖片生成影片
- **自定義參數**: 支援設定時長、寬高比、水印等
- **任務管理**: 建立任務、查詢狀態、自動下載

## 使用方法

### 1. 快速生成影片 (文生影片)

```bash
cd ~/.openclaw/workspace/skills/seedance-video
python3 scripts/generate_video.py "一隻可愛的貓咪在草地上玩耍" --wait -o cat.mp4
```

### 2. 自定義參數

```bash
python3 scripts/generate_video.py "日落時分的海邊" \
  --duration 10 \
  --ratio 16:9 \
  --wait \
  -o sunset.mp4
```

### 3. 圖生影片

```bash
python3 scripts/generate_video.py "貓咪動起來" \
  --image-url https://example.com/cat.jpg \
  --duration 5 \
  --wait
```

### 4. 僅建立任務（不等待）

```bash
python3 scripts/generate_video.py "星空下的城市" -o starry.mp4
# 返回任務ID
```

然後稍後查詢狀態並下載：
```bash
python3 scripts/generate_video.py --status <task_id> --wait -o starry.mp4
```

## 參數說明

| 參數 | 預設值 | 說明 |
|------|--------|------|
| `prompt` | 必填 | 影片描述提示詞 |
| `-o, --output` | output.mp4 | 輸出文件路徑 |
| `-m, --model` | doubao-seedance-1-5-pro-251215 | 模型 ID |
| `-d, --duration` | 5 | 影片時長(秒) |
| `-r, --ratio` | 16:9 | 寬高比 (16:9, 9:16, 1:1, 4:3 等) |
| `--watermark` | false | 添加水印 |
| `--return-last-frame` | false | 返回最後一幀圖片 |
| `--image-url` | 無 | 首幀圖片 URL (圖生影片) |
| `--wait` | false | 等待影片生成完成並下載 |
| `--status` | 無 | 查詢指定任務ID的狀態 |

## API 密鑰配置

需要設定 `ARK_API_KEY` 或 `SEEDANCE_API_KEY` 環境變量。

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
# 或
export SEEDANCE_API_KEY="your-api-key"
```

### 載入優先級

1. 系統環境變量 (`process.env`)
2. 當前目錄 `.canghe-skills/.env`
3. 使用者主目錄 `~/.canghe-skills/.env`

## 提示詞優化建議

根據 [Seedance-1.5-pro 提示詞指南](https://www.volcengine.com/docs/82379/2168087)：

1. **具體描述**: 描述場景、主體、動作、環境等細節
2. **風格明確**: 指定攝影風格（如"電影感"、"紀錄片風格"）
3. **光線描述**: 說明光線條件（如"黃金時刻"、"柔和自然光"）
4. **鏡頭語言**: 描述鏡頭運動（如"緩慢推進"、"穩定器拍攝"）

### 示例提示詞

```
一隻金毛犬在秋天的公園裡奔跑，金色落葉飄落，下午的陽光透過樹葉，電影感鏡頭，穩定器拍攝，4K畫質
```

```
一個機器人在未來城市的霓虹燈街道上行走，賽博朋克風格，雨夜，倒影，廣角鏡頭，電影色調
```

## Python API 使用

```python
from volcenginesdkarkruntime import Ark
from scripts.generate_video import create_video_task, wait_for_video

# 初始化客戶端
client = Ark(
    base_url="https://ark.cn-beijing.volces.com/api/v3",
    api_key="your-api-key"
)

# 建立影片任務
result = create_video_task(
    client=client,
    model="doubao-seedance-1-5-pro-251215",
    prompt="一隻鳥在天空中飛翔",
    duration=5
)

task_id = result["task_id"]

# 等待並獲取結果
final_status = wait_for_video(client, task_id)
video_url = final_status["video_url"]
```

## 注意事項

- **異步生成**: 影片生成是異步過程，通常需要 30-60 秒
- **任務保存時間**: 任務資料僅保留 24 小時
- **限流**: 注意賬號的 RPM 和併發數限制
- **影片比例**: 建議影片寬高比與首幀圖片比例接近

## 任務狀態

- `queued`: 排隊中
- `running`: 生成中
- `succeeded`: 成功
- `failed`: 失敗
