# -*- coding: utf-8 -*-
"""브로콜리 hwpx_create 호환 다리 — hangeul-gosu 엔진(Book)으로 새 .hwpx 문서를 만든다.

    python broccoli_create.py request.json result.json

request.json
  {"mode": "template"|"markdown"|"plan",
   "output": "C:/.../out.hwpx",
   "template": "gongmun"|"report"|"plan"|"minutes",
   "values": {...},
   "markdown": "…",
   "plan": {...},
   "style": "report"|"plain"}

result.json
  {"ok": true, "output": "...", "check": {"fix": 0, "look": 0, "ok": true}, ...}

- 표준 템플릿 이름 4종(gongmun·report·plan·minutes)을 hangeul-gosu 엔진 문서로 만든다.
- 만든 문서는 check_all.py --no-render 로 점검해 요약(fix/look)만 돌려준다(쪽 파일은 임시 폴더에 남기지 않는다).
- 값이 빠진 필수 항목은 blocked=true + unresolved 로 알린다(파일을 쓰지 않는다).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GOSU = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(GOSU, 'engine'))
from gosu import Book  # noqa: E402

TEMPLATE_NAMES = ('gongmun', 'report', 'plan', 'minutes')
TEMPLATE_REQUIRED = {
    'gongmun': ('제목', 'title'),
    'report': ('보고서명', '제목', 'title'),
    'plan': ('사업명', '제목', 'title'),
    'minutes': ('회의명', 'title'),
}
META_KEYS = {
    '제목', 'title', '수신', 'recipient', '경유', 'via', '발신명의', 'sender', '시행일', 'date', 'issued',
    '공개구분', 'release', '담당부서', 'department', '담당자', 'contact_name', '연락처', 'contact',
    '붙임', 'attachments', '본문', 'body', 'items', '결재', 'approvers', '기관명', 'organization',
    '보고서명', '부제', 'subtitle', '작성일', '작성부서', '요약', 'summary', '추진배경', '추진내용',
    '기대효과', '향후계획', '참고', 'note', '사업명', '기간', '목표', '일정', '예산', '회의명', '일시',
    '장소', '참석자', '논의내용', '결정사항', '후속조치', '작성자', '세부계획', '예산액',
}


def _has_any(values, keys):
    return any(str(values.get(k) or '').strip() for k in keys)


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if str(v).strip()]
    text = str(value).strip()
    if not text:
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def _items_json(item):
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        name = item.get('name') or item.get('품목') or item.get('text') or ''
        lv = item.get('level') or item.get('lv')
        text = item.get('text') or item.get('content') or name
        if lv:
            return (int(lv), str(text))
        return str(text)
    return str(item)


def _save_clean(book, output):
    """Book.save 는 옆에 .heads.json 등을 남기므로 임시 폴더에 저장한 뒤 본문만 옮긴다."""
    out = os.path.abspath(output)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix='gosu-build-')
    try:
        tmp = os.path.join(tmp_dir, 'doc.hwpx')
        book.save(tmp)
        if not os.path.exists(tmp):
            raise RuntimeError('엔진이 .hwpx 파일을 만들지 않았습니다')
        shutil.copyfile(tmp, out)
        return tmp_dir, tmp
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise


def _run_check(path):
    env = os.environ.copy()
    env.setdefault('PYTHONIOENCODING', 'utf-8')
    env.setdefault('PYTHONDONTWRITEBYTECODE', '1')
    script = os.path.join(HERE, 'check_all.py')
    if getattr(sys, 'frozen', False):
        # v0.7.1: 동결 앱에는 별도 python.exe 가 없으므로 같은 프로세스에서 check_all 을 돌려 요약을 받는다.
        import contextlib, io, runpy
        buf = io.StringIO()
        old_argv = list(sys.argv)
        old_path = list(sys.path)
        saved_hwpx = sys.modules.pop('hwpx', None)   # gosu 엔진 hwpx.py 와 서드파티 hwpx 충돌 방지
        try:
            sys.argv = [script, str(path), '--no-render']
            sys.path.insert(0, HERE)      # 동결 EXE: runpy 는 스크립트 폴더를 sys.path 에 넣지 않는다(utf8io 등)
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                try:
                    runpy.run_path(script, run_name='__main__')
                except SystemExit:
                    pass
        except Exception as exc:  # noqa: BLE001 — 점검은 부가 정보다
            return {'ok': False, 'fix': None, 'look': None, 'note': f'점검을 돌리지 못했어요: {str(exc)[:120]}'}
        finally:
            sys.argv = old_argv
            sys.path[:] = old_path
            sys.modules.pop('hwpx', None)
            if saved_hwpx is not None:
                sys.modules['hwpx'] = saved_hwpx
        out = buf.getvalue()
    else:
        try:
            proc = subprocess.run([sys.executable, script, path, '--no-render'], capture_output=True,
                                  text=True, encoding='utf-8', errors='replace', timeout=120, env=env)
            out = (proc.stdout or '') + '\n' + (proc.stderr or '')
        except Exception as exc:  # noqa: BLE001 — 점검은 부가 정보다
            return {'ok': False, 'fix': None, 'look': None, 'note': f'점검을 돌리지 못했어요: {str(exc)[:120]}'}
    m = re.search(r'고칠 것\s+(\d+)\s*·\s*살펴볼 것\s+(\d+)', out)
    if not m:
        return {'ok': False, 'fix': None, 'look': None, 'note': '점검 요약을 읽지 못했어요'}
    fix, look = int(m.group(1)), int(m.group(2))
    return {'ok': fix == 0, 'fix': fix, 'look': look, 'summary': f'고칠 것 {fix} · 살펴볼 것 {look}'}


# ── 템플릿 4종 ───────────────────────────────────────────────
def _gongmun(values):
    b = Book(preset='plain', margins=(30, 15, 20, 15), page_number=False, tabs=False, running_head='',
             fonts=('휴먼명조', '휴먼명조', 'HY헤드라인M', '휴먼명조', '휴먼명조'))
    title = str(values.get('제목') or values.get('title') or '').strip()
    recipient = str(values.get('수신') or values.get('recipient') or '').strip()
    via = str(values.get('경유') or values.get('via') or '').strip()
    sender = str(values.get('발신명의') or values.get('sender') or '').strip()
    issued = str(values.get('시행일') or values.get('issued') or values.get('date') or '').strip()
    release = str(values.get('공개구분') or values.get('release') or '').strip()
    dept = str(values.get('담당부서') or values.get('department') or '').strip()
    contact_name = str(values.get('담당자') or values.get('contact_name') or '').strip()
    contact = str(values.get('연락처') or values.get('contact') or '').strip()

    b.page(1)
    org = str(values.get('기관명') or values.get('organization') or '').strip()
    if org:
        b.line(org, align='CENTER', size=20, bold=True, nxt=4)
    if recipient:
        b.line('수신  ' + recipient, size=12)
    if via:
        b.line('(경유)  ' + via, size=12)
    b.line('제목  ' + title, size=13, bold=True, nxt=4)

    body = _as_list(values.get('본문') or values.get('body') or values.get('items'))
    # 대항목1·중항목1·소항목1·참고1 처럼 번호가 붙은 키는 들어온 차례대로 본문 항목으로 옮긴다
    pat = re.compile(r'^(대항목|중항목|소항목|참고)(\d*)$')
    lv_map = {'대항목': 1, '중항목': 2, '소항목': 3, '참고': 0}
    ordered = [item for item in body]
    extra = []
    for key, val in values.items():
        m = pat.match(str(key))
        if m:
            ordered.append((lv_map[m.group(1)], str(val)))
        elif str(key) not in META_KEYS and not str(key).startswith('_'):
            extra.append(f'{key}: {val}')
    if not ordered and extra:
        ordered = [(1, x) for x in extra]
    elif extra:
        ordered.extend((1, x) for x in extra)

    mark = {1: lambda i: f'{i}.', 2: lambda i: '가나다라마바사아자차카타파하'[(i - 1) % 14] + '.',
            3: lambda i: f'{i})'}
    counts = {1: 0, 2: 0, 3: 0}
    for item in ordered:
        if isinstance(item, tuple):
            lv, text = item
        else:
            lv, text = 1, str(item)
        if lv == 0:
            b.note(str(text))
            continue
        if lv not in (1, 2, 3):
            lv = 1
        counts[lv] += 1
        for k in range(lv + 1, 4):
            counts[k] = 0
        prefix = mark[lv](counts[lv])
        indent = '  ' * (lv - 1)
        b.para(f'{indent}{prefix} {text}', size=12)

    attaches = _as_list(values.get('붙임') or values.get('attachments'))
    for i, a in enumerate(attaches):
        head = '붙임  ' if i == 0 else '      '
        num = f'{i + 1}. ' if len(attaches) > 1 else ''
        b.para(head + num + a, size=12, prev=2.4 if i == 0 else None)
    b.para('끝.', size=12, prev=1.5)
    b.gap(10)
    if sender:
        b.line(sender, align='CENTER', size=18, bold=True, nxt=4)
    approvers = values.get('결재') or values.get('approvers')
    if isinstance(approvers, (list, tuple)) and approvers:
        b.approval(tuple(str(x) for x in approvers))
    meta_lines = []
    if issued:
        meta_lines.append('시행  ' + issued)
    if release:
        meta_lines.append('공개구분  ' + release)
    staff = [x for x in (dept, contact_name, contact) if x]
    if staff:
        meta_lines.append('담당  ' + ' · '.join(staff))
    for line in meta_lines:
        b.line(line, size=10)
    return b


def _report_like(title, values, sections, meta_pairs):
    b = Book(preset='formal', running_head=title, page_number=True)
    b.page(1)
    b.line(title, align='LEFT', size=20, bold=True, nxt=3)
    sub = str(values.get('부제') or values.get('subtitle') or '').strip()
    if sub:
        b.line(sub, size=11, color='#555555', nxt=2)
    pairs = []
    for label, keys in meta_pairs:
        for k in keys:
            val = values.get(k)
            if val not in (None, '') and str(val).strip():
                pairs.append((label, str(val).strip()))
                break
    if pairs:
        b.keyvalue(pairs, label_w=32)
    n = 0
    seen = set()
    for label, keys in sections:
        val = None
        for k in keys:
            if k in values and str(values.get(k) or '').strip():
                val = values.get(k)
                break
        if val is None:
            continue
        n += 1
        b.section(n, label)
        if isinstance(val, (list, tuple)):
            lines = [str(x).strip() for x in val if str(x).strip()]
            if len(lines) > 1:
                b.bullets(lines)
            elif lines:
                b.para(lines[0])
        else:
            text = str(val).strip()
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if len(lines) > 1:
                b.bullets(lines)
            else:
                b.para(text)
    return b


def _report(values):
    title = str(values.get('보고서명') or values.get('제목') or values.get('title') or '').strip()
    sections = [
        ('요약', ('요약', 'summary')),
        ('추진 배경', ('추진배경', 'background')),
        ('추진 내용', ('추진내용', '추진 내용', 'content')),
        ('기대 효과', ('기대효과', 'effect')),
        ('향후 계획', ('향후계획', 'plan')),
        ('붙임', ('붙임', 'attachments')),
        ('참고', ('참고', 'note')),
    ]
    meta = [('작성일', ('작성일', 'date')), ('작성부서', ('작성부서', 'department'))]
    return _report_like(title, values, sections, meta)


def _plan(values):
    title = str(values.get('사업명') or values.get('제목') or values.get('title') or '').strip()
    sections = [
        ('목표', ('목표', 'goal')),
        ('추진 배경', ('추진배경', 'background')),
        ('세부 계획', ('세부계획', '세부계획1', '세부계획2', '세부계획3')),
        ('일정', ('일정', 'schedule')),
        ('예산', ('예산', '예산액', 'budget')),
        ('기대 효과', ('기대효과', 'effect')),
        ('담당', ('담당', '작성자', 'owner')),
    ]
    values = dict(values)
    if '세부계획' not in values:
        plans = [str(values.get(f'세부계획{i}') or '').strip() for i in (1, 2, 3)]
        plans = [x for x in plans if x]
        if plans:
            values['세부계획'] = plans if len(plans) > 1 else plans[0]
    meta = [('기간', ('기간', 'period')), ('담당', ('담당', 'owner'))]
    return _report_like(title, values, sections, meta)


def _minutes(values):
    title = str(values.get('회의명') or values.get('title') or '').strip()
    b = Book(preset='plain', page_number=True)
    b.page(1)
    b.line(title, align='LEFT', size=20, bold=True, nxt=3)
    pairs = []
    for label, keys in (('일시', ('일시', 'date')), ('장소', ('장소', 'place')),
                        ('참석자', ('참석자', 'attendees')), ('작성자', ('작성자', 'author'))):
        for k in keys:
            val = values.get(k)
            if val not in (None, '') and str(val).strip():
                pairs.append((label, str(val).strip()))
                break
    if pairs:
        b.keyvalue(pairs, label_w=26)
    n = 0
    handled = set()
    for key, val in values.items():
        if key in META_KEYS or key in ('회의명', '일시', '장소', '참석자', '작성자'):
            continue
        if not str(val or '').strip():
            continue
        n += 1
        b.section(n, str(key))
        if isinstance(val, (list, tuple)):
            b.bullets([str(x) for x in val if str(x).strip()])
        else:
            lines = [ln.strip() for ln in str(val).splitlines() if ln.strip()]
            if len(lines) > 1:
                b.bullets(lines)
            else:
                b.para(str(val).strip())
        handled.add(key)
    for label, keys in (('논의 내용', ('논의내용',)), ('결정 사항', ('결정사항',)), ('후속 조치', ('후속조치',))):
        for k in keys:
            if k in handled:
                break
            val = values.get(k)
            if val in (None, '') or not str(val).strip():
                continue
            n += 1
            b.section(n, label)
            text = str(val).strip()
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if len(lines) > 1:
                b.bullets(lines)
            else:
                b.para(text)
            handled.add(k)
            break
    return b


def _template(name, values):
    if name == 'gongmun':
        return _gongmun(values)
    if name == 'report':
        return _report(values)
    if name == 'plan':
        return _plan(values)
    if name == 'minutes':
        return _minutes(values)
    raise ValueError(f'모르는 표준 템플릿: {name}')


# ── Markdown ────────────────────────────────────────────────
def _parse_markdown(md):
    """Markdown → 블록 목록: ('h1', text) | ('h2', text) | ('h3', text) | ('para', text) |
    ('bullets', [..]) | ('table', header, rows)."""
    lines = str(md or '').replace('\r\n', '\n').replace('\r', '\n').split('\n')
    blocks = []
    i = 0
    para_buf = []

    def flush_para():
        if para_buf:
            blocks.append(('para', ' '.join(para_buf)))
            para_buf.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            flush_para()
            i += 1
            continue
        m = re.match(r'^(#{1,3})\s+(.*)$', s)
        if m:
            flush_para()
            blocks.append((f'h{len(m.group(1))}', m.group(2).strip()))
            i += 1
            continue
        if s.startswith('|') and i + 1 < len(lines) and re.match(r'^\s*\|?\s*:?-{2,}', lines[i + 1]):
            flush_para()
            rows = []
            header = [c.strip() for c in s.strip('|').split('|')]
            i += 2
            while i < len(lines) and lines[i].strip().startswith('|'):
                cells = [c.strip() for c in lines[i].strip().strip('|').split('|')]
                while len(cells) < len(header):
                    cells.append('')
                rows.append(cells[:len(header)])
                i += 1
            blocks.append(('table', header, rows))
            continue
        if re.match(r'^[-*•]\s+', s):
            flush_para()
            items = []
            while i < len(lines) and re.match(r'^[-*•]\s+', lines[i].strip()):
                items.append(re.sub(r'^[-*•]\s+', '', lines[i].strip()))
                i += 1
            blocks.append(('bullets', items))
            continue
        para_buf.append(s)
        i += 1
    flush_para()
    return blocks


def _markdown_book(md, style):
    blocks = _parse_markdown(md)
    title = next((b[1] for b in blocks if b[0] == 'h1'), '')
    preset = 'refined' if style == 'report' else 'plain'
    b = Book(preset=preset, running_head=title[:80], page_number=True)
    b.page(1)
    sec = 0
    for idx, blk in enumerate(blocks):
        kind = blk[0]
        if kind == 'h1':
            if idx == 0 or not any(x[0] == 'h1' for x in blocks[:idx]):
                b.line(blk[1], align='LEFT', size=20, bold=True, nxt=3)
            else:
                sec += 1
                b.section(sec, blk[1])
        elif kind == 'h2':
            sec += 1
            b.section(sec, blk[1])
        elif kind == 'h3':
            b.sub(blk[1])
        elif kind == 'bullets':
            if blk[1]:
                b.bullets(blk[1])
        elif kind == 'table':
            header, rows = blk[1], blk[2]
            if not rows:
                rows = [['' for _ in header]]
            b.table(None, header, rows)
        else:
            b.para(blk[1])
    if not blocks:
        b.para(' ')
    return b


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    req_path, res_path = sys.argv[1], sys.argv[2]
    with open(req_path, encoding='utf-8') as fh:
        req = json.load(fh)
    mode = str(req.get('mode') or 'markdown')
    output = req.get('output')
    if not output:
        raise SystemExit('출력 경로(output)가 없습니다')
    result = {'ok': True}
    try:
        if mode == 'template':
            name = str(req.get('template') or '').strip()
            if name not in TEMPLATE_NAMES:
                result = {'ok': False, 'error': f'모르는 표준 템플릿: {name}',
                          'error_class': 'permanent'}
            else:
                values = req.get('values') if isinstance(req.get('values'), dict) else {}
                if not _has_any(values, TEMPLATE_REQUIRED[name]):
                    key = TEMPLATE_REQUIRED[name][0]
                    result = {'ok': False, 'blocked': True, 'output': None, 'filled': 0,
                              'unresolved': [{'key': key, 'kind': 'required',
                                              'reason': f"'{key}' 값이 없어 문서를 만들지 않았어요"}],
                              'reason': f"'{key}' 값이 없어 문서를 만들지 않았어요."}
                else:
                    book = _template(name, values)
                    tmp_dir, tmp_path = _save_clean(book, output)
                    try:
                        result = {'ok': True, 'output': output, 'template': name,
                                  'check': _run_check(tmp_path)}
                    finally:
                        shutil.rmtree(tmp_dir, ignore_errors=True)
        elif mode == 'markdown':
            md = str(req.get('markdown') or '')
            if not md.strip():
                result = {'ok': False, 'error': 'Markdown 원고가 비어 있어요.', 'error_class': 'permanent'}
            else:
                style = str(req.get('style') or 'report').strip().lower()
                if style not in ('report', 'plain'):
                    result = {'ok': False, 'error': "style 은 'report' 또는 'plain' 중 하나여야 해요.",
                              'error_class': 'permanent'}
                else:
                    book = _markdown_book(md, style)
                    tmp_dir, tmp_path = _save_clean(book, output)
                    try:
                        result = {'ok': True, 'output': output, 'style': style,
                                  'check': _run_check(tmp_path)}
                    finally:
                        shutil.rmtree(tmp_dir, ignore_errors=True)
        else:
            result = {'ok': False, 'error': f'지원하지 않는 mode: {mode}', 'error_class': 'permanent'}
    except Exception as exc:  # noqa: BLE001
        result = {'ok': False, 'error': f'문서를 만들지 못했어요: {str(exc)[:300]}',
                  'error_class': 'permanent'}
    with open(res_path, 'w', encoding='utf-8') as fh:
        json.dump(result, fh, ensure_ascii=False)
    return 0 if result.get('ok') or result.get('blocked') else 1


if __name__ == '__main__':
    raise SystemExit(main())
