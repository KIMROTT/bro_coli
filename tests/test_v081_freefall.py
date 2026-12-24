"""v0.8.1 한국어 무료 즉시 명령(freefall) 파서·가드·반복·위험 확인 테스트."""

from __future__ import annotations

import pytest

from broccoli.core import freefall
from broccoli.core import keynames


PARSE_CASES = [
    # 스크롤
    ("아래로 내려", "scroll_down", {"direction": "down", "mode": "notches", "amount": 1}),
    ("아래로 내려줘", "scroll_down", None),
    ("위로 올려", "scroll_up", {"direction": "up"}),
    ("조금 내려", "scroll_down", {"mode": "notches", "amount": 1}),
    ("많이 내려", "scroll_down", {"mode": "notches", "amount": 5}),
    ("5칸 내려", "scroll_down", {"mode": "lines", "amount": 5}),
    ("아래로 10칸 내려", "scroll_down", {"mode": "lines", "amount": 10}),
    ("한 페이지 내려", "scroll_down", {"mode": "page"}),
    ("반 페이지 올려", "scroll_up", {"mode": "half"}),
    ("스크롤 내려", "scroll_down", None),
    ("스크롤 올려", "scroll_up", None),
    # 15초 반복
    ("다시", "repeat", {"mode": "same"}),
    ("한 번 더", "repeat", {"mode": "same"}),
    ("계속 내려", "repeat_down", {"mode": "down"}),
    ("계속 올려", "repeat_up", {"mode": "up"}),
    ("조금 더", "repeat_little", {"mode": "little"}),
    ("한 페이지 더", "repeat_page", {"mode": "page"}),
    # 탭 이동
    ("다음 탭", "next_tab", {"tokens": ["ctrl", "tab"]}),
    ("이전 탭", "prev_tab", {"tokens": ["ctrl", "shift", "tab"]}),
    # 확대·축소
    ("확대해", "zoom_in", {"tokens": ["ctrl", "="]}),
    ("키워", "zoom_in", None),
    ("축소해", "zoom_out", {"tokens": ["ctrl", "-"]}),
    ("줄여", "zoom_out", None),
    # 브라우저 기본
    ("찾기", "find", {"tokens": ["ctrl", "f"]}),
    ("뒤로 가", "back", {"tokens": ["alt", "left"]}),
    ("앞으로 가", "forward", {"tokens": ["alt", "right"]}),
    ("새로고침", "reload", {"tokens": ["f5"]}),
    ("새 탭", "new_tab", {"tokens": ["ctrl", "t"]}),
    # 되돌리기
    ("실행 취소", "undo", {"tokens": ["ctrl", "z"]}),
    ("되돌려", "undo", None),
    # 클릭
    ("클릭", "click", {"button": "left"}),
    ("여기 눌러", "click", None),
    ("더블 클릭", "double_click", {"double": True}),
    ("우클릭", "right_click", {"button": "right"}),
    # 창 제어
    ("창 닫아", "win_close", {"tokens": ["alt", "f4"]}),
    ("최소화", "win_min", {"tokens": ["win", "down"]}),
    ("최대화", "win_max", {"tokens": ["win", "up"]}),
    ("이전 창", "win_prev", None),
    ("다음 창", "win_next", None),
    ("바탕화면 보여줘", "show_desktop", {"tokens": ["win", "d"]}),
    ("왼쪽 분할", "snap_left", {"tokens": ["win", "left"]}),
    ("오른쪽 분할", "snap_right", {"tokens": ["win", "right"]}),
    ("다른 모니터로 옮겨", "move_monitor", {"tokens": ["win", "shift", "right"]}),
    # 탭·브라우저 확장
    ("탭 닫아", "close_tab", {"tokens": ["ctrl", "w"]}),
    ("닫은 탭 다시 열어", "reopen_tab", {"tokens": ["ctrl", "shift", "t"]}),
    ("주소창", "address_bar", {"tokens": ["ctrl", "l"]}),
    ("시크릿 창", "incognito", {"tokens": ["ctrl", "shift", "n"]}),
    ("북마크", "bookmarks", {"tokens": ["ctrl", "shift", "b"]}),
    ("다운로드 목록", "downloads_page", {"tokens": ["ctrl", "j"]}),
    ("원래 크기", "zoom_reset", {"tokens": ["ctrl", "0"]}),
    ("전체화면", "fullscreen", {"tokens": ["f11"]}),
    ("맨 위로", "top", {"tokens": ["ctrl", "home"]}),
    ("맨 아래로", "bottom", {"tokens": ["ctrl", "end"]}),
    ("3번 탭", "tab_3", {"tokens": ["ctrl", "3"]}),
    ("8번 탭", "tab_8", {"tokens": ["ctrl", "8"]}),
    ("마지막 탭", "last_tab", {"tokens": ["ctrl", "9"]}),
    # 편집·클립보드
    ("복사해", "copy", {"tokens": ["ctrl", "c"]}),
    ("붙여넣기", "paste", {"tokens": ["ctrl", "v"]}),
    ("서식 없이 붙여넣기", "paste_plain", {"tokens": ["ctrl", "shift", "v"]}),
    ("클립보드 기록", "clipboard_history", {"tokens": ["win", "v"]}),
    ("잘라내기", "cut", {"tokens": ["ctrl", "x"]}),
    ("전체 선택", "select_all", {"tokens": ["ctrl", "a"]}),
    ("저장해", "save", {"tokens": ["ctrl", "s"]}),
    ("다시 실행", "redo", {"tokens": ["ctrl", "y"]}),
    ("지워", "delete", {"tokens": ["delete"]}),
    ("엔터", "enter", {"tokens": ["enter"]}),
    ("줄 바꿈", "newline", {"tokens": ["shift", "enter"]}),
    ("한영 전환", "ime_toggle", {"tokens": ["hanja"]}),
    ("취소", "esc", {"tokens": ["esc"]}),
    ("새로 만들기", "new_file", {"tokens": ["ctrl", "n"]}),
    ("인쇄", "print", {"tokens": ["ctrl", "p"]}),
    # 소리·미디어
    ("볼륨 올려", "vol_up", {"vk": 0xAF}),
    ("볼륨 내려", "vol_down", {"vk": 0xAE}),
    ("음소거", "mute", {"vk": 0xAD}),
    ("재생 일시정지", "play_pause", {"vk": 0xB3}),
    ("다음 곡", "media_next", {"vk": 0xB0}),
    ("이전 곡", "media_prev", {"vk": 0xB1}),
    ("10초 앞으로", "seek_fwd", {"tokens": ["right"]}),
    ("10초 뒤로", "seek_back", {"tokens": ["left"]}),
    ("자막 켜", "captions", {"tokens": ["c"]}),
    # 화면·시스템
    ("화면 캡처", "screenshot", {"tokens": ["win", "shift", "s"]}),
    ("스크린샷", "screenshot", None),
    ("밝기 올려", "bright_up", {"cmd": "brightness_up"}),
    ("밝기 내려", "bright_down", {"cmd": "brightness_down"}),
    ("화상 키보드", "osk", {"target": "osk.exe"}),
    ("돋보기 켜", "magnifier_on", {"target": "magnify.exe"}),
    ("돋보기 꺼", "magnifier_off", {"cmd": "magnifier_close"}),
    ("탐색기 열어", "open_explorer", {"target": "explorer.exe"}),
    ("설정 열어", "open_settings", {"target": "ms-settings:"}),
    ("작업 관리자", "task_manager", {"tokens": ["ctrl", "shift", "esc"]}),
    ("실행 창", "run_dialog", {"tokens": ["win", "r"]}),
    ("화면 잠궈", "lock_screen", {"tokens": ["win", "l"]}),
    ("이모지 창", "emoji", {"tokens": ["win", "."]}),
    ("알림 창", "notifications", {"tokens": ["win", "n"]}),
    ("빠른 설정", "quick_settings", {"tokens": ["win", "a"]}),
    ("작업 보기", "task_view", {"tokens": ["win", "tab"]}),
    ("새 데스크톱", "new_desktop", {"tokens": ["win", "ctrl", "d"]}),
    ("다음 데스크톱", "next_desktop", {"tokens": ["win", "ctrl", "right"]}),
    ("이전 데스크톱", "prev_desktop", {"tokens": ["win", "ctrl", "left"]}),
    # 탐색기 전용
    ("새 폴더", "new_folder", {"tokens": ["ctrl", "shift", "n"]}),
    ("이름 바꾸기", "rename", {"tokens": ["f2"]}),
    ("상위 폴더", "parent_folder", {"tokens": ["alt", "up"]}),
    ("속성 보기", "properties", {"tokens": ["alt", "enter"]}),
    ("새로고침해", "explorer_refresh", {"tokens": ["f5"]}),
    # 자주 쓰는 폴더
    ("다운로드 폴더 열어", "open_downloads", {"kind": "folder", "target": "downloads"}),
    ("바탕화면 폴더 열어", "open_desktop", {"kind": "folder", "target": "desktop"}),
    ("문서 폴더 열어", "open_documents", {"kind": "folder", "target": "documents"}),
    # 열기·입력·단축키
    ("메모장 열어", "open_메모장", {"kind": "app", "target": "notepad.exe"}),
    ("계산기 열어줘", "open_계산기", {"target": "calc.exe"}),
    ("다운로드 폴더 열어줘", "open_downloads", None),
    ("https://example.com 열어", "open_url", {"kind": "url", "target": "https://example.com"}),
    ("안녕하세요 입력해", "type_text", {"text": "안녕하세요"}),
    ("ctrl shift s 눌러", "hotkey", {"tokens": ["ctrl", "shift", "s"]}),
    ("alt f4 눌러", "hotkey", {"tokens": ["alt", "f4"]}),
]


