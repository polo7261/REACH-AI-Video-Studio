"""MCP 工具層（M2-9；MCP_TOOL_CONTRACT.md §2 P0）。

邊界規則（MCP_SERVER.md §5 防繞過）：
- 只允許 import `reach_video.services/*`、`reach_video.iam.tokens`（驗 token 用）與 Flask app context；
  **禁止** import `store`／`providers`（靜態檢查測試 tests/test_mcp_tools.py::test_static_no_forbidden_imports）。
- 工具一律經 ToolCtx.require_scope 後呼叫 services；授權交集由 services.authz.authorize 執行。
"""
