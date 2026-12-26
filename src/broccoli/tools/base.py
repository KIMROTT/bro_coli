"""도구 계약(ToolSpec)과 레지스트리, 작은 인자 검증기 (§5.1)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable


class ToolError(Exception):
    """도구 실행 오류. error_class: transient | auth | permanent | policy"""

    def __init__(self, message: str, error_class: str = "permanent"):
        super().__init__(message)
        self.message = message
        self.error_class = error_class


@dataclass
class ToolContext:
    settings: Any = None
    conn: Any = None
    run_id: str = ""
    session_id: str = ""
    allowed_folders: list[str] = field(default_factory=list)
    autonomy: bool = False
    allow_local_fetch: bool = False
    skills_dir: str = ""          # 데이터 폴더의 skills/ 경로(스킬 본문 읽기 허용)
    tool_call_id: str = ""        # 지금 실행 중인 tool_calls.id (체크포인트 기록용)
    blocked_domains: tuple[str, ...] = ()   # 사이트 차단 목록(security.website_blocklist, 켜져 있을 때만 채워진다)
    extra_read_roots: tuple[str, ...] = ()  # M3-4 D6: 외부 스킬 폴더 — 읽기만 허용(쓰기·삭제 불가)
    cancel_event: Any = None      # v0.3: [중지] 즉시 취소 신호(threading.Event)
    provider: str = ""            # v0.8.4: 이 실행에 쓰는 AI 공급자(Drive WebP 지원 판별용)
    model: str = ""               # v0.8.4: 이 실행에 쓰는 모델 ID


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    side_effect: str                      # read | write | destructive
    handler: Callable[[dict, ToolContext], dict]
    summarize: Callable[[dict], str] | None = None
    preview: Callable[[dict, ToolContext], str] | None = None   # 승인 카드에 보여 줄 변경 미리보기(diff 등)
    # v0.8.0: 승인 카드 생성 직전 사전 검증 — 실패(ToolError)하면 카드 없이 실패 처리한다.
    precheck: Callable[[dict, ToolContext], None] | None = None
    timeout_s: float = 30.0
    idempotent: bool = True

    def summary(self, args: dict) -> str:
        if self.summarize:
            try:
                return self.summarize(args or {})
            except Exception:  # noqa: BLE001
                pass
        return f"{self.name} 도구를 실행합니다"


TOOLS: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    TOOLS[spec.name] = spec
    return spec


def get_tool(name: str) -> ToolSpec | None:
    return TOOLS.get(name)


def all_tools() -> list[ToolSpec]:
    return [TOOLS[name] for name in sorted(TOOLS)]


def validate_args(spec: ToolSpec, args: Any) -> list[str]:
    """작은 JSON Schema 검증(required · type · enum · min/max) — 실패하면 모델에 오류를 돌려준다."""
    errors: list[str] = []
    schema = spec.input_schema or {}
    if not isinstance(args, dict):
        return ["args 는 JSON 객체여야 합니다."]
    props: dict = schema.get("properties") or {}
    for key in schema.get("required") or []:
        if key not in args or args[key] in (None, ""):
            errors.append(f"필수 인자 '{key}' 가 없습니다.")
    for key, value in args.items():
        if key not in props:
            errors.append(f"알 수 없는 인자 '{key}' 입니다. 쓸 수 있는 인자: {', '.join(props) or '(없음)'}")
            continue
        rule = props[key] or {}
        kind = rule.get("type")
        ok = True
        if kind == "string":
            ok = isinstance(value, str)
        elif kind == "integer":
            ok = isinstance(value, int) and not isinstance(value, bool)
        elif kind == "number":
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        elif kind == "boolean":
            ok = isinstance(value, bool)
        elif kind == "array":
            ok = isinstance(value, list)
        if not ok:
            errors.append(f"인자 '{key}' 는 {kind} 형이어야 합니다.")
            continue
        if "enum" in rule and value not in rule["enum"]:
            errors.append(f"인자 '{key}' 는 {rule['enum']} 중 하나여야 합니다.")
        if kind == "string" and isinstance(value, str):
            if "minLength" in rule and len(value) < rule["minLength"]:
                errors.append(f"인자 '{key}' 가 너무 짧습니다(최소 {rule['minLength']}자).")
            if "maxLength" in rule and len(value) > rule["maxLength"]:
                errors.append(f"인자 '{key}' 가 너무 깁니다(최대 {rule['maxLength']}자).")
        if kind in ("integer", "number") and isinstance(value, (int, float)) and not isinstance(value, bool):
            if "minimum" in rule and value < rule["minimum"]:
                errors.append(f"인자 '{key}' 는 {rule['minimum']} 이상이어야 합니다.")
            if "maximum" in rule and value > rule["maximum"]:
                errors.append(f"인자 '{key}' 는 {rule['maximum']} 이하여야 합니다.")
    return errors


_TYPE_SHORT = {"string": "str", "integer": "int", "number": "num", "boolean": "bool", "array": "arr", "object": "obj"}
CATALOG_DESC_MAX = 100


def _catalog_desc(description: str, limit: int = CATALOG_DESC_MAX) -> str:
    """카탈로그용 한 줄 설명 — 공백 정리 후 limit 자로 자른다(중복 서술 제거)."""
    text = " ".join(str(description or "").split())
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _compact_args(schema: dict) -> str:
    """입력 스키마를 짧게: 이름*:타입, 선택인자:타입, enum(a|b) — 필수 이름·타입·enum 은 유지한다."""
    schema = schema or {}
    props = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    tokens: list[str] = []
    for name, rule in props.items():
        rule = rule if isinstance(rule, dict) else {}
        kind = _TYPE_SHORT.get(str(rule.get("type") or ""), str(rule.get("type") or "any"))
        enum = rule.get("enum")
        if isinstance(enum, list) and enum:
            kind = "enum(" + "|".join(str(v) for v in enum) + ")"
        tokens.append(f"{name}{'*' if name in required else ''}:{kind}")
    return ", ".join(tokens)


def tool_catalog_text(tools: list[ToolSpec] | None = None) -> str:
    """플래너 프롬프트에 넣을 컴팩트 도구 목록(v0.6.2 T1) — 이름(인자): 짧은 설명.

    필수 인자(*), 타입, enum 값은 그대로 남겨 모델이 정확한 인자를 쓰게 한다.
    긴 설명·반복되는 JSON 스키마 서술은 잘라 토큰을 아낀다.
    """
    lines = ["형식: - 이름(인자*:타입, 선택:타입): 설명 (*=필수, enum=허용값)"]
    for spec in tools if tools is not None else all_tools():
        args = _compact_args(spec.input_schema)
        lines.append(f"- {spec.name}({args}): {_catalog_desc(spec.description)}")
    return "\n".join(lines)


# ── v0.7.0 A1: 도구 그룹 지연 로딩 ──────────────────────────────────────────
# 그룹 id · 한국어 라벨 · 짧은 설명 · 목표 문장에서 그룹을 추론하는 키워드(정규식 조각)
# · 회원 도구 이름/접두어(레지스트리에서 파생). 메타 도구(tool_load·skill_search)는 어느 그룹에도 속하지 않는다.
TOOL_GROUPS: tuple[dict, ...] = (
    {"id": "fs", "label": "파일", "description": "파일·폴더 목록·읽기·검색·쓰기·정리",
     "keywords": ("파일", "폴더", "디렉터", "디렉토", "경로", "목록", "읽어", "읽기", "저장", "쓰기",
                  "삭제", "지워", "옮겨", "정리", "압축", r"\bfile\b", r"\bfolder\b", r"\bdirectory\b"),
     "prefixes": ("fs_",), "names": ()},
    {"id": "shell", "label": "터미널", "description": "터미널 명령 실행",
     "keywords": ("터미널", "셸", r"\bshell\b", r"\bcmd\b", "powershell", r"명령", r"실행해", "설치",
                  "빌드", "컴파일", r"\bpip\b", r"\bgit\b", "버전"),
     "prefixes": (), "names": ("shell_exec",)},
    {"id": "web", "label": "웹", "description": "웹 검색·페이지 읽기·HTTP 요청",
     "keywords": ("검색", r"\b웹\b", "인터넷", "뉴스", "날씨", r"\burl\b", r"https?://", r"\bapi\b", "사이트"),
     "prefixes": (), "names": ("web_search", "fetch_url", "http_request")},
    {"id": "browser", "label": "브라우저", "description": "PC 브라우저 열기·읽기·클릭·로그인",
     "keywords": ("브라우저", "크롬", "엣지", r"\bchrome\b", r"\bedge\b", r"browser_[a-z_]+", r"웹\s*페이지",
                  "웹페이지", "웹사이트", "홈페이지", "사이트", "로그인", r"2단계\s*인증", "캡차", "captcha",
                  "메일", "본인인증", "간편인증", "공동인증서", "정부24", "홈택스", "위택스", "네이버 로그인",
                  r"https?://", r"www\."),
     "prefixes": ("browser_",), "names": ()},
    {"id": "hwpx", "label": "한글문서", "description": "한글(.hwpx) 읽기·양식 채우기·생성·검수",
     "keywords": (r"hwpx", r"\.?hwp(?:$|[^a-z])", r"한글\s*(?:문서|파일|양식)", "공문", "기안", "kordoc",
                  r"hwpx_[a-z_]+", r"양식을?\s*채", r"표를?\s*채", "영수증", r"지출\s*결의", "지출결의서", "품의서"),
     "prefixes": ("hwpx_",), "names": ()},
    {"id": "kb", "label": "내자료", "description": "내 자료(지식 베이스) 검색",
     "keywords": (r"내\s*자료", "지식\\s*베이스", r"\bkb\b", "자료에서", "자료를\\s*찾"),
     "prefixes": (), "names": ("kb_search",)},
    {"id": "sessions", "label": "대화기록", "description": "다른 대화방 기록 검색",
     "keywords": (r"지난\s*대화", r"이전\s*대화", r"대화\s*기록", r"다른\s*대화", "세션", "예전에", "저번에"),
     "prefixes": (), "names": ("session_search",)},
    {"id": "drive", "label": "화면조작", "description": "마우스·키보드로 실제 화면 조작(Drive)",
     "keywords": (r"화면\s*조작", "마우스", "드래그", "타이핑", r"drive_[a-z_]+", r"컴퓨터\s*조작", r"\bcomputer\b"),
     "prefixes": ("drive_",), "names": ()},
    {"id": "system", "label": "시스템", "description": "PC 사양(OS·CPU·RAM·GPU·디스크)",
     "keywords": ("사양", "스펙", r"시스템\s*정보", r"내\s*pc", r"컴퓨터\s*(?:사양|정보)", r"\bcpu\b",
                  r"\bram\b", r"\bgpu\b", "운영체제"),
     "prefixes": (), "names": ("system_info",)},
    # v0.9.0: 단골 앱 레시피(유튜브 타임라인·재생, 지메일 작성, 최근 문서·한글 문서).
    {"id": "recipes", "label": "레시피", "description": "유튜브·Gmail·문서 빠른 실행",
     "keywords": (r"타임라인", "유튜브", r"\bgmail\b", "지메일", r"최근\s*(?:문서|파일|사진|영상)",
                  r"한글\s*문서", r"메일\s*(?:써|작성|보내)", r"app_recipe", r"재생\s*속도"),
     "prefixes": (), "names": ("app_recipe",)},
)
TOOL_GROUP_IDS: tuple[str, ...] = tuple(str(g["id"]) for g in TOOL_GROUPS)
TOOL_GROUPS_BY_ID: dict[str, dict] = {str(g["id"]): g for g in TOOL_GROUPS}
_GROUP_ALIASES = {
    "file": "fs", "files": "fs", "파일": "fs", "terminal": "shell", "터미널": "shell", "shell_exec": "shell",
    "웹": "web", "브라우저": "browser", "한글": "hwpx", "한글문서": "hwpx", "내자료": "kb",
    "대화기록": "sessions", "시스템": "system", "화면조작": "drive", "화면": "drive", "컴퓨터": "drive",
    # v0.8.0: 메일·인증·정부 사이트 별칭은 tool_load 그룹 설명에서만 쓴다.
    "메일": "browser", "본인인증": "browser", "간편인증": "browser", "공동인증서": "browser",
    "정부24": "browser", "홈택스": "browser", "위택스": "browser", "네이버 로그인": "browser",
}


def tool_group_of(name: str) -> str | None:
    """도구 이름 → 소속 그룹 id (메타 도구·MCP 도구처럼 그룹이 없는 도구는 None)."""
    text = str(name or "")
    if not text:
        return None
    for group in TOOL_GROUPS:
        if text in (group.get("names") or ()):
            return str(group["id"])
    for group in TOOL_GROUPS:
        if any(text.startswith(prefix) for prefix in (group.get("prefixes") or ())):
            return str(group["id"])
    return None


def resolve_tool_group(raw: str) -> str | None:
    """그룹 id·라벨·별칭 → 정규 그룹 id. 모르면 None."""
    key = str(raw or "").strip().casefold()
    if not key:
        return None
    for group in TOOL_GROUPS:
        if key in (str(group["id"]).casefold(), str(group["label"]).casefold()):
            return str(group["id"])
    return _GROUP_ALIASES.get(key)


@lru_cache(maxsize=32)
def _group_hint_pattern(group_id: str) -> re.Pattern | None:
    group = TOOL_GROUPS_BY_ID.get(str(group_id))
    if not group:
        return None
    parts = [str(k) for k in (group.get("keywords") or ()) if str(k)]
    if not parts:
        return None
    return re.compile("|".join(f"(?:{part})" for part in parts), re.IGNORECASE)


def infer_tool_groups(goal: str, tool_names=None) -> list[str]:
    """목표 문장 키워드와 이미 쓰인 도구 이름으로 이번 실행에 미리 불러올 그룹을 추론한다(고정 순서)."""
    text = str(goal or "")
    found: set[str] = set()
    for group in TOOL_GROUPS:
        pattern = _group_hint_pattern(str(group["id"]))
        if pattern is not None and pattern.search(text):
            found.add(str(group["id"]))
    for name in tool_names or ():
        gid = tool_group_of(str(name))
        if gid:
            found.add(gid)
    return [str(group["id"]) for group in TOOL_GROUPS if str(group["id"]) in found]


def group_index_text() -> str:
    """정적 프롬프트에 기계적으로 들어가는 컴팩트 그룹 목록(그룹당 1줄, 내용 고정)."""
    lines = ['도구 그룹 (필요한 그룹만 tool_load(group="<id>")로 불러온다):']
    for group in TOOL_GROUPS:
        lines.append(f"- {group['id']}({group['label']}): {group['description']}")
    return "\n".join(lines)


def group_catalog_text(groups, tools: list[ToolSpec] | None = None) -> str:
    """지정한 그룹들에 속한 도구의 카탈로그(이름(인자): 설명) — 로딩된 그룹을 동적 꼬리에 넣을 때 쓴다."""
    wanted = {resolve_tool_group(str(g)) or str(g).strip().casefold() for g in (groups or []) if str(g).strip()}
    if not wanted:
        return ""
    subset = [spec for spec in (tools if tools is not None else all_tools())
              if tool_group_of(spec.name) in wanted]
    if not subset:
        return ""
    return tool_catalog_text(subset)


def group_tool_names(group_id: str, tools: list[ToolSpec] | None = None) -> list[str]:
    """그룹에 속한 레지스트리 도구 이름 목록(그룹 id 가 아니면 빈 목록)."""
    gid = resolve_tool_group(group_id)
    if not gid:
        return []
    return [spec.name for spec in (tools if tools is not None else all_tools()) if tool_group_of(spec.name) == gid]


__all__ = ["TOOLS", "ToolContext", "ToolError", "ToolSpec", "register", "get_tool", "all_tools",
           "validate_args", "tool_catalog_text", "TOOL_GROUPS", "TOOL_GROUP_IDS", "TOOL_GROUPS_BY_ID",
           "tool_group_of", "resolve_tool_group", "infer_tool_groups", "group_index_text",
           "group_catalog_text", "group_tool_names"]
