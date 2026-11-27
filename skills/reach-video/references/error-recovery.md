# 錯誤復原

| 狀況 | 處置 |
|---|---|
| exit 3 連線 | local：請使用者 start.command；server：檢查位址／服務／防火牆 |
| exit 4 | 確認 ID；用 `project list` 重取 |
| exit 6 逾時 | **不要重送**；用 `job get` 查是否已建立 |
| Job failed | 讀 error；金鑰缺失→請使用者設定；模型限制→改 Unit／模型 |
| 同一錯誤出現兩次 | 停止重試，回報使用者並提出替代方案 |
| 雲端額度 | 未經授權不得消耗；Plan Only 預設 |
