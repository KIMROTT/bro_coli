"""한국어 무료 즉시 명령(freefall) 파서 — 순수 규칙, Windows 호출 없음.

- AI 호출 없이 ~1ms 안에 로컬 동작으로 바꾼다.
- 목록에 없거나 복합 문장이거나 앞 창 가드에 걸리면 route="ai" 로 넘긴다.
- 실제 입력 실행은 core/drive.py 가 맡는다(테스트는 FakeInput).
"""

from __future__ import annotations

import re
import time
from urllib.parse import quote

from . import keynames
from .korean import to_hae

REPEAT_WINDOW_S = 15.0

BROWSER_GUARD = "browser"
EXPLORER_GUARD = "explorer"
BROWSER_EXPLORER_GUARD = "browser_explorer"

OPEN_TARGETS: dict[str, tuple[str, str]] = {
    "메모장": ("app", "notepad.exe"),
    "계산기": ("app", "calc.exe"),
    "그림판": ("app", "mspaint.exe"),
    "크롬": ("app", "chrome.exe"),
    "엣지": ("app", "msedge.exe"),
    "파이어폭스": ("app", "firefox.exe"),
    "워드": ("app", "winword.exe"),
    "엑셀": ("app", "excel.exe"),
    "탐색기": ("app", "explorer.exe"),
    "설정": ("shell", "ms-settings:"),
    "화상 키보드": ("app", "osk.exe"),
    "돋보기": ("app", "magnify.exe"),
    "브라우저": ("url", "https://www.google.com"),
    "카톡": ("app", "KakaoTalk.exe"),
    "디스코드": ("app", "Discord.exe"),
    "슬랙": ("app", "slack.exe"),
    "노션": ("app", "Notion.exe"),
    "스포티파이": ("app", "Spotify.exe"),
    "vs코드": ("app", "Code.exe"),
    "파워포인트": ("app", "powerpnt.exe"),
    "한글": ("app", "Hwp.exe"),
    "터미널": ("app", "cmd.exe"),
    "유튜브": ("url", "https://www.youtube.com"),
    "네이버": ("url", "https://www.naver.com"),
    "구글": ("url", "https://www.google.com"),
    "깃허브": ("url", "https://github.com"),
    "지메일": ("url", "https://mail.google.com"),
    "넷플릭스": ("url", "https://www.netflix.com"),
    "다운로드 폴더": ("folder", "downloads"),
    "바탕화면": ("folder", "desktop"),
    "문서 폴더": ("folder", "documents"),
    "사진 폴더": ("folder", "pictures"),
    "동영상 폴더": ("folder", "videos"),
    "음악 폴더": ("folder", "music"),
}
OPEN_ALIASES = {
    "크롬 브라우저": "크롬", "구글 크롬": "크롬", "마이크로소프트 엣지": "엣지",
    "윈도우 탐색기": "탐색기", "파일 탐색기": "탐색기", "내 pc": "탐색기",
    "다운로드": "다운로드 폴더", "다운로드 폴더": "다운로드 폴더",
    "바탕 화면": "바탕화면", "바탕화면 폴더": "바탕화면",
    "문서": "문서 폴더", "문서 폴더": "문서 폴더",
    "웹 브라우저": "브라우저", "인터넷": "브라우저", "인터넷 브라우저": "브라우저",
    "카카오톡": "카톡", "카카오 톡": "카톡",
    "slack": "슬랙", "discord": "디스코드", "notion": "노션", "spotify": "스포티파이",
    "vscode": "vs코드", "vs code": "vs코드", "브이에스코드": "vs코드", "비주얼 스튜디오 코드": "vs코드",
    "ppt": "파워포인트", "피피티": "파워포인트", "powerpoint": "파워포인트",
    "한컴": "한글", "한컴오피스": "한글", "한글과컴퓨터": "한글", "아래한글": "한글",
    "cmd": "터미널", "명령 프롬프트": "터미널", "명령프롬프트": "터미널", "windows terminal": "터미널",
    "youtube": "유튜브", "naver": "네이버", "google": "구글", "github": "깃허브",
    "gmail": "지메일", "netflix": "넷플릭스",
    "사진": "사진 폴더", "사진 폴더": "사진 폴더",
    "동영상": "동영상 폴더", "영상": "동영상 폴더", "영상 폴더": "동영상 폴더", "동영상 폴더": "동영상 폴더",
    "음악": "음악 폴더", "음악 폴더": "음악 폴더",
    "휴지통": None,
}
URL_RE = re.compile(r"^(https?://[^\s]+|www\.[^\s]+)$", re.I)
COMPOSITE_RE = re.compile(
    r"(?:,\s*|,\s*|\s+그리고\s+|\s+그\s*다음\s+|\s+한다음\s+|\s+한\s*다음\s+|\s+한\s*뒤\s+|\s+뒤에\s+|\s+후에\s+"
    r"|\s*하고\s*|\s*하고서\s*|\s*열고\s*|\s*켜고\s*|\s*해\s*놓고\s*|\s+끝나고\s+)"
)
# v0.8.3: STT 말줄임표(…, ..., …)와 끝 구두점·닫는 따옴표를 먼저 걷어 낸다.
TRAILING_RE = re.compile(r"[\s.,!?~…⋯。、\"'“”‘’)\]]+$")
_ELLIPSIS_RE = re.compile(r"[…⋯]+|\.{2,}")
# v0.8.2: 구어체 군더더기 부사(조금/많이는 스크롤 강도라 보존). "한 번 더"는 반복 명령이라 잠시 보호한다.
_FILLER_RE = re.compile(r"(?:좀|한번|한\s*번|바로|빨리|잠깐|살짝)(?=\s|$)")  # v0.8.3: 앞 단어에 붙은 "크롬좀"도 제거
_ONCE_MORE_RE = re.compile(r"한\s*번\s*더")
_ONCE_PLACEHOLDER = "__ONCE_MORE__"
_ENDING_RE = re.compile(
    r"(?:\s*(?:해\s*주세요|해\s*줄래요|해\s*줄래|해\s*줘요|해\s*줘라|해\s*주라|해\s*줘|해\s*봐라|해\s*봐|해\s*라|해\s*다오|"
    r"해주세요|해줄래요|해줄래|해줘요|해줘라|해주라|해줘|해봐라|해봐|해라|해다오|"
    r"주세요|줄래요|줄래|줘요|줘라|주라요|주라|줘|봐라|봐))+$"
)


