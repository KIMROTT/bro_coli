"""PyInstaller 진입점 — 패키지로 묶인 broccoli.app.main 을 호출한다.

소스 실행(`python -m broccoli`)과 같은 main() 을 쓰므로 인자(--port·--window·--no-window·--restore)도 그대로다.
"""
from broccoli.app import main

if __name__ == "__main__":
    raise SystemExit(main())
