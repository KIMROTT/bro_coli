"""도구 33종(파일 11 · 터미널 1 · 웹 2 · 내 자료 검색 1 · 대화 기록 검색 1 · 외부 API 1 · 브라우저 7 · 한글 문서 5 · 시스템 1)
v0.7.0 메타 도구 2종(tool_load · skill_search). import 하면 레지스트리에 등록된다."""

from .base import (  # noqa: F401
    TOOL_GROUP_IDS, TOOL_GROUPS, TOOL_GROUPS_BY_ID, TOOLS, ToolContext, ToolError, ToolSpec, all_tools,
    get_tool, group_catalog_text, group_index_text, group_tool_names, infer_tool_groups, register,
    resolve_tool_group, tool_catalog_text, tool_group_of, validate_args,
)
from . import fs  # noqa: F401,E402  — 등록 부수효과
from . import shell  # noqa: F401,E402
from . import web  # noqa: F401,E402
from . import kb  # noqa: F401,E402
from . import sessions  # noqa: F401,E402
from . import http  # noqa: F401,E402
from . import browser  # noqa: F401,E402  — M5-2 PC 브라우저 도구 7종
from . import hwpx  # noqa: F401,E402  — M5-3 한글(.hwpx) 공문서·양식 도구 5종
from . import system  # noqa: F401,E402  — 내장 PC 사양 조회(읽기 전용)
from . import catalog  # noqa: F401,E402  — v0.7.0 메타 도구(tool_load·skill_search)
from . import drive  # noqa: F401,E402  — v0.8.1 화면 조작 도구 5종
from . import recipes  # noqa: F401,E402  — v0.9.0 단골 앱 레시피 도구(app_recipe)

__all__ = [
    "TOOLS", "ToolContext", "ToolError", "ToolSpec", "all_tools", "get_tool", "register",
    "tool_catalog_text", "validate_args", "TOOL_GROUPS", "TOOL_GROUP_IDS", "TOOL_GROUPS_BY_ID",
    "tool_group_of", "resolve_tool_group", "infer_tool_groups", "group_index_text",
    "group_catalog_text", "group_tool_names",
]
