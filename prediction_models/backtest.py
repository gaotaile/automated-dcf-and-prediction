"""Build DCFs at past dates and score them against what happened next."""
from datetime import date

import numpy as np
import pandas as pd

from autodcf import bank, edgar
from autodcf.build import build
from autodcf.model import YEARS

HORIZONS = (1, 3, 5)


def _add_years(d: date, n: int) -> date:
    return date(d.year + n, d.month, min(d.day, 28) if d.month == 2 else d.day)


def actuals(facts, today: date, is_bank=False) -> dict:
    """{fiscal year end: (size, profitability)} as FIRST reported, to score forecasts.

    Size is revenue and profitability is operating margin. For a bank they are common book
    equity and return on opening book equity.
    """
    size, profit = {}, {}
    filed = sorted({r["filed"] for t in (["StockholdersEquity"] if is_bank else edgar.REVENUE)
                    for r in edgar._rows(facts, t, "USD", today)
                    if r["form"].startswith(("10-K", "20-F"))})
    for f in map(date.fromisoformat, filed):
        if is_bank:
            p, s = bank.history(facts, f)
        else:
            s, p = edgar.revenue(facts, f), edgar.operating_income(facts, f)
        for y, v in s.items():
            size.setdefault(y, v)
        for y, v in p.items():
            profit.setdefault(y, v)
    base = (lambda y: _near(size, _add_years(y, -1))) if is_bank else (lambda y: size[y])
    return {y: (size[y], profit[y] / base(y) if y in profit and base(y) else None) for y in size}


def _near(by_date, target):
    """Value for the fiscal year end within 15 days of target; year ends move a little."""
    return next((v for y, v in by_date.items() if abs((y - target).days) <= 15), None)


def hindsight(ctx, act):
    """The same model fed what really happened, once ten later years are on file.

    It separates bad forecasts from an odd market price, because nothing but the
    forecast differs from the base cases.
    """
    snap = ctx["snap"]
    path = [_near(act, _add_years(snap.years[-1], h)) for h in range(1, YEARS + 1)]
    if any(p is None or p[0] <= 0 or p[1] is None for p in path):
        return None
    size = np.array([(snap.book if hasattr(snap, "book") else snap.revenue)[-1]] + [p[0] for p in path])
    return ctx["run"]((size[1:] / size[:-1] - 1, np.array([p[1] for p in path])))


def score(ticker, facts, prices, index, treasury, dates, today, is_bank=False) -> list[dict]:
    act = actuals(facts, today, is_bank)
    rows = []
    for as_of in dates:
        built = build(facts, prices, index, treasury, as_of, is_bank)
        if built is None:
            continue
        ctx, vals = built
        snap = ctx["snap"]
        known = hindsight(ctx, act)
        for case, v in vals.items():
            row = dict(ticker=ticker, as_of=as_of, case=case, price=ctx["price"],
                       value=v.per_share, upside=v.per_share / ctx["price"] - 1,
                       hindsight_value=known.per_share if known else np.nan,
                       discount_rate=v.wacc, rf=ctx["rf"], beta=ctx["beta"],
                       growth_y1=v.growth[0], margin_y1=v.margin[0])
            for h in HORIZONS:
                hit = _near(act, _add_years(snap.years[-1], h))
                if hit and hit[0] > 0:
                    row[f"rev_err_{h}y"] = float(np.log(v.revenue[h - 1] / hit[0]))
                    if hit[1] is not None:
                        row[f"margin_err_{h}y"] = float(v.margin[h - 1] - hit[1])
                end = _add_years(as_of, h)
                if end <= today:
                    r, m = prices.total_return(as_of, end), index.total_return(as_of, end)
                    if r is not None and m is not None:
                        row[f"excess_{h}y"] = r - m
            rows.append(row)
    return rows


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    """One row per base case and horizon. Errors are medians across stock-years.

    `direction_right` is how often calling a stock cheap or dear matched whether it then
    beat or trailed the index. With few stocks and overlapping windows it is weak evidence.
    """
    out = []
    for case, g in df.groupby("case", sort=False):
        for h in HORIZONS:
            e, m = g[f"rev_err_{h}y"].dropna(), g[f"margin_err_{h}y"].dropna()
            row = dict(case=case, horizon=h, forecasts=len(e),
                       rev_abs_err=e.abs().median(), rev_bias=e.median(),
                       margin_abs_err=m.abs().median(), margin_bias=m.median())
            r = g[["upside", f"excess_{h}y"]].dropna()
            if case != "market_implied" and len(r):   # its upside is zero by construction
                x = r[f"excess_{h}y"]
                row |= dict(calls=len(r), called_cheap=(r.upside > 0).mean(),
                            direction_right=((r.upside > 0) == (x > 0)).mean(),
                            excess_if_cheap=x[r.upside > 0].mean(),
                            excess_if_dear=x[r.upside <= 0].mean())
            out.append(row)
    return pd.DataFrame(out)
