# -*- coding: utf-8 -*-
"""영수증·거래 내역 JSON으로 엑셀 품의서(.xlsx)를 만든다(openpyxl).

    python make_expense_xlsx.py data.json out.xlsx

data.json 은 make_expense_report.py 와 같은 형식을 쓴다.
시트에 제목, 기안 정보, 품목 표(수량·단가·금액·합계), 결재란을 넣는다.
원본 양식(.xlsx)이 있으면 이 스크립트 대신 openpyxl 로 그 양식의 칸을 채운다.
"""
import json
import os
import sys

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from make_expense_report import fmt_date, normalize  # 같은 폴더 도우미 재사용


def build(data, out_path):
    info = normalize(data)
    wb = Workbook()
    ws = wb.active
    ws.title = "품의서"
    thin = Side(style="thin", color="999999")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center", vertical="center")
    right = Alignment(horizontal="right", vertical="center")
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    head_fill = PatternFill("solid", fgColor="E8EDF5")
    title_font = Font(size=16, bold=True)
    bold = Font(bold=True)

    ws.merge_cells("A1:E1")
    ws["A1"] = str(data.get("title") or "품의서").replace("지출결의서", "지출 품의서")
    ws["A1"].font = title_font
    ws["A1"].alignment = center

    meta = [("기안일", fmt_date(data.get("date") or data.get("날짜") or data.get("일자"))),
            ("기안부서", info["department"]),
            ("기안자", info["requester"]),
            ("거래처", info["vendor"]),
            ("지출 사유", info["purpose"])]
    r = 3
    for label, value in meta:
        ws.cell(row=r, column=1, value=label).font = bold
        ws.cell(row=r, column=1).fill = head_fill
        ws.cell(row=r, column=1).border = border
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        c = ws.cell(row=r, column=2, value=value)
        c.alignment = left
        c.border = border
        r += 1

    r += 1
    headers = ["연번", "품목", "수량", "단가", "금액"]
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=r, column=col, value=h)
        c.font = bold
        c.fill = head_fill
        c.alignment = center
        c.border = border
    header_row = r
    r += 1
    for i, it in enumerate(info["items"], 1):
        vals = [i, it["name"], it["qty"], it["unit_price"], it["amount"]]
        for col, v in enumerate(vals, 1):
            c = ws.cell(row=r, column=col, value=v)
            c.border = border
            c.alignment = center if col in (1, 3) else (right if col in (4, 5) else left)
            if col in (4, 5):
                c.number_format = "#,##0"
        r += 1
    total_row = r
    ws.cell(row=r, column=1, value="")
    ws.cell(row=r, column=2, value="합계").font = bold
    ws.cell(row=r, column=5, value=info["total"]).font = bold
    ws.cell(row=r, column=5).number_format = "#,##0"
    for col in range(1, 6):
        ws.cell(row=r, column=col).border = border
        ws.cell(row=r, column=col).fill = head_fill
        ws.cell(row=r, column=col).alignment = center if col != 5 else right
    r += 2

    ws.cell(row=r, column=1, value="결재").font = bold
    ws.cell(row=r, column=1).fill = head_fill
    ws.cell(row=r, column=1).border = border
    for col, role in enumerate(("기안", "검토", "팀장", "승인"), 2):
        c = ws.cell(row=r, column=col, value=role)
        c.font = bold
        c.fill = head_fill
        c.alignment = center
        c.border = border
    r += 1
    for col in range(1, 6):
        c = ws.cell(row=r, column=col, value="")
        c.border = border
    ws.row_dimensions[r].height = 36
    if info.get("note"):
        r += 2
        ws.cell(row=r, column=1, value="비고").font = bold
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=5)
        ws.cell(row=r, column=2, value=info["note"]).alignment = left

    for col, width in zip("ABCDE", (10, 30, 8, 14, 16)):
        ws.column_dimensions[col].width = width
    out = os.path.abspath(str(out_path))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    wb.save(out)
    return {"ok": True, "output": out, "total": info["total"], "vendor": info["vendor"],
            "items": len(info["items"]), "header_row": header_row, "total_row": total_row}


def main():
    if len(sys.argv) < 3:
        raise SystemExit("사용법: python make_expense_xlsx.py data.json out.xlsx")
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
    res = build(data, sys.argv[2])
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
