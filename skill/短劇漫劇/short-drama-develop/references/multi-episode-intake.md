# 多集整稿接入與斷點續跑

當創作者給的是一份已經寫好的多集劇本、散稿或合訂稿，並希望生成或補齊
`專案開發/episode-map.jsonl` 時使用本流程。它不是小說改編分析，也不是把整份檔案塞進一次
提示詞：**Agent 判斷這份檔案實際怎樣分集、每集講了什麼；指令碼只儲存精確定位並防止重複勞動**。

## 不變邊界

- 原檔案原樣儲存在 `輸入/`；byte span 按原始位元組計算，CRLF 不做歸一化。
- 自動標題識別只生成候選索引，不是對檔案語義的裁決。不要為了迎合指令碼而改寫創作者原文。
- 不把整稿、全部分集正文或整季 map 塞進 heredoc、內聯 Python、命令引數或單次模型上下文。
- `episode_intake.py` 不生成轉折、回報、鉤子等創作欄位。它只做索引、校驗、單集切片、
  完成集推導和 Agent 所寫記錄的原子合併。
- 批次沒有通用固定值。Agent 先看索引裡的各集 `byte_length`、實際複雜度和當前可用上下文，
  再為**本輪**明確選擇 `--batch-size`；首輪宜保守，讀過真實切片後可以調整。

## 1. 在工作區只建一次候選索引

```text
python3 <本技能目錄>/scripts/episode_intake.py index \
  輸入/<完整劇本> \
  --source-ref 輸入/<完整劇本> \
  --out 專案開發/_work/episode-intake-index.next.json
```

指令碼識別短獨立行形式的 `第N集`、`第N集 標題` 與 Markdown `# EP N`，統一寫成規範
`EP001` ID。索引只含行/位元組跨度、長度與結構問題，不含正文。

退出碼 `0` 表示機械結構自洽；退出碼 `2` 表示候選已落盤但有缺號、重號、空集或未識別等
問題。

`unmapped_spans` 用 locator 標出**落在任何一集跨度之外**的材料——實際上就是第一個集標題
之前的前言與目錄。它標不出集間說明與尾註：分集跨度從一個集標題一直延伸到下一個集標題
（最後一集延伸到檔案末尾），兩集之間不存在空隙，所以一段插在中間的製作方說明會被並進
前一集，尾註會被並進最後一集，`problems` 仍是空的。**這不是可以靠正則補上的**：
「這一段屬於上一集還是不屬於任何一集」是語義判斷，擴大正則去猜作品語義正是下一段
禁止的做法。

所以「材料不會靜默丟失」這條要靠下面的邊界檢查來保證，而不是靠 `unmapped_spans` 報全：
Agent 必須對每個 `unmapped_spans` 做小範圍檢查，**並且**按下一段的做法讀每一集的首尾幾行，
確認邊界落在正確的位置。
此時根據候選中的 line span，只讀取疑似邊界附近的小段，判斷**這份檔案**使用的是
幕標題、分隔線、混合標題、目錄加正文還是別的規律。不要擴大自動正則去猜作品語義。

非標準結構由 Agent 寫一個很短的 JSONL 邊界檔案，每行只給規範 `episode_id` 與 1-based
`line_start`，必要時給 `line_end`；然後讓工具推導精確 byte span：

```jsonl
{"episode_id":"EP001","line_start":12}
{"episode_id":"EP002","line_start":58}
```

```text
python3 <本技能目錄>/scripts/episode_intake.py manual-index \
  輸入/<完整劇本> <臨時邊界.jsonl> \
  --source-ref 輸入/<完整劇本> \
  --out 專案開發/_work/episode-intake-index.next.json
```

`manual-index` 仍會機械阻斷重號、跳號、倒序、空跨度和非規範 ID，但不會判斷一幕是否應該
屬於上一集還是下一集；這個選擇仍由 Agent 結合檔案內容完成。

自動或手工候選透過檢查後，把它釋出到正式 owner 路徑；不要讓 intake 工具直接覆蓋規範索引：

```text
python3 <本技能目錄>/scripts/episode_intake.py verify \
  專案開發/_work/episode-intake-index.next.json 輸入/<完整劇本>

python3 <core 技能目錄>/scripts/project_tool.py publish <專案根> \
  --owner short-drama-develop --artifact-id series:episode-intake-index \
  --output 專案開發/episode-intake-index.json=專案開發/_work/episode-intake-index.next.json \
  --input 輸入/<完整劇本>
```

釋出成功且下游命令已改讀正式索引後再刪除工作區候選。可重建索引仍透過 owner 的 `publish` 釋出，以保持路徑所有權和原子替換。

## 2. 每次只讀當前集

任何切片前都驗證索引；原檔案變化一個位元組就重建，不沿用舊 locator：

```text
python3 <本技能目錄>/scripts/episode_intake.py verify \
  專案開發/episode-intake-index.json 輸入/<完整劇本>

python3 <本技能目錄>/scripts/episode_intake.py progress \
  專案開發/episode-intake-index.json 輸入/<完整劇本> \
  專案開發/episode-map.jsonl --batch-size <本輪由 Agent 決定>

python3 <本技能目錄>/scripts/episode_intake.py slice \
  專案開發/episode-intake-index.json 輸入/<完整劇本> EP001 \
  --out <臨時單集檔案>
```

只讀取 `next_batch` 指向的單集切片。Agent 根據每集自己的進入狀態、追求、阻力、因果升級、
區域性結果和出去壓力寫 map 記錄；需要連續性時只攜帶已接受的緊湊前情、上一集交接和已有 map
相關記錄，不回讀整稿。每完成一集先落到短 batch JSONL，隨後再處理下一集。

## 3. 合併與釋出

`merge` 讀取當前 map，但必須把結果寫到另一個候選檔案，絕不直接覆蓋當前專案事實：

```text
python3 <本技能目錄>/scripts/episode_intake.py merge \
  專案開發/episode-intake-index.json 輸入/<完整劇本> \
  <本輪 batch.jsonl> 專案開發/episode-map.jsonl \
  --out 專案開發/episode-map.next.jsonl \
  --batch-size <本輪由 Agent 決定>
```

它拒絕未知 ID、批內重號、超過本輪顯式上限的記錄和對已完成集的衝突重寫；相同記錄重放是
no-op。合併成功後，透過 core 的公開生命週期把 `episode-map.next.jsonl` 作為同一 artifact
的新候選釋出，並宣告它實際讀取的完整劇本與索引：

```text
python3 <core 技能目錄>/scripts/project_tool.py publish <專案根> \
  --owner short-drama-develop --artifact-id series:episode-map \
  --output 專案開發/episode-map.jsonl=專案開發/episode-map.next.jsonl \
  --input 輸入/<完整劇本> \
  --input 專案開發/episode-intake-index.json
```

釋出完成後再刪除臨時候選和單集切片。不要讓 `merge` 直接覆蓋
`專案開發/episode-map.jsonl`，也不要繞過 `project_tool.py` 手工替換它。

中斷後先重新執行 `progress`；專案工具可用時也讀取 `status`。磁碟上的當前
`episode-map.jsonl` 是唯一完成真相；checkpoint 若需要只是由它重建的快取，不能用
`last_completed` 猜連續進度。已有 `EP001`、`EP003` 時，`EP002` 仍會出現在 pending，已完成
記錄不會重跑。全部 `pending` 清空後，再做所有者檢查、創作者接受與審查。
