"""Application Service 層（M1）。

Web 路由與未來的 MCP 工具共用此層；MCP 層（M2）不得 import store/providers/data，
只依賴 `reach_video.services.*`。授權一律經 `services.authz.authorize`。
"""
