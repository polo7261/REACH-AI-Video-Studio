# Dreamina CLI 集成指南（可選增值）

> 即夢官方命令行工具 `dreamina` 的集成規範。Skill 的主輸出仍是"可複製的中文提示詞"，CLI 執行是**可選增值步驟**，使用者明確說"跑"才執行。

---

## 0. 設計原則（寫在最前，不能違反）

1. **提示詞輸出是主線，CLI 執行是支線。** 任何情況下都要先給出可複製的提示詞文本；CLI 跑不通不影響 Skill 可用性。
2. **消耗積分的命令執行前必須警告。** 跑之前明確告知模型、分辨率、時長、預估消耗；餘額不足（<100）拒跑。
3. **預設保守（模式 A）**：生成完提示詞後**詢問**使用者是否執行，絕不預設跑。
4. **不硬編碼模型參數。** 以官方 `dreamina <cmd> -h` 的實時輸出為準；本文檔只描述當前約定的預設值。
5. **以 `submit_id` 和 `gen_status` 判斷成敗**，不看 exit code。
6. **遇到 `AigcComplianceConfirmationRequired`**：引導使用者先去 Web 端完成授權，再 retry。
7. **單次對話內連續失敗 3 次後必須停下**，問使用者"問題是提示詞還是模型，是否換策略"，避免無腦燒積分。

---

## 1. 前置檢查

呼叫 CLI 前按順序驗證：

```bash
# 1. 命令存在
command -v dreamina || echo "CLI 未安裝，訪問 jimeng.jianying.com/cli 安裝"

# 2. 已登錄 + 看餘額
dreamina user_credit
```

`user_credit` 返回示例：

```json
{
  "total_credit": 5077,
  "user_id": 2107134092516990,
  "user_name": "",
  "vip_level": "maestro"
}
```

**判斷規則**：

| 場景 | 動作 |
|--|--|
| 無返回 / 報未登錄 | 提示使用者 `dreamina login` 後再試，暫停執行 |
| `total_credit < 100` | 拒跑，提示充值 |
| `total_credit < 500` | 警告餘額偏低，讓使用者確認是否繼續 |
| `vip_level` 為 `maestro` / `pro` / `vip` | 可以用 `seedance2.0_vip`（1080p 支援） |
| `vip_level` 為空 / 普通 | 降級到 `seedance2.0` 或 `seedance2.0fast`，720p |

---

## 2. 命令選型決策樹（路徑 C）

```
使用者素材只有 1 張圖 + 提示詞？
├─ 是 → image2video（最輕量，比例自動從圖推斷）
└─ 否（多圖 / 參考影片 / 音頻 / @圖片1@圖片2 多素材 @引用）
    → multimodal2video（全能參考，需手動指定 --ratio）
```

### 2.1 `image2video`（單圖場景，路徑 C 預設）

**典型呼叫**：

```bash
dreamina image2video \
  --image='/path/to/scene.jpg' \
  --prompt="$(cat /tmp/dreamina_prompt.txt)" \
  --duration=15 \
  --model_version=seedance2.0_vip \
  --video_resolution=720p \
  --poll=120
```

**關鍵點**：
- **比例自動從輸入圖推斷**，不要傳 `--ratio`（傳了會報錯）
- `--prompt` 用 `$(cat file)` 讀文件的方式傳，徹底避開 shell 轉義問題（見第 5 節）
- `--duration` 支援 `4-15`，**路徑 C v2 預設值由 image-to-prompt.md 的"建議時長"推算決定，不再硬編碼 15**（v2 升級）
- `--poll=120` 提交後最多前臺等 120 秒，超時自動 fallback 到 `query_result`

### 2.2 `multimodal2video`（全能參考場景）

**典型呼叫**：

```bash
dreamina multimodal2video \
  --image='/path/to/img1.jpg' \
  --image='/path/to/img2.jpg' \
  --prompt="$(cat /tmp/dreamina_prompt.txt)" \
  --ratio=9:16 \
  --duration=15 \
  --model_version=seedance2.0_vip \
  --video_resolution=720p \
  --poll=120
```

**關鍵點**：
- 必須指定 `--ratio`，可選 `1:1, 3:4, 16:9, 4:3, 9:16, 21:9`
- `--image` 可重複多次傳多張圖（上限 9 張）
- 可選 `--video`（上限 3）`--audio`（上限 3，時長 2-15s）
- 至少需要一張 `--image` 或 `--video`

