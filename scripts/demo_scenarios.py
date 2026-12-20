"""확인용: 가짜 AI 서버(scripts/fake_openai.py --port 18901)에 시나리오 대본을 미리 넣는다.

사용 예 (프로젝트 폴더에서):
    uv run python scripts/demo_scenarios.py approval   # 승인 카드('이번 대화 동안 허용') 시나리오
    uv run python scripts/demo_scenarios.py failure    # 같은 도구 3회 실패 → 스킬 수정안 카드
    uv run python scripts/demo_scenarios.py memory     # 기억 '물어보고 저장' 카드
    uv run python scripts/demo_scenarios.py reset      # 대본 비우기

대본을 넣은 뒤 화면에서 **새 세션**을 만들고 아무 말이나 보내면 그 시나리오가 진행된다.
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

FAKE = "http://127.0.0.1:18901"
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data_ui_m25"
WORK = DATA / "work"
OTHER = DATA / "other"


def plan(action: str, **kw) -> str:
    return json.dumps({"action": action, **kw}, ensure_ascii=False)


def _post(path: str, body: dict) -> str:
    req = urllib.request.Request(FAKE + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    return urllib.request.urlopen(req).read().decode("utf-8")


def _queue(script: list[str]) -> None:
    print(_post("/__reset", {}))
    print(_post("/__script", {"script": script}))


def approval() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    OTHER.mkdir(parents=True, exist_ok=True)
    for stale in (WORK / "a.txt", WORK / "b.txt", OTHER / "c.txt"):  # 다시 해 볼 수 있게 지난 파일 정리
        if stale.exists():
            stale.unlink()
    _queue([
        plan("tool", tool="fs_write", args={"path": str(WORK / "a.txt"), "content": "하나"}, thought="쓰기"),
        plan("tool", tool="fs_write", args={"path": str(WORK / "b.txt"), "content": "둘"}, thought="쓰기"),
        plan("tool", tool="fs_write", args={"path": str(OTHER / "c.txt"), "content": "셋"}, thought="다른 폴더"),
        plan("respond", text="파일 세 개를 썼어요."),
    ])
    print("→ 새 세션에서 아무 말이나 보내면: 승인 카드(체크박스 '이번 대화 동안 허용') → 체크하고 실행 →")
    print("   같은 폴더 b.txt 는 카드 없이 진행, 다른 폴더 c.txt 만 두 번째 카드가 뜹니다.")


def failure() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    missing = WORK / "missing.txt"
    fail = plan("tool", tool="fs_read", args={"path": str(missing)}, thought="메모 읽기")
    mem_empty = json.dumps({"items": [], "memory_md_patch": ""}, ensure_ascii=False)
    skill_fix = json.dumps({
        "should_save": True, "update_slug": "메모-읽기", "name": "메모 읽기",
        "description": "메모 파일을 읽을 때 쓴다", "triggers": ["메모", "읽기"],
        "body": "## 언제 쓰나\n메모 파일을 읽을 때.\n\n## 절차\n1. fs_list로 폴더를 본다.\n2. fs_read로 읽는다.\n\n"
                "## 주의\n- 경로를 정확히 쓴다.\n- 파일이 없으면 fs_list로 먼저 확인한다.",
    }, ensure_ascii=False)
    _queue([fail, fail, fail, plan("respond", text="메모 파일을 찾지 못했어요."), mem_empty, skill_fix])
    print("→ 새 세션에서 아무 말이나 보내면: fs_read 3회 실패 뒤 '같은 실패가 반복돼요 — 스킬 수정안' 카드가 뜹니다.")
    print("   (스킬 '메모 읽기'가 있어야 '보강' 카드가 됩니다 — 없으면 앱이 안내를 보여 줍니다)")


def memory() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "todo.txt").write_text("장보기: 브로콜리", encoding="utf-8")
    mem_ok = json.dumps({
        "items": [{"kind": "preference", "text": "답변은 짧게", "pinned": True},
                  {"kind": "project", "text": "브로콜리 앱을 만들고 있다", "pinned": False}],
        "memory_md_patch": "## 나에 대해서\n- 파이썬을 배우는 중",
    }, ensure_ascii=False)
    _queue([
        plan("tool", tool="fs_list", args={"path": str(WORK)}, thought="목록 보기"),
        plan("tool", tool="fs_read", args={"path": str(WORK / "todo.txt")}, thought="메모 읽기"),
        plan("respond", text="메모를 확인했어요."),
        mem_ok,
    ])
    print("→ 새 세션에서 아무 말이나 보내면: '이번 대화에서 기억할 것이 있어요' 카드가 뜹니다.")
    print("   (설정의 기억 저장 방식이 '물어보고 저장'이어야 카드로 뜹니다)")


def mcp() -> None:
    """MCP 도구 시나리오 — 설정에 MCP 서버(별칭 notes)의 echo(읽기 자동)·add_note(쓰기 승인)를 켜 둔 상태에서."""
    _queue([
        plan("tool", tool="mcp_notes_echo", args={"text": "안녕, 콜리!"}, thought="MCP 읽기 도구"),
        plan("tool", tool="mcp_notes_add_note", args={"text": "브로콜리 MCP 확인"}, thought="MCP 쓰기 도구"),
        plan("respond", text="MCP 도구로 에코를 확인하고, 메모도 저장했어요."),
    ])
    print("→ 새 세션에서 아무 말이나 보내면: 읽기 자동 도구(mcp_notes_echo)는 카드 없이 실행 →")
    print("   쓰기 승인 도구(mcp_notes_add_note)는 승인 카드 → 승인하면 실행됩니다.")
    print("   (설정 > MCP 서버에 별칭 notes 서버가 있고, echo=읽기 자동·add_note=쓰기 승인으로 켜져 있어야 해요)")


def reset() -> None:
    print(_post("/__reset", {}))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["approval", "failure", "memory", "mcp", "reset"])
    args = parser.parse_args()
    {"approval": approval, "failure": failure, "memory": memory, "mcp": mcp, "reset": reset}[args.scenario]()
    if args.scenario not in ("approval", "failure", "memory", "mcp"):
        print("→ 대본을 비웠습니다(이제부터는 기본 인사 응답만).")


if __name__ == "__main__":
    main()
