# CLI 指令參考（v0.1.0）

全域：`--version --base-url --profile --timeout`。連線優先序：`--base-url` > `REACH_BASE_URL` > profile > `http://127.0.0.1:35350`。

## 已實作
| 指令 | 用途 |
|---|---|
| `doctor` | 連線、mode（local/server）、供應商 key 狀態 |
| `profile add\|list\|use\|remove` | 管理連線設定（只存 url 與 token 環境變數名稱） |
| `project list` / `project get <pid>` | 讀專案 |
| `project create --idea ... [--duration --ratio --style --title] [--dry-run]` | 建專案；`--dry-run` 不送出 |
| `model list [--provider id]` | 供應商與模型、key 狀態、routing |
| `job get <jid>` | 查 Job 狀態 |
| `canvas get <pid>` / `canvas validate <pid>` | 讀畫布；本地驗證 DAG（重複、未知 kind、不存在節點、環） |
| `canvas layout <pid> [--dry-run]` | 依拓撲層級由左至右自動排版 |
| `node list <pid>` / `node add <pid> --kind text\|image\|video\|audio\|compose [--title --prompt --model --x --y] [--dry-run]` / `node remove <pid> <nid> [--dry-run]` | 節點讀寫（remove 連帶刪其連線） |
| `edge add\|remove <pid> <from> <to> [--dry-run]` | 連線讀寫；`add` 若成環會被拒絕（exit 2） |

## 規劃中（尚未實作，不可使用）
auth、asset、character、storyboard、image、video（生成類，Phase 4 才開放）、job（cancel/rerun/wait）、gpu、export、`skill install`。待後續 Phase 與後端 API 完成後補上。

## 注意
- 後端目前無驗證／RBAC，token 尚未被伺服器驗證（Phase 4）。
- ID 格式：專案 10 位 hex、Job 12 位 hex；錯誤格式在送出前即 exit 2。
- canvas 寫入為「讀取 → 本地修改與驗證 → 重讀比對 → PUT」，期間被他人改動則中止（exit 1）；後端無 revision，非原子，樂觀鎖待後端提供。
- canvas/node/edge 只改畫布結構，不觸發任何生成；節點 kind 目前為後端的 5 種。