def _cmd(cid: str, label: str, result: str, kind: str, args: dict | None = None, *,
         guard: str | None = None, danger: bool = False, repeatable: bool = False) -> dict:
    return {
        "id": cid, "label": label, "result": to_hae(result), "kind": kind, "args": args or {},
        "guard": guard, "danger": bool(danger), "repeatable": bool(repeatable),
    }


def _keys(cid: str, label: str, result: str, tokens: list[str], **kw) -> dict:
    return _cmd(cid, label, result, "keys", {"tokens": tokens}, **kw)


def _vk(cid: str, label: str, result: str, vk: int, **kw) -> dict:
    return _cmd(cid, label, result, "vk", {"vk": vk}, **kw)


# 동의어 묶음. 모두 소문자 기준.
_EXACT_ENTRIES: list[tuple[str, dict]] = [
    # 탭 이동
    (r"다음\s*탭", _keys("next_tab", "다음 탭", "다음 탭으로 옮겼습니다", ["ctrl", "tab"], guard=BROWSER_GUARD)),
    (r"이전\s*탭", _keys("prev_tab", "이전 탭", "이전 탭으로 옮겼습니다", ["ctrl", "shift", "tab"], guard=BROWSER_GUARD)),
    # 확대·축소
    (r"확대해|확대해줘|확대|키워|키워줘", _keys("zoom_in", "확대", "확대했습니다", ["ctrl", "="])),
    (r"축소해|축소해줘|축소|줄여|줄여줘", _keys("zoom_out", "축소", "축소했습니다", ["ctrl", "-"])),
    # 브라우저 기본 (BROWSER_ONLY)
    (r"찾아|찾기|찾아줘", _keys("find", "페이지에서 찾기", "찾기를 열었습니다", ["ctrl", "f"], guard=BROWSER_GUARD)),
    (r"뒤로\s*가|뒤로가|뒤로\s*가줘", _keys("back", "뒤로 가기", "뒤로 갔습니다", ["alt", "left"], guard=BROWSER_GUARD)),
    (r"앞으로\s*가|앞으로가|앞으로\s*가줘", _keys("forward", "앞으로 가기", "앞으로 갔습니다", ["alt", "right"], guard=BROWSER_GUARD)),
    (r"새로고침|새로\s*고침|리프레시", _keys("reload", "새로고침", "새로고침했습니다", ["f5"], guard=BROWSER_EXPLORER_GUARD)),
    (r"새\s*탭", _keys("new_tab", "새 탭", "새 탭을 열었습니다", ["ctrl", "t"], guard=BROWSER_GUARD)),
    # 되돌리기
    (r"실행\s*취소|되돌려|되돌려줘|되돌리기|취소해줘", _keys("undo", "실행 취소", "되돌렸습니다", ["ctrl", "z"])),
    # 클릭
    (r"클릭|클릭해|클릭해줘", _cmd("click", "클릭", "클릭했습니다", "click", {"button": "left"})),
    (r"여기\s*눌러|여기\s*눌러줘|눌러|눌러줘", _cmd("click", "클릭", "클릭했습니다", "click", {"button": "left"})),
    (r"더블\s*클릭|두\s*번\s*클릭|두번\s*클릭", _cmd("double_click", "더블 클릭", "더블 클릭했습니다", "click", {"button": "left", "double": True})),
    (r"우클릭|오른쪽\s*클릭|오른쪽\s*버튼", _cmd("right_click", "우클릭", "우클릭했습니다", "click", {"button": "right"})),
    # 창 제어
    (r"창\s*닫아|창\s*닫아줘|창\s*닫아주세요|창\s*닫기", _keys("win_close", "창 닫기", "닫았습니다", ["alt", "f4"], danger=True)),
    (r"최소화|창\s*최소화|최소화해", _keys("win_min", "창 최소화", "최소화했습니다", ["win", "down"])),
    (r"최대화|창\s*최대화|최대화해", _keys("win_max", "창 최대화", "최대화했습니다", ["win", "up"])),
    (r"이전\s*창", _keys("win_prev", "이전 창", "이전 창으로 옮겼습니다", ["alt", "shift", "tab"])),
    (r"다음\s*창", _keys("win_next", "다음 창", "다음 창으로 옮겼습니다", ["alt", "tab"])),
    (r"바탕화면\s*보여줘|바탕화면\s*보여|바탕화면\s*보기|바탕화면\s*가려줘|바탕화면\s*가려", _keys("show_desktop", "바탕화면 보기", "바탕화면을 보여 드렸습니다", ["win", "d"])),
    (r"왼쪽\s*분할|왼쪽으로\s*분할|왼쪽에\s*붙여", _keys("snap_left", "왼쪽 분할", "왼쪽에 붙였습니다", ["win", "left"])),
    (r"오른쪽\s*분할|오른쪽으로\s*분할|오른쪽에\s*붙여", _keys("snap_right", "오른쪽 분할", "오른쪽에 붙였습니다", ["win", "right"])),
    (r"다른\s*모니터로\s*옮겨|다른\s*모니터|모니터\s*옮겨", _keys("move_monitor", "다른 모니터로 옮기기", "옮겼습니다", ["win", "shift", "right"])),
    # 탭·브라우저 확장
    (r"탭\s*닫아|탭\s*닫아줘|탭\s*닫기", _keys("close_tab", "탭 닫기", "탭을 닫았습니다", ["ctrl", "w"], guard=BROWSER_GUARD)),
    (r"닫은\s*탭\s*다시\s*열어|닫은\s*탭\s*열어|닫은\s*탭\s*복구", _keys("reopen_tab", "닫은 탭 다시 열기", "닫은 탭을 다시 열었습니다", ["ctrl", "shift", "t"], guard=BROWSER_GUARD)),
    (r"주소창|주소\s*창|주소창\s*열어", _keys("address_bar", "주소창", "주소창을 열었습니다", ["ctrl", "l"], guard=BROWSER_GUARD)),
    (r"시크릿\s*창|시크릿\s*모드|비밀\s*창", _keys("incognito", "시크릿 창", "시크릿 창을 열었습니다", ["ctrl", "shift", "n"], guard=BROWSER_GUARD)),
    (r"북마크|즐겨찾기", _keys("bookmarks", "북마크", "북마크를 열었습니다", ["ctrl", "shift", "b"], guard=BROWSER_GUARD)),
    (r"다운로드\s*목록|다운로드\s*열어", _keys("downloads_page", "다운로드 목록", "다운로드 목록을 열었습니다", ["ctrl", "j"], guard=BROWSER_GUARD)),
    (r"원래\s*크기|화면\s*원래대로|기본\s*크기", _keys("zoom_reset", "원래 크기", "원래 크기로 되돌렸습니다", ["ctrl", "0"], guard=BROWSER_GUARD)),
    (r"전체\s*화면|전체화면", _keys("fullscreen", "전체 화면", "전체 화면으로 바꿨습니다", ["f11"])),
    (r"맨\s*위로|제일\s*위로", _keys("top", "맨 위로", "맨 위로 올렸습니다", ["ctrl", "home"])),
    (r"맨\s*아래로|제일\s*아래로", _keys("bottom", "맨 아래로", "맨 아래로 내렸습니다", ["ctrl", "end"])),
    (r"[1-8]번\s*탭", None),  # 아래에서 숫자 처리
    (r"마지막\s*탭", _keys("last_tab", "마지막 탭", "마지막 탭으로 옮겼습니다", ["ctrl", "9"], guard=BROWSER_GUARD)),
    # 편집·클립보드
    (r"복사해|복사|복사해줘", _keys("copy", "복사", "복사했습니다", ["ctrl", "c"])),
    (r"붙여넣기|붙여넣어|붙여넣어줘", _keys("paste", "붙여넣기", "붙여넣었습니다", ["ctrl", "v"])),
    (r"서식\s*없이\s*붙여넣기|서식없이\s*붙여넣기", _keys("paste_plain", "서식 없이 붙여넣기", "서식 없이 붙여넣었습니다", ["ctrl", "shift", "v"])),
    (r"클립보드\s*기록|클립보드\s*열어", _keys("clipboard_history", "클립보드 기록", "클립보드 기록을 열었습니다", ["win", "v"])),
    (r"잘라내기|잘라내", _keys("cut", "잘라내기", "잘라냈습니다", ["ctrl", "x"])),
    (r"전체\s*선택", _keys("select_all", "전체 선택", "전체 선택했습니다", ["ctrl", "a"])),
    (r"저장해|저장|저장해줘", _keys("save", "저장", "저장했습니다", ["ctrl", "s"])),
    (r"다시\s*실행|재실행", _keys("redo", "다시 실행", "다시 실행했습니다", ["ctrl", "y"])),
    (r"지워|지워줘|삭제해|삭제해줘", _keys("delete", "지우기", "지웠습니다", ["delete"], danger=True)),
    (r"엔터|엔터쳐|확인", _keys("enter", "엔터", "엔터를 눌렀습니다", ["enter"])),
    (r"줄\s*바꿈|줄바꿈|한\s*줄\s*띄워", _keys("newline", "줄 바꿈", "줄을 바꿨습니다", ["shift", "enter"])),
    (r"한영\s*전환|한영|영어로|한글로", _keys("ime_toggle", "한영 전환", "한영을 바꿨습니다", ["hanja"])),
    (r"취소|취소해|이스케이프", _keys("esc", "취소", "취소했습니다", ["esc"])),
    (r"새로\s*만들기|새\s*파일", _keys("new_file", "새로 만들기", "새로 만들었습니다", ["ctrl", "n"])),
    (r"인쇄|인쇄해|프린트", _keys("print", "인쇄", "인쇄 창을 열었습니다", ["ctrl", "p"])),
    # 소리·미디어
    (r"볼륨\s*올려|볼륨\s*높여|소리\s*키워|소리\s*올려", _vk("vol_up", "볼륨 올리기", "볼륨을 올렸습니다", 0xAF)),
    (r"볼륨\s*내려|볼륨\s*줄여|소리\s*줄여|소리\s*내려", _vk("vol_down", "볼륨 내리기", "볼륨을 내렸습니다", 0xAE)),
    (r"음소거|무음|소리\s*꺼", _vk("mute", "음소거", "음소거했습니다", 0xAD)),
    (r"재생|일시정지|재생\s*일시정지|재생해|멈춰", _vk("play_pause", "재생/일시정지", "재생과 멈춤을 바꿨습니다", 0xB3)),
    (r"다음\s*곡|다음\s*노래|다음\s*트랙", _vk("media_next", "다음 곡", "다음 곡으로 넘겼습니다", 0xB0)),
    (r"이전\s*곡|이전\s*노래|이전\s*트랙", _vk("media_prev", "이전 곡", "이전 곡으로 돌아갔습니다", 0xB1)),
    (r"10초\s*앞으로|십초\s*앞으로|앞으로\s*10초", _keys("seek_fwd", "10초 앞으로", "10초 앞으로 옮겼습니다", ["right"])),
    (r"10초\s*뒤로|십초\s*뒤로|뒤로\s*10초", _keys("seek_back", "10초 뒤로", "10초 뒤로 옮겼습니다", ["left"])),
    (r"자막\s*켜|자막\s*켜줘|자막\s*꺼|자막\s*꺼줘", _keys("captions", "자막 켜기/끄기", "자막을 바꿨습니다", ["c"])),
    # 화면·시스템
    (r"화면\s*캡처|스크린샷|화면\s*저장", _keys("screenshot", "화면 캡처", "화면 캡처를 열었습니다", ["win", "shift", "s"])),
    (r"밝기\s*올려|밝기\s*높여|화면\s*밝게", _cmd("bright_up", "밝기 올리기", "밝기를 조절했습니다", "shell", {"cmd": "brightness_up"})),
    (r"밝기\s*내려|밝기\s*줄여|화면\s*어둡게", _cmd("bright_down", "밝기 내리기", "밝기를 조절했습니다", "shell", {"cmd": "brightness_down"})),
    (r"화상\s*키보드", _cmd("osk", "화상 키보드", "화상 키보드를 열었습니다", "open", {"kind": "app", "target": "osk.exe"})),
    (r"돋보기\s*켜|돋보기|돋보기\s*열어", _cmd("magnifier_on", "돋보기 켜기", "돋보기를 켰습니다", "open", {"kind": "app", "target": "magnify.exe"})),
    (r"돋보기\s*꺼|돋보기\s*닫아", _cmd("magnifier_off", "돋보기 끄기", "돋보기를 껐습니다", "shell", {"cmd": "magnifier_close"})),
    (r"탐색기\s*열어|탐색기\s*열어줘", _cmd("open_explorer", "탐색기 열기", "탐색기를 열었습니다", "open", {"kind": "app", "target": "explorer.exe"})),
    (r"설정\s*열어|설정\s*열어줘", _cmd("open_settings", "설정 열기", "설정을 열었습니다", "open", {"kind": "shell", "target": "ms-settings:"})),
    (r"작업\s*관리자|작업관리자", _keys("task_manager", "작업 관리자", "작업 관리자를 열었습니다", ["ctrl", "shift", "esc"], danger=True)),
    (r"실행\s*창|실행\s*창\s*열어", _keys("run_dialog", "실행 창", "실행 창을 열었습니다", ["win", "r"], danger=True)),
    (r"화면\s*잠궈|화면\s*잠금|잠궈|잠금", _keys("lock_screen", "화면 잠금", "화면을 잠갔습니다", ["win", "l"], danger=True)),
    (r"이모지\s*창|이모지|이모티콘", _keys("emoji", "이모지 창", "이모지 창을 열었습니다", ["win", "."])),
    (r"알림\s*창|알림\s*보기|알림", _keys("notifications", "알림 창", "알림 창을 열었습니다", ["win", "n"])),
    (r"빠른\s*설정", _keys("quick_settings", "빠른 설정", "빠른 설정을 열었습니다", ["win", "a"])),
    (r"작업\s*보기|작업보기", _keys("task_view", "작업 보기", "작업 보기를 열었습니다", ["win", "tab"])),
    (r"새\s*데스크톱", _keys("new_desktop", "새 데스크톱", "새 데스크톱을 만들었습니다", ["win", "ctrl", "d"])),
    (r"다음\s*데스크톱", _keys("next_desktop", "다음 데스크톱", "다음 데스크톱으로 옮겼습니다", ["win", "ctrl", "right"])),
    (r"이전\s*데스크톱", _keys("prev_desktop", "이전 데스크톱", "이전 데스크톱으로 옮겼습니다", ["win", "ctrl", "left"])),
    # 탐색기 전용
    (r"새\s*폴더|폴더\s*만들어", _keys("new_folder", "새 폴더", "새 폴더를 만들었습니다", ["ctrl", "shift", "n"], guard=EXPLORER_GUARD)),
    (r"이름\s*바꾸기|이름\s*바꿔", _keys("rename", "이름 바꾸기", "이름 바꾸기를 시작했습니다", ["f2"], guard=EXPLORER_GUARD)),
    (r"상위\s*폴더|위로\s*폴더", _keys("parent_folder", "상위 폴더", "상위 폴더로 올라갔습니다", ["alt", "up"], guard=EXPLORER_GUARD)),
    (r"속성\s*보기|속성\s*보여줘|속성", _keys("properties", "속성 보기", "속성 창을 열었습니다", ["alt", "enter"], guard=EXPLORER_GUARD)),
    (r"새로고침해|탐색기\s*새로고침", _keys("explorer_refresh", "새로고침", "새로고침했습니다", ["f5"], guard=EXPLORER_GUARD)),
    # 자주 쓰는 폴더
    (r"다운로드\s*폴더\s*열어(?:줘)?|다운로드\s*열어(?:줘)?|다운로드\s*폴더", _cmd("open_downloads", "다운로드 폴더", "다운로드 폴더를 열었습니다", "open", {"kind": "folder", "target": "downloads"})),
    (r"바탕화면\s*폴더\s*열어(?:줘)?|바탕화면\s*열어(?:줘)?|바탕\s*화면\s*열어(?:줘)?", _cmd("open_desktop", "바탕화면 폴더", "바탕화면 폴더를 열었습니다", "open", {"kind": "folder", "target": "desktop"})),
    (r"문서\s*폴더\s*열어(?:줘)?|문서\s*열어(?:줘)?|문서\s*폴더", _cmd("open_documents", "문서 폴더", "문서 폴더를 열었습니다", "open", {"kind": "folder", "target": "documents"})),
    # 반복(15초 창은 dispatch 가 판단)
    (r"다시|한\s*번\s*더|한번\s*더|다시\s*해|또", _cmd("repeat", "반복", "실행했습니다", "repeat", {"mode": "same"}, repeatable=True)),
    (r"계속\s*내려|더\s*내려|좀\s*만\s*더\s*내려|좀\s*더\s*내려|조금\s*만\s*더\s*내려", _cmd("repeat_down", "계속 내리기", "스크롤 내렸습니다", "repeat", {"mode": "down"}, repeatable=True)),
    (r"계속\s*올려|더\s*올려|좀\s*만\s*더\s*올려|좀\s*더\s*올려|조금\s*만\s*더\s*올려", _cmd("repeat_up", "계속 올리기", "스크롤 올렸습니다", "repeat", {"mode": "up"}, repeatable=True)),
    (r"조금\s*더|좀\s*만\s*더|좀\s*더|조금\s*만\s*더|살짝\s*더", _cmd("repeat_little", "조금 더", "조절했습니다", "repeat", {"mode": "little"}, repeatable=True)),
    (r"한\s*페이지\s*더", _cmd("repeat_page", "한 페이지 더", "스크롤 내렸습니다", "repeat", {"mode": "page"}, repeatable=True)),
]

