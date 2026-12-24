"""Prices, splits and Treasury yields."""
import bisect
import csv
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

import numpy as np

from . import net


@dataclass
class Prices:
    dates: list
    close: list      # split-adjusted to today
    adj: list        # split- and dividend-adjusted, for total returns
    splits: list     # (date, ratio)

    def at(self, d: date, series="close", max_stale=10):
        i = bisect.bisect_right(self.dates, d) - 1
        if i < 0 or (d - self.dates[i]).days > max_stale:
            return None
        return getattr(self, series)[i]

    def split_factor(self, after: date) -> float:
        """Shares today per share held on `after`."""
        return float(np.prod([r for d, r in self.splits if d > after] or [1.0]))

    def total_return(self, start: date, end: date):
        a, b = self.at(start, "adj"), self.at(end, "adj")
        return None if a is None or b is None else b / a - 1


def load_prices(ticker: str) -> Prices:
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
           "?period1=1136073600&period2=1798070400&interval=1d&events=div%2Csplit")
    return parse_yahoo(json.loads(net.get(url)))


def parse_yahoo(doc) -> Prices:
    res = doc["chart"]["result"][0]
    day = lambda ts: datetime.fromtimestamp(ts, timezone.utc).date()
    rows = [(day(t), c, a) for t, c, a in zip(
        res["timestamp"], res["indicators"]["quote"][0]["close"],
        res["indicators"]["adjclose"][0]["adjclose"]) if c and a]
    splits = [(day(s["date"]), s["numerator"] / s["denominator"])
              for s in res.get("events", {}).get("splits", {}).values()]
    return Prices([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows], sorted(splits))


def load_treasury() -> dict:
    text = net.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10").decode()
    return {date.fromisoformat(r[0]): float(r[1]) / 100
            for r in list(csv.reader(io.StringIO(text)))[1:] if r[1] not in ("", ".")}


def rate_at(series: dict, d: date) -> float:
    for k in range(15):
        if d - timedelta(days=k) in series:
            return series[d - timedelta(days=k)]
    raise KeyError(f"no Treasury yield near {d}")


def beta(stock: Prices, index: Prices, as_of: date, years=5) -> float:
    """Monthly beta over the years before as_of, shrunk a third of the way to 1."""
    ends = [as_of - timedelta(days=round(30.4375 * k)) for k in range(12 * years, -1, -1)]
    pairs = [(stock.at(d, "adj"), index.at(d, "adj")) for d in ends]
    pairs = [p for p in pairs if None not in p]
    if len(pairs) < 25:
        return 1.0
    r = np.diff(np.log(np.array(pairs)), axis=0)
    raw = np.cov(r[:, 0], r[:, 1])[0, 1] / np.var(r[:, 1], ddof=1)
    return float(np.clip(raw * 2 / 3 + 1 / 3, 0.5, 2.0))
