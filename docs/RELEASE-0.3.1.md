# 브로, 콜리 v0.3.1 (긴급 수정)

- **실행 시 흰 화면·응답 없음 수정**
  - 원인: JS 브리지(`set_window_theme`) 스레드에서 WinForms `native.ShowIcon` 속성을 건드려 UI 스레드와 교착(6초쯤 응답 없음).
  - 수정: 브리지·타이머·이벤트 콜백에서는 Win32 API(DWM `DwmSetWindowAttribute`, `WM_SETICON`)만 호출하도록 변경.
- **창 즉시 표시 + 초기화 백그라운드 분리**
  - pywebview 창을 로컬 스플래시 HTML과 함께 0초에 먼저 띄우고, 서버 기동·DB 초기화·앱 생성·업데이트 확인은 `broccoli-prepare` 배경 스레드에서 수행 후 `load_url`로 본 화면 로드.
  - 시작 실패 시 `logs/startup.log`에 트레이스백 기록 + 창에 오류 문구 표시.
- 그 외 v0.3.0 기능 유지: 중지 즉시 취소, 타이핑↔언타이핑 반복 스플래시, kordoc 한글 엔진, 토스트 알림, UX 5종.
