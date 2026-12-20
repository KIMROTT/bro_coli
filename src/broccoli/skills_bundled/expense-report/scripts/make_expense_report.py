# -*- coding: utf-8 -*-
"""영수증·거래 내역 JSON으로 표준 지출결의서(.hwpx)를 만든다(hangeul-gosu 엔진).

    python make_expense_report.py data.json out.hwpx

data.json (한글 키도 받는다)
  {"title": "지출결의서", "date": "2026-12-19", "department": "총무과", "requester": "홍길동",
   "vendor": "한글문구", "purpose": "사무용품 구입", "note": "영수증 첨부",
   "items": [{"name": "A4 용지", "qty": 2, "unit_price": 5000, "amount": 10000}],
   "amount": 12340}

- 금액은 항목 합계로 계산한다(amount 가 있으면 대조만 하고 합계를 쓴다).
- 날짜는 '2026. 12. 19.(토)' 꼴로 맞춘다.
- 저장한 뒤 브로콜리 도구 hwpx_read/hwpx_check 또는 gosu check_all.py 로 검수한다.
"""
import datetime
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

SKILLS_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS_ROOT / "hwpx-docs" / "gosu" / "engine"))
from gosu import Book  # noqa: E402

WEEKDAYS = ("월", "화", "수", "목", "금", "토", "일")


def _pick(data, *keys, default=""):
    for k in keys:
        if k in data and data[k] not in (None, ""):
            return data[k]
    return default


def fmt_date(raw):
    text = str(raw or "").strip()
    if not text:
        return ""
    cleaned = text.split("(")[0].strip()
    for sep in (".", "-", "/", " "):
        parts = [p for p in cleaned.replace(sep, " ").split() if p]
        if len(parts) == 3 and all(p.isdigit() for p in parts):
            try:
                d = datetime.date(int(parts[0]), int(parts[1]), int(parts[2]))
                return f"{d.year}. {d.month}. {d.day}.({WEEKDAYS[d.weekday()]})"
            except ValueError:
                pass
    return text


def _to_int(value):
    if isinstance(value, (int, float)):
        return int(value)
    s = str(value or "").replace(",", "").replace("원", "").strip()
    return int(s) if s.isdigit() else 0


def normalize(data):
    if not isinstance(data, dict):
        raise SystemExit("입력은 JSON 객체여야 합니다.")
    date = fmt_date(_pick(data, "date", "날짜", "일자", "기안일"))
    vendor = str(_pick(data, "vendor", "거래처", "상호", "가맹점")).strip()
    requester = str(_pick(data, "requester", "신청인", "기안자", "담당자")).strip()
    department = str(_pick(data, "department", "부서", "기안부서")).strip()
    purpose = str(_pick(data, "purpose", "용도", "목적", "사유", "지출목적")).strip()
    note = str(_pick(data, "note", "비고", "메모")).strip()
    raw_items = _pick(data, "items", "항목", "품목", "내역", default=[])
    if isinstance(raw_items, dict):
        raw_items = [raw_items]
    if not isinstance(raw_items, list):
        raw_items = []
    items = []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        name = str(_pick(it, "name", "품목", "내용", "item")).strip()
        qty = _to_int(_pick(it, "qty", "수량", "quantity", default=1)) or 1
        unit = _to_int(_pick(it, "unit_price", "단가", "price"))
        amount = _to_int(_pick(it, "amount", "금액", "합계금액"))
        if not amount and unit:
            amount = qty * unit
        if not unit and amount:
            unit = amount // qty if qty else amount
        if not name:
            raise SystemExit("항목 이름(name/품목)이 비어 있습니다.")
        items.append({"name": name, "qty": qty, "unit_price": unit, "amount": amount})
    explicit = _to_int(_pick(data, "amount", "합계", "금액", "총액", "지출금액"))
    if not items:
        if explicit:
            items = [{"name": purpose or "지출 합계", "qty": 1, "unit_price": explicit, "amount": explicit}]
        else:
            raise SystemExit("항목(items/내역)이나 금액(amount)이 필요합니다.")
    total = sum(i["amount"] for i in items)
    if explicit and explicit != total:
        raise SystemExit(f"합계 금액({explicit:,})이 항목 합계({total:,})와 다릅니다. 항목을 확인해 주세요.")
    missing = [label for label, val in (("날짜", date), ("거래처", vendor), ("항목", items)) if not val]
    if missing:
        raise SystemExit("빠진 값이 있습니다: " + ", ".join(missing))
    return {"title": str(_pick(data, "title", "제목", default="지출결의서")).strip() or "지출결의서",
            "date": date, "vendor": vendor, "requester": requester or "-",
            "department": department or "-", "purpose": purpose or "-",
            "note": note or "영수증 첨부", "items": items, "total": total}


def build(data, out_path):
    info = normalize(data)
    b = Book(preset="plain", page_number=False, running_head=info["title"])
    b.page(1)
    b.line(info["title"], align="CENTER", size=22, bold=True, nxt=4)
    b.keyvalue([("기안일", info["date"]), ("기안부서", info["department"]),
                ("기안자", info["requester"])], label_w=30)
    b.section(1, "지출 내역")
    rows = [[str(i + 1), it["name"], str(it["qty"]), f'{it["unit_price"]:,}', f'{it["amount"]:,}']
            for i, it in enumerate(info["items"])]
    rows.append(["", "계", "", "", f'{info["total"]:,}'])
    b.table(None, ["연번", "품목", "수량", "단가", "금액"], rows,
            aligns=["CENTER", "LEFT", "CENTER", "RIGHT", "RIGHT"], total=True)
    b.keyvalue([("거래처", info["vendor"]), ("지출 금액", f'금{info["total"]:,}원'),
                ("지출 사유", info["purpose"]), ("비고", info["note"])], label_w=30)
    b.section(2, "결재")
    b.approval(("기안", "검토", "팀장", "승인"))
    out = os.path.abspath(str(out_path))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix="expense-hwpx-")
    try:
        tmp = os.path.join(tmp_dir, "doc.hwpx")
        b.save(tmp)
        shutil.copyfile(tmp, out)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return {"ok": True, "output": out, "total": info["total"], "items": len(info["items"]),
            "vendor": info["vendor"]}


def main():
    if len(sys.argv) < 3:
        raise SystemExit("사용법: python make_expense_report.py data.json out.hwpx")
    data_path, out_path = sys.argv[1], sys.argv[2]
    with open(data_path, encoding="utf-8") as fh:
        data = json.load(fh)
    res = build(data, out_path)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
