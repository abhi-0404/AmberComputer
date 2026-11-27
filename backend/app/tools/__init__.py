"""Importing this package registers every tool in TOOLS."""
from app.tools import documents, email, procurement, records, schedule, spreadsheets  # noqa: F401
from app.tools.runner import TOOLS, ToolError, ToolRunner

__all__ = ["TOOLS", "ToolError", "ToolRunner"]
