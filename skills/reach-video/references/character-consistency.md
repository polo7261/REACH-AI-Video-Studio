# 角色一致性

- 先產出角色三視圖（正／側／背）與固定描述詞（髮型、服裝、配色、特徵）；每個 Unit 的 prompt 逐字重用同一段。
- I2V 以角色首幀為準，不在 video prompt 重新描述外觀。
- 參考圖：平台 preset 標示 qwen-image-edit-2511（含 fast）需參考圖改圖、minimax-h3-r2v 為參考圖→影片（角色連戲）；這些尚未收錄於 capabilities.json。其餘模型與角色 LoRA 為 `unknown`，以實測驗證，不要承諾。
- 驗收：同一角色在各 Unit 的臉、服裝顏色一致；不一致就重抽首幀，不要硬改 prompt。
