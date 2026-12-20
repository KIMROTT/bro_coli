# -*- coding: utf-8 -*-
"""윈도 기본 코드 페이지(cp949)에서도 도구가 멈추거나 한글이 깨지지 않게 주고받는 글을 UTF-8로 맞춘다.

    import utf8io; utf8io.stdio()          # 화면 출력(stdout·stderr)을 UTF-8로
    r = utf8io.run([sys.executable, ...])  # subprocess.run(..., capture_output=True, text=True)와 같되 UTF-8로 주고받는다

PYTHONUTF8=1을 따로 켜지 않아도 된다. 리눅스·맥은 원래 UTF-8이라 달라지는 것이 없다.

브로콜리 v0.7.1: 동결 EXE(sys.frozen)에는 별도 python.exe 가 없으므로(sys.executable=Broccoli.exe),
`[sys.executable, 도구.py, 인자…]` 꼴은 같은 프로세스에서 runpy 로 실행하고 출력·종료 코드를 똑같이 돌려준다.
"""
import os, sys, subprocess

# 불러낸 파이썬 도구도 UTF-8로 쓰고 읽게 한다(부모가 UTF-8로 읽으니 양쪽이 같아야 한다)
ENV = {'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1'}
_LOCK = None


class _InlineResult:
    def __init__(self, stdout='', stderr='', returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def _is_self_python(exe):
    try:
        return os.path.normcase(os.path.abspath(str(exe))) == os.path.normcase(os.path.abspath(sys.executable))
    except Exception:
        return False


def _run_inline(script, args, cwd=None):
    """동결 앱: 파이썬 도구 스크립트를 같은 프로세스에서 실행하고 stdout·stderr·종료 코드를 받는다."""
    global _LOCK
    import io, runpy, traceback, contextlib, threading
    if _LOCK is None:
        _LOCK = threading.RLock()
    out, err = io.StringIO(), io.StringIO()
    rc = 0
    old_argv, old_cwd, old_path = list(sys.argv), os.getcwd(), list(sys.path)
    # gosu 엔진의 hwpx.py 는 서드파티 hwpx 패키지와 이름이 같다 — 실행 중에만 잠시 치워 둔다
    saved_hwpx = sys.modules.pop('hwpx', None)
    saved_dwb = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    with _LOCK:
        sys.argv = [str(script)] + [str(a) for a in args]
        try:
            sd = os.path.dirname(os.path.abspath(str(script)))
            if sd and sd not in sys.path:
                sys.path.insert(0, sd)
            engine = os.path.join(os.path.dirname(sd), 'engine')
            if os.path.isfile(os.path.join(engine, 'hwpx.py')) and engine not in sys.path:
                sys.path.insert(0, engine)
            if cwd:
                os.chdir(cwd)
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    runpy.run_path(str(script), run_name='__main__')
                except SystemExit as exc:
                    code = exc.code
                    if code in (None, 0):
                        rc = 0
                    elif isinstance(code, int):
                        rc = code
                    else:
                        print(str(code), file=sys.stderr)
                        rc = 1
                except BaseException:
                    traceback.print_exc(file=sys.stderr)
                    rc = 1
        finally:
            sys.argv = old_argv
            sys.path[:] = old_path
            sys.dont_write_bytecode = saved_dwb
            sys.modules.pop('hwpx', None)
            if saved_hwpx is not None:
                sys.modules['hwpx'] = saved_hwpx
            try:
                os.chdir(old_cwd)
            except Exception:
                pass
    return _InlineResult(out.getvalue(), err.getvalue(), rc)


def stdio(stdin=False):
    """화면 출력을 UTF-8로 바꾼다. 쓸 수 없는 글자는 ?로 바꿔 멈추지 않는다. stdin=True면 입력도 UTF-8로 읽는다."""
    for s, err in ((sys.stdout, 'replace'), (sys.stderr, 'backslashreplace')) + (((sys.stdin, 'replace'),) if stdin else ()):
        if hasattr(s, 'reconfigure'):
            try:
                s.reconfigure(encoding='utf-8', errors=err)
            except Exception:
                pass


def env_for(base=None):
    """불러낼 프로그램에 줄 환경 변수: base(없으면 지금 환경)에 UTF-8 설정을 더한다."""
    return dict(os.environ if base is None else base, **ENV)


def run(cmd, env=None, **kw):
    """출력을 받아 오는 subprocess.run. 주고받는 글은 UTF-8, 못 읽는 바이트는 �로 바꾼다."""
    if getattr(sys, 'frozen', False) and cmd and len(cmd) >= 2 and _is_self_python(cmd[0]):
        return _run_inline(cmd[1], list(cmd[2:]), cwd=kw.get('cwd'))
    kw.setdefault('capture_output', True)
    return subprocess.run(cmd, encoding='utf-8', errors='replace', env=env_for(env), **kw)