_EXACT_PATTERNS: list[tuple[re.Pattern, dict]] = []
for _p, _a in _EXACT_ENTRIES:
    if _a is None:
        continue
    _EXACT_PATTERNS.append((re.compile(r"^(?:" + _p + r")$"), _a))

_TAB_INDEX_RE = re.compile(r"^([1-8])\s*번\s*탭$")
_OPEN_RE = re.compile(r"^(?:(\S.*?)(?:\s*))?(?:열어|켜|실행해|실행|띄워|틀어|열기)(?:줘|주세요|봐)?$")
# v0.8.3: "크롬 열린 탭에서 유튜브 실행해줘" 처럼 브라우저 탭에서 사이트를 여는 말을 로컬 명령으로 받는다.
_BROWSER_TAB_RE = re.compile(
    r"^(?:(?P<browser>크롬|엣지|파이어폭스|웹\s*브라우저|브라우저|인터넷)\s*)?"
    r"(?:(?:열린|새|새로운|현재|기존)\s*)?(?:(?:탭|창)\s*)?(?:에서|에)\s*"
    r"(?P<site>.+?)(?:\s*(?:을|를))?\s*(?:열어|열기|켜|실행해|실행|띄워|틀어|틀어줘|열어줘)$"
)
_BROWSER_APPS = {"크롬": "chrome.exe", "엣지": "msedge.exe", "파이어폭스": "firefox.exe"}
_TYPE_RE = re.compile(r"^(.+?)\s*입력해(?:줘)?$")
_TYPE_RE2 = re.compile(r"^(.+?)\s*입력$")
_HOTKEY_RE = re.compile(r"^(.+?)\s*눌러(?:줘)?$")
# v0.8.4: "현재 브라우저 검색창에 ~ 검색해줘" / "주소창에 ~ 쳐줘" — 마우스 클릭 없이 Ctrl+L → 입력 → Enter.
_ADDRESS_INPUT_RE = re.compile(
    r"^(?:(?:현재|지금|열려\s*있는|열린)\s*)?"
    r"(?:(?:브라우저|크롬|엣지|파이어폭스)\s*)?"
    r"(?:검색창|검색\s*창|주소창|주소\s*창|검색\s*바|주소\s*바)에\s+"
    r"(?P<text>.+?)\s*(?:검색|검색해|쳐|쳐\s*줘|입력|입력해|찾아|찾아\s*줘)$"
)

