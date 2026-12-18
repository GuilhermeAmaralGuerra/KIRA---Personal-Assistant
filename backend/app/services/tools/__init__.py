"""Catálogo das ferramentas que a KIRA oferece ao Claude (via MCP)."""

from collections.abc import Callable

from app.services.tools import agenda_tools, app_tools, board_tools, browser_tools, file_tools, media_tools, pc_tools, productivity_tools
from app.services.tools.base import Tool, ToolContext


def build_tools(context_getter: Callable[[], ToolContext]) -> list[Tool]:
    return [
        *pc_tools.TOOLS,
        *app_tools.TOOLS,
        *file_tools.build(context_getter),
        *media_tools.TOOLS,
        *productivity_tools.TOOLS,
        *board_tools.TOOLS,
        *agenda_tools.TOOLS,
        *browser_tools.build(context_getter),
    ]
