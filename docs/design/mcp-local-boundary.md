# MCP 本機邊界（reach_mcp.py 繞過 IAM）——feat/plugin-login-wall 裁定附註

**結論：`reach_mcp.py` 是本機 stdio MCP server，直呼 `reach_video`（pipeline／providers／store），完全不經過
Flask HTTP API，因此 IAM gate（`reach_video/iam/http.py`）與 S2 workspace 授權（`reach_video/workspace.py`）
都管不到它。本分支（feat/plugin-login-wall）不修改 reach_mcp.py；其授權串接另開後續任務。**

## 現況與風險

| 項目 | 事實 |
|---|---|
| 啟動方式 | 由 MCP 客戶端（Agent CLI）以子行程 spawn：`.venv/bin/python reach_mcp.py`（stdio，newline-delimited JSON-RPC 2.0） |
| 網路監聽 | **無**。原始碼僅 import `json`、`sys`、`reach_video`，無 `socket`／`bind`／`listen`／`HTTPServer`／Flask／port 字樣（`reach_mcp.py:13-21`）；輸入輸出走 stdin/stdout 管線 |
| 生成路徑 | `tool_create_project`（`reach_mcp.py:41`）、`tool_generate_image`（:76）、`tool_generate_video`（:85）直接呼叫 `reach_video.store`／`providers`，不帶任何使用者身份、不產生審計 |
| 風險 | MCP 工具以「本機使用者」的權限寫專案檔、打 provider；無登入牆、無 key_mask、無 audit |

## 邊界要求（不得違反）

1. **僅限本機 stdio**：reach_mcp.py 不得加任何網路監聽（port／socket）；遠端一律走 Flask API＋IAM。
2. **不得對外暴露**：不得在 deploy／nginx／反向代理設定中把 MCP 暴露到網路；App 內嵌 MCP 亦限本機行程間通訊。
3. **後續任務（未做）**：MCP 授權串接——方案候選：(a) MCP 改走 Flask HTTP API（帶 session token），
   (b) 本機 token 檢查（啟動時讀 App 帳戶 token，拒絕未登入生成）。屆時需補審計與 key_mask。

## 與登入牆的關係

- Web／外掛 HTTP 生成入口的登入牆見 `reach_video/iam/http.py` `_deny()`（401 body：
  `{"error":"請先登入","code":"login_required","login_url":"/login?next=…"}`）與
  `static/{studio,canvas,workbench,director,api}.js` 的統一 `api()` 攔截。
- MCP 生成**不在**牆內（見上）；使用者在 /plugin 頁安裝的 MCP 連線是否有效，仍由 App 端帳戶授權另行控管。