@pytest.mark.parametrize("text,cid,args", PARSE_CASES)
def test_parse_korean_commands(text, cid, args):
    action = freefall.parse(text)
    assert action is not None, text
    assert action["id"] == cid, (text, action)
    if args:
        for k, v in args.items():
            assert action["args"].get(k) == v, (text, k, action["args"])


def test_command_table_covers_80_plus_phrases():
    # 서로 다른 문구가 80개 이상 파싱된다
    texts = {c[0] for c in PARSE_CASES}
    assert len(texts) >= 100


def test_parse_unknown_returns_none():
    for text in ("오늘 날씨 어때", "휴지통 열어", "내일 일정 알려줘", ""):
        assert freefall.parse(text) is None, text


def test_composite_sentence_goes_to_ai():
    for text in ("크롬 열고 다크모드 켜줘", "메모장 열고 글 써줘", "아래로 내려, 복사해", "복사하고 붙여넣기"):
        assert freefall.is_composite(text), text
        out = freefall.dispatch(text, foreground="other")
        assert out["route"] == "ai", text
        assert out["reason"] == "composite"


def test_unknown_command_goes_to_ai():
    out = freefall.dispatch("오늘 날씨 알려줘")
    assert out["route"] == "ai" and out["reason"] == "no_match"
    assert "AI" in out["message"]