_SCROLL_DIR_RE = re.compile(r"내려|내려줘|올려|올려줘")
_SCROLL_HEAD_RE = re.compile(r"^(?:스크롤\s*)?(.*)$")


def _parse_scroll(text: str) -> dict | None:
    """'아래로 조금 내려', '5칸 내려', '한 페이지 올려', '스크롤 내려' 같은 문장을 해석한다."""
    t = text.strip()
    if not t:
        return None
    mh = _SCROLL_HEAD_RE.match(t)
    if mh:
        t = mh.group(1).strip()
    if not _SCROLL_DIR_RE.search(t):
        return None
    # 방향 단어가 앞에 있고 동사가 뒤에 있거나, 동사 하나만 있는 형태를 허용한다.
    if not re.fullmatch(
        r"(?:(?:아래로|아래|밑으로|위로|위)\s+)?(?:(?:조금|좀|쭉|많이|한\s*페이지|반\s*페이지|한\s*화면|\d+\s*칸)\s+)?"
        r"(?:내려|내려줘|올려|올려줘)?(?:\s*(?:조금|좀|쭉|많이|한\s*페이지|반\s*페이지|한\s*화면|\d+\s*칸))?",
        t,
    ):
        return None
    if not re.search(r"내려|올려", t):
        return None
    direction = "down" if ("아래" in t or "밑" in t or "내려" in t) else "up"
    if "위" in t or "올려" in t:
        direction = "up"
    mode, amount = "notches", 1
    if "한 페이지" in t or "한 화면" in t:
        mode, amount = "page", 1
    elif "반 페이지" in t:
        mode, amount = "half", 1
    elif "많이" in t or "쭉" in t:
        mode, amount = "notches", 5
    elif "좀" in t:
        mode, amount = "notches", 2
    elif "조금" in t:
        mode, amount = "notches", 1
    else:
        mn = re.search(r"(\d+)\s*칸", t)
        if mn:
            mode, amount = "lines", max(1, min(200, int(mn.group(1))))
    label = "스크롤 " + ("내리기" if direction == "down" else "올리기")
    result = "스크롤 내렸습니다" if direction == "down" else "스크롤 올렸습니다"
    return _cmd("scroll_" + direction, label, result, "scroll",
                {"direction": direction, "mode": mode, "amount": amount}, repeatable=True)


