"""Excess-return model for banks.

Debt is a bank's raw material, so free cash flow to the firm has no useful meaning.
Value here is common book equity plus the present value of returns above the cost of equity.
The base cases mirror the ones for operating companies, with book equity in place of
revenue and return on equity in place of operating margin.
"""
from dataclasses import dataclass
from datetime import date

import numpy as np

from . import edgar
from .basecases import _cagr, _clip, _fade
from .model import EQUITY_RISK_PREMIUM, TERMINAL_ROIC_SPREAD, YEARS, terminal_growth

INCOME = ["NetIncomeLossAvailableToCommonStockholdersBasic", "NetIncomeLoss"]


@dataclass
class BankSnapshot:
    as_of: date
    years: list
    book: list        # common equity at each fiscal year end
    income: list      # net income to common
    roe: list         # income over opening book equity, one fewer than years
    shares: float
    shares_filed: date


@dataclass
class BankValuation:
    growth: np.ndarray
    margin: np.ndarray       # return on opening equity
    revenue: np.ndarray      # closing book equity
    opening: np.ndarray
    excess: np.ndarray
    weight: np.ndarray
    time: np.ndarray
    terminal_time: float
    terminal_growth: float
    terminal_value: float
    wacc: float              # cost of equity
    per_share: float


def _instants(facts, tag, as_of):
    out = {}
    for r in edgar._rows(facts, tag, "USD", as_of):
        end = date.fromisoformat(r["end"])
        if end not in out or r["filed"] >= out[end][0]:
            out[end] = (r["filed"], r["val"])
    return {k: v for k, (_, v) in out.items()}


def history(facts, as_of):
    """(net income, common book equity) by fiscal year end, as known at as_of."""
    income = edgar.annual(facts, INCOME, as_of)
    equity = _instants(facts, "StockholdersEquity", as_of)
    preferred = _instants(facts, "PreferredStockValue", as_of)
    return income, {y: equity[y] - preferred.get(y, 0) for y in income if y in equity}


def snapshot(facts, as_of):
    income, book = history(facts, as_of)
    years = sorted(y for y in book if book[y] > 0)
    shares, filed = edgar._shares(facts, as_of)
    if len(years) < 3 or (as_of - years[-1]).days > 550 or not shares:
        return None
    b, n = [book[y] for y in years], [income[y] for y in years]
    return BankSnapshot(as_of, years, b, n, [n[i] / b[i - 1] for i in range(1, len(b))], shares, filed)


def _hold_fade(g, gt):
    return np.concatenate([np.full(5, g), np.linspace(g, gt, 6)[1:]])


def cases(s, rf):
    gt, roe = terminal_growth(rf), np.array(s.roe)
    g1, g3 = _clip(_cagr(s.book, 1)), _clip(_cagr(s.book, 3))
    return {
        "momentum": (_hold_fade(g1, gt), np.full(YEARS, roe[-1])),
        "trend": (_hold_fade(g3, gt), np.full(YEARS, roe[-3:].mean())),
        "fade": (_fade(g3, gt), _fade(roe[-1], roe[-5:].mean())),
        "steady": (np.full(YEARS, gt), np.full(YEARS, roe[-1])),
    }


def cost_of_equity(beta, rf):
    return rf + beta * EQUITY_RISK_PREMIUM


def value(s, growth, roe, ke, rf, shares):
    growth, roe = np.asarray(growth, float), np.asarray(roe, float)
    book = s.book[-1] * np.cumprod(1 + growth)
    opening = np.concatenate([[s.book[-1]], book[:-1]])
    excess = opening * (roe - ke)
    elapsed = min((s.as_of - s.years[-1]).days / 365.25, 1.99)
    ends = np.arange(1, YEARS + 1) - elapsed
    weight = np.clip(ends, 0, 1)
    time = np.maximum(ends - weight / 2, 0)
    g = terminal_growth(rf)
    # Competition caps the long-run return at the same spread used for operating companies.
    tv = book[-1] * min(roe[-1] - ke, TERMINAL_ROIC_SPREAD) / (ke - g)
    t_term = ends[-1] - 0.5
    total = s.book[-1] + (excess * weight / (1 + ke) ** time).sum() + tv / (1 + ke) ** t_term
    return BankValuation(growth, roe, book, opening, excess, weight, time, t_term, g, tv, ke,
                         max(float(total), 0) / shares)


def market_implied(s, rf, ke, shares, price):
    """The constant ROE, with book growth on the fade path, that justifies the price."""
    growth = _fade(_clip(_cagr(s.book, 3)), terminal_growth(rf))
    f = lambda r: value(s, growth, np.full(YEARS, r), ke, rf, shares).per_share - price
    lo, hi = -0.10, 0.80
    if f(lo) > 0 or f(hi) < 0:
        return None
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return growth, np.full(YEARS, (lo + hi) / 2)