def test_browser_only_guard():
    for text in ("찾기", "뒤로 가", "새 탭", "주소창", "3번 탭", "마지막 탭"):
        act = freefall.parse(text)
        assert act["guard"] == freefall.BROWSER_GUARD, text
        blocked = freefall.dispatch(text, foreground="other")
        assert blocked["route"] == "ai" and blocked["reason"] == "guard", text
        blocked_ex = freefall.dispatch(text, foreground="explorer")
        assert blocked_ex["route"] == "ai", text
        ok = freefall.dispatch(text, foreground="browser")
        assert ok["route"] == "local" and ok["action"]["id"] == act["id"], text


def test_explorer_only_guard():
    for text in ("새 폴더", "이름 바꾸기", "상위 폴더", "속성 보기"):
        blocked = freefall.dispatch(text, foreground="browser")
        assert blocked["route"] == "ai" and blocked["reason"] == "guard", text
        ok = freefall.dispatch(text, foreground="explorer")
        assert ok["route"] == "local", text


def test_refresh_works_in_browser_and_explorer_only():
    assert freefall.dispatch("새로고침", foreground="browser")["route"] == "local"
    assert freefall.dispatch("새로고침", foreground="explorer")["route"] == "local"
    blocked = freefall.dispatch("새로고침", foreground="other")
    assert blocked["route"] == "ai" and blocked["reason"] == "guard"


