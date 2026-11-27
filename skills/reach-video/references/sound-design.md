# 音效設計

音訊依模型而異：wan22-i2v 不輸出音訊；ltx-25 與 minimax-h3 系列（comfy_presets.py 標示）含原生／同步音訊。選模型時以 `model list` 與平台為準；不含音訊者，音效、配樂、旁白在剪輯／合成階段加入。
每個 Unit 記錄：環境音、動作音效、配樂情緒、對白；特效對應音效（如爆炸＋低頻衝擊、Time Freeze＋音訊驟停）。
TTS／音樂供應商是否可用以 `model list` 為準。
