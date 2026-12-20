"""표준 한글 템플릿 4종 빌더 (v0.2, kordoc A안).

`scripts/hwpx_template_sources/*.hwpx`(우리 자체 제작 `{{마커}}` 원본)를
HWPX 누름틀(CLICK_HERE) 필드로 변환해 `src/broccoli/skills_bundled/hwpx-docs/templates/`에
결정론적으로(고정 ZIP 타임스탬프) 저장한다. 옛 python-hwpx 엔진에 의존하지 않는다.

사용:
  python scripts/build_hwpx_templates.py           # 다시 생성
  python scripts/build_hwpx_templates.py --check    # 저장본 == 재생성 결과 확인
"""

from __future__ import annotations

import argparse
import hashlib
import html
import io
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "scripts" / "hwpx_template_sources"
OUT_DIR = ROOT / "src" / "broccoli" / "skills_bundled" / "hwpx-docs" / "templates"

MARKER_RE = re.compile(r"\{\{\s*([^{}\n]{1,40}?)\s*\}\}")
RUN_RE = re.compile(r"<(?P<pfx>[A-Za-z0-9_]+:)?run\b(?P<attrs>[^>]*)>(?P<body>.*?)</(?P=pfx)?run>", re.S)
T_RE = re.compile(r"^<(?P<pfx>[A-Za-z0-9_]+:)?t\b(?P<attrs>[^>]*)>(?P<text>.*?)</(?P=pfx)?t>$", re.S)

EXPECTED_MARKERS = {
    "gongmun": ["제목", "수신", "경유", "대항목1", "중항목1", "소항목1", "참고1", "중항목2", "대항목2",
                "중항목3", "소항목2", "붙임", "발신명의", "시행일", "공개구분", "담당부서", "담당자", "연락처"],
    "report": ["보고서명", "부제", "작성일", "작성부서", "요약", "추진배경", "추진내용", "기대효과",
               "향후계획", "붙임", "참고"],
    "plan": ["사업명", "기간", "목표", "추진배경", "세부계획1", "세부계획2", "세부계획3", "일정", "예산",
             "기대효과", "담당"],
    "minutes": ["회의명", "일시", "장소", "참석자", "안건1", "안건2", "안건3", "논의내용", "결정사항",
                "후속조치", "작성자"],
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _escape_text(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _field_xml(prefix: str, field_id: int, key: str) -> str:
    cmd = f"Clickhere:set:48:Direction:wstring:{len(key)}:{key} HelpState:wstring:0:  "
    return (
        f'<{prefix}ctrl><{prefix}fieldBegin id="{field_id}" type="CLICK_HERE" name="{html.escape(key, quote=True)}" editable="1">'
        f'<{prefix}parameters cnt="1" name=""><{prefix}stringParam name="Command">{_escape_text(cmd)}</{prefix}stringParam></{prefix}parameters>'
        f'</{prefix}fieldBegin></{prefix}ctrl>'
        f'<{prefix}ctrl><{prefix}fieldEnd beginIDRef="{field_id}"/></{prefix}ctrl>'
    )


def convert_section_xml(xml: str, counter: list[int]) -> str:
    def repl_run(m: re.Match) -> str:
        pfx = m.group("pfx") or ""
        body = m.group("body")
        tm = T_RE.match(body)
        if not tm:
            return m.group(0)
        text = tm.group("text")
        if "{{" not in text:
            return m.group(0)
        parts: list[str] = []
        last = 0
        for mm in MARKER_RE.finditer(text):
            key = mm.group(1).strip()
            if not key:
                continue
            if mm.start() > last:
                parts.append(f"<{pfx}t>{text[last:mm.start()]}</{pfx}t>")
            counter[0] += 1
            parts.append(_field_xml(pfx, 1700000000 + counter[0], key))
            last = mm.end()
        if last < len(text):
            parts.append(f"<{pfx}t>{text[last:]}</{pfx}t>")
        if not parts:
            return m.group(0)
        return f'<{pfx}run{m.group("attrs")}>{"".join(parts)}</{pfx}run>'

    return RUN_RE.sub(repl_run, xml)


def render_template(name: str) -> bytes:
    src = SRC_DIR / f"{name}.hwpx"
    if not src.is_file():
        raise FileNotFoundError(f"템플릿 원본이 없어요: {src}")
    counter = [0]
    zin = zipfile.ZipFile(src)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if re.search(r"section\d+\.xml$", info.filename, re.I):
                data = convert_section_xml(data.decode("utf-8"), counter).encode("utf-8")
            elif info.filename == "Preview/PrvText.txt":
                text = data.decode("utf-8", "replace")
                data = MARKER_RE.sub("", text).encode("utf-8")
            zi = zipfile.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            zout.writestr(zi, data)
    raw = out.getvalue()
    probe = zipfile.ZipFile(io.BytesIO(raw))
    xml_all = "".join(probe.read(n).decode("utf-8", "ignore") for n in probe.namelist() if n.endswith(".xml"))
    names = re.findall(r'fieldBegin\b[^>]*\bname="([^"]+)"', xml_all)
    if sorted(names) != sorted(EXPECTED_MARKERS[name]):
        raise ValueError(f"{name}: 필드 목록 불일치 {names}")
    if re.search(r"\{\{\s*[^{}\n]{1,40}?\s*\}\}", xml_all):
        raise ValueError(f"{name}: 변환 후 {{마커}} 잔존")
    return raw


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="파일을 쓰지 않고 저장본 == 재생성 결과인지만 확인")
    args = ap.parse_args()
    errors: list[str] = []
    rows: list[tuple[str, int, str]] = []
    for name in EXPECTED_MARKERS:
        try:
            raw = render_template(name)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
            continue
        target = OUT_DIR / f"{name}.hwpx"
        if args.check:
            if not target.exists():
                errors.append(f"{name}: 파일 없음 ({target.name})")
            elif _sha(target.read_bytes()) != _sha(raw):
                errors.append(f"{name}: 저장된 파일이 재생성 결과와 다르다 — build_hwpx_templates.py 를 다시 실행하세요")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        rows.append((name, len(raw), _sha(raw)[:12]))
    for name, size, sha in rows:
        print(f"{name:8s} {size:6d} B  sha256={sha}…")
    for e in errors:
        print("FAIL", e)
    print("RESULT", "FAIL" if errors else "OK", f"errors={len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