def test_repeat_within_15s_and_expiry():
    t0 = 1000.0
    first = freefall.dispatch("아래로 내려", foreground="other", now=t0)
    last = first["last"]
    again = freefall.dispatch("다시", foreground="other", now=t0 + 10, last=last)
    assert again["route"] == "local" and again["action"]["id"] == "scroll_down"
    assert again["last"]["at"] == t0 + 10
    expired = freefall.dispatch("다시", foreground="other", now=t0 + 16, last=last)
    assert expired["route"] == "ai" and expired["reason"] == "repeat_expired"


def test_repeat_little_and_page_keep_direction():
    t0 = 500.0
    up = freefall.dispatch("위로 올려", now=t0)["last"]
    little = freefall.dispatch("조금 더", now=t0 + 3, last=up)
    assert little["route"] == "local" and little["action"]["args"]["direction"] == "up"
    assert little["action"]["args"]["mode"] == "notches" and little["action"]["args"]["amount"] == 1
    page = freefall.dispatch("한 페이지 더", now=t0 + 4, last=up)
    assert page["route"] == "local" and page["action"]["args"]["mode"] == "page"
    assert page["action"]["args"]["direction"] == "up"


def test_repeat_without_target_goes_to_ai():
    out = freefall.dispatch("다시", now=10.0, last=None)
    assert out["route"] == "ai" and out["reason"] == "repeat_expired"
    # 반복 대상이 아닌 동작(복사)은 last 가 없다
    copied = freefall.dispatch("복사해", now=10.0)
    assert "last" not in copied


def test_continue_down_keeps_last_scroll_amount():
    t0 = 200.0
    last = freefall.dispatch("5칸 내려", now=t0)["last"]
    more = freefall.dispatch("계속 내려", now=t0 + 5, last=last)
    assert more["route"] == "local" and more["action"]["args"]["mode"] == "lines"
    assert more["action"]["args"]["amount"] == 5


def test_danger_commands_need_one_second_confirm():
    for text in ("창 닫아", "화면 잠궈", "지워", "작업 관리자", "실행 창"):
        out = freefall.dispatch(text, confirm_danger=True)
        assert out["route"] == "local" and out["confirm"] is True, text
        assert "1초" in out["message"] and "Esc" in out["message"]
        direct = freefall.dispatch(text, confirm_danger=False)
        assert direct["confirm"] is False, text
        assert direct["result"] == freefall.parse(text)["result"]


def test_results_use_plain_korean_feedback():
    assert freefall.dispatch("아래로 내려")["result"] == "스크롤 내렸습니다"
    assert freefall.dispatch("위로 올려")["result"] == "스크롤 올렸습니다"
    assert freefall.dispatch("창 닫아", confirm_danger=False)["result"] == "닫았습니다"
    assert freefall.dispatch("다른 모니터로 옮겨")["result"] == "옮겼습니다"
    assert freefall.dispatch("볼륨 올려")["result"].endswith("올렸습니다")


def test_open_only_allowlisted_targets():
    for text in ("notepad 열어", "휴지통 열어", "powershell 열어"):
        out = freefall.dispatch(text)
        assert out["route"] == "ai", text
    # v0.8.2: 터미널·CMD 는 허용 목록에 추가됐다
    assert freefall.dispatch("cmd 열어")["route"] == "local"
    # 허용 목록과 URL 은 로컬
    assert freefall.dispatch("메모장 열어")["route"] == "local"
    assert freefall.dispatch("www.example.com 열어")["action"]["args"]["target"] == "https://www.example.com"


def test_keynames_parse_combo_and_display():
    assert keynames.parse_combo("ctrl+shift+space") == ["ctrl", "shift", "space"]
    assert keynames.parse_combo("컨트롤 시프트 에스") == ["ctrl", "shift", "s"]
    assert keynames.parse_combo("ctrl") is None
    assert keynames.parse_combo("ctrl+banana") is None
    assert keynames.display_combo(["ctrl", "shift", "space"]) == "Ctrl+Shift+Space"
    assert keynames.vk_for("f5") == 0x74
    assert keynames.vk_for("hanja") == 0x15  # v0.8.2: VK_HANGUL