---

## 3. 預設參數約定（Skill 路徑 C 用）

| 參數 | 預設值 | 何時改 |
|--|--|--|
| `--model_version` | `seedance2.0_vip` | 想快速試片/降本 → `seedance2.0fast_vip`；無 VIP → `seedance2.0` |
| `--video_resolution` | `720p` | 成品滿意後使用者要 1080p → 改 `1080p`（僅 `seedance2.0_vip` 支援） |
| `--duration` | `15` | 使用者要更短就按使用者的 |
| `--poll` | `120` | 網路差可調到 `180`；不想等就設 `0` |
| `--ratio`（僅 multimodal） | 跟隨路徑 C 的比例診斷結果 | - |

**品質 / 速度 / 成本光譜**（從高到低）：

```
seedance2.0_vip (1080p)   ← 最終成片
seedance2.0_vip (720p)    ← 預設
seedance2.0               ← 標準
seedance2.0fast_vip       ← VIP 快速試片
seedance2.0fast           ← 最便宜的試片
```

---

## 4. 交互模板（Skill 路徑 C Step 4）

**生成提示詞後，Skill 預設輸出這段詢問**：

```
---

## 是否直接呼叫 dreamina CLI 生成？

- **圖片**：./scene.jpg
- **模型**：seedance2.0_vip
- **分辨率**：720p（效果滿意後可升級 1080p）
- **時長**：15s
- **比例**：自動從圖推斷（image2video）
- **預計前臺等待**：最多 120s，超時轉後臺輪詢

**當前餘額**：[執行 user_credit 查到的值] 積分

回覆：
- `跑` / `yes` → 直接執行 image2video（預設配置）
- `fast` → 換 seedance2.0fast_vip 試片（更便宜更快）
- `1080p` → 升到 1080p 高品質（僅 seedance2.0_vip）
- `no` / 不回 → 只保留提示詞，不執行
```

**使用者回覆後的處理**：

| 回覆 | 動作 |
|--|--|
| `跑` / `yes` / `執行` / `go` | 按預設配置呼叫 image2video |
| `fast` / `試片` | 切換 `--model_version=seedance2.0fast_vip`，其他不變 |
| `1080p` / `高清` | 切換 `--video_resolution=1080p`，警告消耗翻倍 |
| `no` / 不回 / 其他話題 | 不執行，保留提示詞 |
| 提出調整提示詞 | 回到提示詞迭代，調整完再次詢問 |

---

## 5. Shell 轉義與提示詞傳遞

**問題**：Seedance 提示詞經常包含中文引號、英文引號、冒號、逗號、換行，直接塞 `--prompt="..."` 容易翻車。

**穩妥方案：寫入臨時文件 + `$(cat ...)`**

```bash
# 1. 把提示詞寫入臨時文件（cat heredoc 避開所有轉義）
cat > /tmp/dreamina_prompt.txt <<'PROMPT_EOF'
15秒賽博朋克暴雨追逐，8K超高清...（完整提示詞多行都可以）
PROMPT_EOF

# 2. 呼叫時用 $(cat file) 讀入
dreamina image2video \
  --image='/path/to/scene.jpg' \
  --prompt="$(cat /tmp/dreamina_prompt.txt)" \
  --duration=15 \
  --model_version=seedance2.0_vip \
  --video_resolution=720p \
  --poll=120
```

**heredoc 用 `<<'PROMPT_EOF'`（帶單引號）很關鍵**，這樣裡面的 `$` `` ` `` `\` 全部按字面量處理，不會被 shell 二次解釋。

**圖片路徑用單引號包裹**（`'/path/with spaces/img.jpg'`），防空格和特殊字符。

**執行完清理臨時文件**：
```bash
rm -f /tmp/dreamina_prompt.txt
```

---

## 6. 異步任務處理

### 6.1 提交成功的識別

提交後 CLI 會返回 JSON（或結構化輸出），**關鍵字段**：

- `submit_id`：任務 ID，必須記下來
- `gen_status`：任務狀態（`pending` / `running` / `success` / `fail`）
- `result`：成功時包含影片 URL 或本地保存路徑

**判斷**：看 `submit_id` 有沒有拿到。**不看 exit code**。

### 6.2 Poll 超時的處理

如果 `--poll=120` 到點還沒完成，CLI 會返回當前狀態（通常是 `running`），此時要告訴使用者：

```
任務已提交，submit_id=xxxx
目前仍在生成中，前臺等待已超時。可以稍後手動查：

  dreamina query_result --submit_id=xxxx