def _collapse_repeated_tail(text: str) -> str:
    """'네이버 열어줘, 네이버.'처럼 같은 대상을 쉼표로 되풀이한 꼬리를 걷어 낸다."""
    parts = re.split(r"\s*[,，]\s*", str(text or ""))
    if len(parts) < 2:
        return str(text or "")
    head = parts[0].strip()
    head_words = set(re.findall(r"[가-힣A-Za-z0-9]+", head))
    kept = [head]
    for seg in parts[1:]:
        tail = _ENDING_RE.sub("", TRAILING_RE.sub("", seg.strip())).strip()
        words = re.findall(r"[가-힣A-Za-z0-9]+", tail)
        if words and all(w in head_words for w in words):
            continue
        if seg.strip():
            kept.append(seg.strip())
    return ", ".join(kept)


def normalize(text: str) -> str:
    """Whisper 인식문을 명령 규칙에 맞게 정리한다(v0.8.2 구어체 정규화).

    - 끝 구두점(.,!?) 제거, 여러 공백 정리
    - 군더더기 부사(좀·한번·한 번·바로·빨리·잠깐·살짝) 제거. 단 '한 번 더' 반복 명령과
      스크롤 강도 키워드(조금·많이)는 건드리지 않는다.
    - 끝 어미(해줘/해 주세요/줘요/줄래/해봐/해라 등)를 공통으로 떼어 낸다.
    """
    t = str(text or "").strip()
    t = _ELLIPSIS_RE.sub("", t)  # 말줄임표(…, ..., ⋯)는 명령에 필요 없다
    t = TRAILING_RE.sub("", t)
    t = " ".join(t.split())
    t = _collapse_repeated_tail(t)
    t = " ".join(t.split())
    t = _ONCE_MORE_RE.sub(_ONCE_PLACEHOLDER, t)
    prev = None
    while prev != t:
        prev = t
        t = _FILLER_RE.sub("", t)
        t = " ".join(t.split())
    t = _ENDING_RE.sub("", t).strip()
    t = " ".join(t.split())
    for _ in range(3):
        t2 = TRAILING_RE.sub("", _ELLIPSIS_RE.sub("", t)).strip()
        t2 = _ENDING_RE.sub("", t2).strip()
        t2 = " ".join(t2.split())
        if t2 == t:
            break
        t = t2
    t = t.replace(_ONCE_PLACEHOLDER, "한 번 더")
    t = " ".join(t.split())
    return t


