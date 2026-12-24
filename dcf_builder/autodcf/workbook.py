"""Write one DCF as an Excel workbook with live formulas."""
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L

from .model import TERMINAL_ROIC_SPREAD, YEARS

BLUE, BOLD = Font(color="0000FF"), Font(bold=True)
HEAD = PatternFill("solid", fgColor="DDE6F0")


def _sheet(ws, ticker, ctx, v, case):
    s = ctx["snap"]
    ws["A1"] = f"{ticker} DCF, {case} base case, as of {s.as_of}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "USD millions except per-share figures. Blue cells are inputs; everything else is a formula."
    inputs = [
        ("Base revenue", s.revenue[-1] / 1e6, "#,##0"), ("Tax rate", s.tax_rate, "0.0%"),
        ("Sales to capital", v.sales_to_capital, "0.00"), ("WACC", v.wacc, "0.0%"),
        ("Terminal growth", v.terminal_growth, "0.0%"),
        ("Terminal ROIC above WACC", TERMINAL_ROIC_SPREAD, "0.0%"),
        ("Debt", s.debt / 1e6, "#,##0"), ("Cash and short-term investments", s.cash / 1e6, "#,##0"),
        ("Diluted shares (millions, today's split basis)", ctx["shares"] / 1e6, "#,##0.0"),
        ("Share price (today's split basis)", ctx["price"], "0.00")]
    for i, (name, val, fmt) in enumerate(inputs, 4):
        ws.cell(i, 1, name)
        c = ws.cell(i, 2, float(val)); c.font = BLUE; c.number_format = fmt
    rev0, tax, s2c, k, g, spread, debt, cash, sh, px = [f"$B${i}" for i in range(4, 14)]

    head = 16
    labels = ["Fiscal year ending", "Revenue growth", "Operating margin", "Revenue", "NOPAT",
              "Reinvestment", "Free cash flow", "Share of year ahead", "Discount time (years)",
              "Present value"]
    for i, t in enumerate(labels):
        ws.cell(head + i, 1, t)
    for j in range(YEARS):
        c, p = L(j + 2), L(j + 1)
        prior = rev0 if j == 0 else f"{p}{head+3}"
        cells = [s.years[-1].year + j + 1, float(v.growth[j]), float(v.margin[j]),
                 f"={prior}*(1+{c}{head+1})",
                 f"={c}{head+3}*{c}{head+2}*(1-IF({c}{head+2}>0,{tax},0))",
                 f"=MAX({c}{head+3}-{prior},0)/{s2c}", f"={c}{head+4}-{c}{head+5}",
                 float(v.weight[j]), float(v.time[j]),
                 f"={c}{head+6}*{c}{head+7}/(1+{k})^{c}{head+8}"]
        fmts = ["0", "0.0%", "0.0%", "#,##0", "#,##0", "#,##0", "#,##0", "0.00", "0.00", "#,##0"]
        for i, (x, f) in enumerate(zip(cells, fmts)):
            cell = ws.cell(head + i, j + 2, x); cell.number_format = f
            if i in (1, 2, 7, 8):
                cell.font = BLUE
    a, z = "B", L(YEARS + 1)
    for j in range(1, YEARS + 2):
        ws.cell(head, j).font = BOLD; ws.cell(head, j).fill = HEAD

    r = head + 12
    nop = f"${z}${head+4}"
    ws.cell(r, 1, "Terminal discount time (years)")
    ws.cell(r, 2, float(v.terminal_time)).font = BLUE
    tt = f"$B${r}"
    tv = lambda k, g: f"MAX({nop},0)*(1+{g})*(1-{g}/({k}+{spread}))/({k}-{g})"
    rows = [("Terminal value", f"={tv(k, g)}", "#,##0"),
            ("Present value of terminal value", f"=B{r+1}/(1+{k})^{tt}", "#,##0"),
            ("Enterprise value", f"=SUM({a}{head+9}:{z}{head+9})+B{r+2}", "#,##0"),
            ("Equity value", f"=B{r+3}-{debt}+{cash}", "#,##0"),
            ("Value per share", f"=MAX(B{r+4},0)/{sh}", "0.00"),
            ("Upside to price", f"=B{r+5}/{px}-1", "0.0%"),
            ("Terminal share of enterprise value", f"=B{r+2}/B{r+3}", "0.0%")]
    for i, (n, f, fmt) in enumerate(rows, r + 1):
        ws.cell(i, 1, n); c = ws.cell(i, 2, f); c.number_format = fmt
    for i in (r + 5, r + 6):
        ws.cell(i, 1).font = BOLD; ws.cell(i, 2).font = BOLD

    q = r + 10
    ws.cell(q, 1, "Value per share: WACC down, terminal growth across").font = BOLD
    for j, dg in enumerate((-0.01, -0.005, 0, 0.005, 0.01)):
        ws.cell(q + 1, j + 2, f"={g}+({dg})").number_format = "0.0%"
    f_, w_, t_ = (f"${a}${head+i}:${z}${head+i}" for i in (6, 7, 8))
    for i, dk in enumerate((-0.01, -0.005, 0, 0.005, 0.01)):
        ws.cell(q + 2 + i, 1, f"={k}+({dk})").number_format = "0.0%"
        for j in range(5):
            kk, gg = f"$A{q+2+i}", f"{L(j+2)}${q+1}"
            ws.cell(q + 2 + i, j + 2,
                    f"=MAX(SUMPRODUCT({f_}*{w_}/(1+{kk})^{t_})+{tv(kk, gg)}/(1+{kk})^{tt}"
                    f"-{debt}+{cash},0)/{sh}").number_format = "0.00"
    ws.column_dimensions["A"].width = 46
    for j in range(2, YEARS + 2):
        ws.column_dimensions[L(j)].width = 12
    ws.freeze_panes = "B4"