或者讓我稍等 30-60 秒再幫你查一次。
```

**我可以在對話裡主動再跑一次 query_result**，但不要無腦輪詢燒 token。

### 6.3 失敗處理

`gen_status=fail` 時，讀 `fail_reason` 字段，常見：

| fail_reason | 含義 | 處理 |
|--|--|--|
| `AigcComplianceConfirmationRequired` | 模型需要先在 Web 端完成授權 | 引導使用者去 https://jimeng.jianying.com 對應模型首次使用授權後重試 |
| 內容安全 / 合規相關 | 提示詞或圖片觸發了內容安全 | 分析提示詞，去掉敏感元素重寫 |
| 配額 / 限流 | 模型當前 capacity 緊張 | 建議換 `seedance2.0fast_vip` 或稍後重試 |
| 超時 / 網路 | 服務端出錯 | 直接重試 |

---

## 7. 審計日誌建議

每次執行後在對話裡簡要回顯一次執行記錄，方便使用者回溯：

```
### 執行記錄
- 命令：dreamina image2video
- 圖片：./scene.jpg
- 模型：seedance2.0_vip / 720p / 15s
- submit_id：xxxxxxxx
- 狀態：success
- 結果：[影片路徑或 URL]
- 消耗：[如 CLI 返回了扣分數就寫]
```

---

## 8. 硬約束（Skill 級 guardrail）

1. **跑之前必須先 `user_credit`**，餘額 < 100 拒跑。
2. **prompt 中含品牌名 / 真人名 / 政治人物**時，即使模型沒攔也要先警告。
3. **連續失敗 3 次強制停下問使用者**："問題是提示詞還是模型，是否換策略？"
4. **使用者沒說"跑"就不要跑。** 哪怕提示詞改了 N 版，也只輸出文本。
5. **不要跑 image2video 時傳 `--ratio`**（不支援，會報錯）。
6. **不要把 `--prompt` 的內容直接寫進命令行字符串**，始終走臨時文件方案（第 5 節）。

---

## 9. 常見錯誤速查

| 現象 | 原因 | 解決 |
|--|--|--|
| `command not found: dreamina` | CLI 沒裝 / PATH 沒刷新 | 重開終端，或 `export PATH="$HOME/.local/bin:$PATH"` |
| 登錄狀態丟失 | token 過期 | `dreamina relogin` |
| `unsupported ratio` | image2video 傳了 `--ratio` | 去掉 `--ratio`，image2video 從圖自動推斷 |
| `1080p not supported` | 非 `seedance2.0_vip` 模型用了 1080p | 要麼換模型，要麼改 720p |
| `AigcComplianceConfirmationRequired` | 模型首次使用未授權 | 去 Web 端該模型下走一次生成流程授權，再 retry |
| `duration out of range` | 超出模型支援範圍 | seedance2.0 家族支援 4-15s |
| prompt 裡的中文冒號變亂碼 | shell 轉義出錯 | 用臨時文件方案（第 5 節） |
| 餘額充足但秒掛 | 可能是圖片格式 / 大小問題 | 換 jpg/png，尺寸控制在 2K 以內 |

---

## 10. 與其他文檔的關係

- 路徑 C 提示詞生成方法論 → [image-to-prompt.md](image-to-prompt.md)
- 平臺基礎參數（畫幅/時長等限制）→ [platform-specs.md](platform-specs.md)
- 實時命令參數以 `dreamina <subcommand> -h` 為準，本文檔僅描述 Skill 約定的預設配置

---

## 11. 非路徑 C 場景的兼容

雖然預設只在路徑 C Step 4 啟用 CLI 詢問，但如果使用者在路徑 A / B 中明確說"幫我直接跑"，也可以按同樣的決策樹呼叫：

- 路徑 A（純文本）→ `dreamina text2video`（參數類似，`-h` 現查）
- 路徑 B 的逐鏡頭 → 每個鏡頭單獨調 `image2video` 或 `multimodal2video`
- 角色圖/首幀圖生成 → `dreamina text2image` / `image2image`

這些不是當前集成的主線，使用者明確要求時現場查 `-h` 組命令即可。