def is_composite(text: str) -> bool:
    t = normalize(text)
    if not COMPOSITE_RE.search(t):
        return False
    # 연결어 앞뒤에 말이 있어야 복합 문장으로 본다.
    pieces = [p for p in COMPOSITE_RE.split(t) if p and p.strip()]
    return len(pieces) >= 2


def _parse_browser_tab(t: str) -> dict | None:
    """'크롬 열린 탭에서 유튜브 실행' / '새 탭에서 네이버 열어' → 로컬 새 탭 열기 동작."""
    m = _BROWSER_TAB_RE.match(t)
    if not m:
        return None
    raw_site = (m.group("site") or "").strip()
    raw_browser = (m.group("browser") or "").strip()
    if not raw_site:
        return None
    key = raw_site.lower()
    if key in OPEN_ALIASES:
        key = OPEN_ALIASES[key]
    else:
        key = OPEN_ALIASES.get(key, key)
    url = ""
    label_site = ""
    if URL_RE.match(key):
        url = key if key.lower().startswith("http") else "https://" + key
        label_site = "웹사이트"
    elif key in OPEN_TARGETS and OPEN_TARGETS[key][0] == "url":
        url = OPEN_TARGETS[key][1]
        label_site = key
    if not url:
        return None
    app = _BROWSER_APPS.get(raw_browser, "")
    aid = "open_site_" + (label_site if label_site != "웹사이트" else "url")
    result = f"{label_site}을 열었습니다" if label_site != "웹사이트" else "웹사이트를 열었습니다"
    return _cmd(aid, f"{label_site} 새 탭에서 열기", result, "open_tab", {"url": url, "app": app})


def _parse_address_input(t: str) -> dict | None:
    m = _ADDRESS_INPUT_RE.match(t)
    if not m:
        return None
    value = (m.group("text") or "").strip()
    if not value:
        return None
    return _cmd("address_input", "주소창에 입력", f"주소창에 '{value}'를 입력했습니다",
                "address_input", {"text": value}, guard=BROWSER_GUARD)


# v0.8.6: "유튜브 검색창에 빅헤드 검색해줘" 처럼 사이트 검색을 검색 결과 주소로 바로 연다(좌표 클릭 없음).
_SITE_SEARCH_RE = re.compile(
    r"^(?P<site>유튜브|youtube|네이버|naver|구글|google|다음|daum)\s*(?:에서|에)?\s*"
    r"(?:검색\s*창에|검색창|검색\s*바에|검색\s*바)?\s*(?P<q>.+?)\s*(?:검색|찾아)$"
)
_SITE_SEARCH_TARGETS = {
    "유튜브": ("유튜브", "https://www.youtube.com/results?search_query={}"),
    "youtube": ("유튜브", "https://www.youtube.com/results?search_query={}"),
    "네이버": ("네이버", "https://search.naver.com/search.naver?query={}"),
    "naver": ("네이버", "https://search.naver.com/search.naver?query={}"),
    "구글": ("구글", "https://www.google.com/search?q={}"),
    "google": ("구글", "https://www.google.com/search?q={}"),
    "다음": ("다음", "https://search.daum.net/search?q={}"),
    "daum": ("다음", "https://search.daum.net/search?q={}"),
}


def _parse_site_search(t: str) -> dict | None:
    m = _SITE_SEARCH_RE.match(t)
    if not m:
        return None
    site = (m.group("site") or "").strip().lower()
    query = (m.group("q") or "").strip().strip("\"'")
    if not site or not query or len(query) > 120:
        return None
    label, tpl = _SITE_SEARCH_TARGETS.get(site, ("", ""))
    if not label:
        return None
    url = tpl.format(quote(query, safe=""))
    return _cmd("open_search_" + label, f"{label}에서 검색", f"{label}에서 '{query}'를 검색했습니다",
                "open_tab", {"url": url, "app": ""})


