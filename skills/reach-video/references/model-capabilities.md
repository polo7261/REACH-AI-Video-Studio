# 模型能力

資料：`data/capabilities.json`（18 維度）。目前只收錄 local-comfy 的三個 preset；平台另有更多 preset（如 ltx-25、hunyuan15、minimax-h3、qwen-image-edit 等，共 16 個）尚未收錄，須以 `model list` 與平台為準，不得臆測。後續 Phase 應改由後端經 REST 提供，避免手動維護而漂移。

| 模型 | 類型 | 重點 |
|---|---|---|
| flux2-dev | image | 20 步、1024²、尺寸倍數 16，品質優先 |
| flux2-turbo | image | 8 步、速度優先 |
| wan22-i2v | video | I2V 需首幀、16fps、81 幀（約 5s）、幀數倍數 4、無音訊 |

流程：先 `reach-video model list` 看 key 狀態與 routing，再對照此表決定 Unit 長度與特效。能力資料可能落後平台，以平台為準，發現不符請回報更新。
