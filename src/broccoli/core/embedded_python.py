"""브로콜리 런타임 내장 파이썬 실행기 (v0.7.1).

동결 EXE 에는 사용자 PC 의 python.exe 가 없다(sys.executable = Broccoli.exe).
그래서 `python "skills/<슬러그>/.../script.py" …` 꼴의 번들 스킬 스크립트 명령은
외부 파이썬을 찾지 않고 **같은 프로세스 안에서** 실행한다(runpy).

- 대상은 데이터 폴더 `skills/` 또는 번들 `skills_bundled/` 안의 .py 파일만 허용한다
  (임의 경로 스크립트를 in-process 로 돌리지 않는다).
- 파이프·연결(&, ;, |)·`python -c`·`-m` 처럼 셸 기능이 필요한 명령은 다루지 않고 None 을 돌려준다
  (호출자가 평소처럼 셸로 넘긴다).
- stdout·stderr·종료 코드를 subprocess 결과와 같은 모양(dict)으로 돌려준다.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import runpy
import sys
import threading
import traceback
from dataclasses import dataclass
from pathlib import Path

_LOCK = threading.RLock()
_LAUNCHER_RE = re.compile(r"^(?:.*[\\/])?(?:python[0-9.]*(?:\.exe)?|py(?:\.exe)?)$", re.IGNORECASE)
_SIMPLE_PY_FLAGS = {"-3", "-u", "-b", "-B", "-E", "-s", "-S", "-O", "-OO"}
_REDIRECT_RE = re.compile(r"(?<!\S)(>>?)\s*(?:\"([^\"]+)\"|'([^']+)'|(\S+))\s*$")


@dataclass
class EmbeddedCall:
    script: Path
    args: list[str]
    redirect: Path | None = None
    append: bool = False


@contextlib.contextmanager
def gosu_module_guard(script: Path, engine_dir: Path | str | None = None):
    """번들 gosu 엔진의 `hwpx.py` 가 서드파티 `hwpx` 패키지와 이름이 같아 생기는 충돌을 막는다.

    - 실행하는 동안 sys.modules 의 서드파티 `hwpx` 를 잠시 치워 두고 끝나면 되돌린다.
    - gosu 의 engine 폴더를 sys.path 맨 앞에 둔다(로컬 `hwpx`·`gosu` 모듈이 잡히게).
    - 스킬 폴더에 __pycache__(.pyc) 를 남기지 않는다.
    """
    saved_hwpx = sys.modules.pop("hwpx", None)
    saved_dwb = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    added: list[str] = []
    cands: list[Path] = []
    if engine_dir:
        cands.append(Path(engine_dir))
    cands += [script.parent / "engine", script.parent.parent / "engine",
              script.parent.parent / "gosu" / "engine"]
    for cand in cands:
        if (cand / "hwpx.py").is_file():
            key = str(cand)
            if key not in sys.path:
                sys.path.insert(0, key)
                added.append(key)
            break
    try:
        yield
    finally:
        for key in added:
            try:
                sys.path.remove(key)
            except ValueError:
                pass
        sys.dont_write_bytecode = saved_dwb
        sys.modules.pop("hwpx", None)          # 이번에 불러온 로컬 hwpx 를 남기지 않는다
        if saved_hwpx is not None:
            sys.modules["hwpx"] = saved_hwpx


def _tokenize(text: str) -> list[str] | None:
    """따옴표를 지우며 토큰으로 나눈다. 셸 연산자(파이프·체인·서브셸)가 보이면 None."""
    tokens: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    for ch in text:
        if quote:
            if ch == quote:
                quote = None
            else:
                buf.append(ch)
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch in "|;&`":
            return None
        elif ch == "$" and len(buf) == 0:
            return None
        elif ch.isspace():
            if buf:
                tokens.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if quote:
        return None
    if buf:
        tokens.append("".join(buf))
    return tokens or None


def _split_redirect(command: str) -> tuple[str, str | None, bool]:
    """명령 끝의 `> 파일` / `>> 파일` 하나만 떼어 낸다(따옴표 안은 건드리지 않는다)."""
    m = _REDIRECT_RE.search(command.strip())
    if not m:
        return command.strip(), None, False
    target = m.group(2) or m.group(3) or m.group(4)
    return command.strip()[: m.start()].strip(), target, m.group(1) == ">>"


def _under(path: Path, root: Path) -> bool:
    try:
        return path == root or root in path.parents
    except OSError:
        return False


def _skill_roots(data_dir: Path | None) -> list[Path]:
    roots: list[Path] = []
    if data_dir is not None:
        try:
            roots.append((Path(data_dir) / "skills").resolve())
        except OSError:
            pass
    try:
        roots.append((Path(__file__).resolve().parents[1] / "skills_bundled").resolve())
    except OSError:
        pass
    return roots


def _resolve_script(raw: str, *, data_dir: Path | None, cwd: str | None) -> Path | None:
    text = str(raw or "").strip().replace("\\", "/")
    if not text:
        return None
    p = Path(os.path.expandvars(text)).expanduser()
    if p.is_absolute():
        return p.resolve() if p.exists() else None
    rel = text.lstrip("./")
    if rel == "skills" or rel.startswith("skills/"):
        rest = rel[len("skills"):].lstrip("/")
        for root in _skill_roots(data_dir):
            cand = root / rest
            if cand.is_file():
                return cand.resolve()
        return None
    if cwd:
        cand = Path(cwd) / p
        if cand.is_file():
            return cand.resolve()
    return None


def parse_command(command: str, *, data_dir: Path | str | None, cwd: str | None = None) -> EmbeddedCall | None:
    """`python "skills/…/x.py" 인자…` 꼴이면 EmbeddedCall 을, 아니면 None 을 돌려준다."""
    text, redirect, append = _split_redirect(str(command or ""))
    tokens = _tokenize(text)
    if not tokens:
        return None
    if not _LAUNCHER_RE.match(tokens[0]):
        return None
    rest = tokens[1:]
    while rest and rest[0] in _SIMPLE_PY_FLAGS:
        rest = rest[1:]
    if not rest or rest[0].startswith("-"):
        return None  # -c, -m, -  등은 내장 실행기 대상이 아니다
    data_path = Path(data_dir) if data_dir else None
    script = _resolve_script(rest[0], data_dir=data_path, cwd=cwd)
    if script is None or script.suffix.lower() != ".py":
        return None
    if not any(_under(script, root) for root in _skill_roots(data_path)):
        return None  # 번들 스킬 폴더 밖의 스크립트는 외부 파이썬/셸에 맡긴다
    red_path: Path | None = None
    if redirect:
        rp = Path(os.path.expandvars(redirect)).expanduser()
        if not rp.is_absolute():
            base = Path(cwd) if cwd else (data_path or script.parent)
            rp = base / rp
        red_path = rp.resolve()
    return EmbeddedCall(script=script, args=[str(a) for a in rest[1:]], redirect=red_path, append=append)


def run_call(call: EmbeddedCall, *, cwd: str | None = None, timeout: float | None = None) -> dict:
    """스크립트를 같은 프로세스에서 실행하고 {exit_code, stdout, stderr, truncated} 를 돌려준다."""
    out_buf, err_buf = io.StringIO(), io.StringIO()
    result: dict = {"exit_code": 0, "stdout": "", "stderr": "", "truncated": False, "embedded": True}
    old_argv = list(sys.argv)
    old_cwd = os.getcwd()
    old_path = list(sys.path)

    def _work() -> None:
        with _LOCK:
            sys.argv = [str(call.script), *call.args]
            sys.path.insert(0, str(call.script.parent))
            if cwd:
                try:
                    os.chdir(cwd)
                except OSError:
                    pass
            try:
                with gosu_module_guard(call.script), \
                        contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                    try:
                        runpy.run_path(str(call.script), run_name="__main__")
                    except SystemExit as exc:
                        code = exc.code
                        if code in (None, 0):
                            result["exit_code"] = 0
                        elif isinstance(code, int):
                            result["exit_code"] = code
                        else:
                            print(str(code), file=sys.stderr)
                            result["exit_code"] = 1
                    except BaseException:  # noqa: BLE001 — 스크립트 오류는 stderr 로 돌려준다
                        traceback.print_exc(file=sys.stderr)
                        result["exit_code"] = 1
            finally:
                sys.argv = old_argv
                sys.path[:] = old_path
                try:
                    os.chdir(old_cwd)
                except OSError:
                    pass

    th = threading.Thread(target=_work, name="broccoli-embedded-python", daemon=True)
    th.start()
    th.join(timeout if timeout and timeout > 0 else None)
    if th.is_alive():
        return {"exit_code": 124, "stdout": out_buf.getvalue()[:8000],
                "stderr": f"스크립트가 {int(timeout or 0)}초 안에 끝나지 않았어요.", "truncated": False,
                "embedded": True}
    stdout, stderr = out_buf.getvalue(), err_buf.getvalue()
    if call.redirect is not None:
        try:
            call.redirect.parent.mkdir(parents=True, exist_ok=True)
            mode = "a" if call.append else "w"
            with open(call.redirect, mode, encoding="utf-8") as fh:
                fh.write(stdout)
            stdout = ""
        except OSError as exc:
            stderr = (stderr + f"\n출력을 파일에 쓰지 못했어요: {exc}").strip()
            result["exit_code"] = result["exit_code"] or 1
    limit = 8000
    result["truncated"] = len(stdout) > limit or len(stderr) > limit
    result["stdout"] = stdout[:limit]
    result["stderr"] = stderr[:limit]
    return result


def maybe_run(command: str, *, data_dir: Path | str | None, cwd: str | None = None,
              timeout: float | None = None) -> dict | None:
    """내장 실행기로 처리할 수 있는 명령이면 실행 결과를, 아니면 None 을 돌려준다."""
    call = parse_command(command, data_dir=data_dir, cwd=cwd)
    if call is None:
        return None
    return run_call(call, cwd=cwd, timeout=timeout)


__all__ = ["EmbeddedCall", "gosu_module_guard", "parse_command", "run_call", "maybe_run"]