def parse(text: str) -> dict | None:
    """문장 하나를 즉시 명령(동작 dict)으로 바꾼다. 모르면 None."""
    t = normalize(text)
    if not t:
        return None
    if is_composite(t):
        return None
    low = t.lower()
    mt = _TAB_INDEX_RE.match(low)
    if mt:
        n = int(mt.group(1))
        return _cmd(f"tab_{n}", f"{n}번 탭", f"{n}번 탭으로 옮겼습니다", "keys", {"tokens": ["ctrl", str(n)]},
                    guard=BROWSER_GUARD)
    for pattern, action in _EXACT_PATTERNS:
        if pattern.match(low):
            return dict(action)
    site_search = _parse_site_search(t)
    if site_search is not None:
        return site_search
    addr = _parse_address_input(t)
    if addr is not None:
        return addr
    scroll = _parse_scroll(low)
    if scroll is not None:
        return scroll
    # v0.8.3: 브라우저 탭에서 사이트 열기 (Ctrl+T → URL → Enter 경로, 마우스 주소창 탐색 없음)
    site_action = _parse_browser_tab(t)
    if site_action is not None:
        return site_action
    # 열기: "<이름> 열어"
    mo = _OPEN_RE.match(t)
    if mo:
        name = (mo.group(1) or "").strip()
        if not name:
            return None
        target = name.lower()
        if URL_RE.match(target):
            if not target.lower().startswith("http"):
                target = "https://" + target
            return _cmd("open_url", "URL 열기", "열었습니다", "open", {"kind": "url", "target": target})
        key = OPEN_ALIASES.get(target, target)
        if not key:
            return None
        if key not in OPEN_TARGETS and key.endswith(" 창"):
            key = OPEN_ALIASES.get(key[:-2].strip(), key[:-2].strip())
        if key in OPEN_TARGETS:
            kind, dest = OPEN_TARGETS[key]
            return _cmd("open_" + key, f"{key} 열기", "열었습니다", "open", {"kind": kind, "target": dest})
        return None
    # 입력: "<문구> 입력해"
    mi = _TYPE_RE.match(t) or _TYPE_RE2.match(t)
    if mi:
        value = mi.group(1).strip()
        if value:
            return _cmd("type_text", "입력", "입력했습니다", "type", {"text": value})
    # 단축키 직접 입력: "<키> 눌러"
    mh = _HOTKEY_RE.match(t)
    if mh:
        combo = keynames.parse_combo(mh.group(1))
        if combo:
            return _cmd("hotkey", "단축키 입력", "눌렀습니다", "keys", {"tokens": combo})
    return None


_CATALOG_CATEGORY_RULES: list[tuple[tuple[str, ...], str]] = [
    (("scroll_",), "스크롤"),
    (("repeat",), "반복 (15초)"),
    (("next_tab", "prev_tab", "close_tab", "reopen_tab", "address_bar", "address_input", "incognito", "bookmarks",
      "downloads_page", "zoom_reset", "fullscreen", "top", "bottom", "last_tab", "tab_"), "탭·브라우저"),
    (("zoom_in", "zoom_out", "find", "back", "forward", "reload", "new_tab"), "브라우저"),
    (("win_", "show_desktop", "snap_", "move_monitor"), "창 제어"),
    (("copy", "paste", "clipboard", "cut", "select_all", "save", "redo", "delete", "enter", "newline",
      "ime_toggle", "esc", "new_file", "print"), "편집·클립보드"),
    (("vol_", "mute", "play_pause", "media_", "seek_", "captions"), "소리·미디어"),
    (("screenshot", "bright_", "osk", "magnifier", "open_explorer", "open_settings", "task_manager",
      "run_dialog", "lock_screen", "emoji", "notifications", "quick_settings", "task_view",
      "new_desktop", "next_desktop", "prev_desktop"), "화면·시스템"),
    (("new_folder", "rename", "parent_folder", "properties", "explorer_refresh"), "탐색기"),
    (("undo",), "되돌리기"),
    (("click", "double_click", "right_click"), "클릭"),
    (("open_",), "앱·폴더·사이트 열기"),
    (("type_text", "hotkey"), "입력·단축키"),
]


def _catalog_category(action_id: str) -> str:
    for prefixes, cat in _CATALOG_CATEGORY_RULES:
        if any(action_id == p or action_id.startswith(p) for p in prefixes):
            return cat
    return "기타"


def _pattern_example(pattern: str) -> str:
    s = str(pattern or "").split("|")[0]
    s = re.sub(r"\(?:\?:[^()]*\)\?", "", s)
    s = s.replace("\\s*", " ").replace("\\s+", " ").replace("\\", "")
    s = s.replace("(?:", "").replace(")", "").replace("^", "").replace("$", "")
    s = " ".join(s.split())
    return s


