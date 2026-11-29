#!/usr/bin/env python3
"""Generate a zero-macro facilitation workbook for the room exercises.

The workbook contains editable examples, not estimated policy parameters.  Its
live sentence is deliberately formula-driven so a changed input remains legible
to a non-technical user.  openpyxl writes formulas but does not calculate their
cached values; Excel-compatible applications must recalculate on open.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
deps = ROOT / ".runtime-deps"
if deps.exists() and str(deps) not in sys.path:
    sys.path.insert(0, str(deps))

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

OUT = ROOT / "data/varian_room_workshop_template.xlsx"
NAVY, CORAL, TEAL, PALE = "264653", "E76F51", "2A9D8F", "F7F3E8"
THIN = Side(style="thin", color="9AA5A8")


def setup(ws, widths: dict[str, float]) -> None:
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.oddFooter.center.text = "Varian room worksheet | page &[Page] of &[Pages]"
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def header(ws, title: str, end_col: int) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=end_col)
    cell = ws.cell(1, 1, title)
    cell.font = Font(size=16, bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor=NAVY)
    cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28


def table_style(ws, row: int, start: int, end: int, fill: str = NAVY) -> None:
    for col in range(start, end + 1):
        c = ws.cell(row, col)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=fill)
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)


def borders(ws, min_row: int, max_row: int, min_col: int, max_col: int) -> None:
    for row in ws.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col):
        for c in row:
            c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
            c.alignment = Alignment(wrap_text=True, vertical="top")


def parameter_cards(ws) -> None:
    setup(ws, {"A": 25, "B": 29, "C": 46})
    header(ws, "1. Parameter Audit Cards", 3)
    ws["A2"] = "Illustrative inputs; not study estimates. Use one card per model input and label its status before discussion."
    ws.merge_cells("A2:C2")
    ws["A2"].alignment = Alignment(wrap_text=True)
    for idx, (label, color, text) in enumerate([
        ("MATCH", TEAL, "Agreement: the operational meaning and parameter align."),
        ("REGIME OR SITE SPLIT", CORAL, "A period, place, or delivery setting changes the mechanism."),
        ("COUNTER-NUMBER AND SOURCE", NAVY, "Record the competing value, source, unit, and reason."),
    ], start=4):
        ws.cell(idx, 1, label)
        ws.cell(idx, 1).font = Font(bold=True, color="FFFFFF")
        ws.cell(idx, 1).fill = PatternFill("solid", fgColor=color)
        ws.cell(idx, 2, text)
        ws.cell(idx, 3, "Facilitator notes / source pointer")
        for col in range(1, 4):
            ws.cell(idx, col).alignment = Alignment(wrap_text=True, vertical="center")
            ws.cell(idx, col).border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
        ws.row_dimensions[idx].height = 52
    ws["A9"] = "Before/after specification ledger"
    ws["A9"].font = Font(bold=True, color="FFFFFF")
    ws["A9"].fill = PatternFill("solid", fgColor=NAVY)
    ws.merge_cells("A9:C9")
    for col, value in enumerate(["Input", "Before specification", "After room check / rationale"], start=1):
        ws.cell(10, col, value)
    table_style(ws, 10, 1, 3)
    for r, values in enumerate([
        ("Era treatment", "One pooled slope", "Split baseline and emergency operating periods"),
        ("Pipeline", "Final outcome only", "Separate intake, triage, and adjudication"),
        ("Selection", "Population average", "Selected participant parameter"),
        ("Vocabulary", "Literal phrases", "Concept-equivalence group"),
    ], start=11):
        for c, value in enumerate(values, start=1): ws.cell(r, c, value)
    borders(ws, 11, 14, 1, 3)
    for r in range(11, 15): ws.row_dimensions[r].height = 38
    ws.print_area = "A1:C14"


def wedge_table(ws) -> None:
    setup(ws, {"A": 33, "B": 18, "C": 24, "D": 48})
    header(ws, "2. Four-Line Additive Wedge Table", 4)
    ws.merge_cells("A2:D2")
    ws["A2"] = "Edit the components as the room clarifies a model. The net parameter is formula-linked."
    ws["A2"].alignment = Alignment(wrap_text=True)
    for c, value in enumerate(["Line", "Value", "Operator", "Interpretation"], start=1): ws.cell(4, c, value)
    table_style(ws, 4, 1, 4)
    rows = [
        ("Unconditional Baseline", 1.00, "", "Starting population-wide parameter"),
        ("+ Selection / Regime Shift", 0.25, "+", "Change when the relevant group or era differs"),
        ("- Capacity / Friction Offset", 0.15, "-", "Operational constraint or countervailing force"),
        ("= Net Effective Parameter", "=B5+B6-B7", "=", "Linked parameter for the revised specification"),
    ]
    for r, row in enumerate(rows, start=5):
        for c, value in enumerate(row, start=1): ws.cell(r, c, value)
    for r in range(5, 9): ws.cell(r, 2).number_format = "0.00"
    borders(ws, 5, 8, 1, 4)
    for r in range(5, 9): ws.row_dimensions[r].height = 32
    ws["A11"] = "Specification ledger note"
    ws["B11"] = "Document the before model, the room evidence, and the after model in Tab 1."
    ws.merge_cells("B11:D11")
    borders(ws, 11, 11, 1, 4)
    ws.row_dimensions[11].height = 32
    ws.print_area = "A1:D11"


def live_statics(ws) -> None:
    setup(ws, {"A": 33, "B": 18, "C": 22, "D": 68})
    header(ws, "3. Live Comparative Statics", 4)
    ws.merge_cells("A2:D2")
    ws["A2"] = "Illustrative inputs; not study estimates. Change the yellow input cells; the sentence and net parameters update when the workbook recalculates."
    ws["A2"].alignment = Alignment(wrap_text=True)
    for c, value in enumerate(["Input / output", "Value", "Role", "Plain-language meaning"], start=1): ws.cell(4, c, value)
    table_style(ws, 4, 1, 4)
    values = [
        ("Parameter name", "priority weight", "input", "Name used in the live sentence"),
        ("Before value", 0.75, "input", "Original specification"),
        ("After value", 0.84, "input", "Revised baseline before additional wedges"),
        ("Selection / regime shift", 0.09, "input", "Additional additive comparison component"),
        ("Capacity / friction offset", 0.02, "input", "Subtract from the revised component"),
        ("Before net effective parameter", "=B6", "formula", "Linked baseline"),
        ("After net effective parameter", "=B7+B8-B9", "formula", "Linked revised value"),
    ]
    for r, row in enumerate(values, start=5):
        for c, value in enumerate(row, start=1): ws.cell(r, c, value)
    for r in (6, 7, 8, 9, 10, 11): ws.cell(r, 2).number_format = "0.00"
    for r in (5, 6, 7, 8, 9): ws.cell(r, 2).fill = PatternFill("solid", fgColor="FFF2CC")
    borders(ws, 5, 11, 1, 4)
    for r in range(5, 12): ws.row_dimensions[r].height = 29
    ws["A13"] = "Live policy sentence"
    ws["A13"].font = Font(bold=True, color="FFFFFF")
    ws["A13"].fill = PatternFill("solid", fgColor=TEAL)
    ws["B13"] = '=CONCATENATE("When ",B5," changes from ",TEXT(B6,"0.00")," to ",TEXT(B7,"0.00"),", the net effective parameter changes from ",TEXT(B10,"0.00")," to ",TEXT(B11,"0.00"),".")'
    ws.merge_cells("B13:D13")
    ws["B13"].alignment = Alignment(wrap_text=True, vertical="center")
    borders(ws, 13, 13, 1, 4)
    ws.row_dimensions[13].height = 42
    ws["A15"] = "Before/after specification ledger"
    ws["A15"].font = Font(bold=True, color="FFFFFF")
    ws["A15"].fill = PatternFill("solid", fgColor=NAVY)
    ws.merge_cells("A15:D15")
    for c, value in enumerate(["Version", "Parameter", "Net value", "Why it changed"], start=1): ws.cell(16, c, value)
    table_style(ws, 16, 1, 4)
    ledger = [("Before", "=B5", "=B10", "Initial worksheet assumption"), ("After", "=B5", "=B11", "Room check plus stated wedge inputs")]
    for r, row in enumerate(ledger, start=17):
        for c, value in enumerate(row, start=1): ws.cell(r, c, value)
    for r in (17, 18): ws.cell(r, 3).number_format = "0.00"
    borders(ws, 17, 18, 1, 4)
    for r in (17, 18): ws.row_dimensions[r].height = 30
    ws.print_area = "A1:D18"


def main() -> int:
    wb = Workbook()
    wb.remove(wb.active)
    parameter_cards(wb.create_sheet("1_Parameter_Audit_Cards"))
    wedge_table(wb.create_sheet("2_Four_Line_Wedge_Table"))
    live_statics(wb.create_sheet("3_Live_Comparative_Statics"))
    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    wb.calculation.calcMode = "auto"
    wb.save(OUT)
    # Formula presence and sheet structure are checkable without inventing a cached Excel evaluation.
    check = load_workbook(OUT, data_only=False, keep_vba=False)
    expected = ["1_Parameter_Audit_Cards", "2_Four_Line_Wedge_Table", "3_Live_Comparative_Statics"]
    if check.sheetnames != expected or not check["2_Four_Line_Wedge_Table"]["B8"].value.startswith("=") or not check["3_Live_Comparative_Statics"]["B13"].value.startswith("=CONCATENATE("):
        raise RuntimeError("Workbook schema or linked formulas did not persist")
    if check.vba_archive is not None:
        raise RuntimeError("Workbook unexpectedly contains a macro archive")
    print(f"Wrote {OUT}; formulas verified structurally. Cached formula values are intentionally not fabricated by openpyxl.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