def _bank_sheet(ws, ticker, ctx, v, case):
    s = ctx["snap"]
    ws["A1"] = f"{ticker} excess-return valuation, {case} base case, as of {s.as_of}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "USD millions except per-share figures. Blue cells are inputs; everything else is a formula."
    inputs = [("Common book equity", s.book[-1] / 1e6, "#,##0"), ("Cost of equity", v.wacc, "0.0%"),
              ("Terminal growth", v.terminal_growth, "0.0%"),
              ("Most a terminal ROE may exceed cost of equity", TERMINAL_ROIC_SPREAD, "0.0%"),
              ("Diluted shares (millions, today's split basis)", ctx["shares"] / 1e6, "#,##0.0"),
              ("Share price (today's split basis)", ctx["price"], "0.00")]
    for i, (name, val, fmt) in enumerate(inputs, 4):
        ws.cell(i, 1, name)
        c = ws.cell(i, 2, float(val)); c.font = BLUE; c.number_format = fmt
    book, ke, g, spread, sh, px = [f"$B${i}" for i in range(4, 10)]
    head = 12
    for i, t in enumerate(["Fiscal year ending", "Book equity growth", "Return on opening equity",
                           "Closing book equity", "Return above cost of equity", "Share of year ahead",
                           "Discount time (years)", "Present value"]):
        ws.cell(head + i, 1, t)
    for j in range(YEARS):
        c = L(j + 2)
        prior = book if j == 0 else f"{L(j+1)}{head+3}"
        cells = [s.years[-1].year + j + 1, float(v.growth[j]), float(v.margin[j]),
                 f"={prior}*(1+{c}{head+1})", f"={prior}*({c}{head+2}-{ke})",
                 float(v.weight[j]), float(v.time[j]),
                 f"={c}{head+4}*{c}{head+5}/(1+{ke})^{c}{head+6}"]
        for i, (x, f) in enumerate(zip(cells, ["0", "0.0%", "0.0%", "#,##0", "#,##0", "0.00", "0.00", "#,##0"])):
            cell = ws.cell(head + i, j + 2, x); cell.number_format = f
            if i in (1, 2, 5, 6):
                cell.font = BLUE
    for j in range(1, YEARS + 2):
        ws.cell(head, j).font = BOLD; ws.cell(head, j).fill = HEAD
    z, r = L(YEARS + 1), head + 10
    ws.cell(r, 1, "Terminal discount time (years)")
    ws.cell(r, 2, float(v.terminal_time)).font = BLUE
    rows = [("Terminal value of excess returns", f"={z}{head+3}*MIN({z}{head+2}-{ke},{spread})/({ke}-{g})", "#,##0"),
            ("Present value of terminal value", f"=B{r+1}/(1+{ke})^B{r}", "#,##0"),
            ("Equity value", f"={book}+SUM(B{head+7}:{z}{head+7})+B{r+2}", "#,##0"),
            ("Value per share", f"=MAX(B{r+3},0)/{sh}", "0.00"),
            ("Upside to price", f"=B{r+4}/{px}-1", "0.0%")]
    for i, (n, f, fmt) in enumerate(rows, r + 1):
        ws.cell(i, 1, n); ws.cell(i, 2, f).number_format = fmt
    for i in (r + 4, r + 5):
        ws.cell(i, 1).font = BOLD; ws.cell(i, 2).font = BOLD
    ws.column_dimensions["A"].width = 46
    for j in range(2, YEARS + 2):
        ws.column_dimensions[L(j)].width = 12
    ws.freeze_panes = "B4"


def write(path, ticker, ctx, vals):
    wb = Workbook()
    wb.remove(wb.active)
    for case, v in vals.items():
        sheet = _bank_sheet if hasattr(ctx["snap"], "book") else _sheet
        sheet(wb.create_sheet(case), ticker, ctx, v, case)
    wb.save(path)