def command_catalog() -> dict:
    """화면의 '무료 명령어 예제 보기'가 쓰는 실제 명령 목록(카테고리·예시 문구).

    규칙 테이블(_EXACT_ENTRIES·OPEN_TARGETS·_parse_scroll)에서 뽑으므로 파서와 따로 놀지 않는다.
    """
    groups: dict[str, dict[str, dict]] = {}

    def add(action: dict, phrase: str) -> None:
        aid = str(action.get("id") or "")
        if not aid:
            return
        cat = _catalog_category(aid)
        bucket = groups.setdefault(cat, {})
        item = bucket.setdefault(aid, {"id": aid, "label": action.get("label") or aid,
                                       "examples": [], "result": action.get("result") or ""})
        phrase = " ".join(str(phrase or "").split())
        if phrase and phrase not in item["examples"] and len(item["examples"]) < 3:
            item["examples"].append(phrase)

    # 1) 정규식 표에서 대표 문구를 만든다
    for pat, action in _EXACT_ENTRIES:
        if action is None:
            continue
        example = _pattern_example(pat)
        if not example:
            continue
        parsed = None
        try:
            parsed = parse(example)
        except Exception:  # noqa: BLE001
            parsed = None
        if parsed is not None and parsed.get("id") == action.get("id"):
            add(parsed, example)
        else:
            # 패턴에서 문구를 못 만들면 action 자체로 항목만 남긴다
            add(action, "")

    # 2) 동적으로 처리하는 명령(스크롤·탭·열기·입력·단축키)
    for phrase in ("아래로 내려", "위로 올려", "조금 내려", "많이 내려", "한 페이지 내려",
                   "반 페이지 내려", "5칸 내려", "좀 내려", "쭉 올려"):
        act = _parse_scroll(phrase)
        if act:
            add(act, phrase)
    for n in range(1, 9):
        act = parse(f"{n}번 탭")
        if act:
            add(act, f"{n}번 탭")
    add(parse("안녕하세요 입력해") or _cmd("type_text", "입력", "입력했습니다", "type"),
        "안녕하세요 입력해")
    add(parse("ctrl+s 눌러") or _cmd("hotkey", "단축키 입력", "눌렀습니다", "keys"),
        "ctrl+s 눌러")
    for name, (kind, dest) in OPEN_TARGETS.items():
        action = {"id": "open_" + name, "label": f"{name} 열기", "result": "열었습니다"}
        phrase = f"{name} 열어"
        add(parse(phrase) or action, phrase)
    site_tab = parse("크롬 열린 탭에서 유튜브 실행")
    if site_tab:
        add(site_tab, "크롬 열린 탭에서 유튜브 실행")
    site_tab2 = parse("새 탭에서 네이버 열어")
    if site_tab2:
        add(site_tab2, "새 탭에서 네이버 열어")

    categories = []
    total = 0
    for cat, items in groups.items():
        rows = sorted(items.values(), key=lambda x: (x["label"], x["id"]))
        if not rows:
            continue
        total += len(rows)
        categories.append({"name": cat, "count": len(rows), "commands": rows})
    return {"categories": categories, "total": total}



def _repeat_action(mode: str, last: dict | None, now: float) -> dict | None:
    """15초 안의 직전 동작을 바탕으로 반복 동작을 만든다. 없으면 None."""
    if not last:
        return None
    at = float(last.get("at") or 0.0)
    if now - at > REPEAT_WINDOW_S:
        return None
    prev = last.get("action") or {}
    if not prev.get("repeatable"):
        return None
    if mode == "same":
        out = dict(prev)
        out["args"] = dict(prev.get("args") or {})
        out["repeated"] = True
        return out
    if mode in ("down", "up"):
        base = _parse_scroll("아래로 내려" if mode == "down" else "위로 올려")
        if prev.get("kind") == "scroll":
            base["args"]["mode"] = prev["args"].get("mode", "notches")
            base["args"]["amount"] = prev["args"].get("amount", 1)
        base["repeated"] = True
        return base
    if mode == "little":
        if prev.get("kind") != "scroll":
            return None
        direction = prev["args"].get("direction", "down")
        out = _parse_scroll("조금 내려" if direction == "down" else "조금 올려")
        out["repeated"] = True
        return out
    if mode == "page":
        if prev.get("kind") != "scroll":
            return None
        direction = prev["args"].get("direction", "down")
        out = _parse_scroll("한 페이지 내려" if direction == "down" else "한 페이지 올려")
        out["repeated"] = True
        return out
    return None


def _guard_ok(action: dict, foreground: str) -> bool:
    guard = action.get("guard")
    if not guard:
        return True
    fg = str(foreground or "other")
    if guard == BROWSER_EXPLORER_GUARD:
        return fg in (BROWSER_GUARD, EXPLORER_GUARD)
    return fg == guard


def dispatch(text: str, *, foreground: str = "other", now: float | None = None,
             last: dict | None = None, confirm_danger: bool = True) -> dict:
    """인식문 하나를 로컬 실행/확인 대기/AI 전달로 나눈다.

    - 반환 route="local": action, confirm, result, message, last(다음 반복 판단용)
    - 반환 route="ai": reason(composite|guard|repeat_expired|no_match), message
    """
    t = normalize(text)
    now_t = float(time.time() if now is None else now)
    if not t:
        return {"route": "ai", "reason": "no_match", "message": "무슨 말인지 못 들었어요. 다시 말해 주세요."}
    if is_composite(t):
        return {"route": "ai", "reason": "composite", "message": "여러 동작이 섞인 문장이라 AI에게 맡길게요."}
    action = parse(t)
    if action is None:
        return {"route": "ai", "reason": "no_match", "message": "목록에 없는 명령이라 AI에게 맡길게요."}
    if action.get("kind") == "repeat":
        repeated = _repeat_action(str((action.get("args") or {}).get("mode") or "same"), last, now_t)
        if repeated is None:
            return {"route": "ai", "reason": "repeat_expired",
                    "message": "15초 안에 반복할 명령이 없어 AI에게 맡길게요."}
        action = repeated
    if not _guard_ok(action, foreground):
        want = {"browser": "브라우저", "explorer": "파일 탐색기"}.get(action.get("guard"), "브라우저나 파일 탐색기")
        if action.get("guard") == BROWSER_EXPLORER_GUARD:
            want = "브라우저나 파일 탐색기"
        return {"route": "ai", "reason": "guard", "guard": action.get("guard"),
                "message": f"{want}가 앞에 있을 때만 바로 실행할 수 있어서 AI에게 맡길게요."}
    confirm = bool(action.get("danger") and confirm_danger)
    message = f"{action['label']} 1초 뒤에 실행할게요. Esc를 두 번 누르면 취소돼요." if confirm else action["result"]
    out = {"route": "local", "action": action, "confirm": confirm, "result": action["result"], "message": message}
    if action.get("repeatable") and not confirm:
        out["last"] = {"action": action, "at": now_t}
    return out


__all__ = [
    "BROWSER_GUARD", "EXPLORER_GUARD", "OPEN_TARGETS", "REPEAT_WINDOW_S",
    "normalize", "is_composite", "parse", "dispatch", "command_catalog",
]
