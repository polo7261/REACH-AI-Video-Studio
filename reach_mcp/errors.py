"""MCP 工具錯誤（MCP_TOOL_CONTRACT.md §5 錯誤契約）。"""
from __future__ import annotations

from typing import Any


class McpError(Exception):
    """工具層預期錯誤：回 isError＋structuredContent.error（code/message/retryable/details）。"""

    def __init__(self, code: str, message: str, *, status: int = 400,
                 retryable: bool = False, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status
        self.retryable, self.details = retryable, (details or {})

    def payload(self) -> dict:
        return {"error": {"code": self.code, "message": self.message,
                          "retryable": self.retryable, "details": self.details}}
