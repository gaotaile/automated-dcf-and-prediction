"""Small made-up companies with known answers, shared by the tests."""
import math
from datetime import date, timedelta

from autodcf import edgar, market


def fact(end, val, filed, start=None, form="10-K"):
    r = dict(end=end, val=val, filed=filed, form=form)
    if start:
        r["start"] = start
    return r


def company(growth=0.10, margin=0.20, first=2010, last=2020, restate=None):
    def flow(m):
        rows = []
        for i, y in enumerate(range(first, last + 1)):
            v = 1e9 * (1 + growth) ** i * m
            rows.append(fact(f"{y}-12-31", v, f"{y+1}-02-15", f"{y}-01-01"))
            if y == restate:
                rows.append(fact(f"{y}-12-31", v * 2, f"{y+2}-02-15", f"{y}-01-01"))
        return {"units": {"USD": rows}}
    inst = lambda v: {"units": {"USD": [fact(f"{y}-12-31", v, f"{y+1}-02-15") for y in range(first, last + 1)]}}
    sh = {"units": {"shares": [fact(f"{y}-12-31", 1e8, f"{y+1}-02-15", f"{y}-01-01") for y in range(first, last + 1)]}}
    return {"facts": {"us-gaap": {
        "Revenues": flow(1), "OperatingIncomeLoss": flow(margin),
        edgar.PRETAX[0]: flow(margin), "IncomeTaxExpenseBenefit": flow(margin * 0.25),
        "StockholdersEquity": inst(1e9), "LongTermDebtNoncurrent": inst(2e8),
        "CashAndCashEquivalentsAtCarryingValue": inst(1e8), edgar.SHARES_WTD[0]: sh}}}


def series(split=None, rate=0.0002):
    days = [date(2006, 1, 2) + timedelta(days=i) for i in range(7600)]
    p = [20 * math.exp(rate * i) for i in range(len(days))]
    return market.Prices(days, p, p, [split] if split else [])


TREASURY = {date(2006, 1, 1) + timedelta(days=i): 0.03 for i in range(7600)}
