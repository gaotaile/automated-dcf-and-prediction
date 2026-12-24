"""The DCF: ten years of free cash flow to the firm, then a Gordon terminal value."""
from dataclasses import dataclass

import numpy as np

from .edgar import Snapshot

YEARS = 10
EQUITY_RISK_PREMIUM = 0.05
CREDIT_SPREAD = 0.015
TERMINAL_ROIC_SPREAD = 0.02   # long-run return on new investment above WACC


@dataclass
class Valuation:
    growth: np.ndarray
    margin: np.ndarray
    revenue: np.ndarray
    nopat: np.ndarray
    reinvestment: np.ndarray
    fcf: np.ndarray
    weight: np.ndarray        # share of each forecast year still ahead at as_of
    time: np.ndarray          # discount time of each cash flow, in years
    terminal_time: float
    terminal_growth: float
    terminal_value: float
    wacc: float
    sales_to_capital: float
    enterprise_value: float
    equity_value: float
    per_share: float


def wacc(snap: Snapshot, market_cap: float, beta: float, rf: float) -> float:
    ke = rf + beta * EQUITY_RISK_PREMIUM
    kd = (rf + CREDIT_SPREAD) * (1 - snap.tax_rate)
    w = market_cap / (market_cap + snap.debt)
    return max(w * ke + (1 - w) * kd, rf + 0.02)


def terminal_growth(rf: float) -> float:
    return min(max(rf, 0.01), 0.03)


def sales_to_capital(snap: Snapshot) -> float:
    invested = snap.debt + snap.equity - snap.cash
    if invested <= 0:
        return 5.0
    return float(np.clip(snap.revenue[-1] / invested, 0.5, 5.0))


def value(snap: Snapshot, growth, margin, discount: float, rf: float, shares: float) -> Valuation:
    growth, margin = np.asarray(growth, float), np.asarray(margin, float)
    revenue = snap.revenue[-1] * np.cumprod(1 + growth)
    prior = np.concatenate([[snap.revenue[-1]], revenue[:-1]])
    ebit = revenue * margin
    nopat = np.where(ebit > 0, ebit * (1 - snap.tax_rate), ebit)
    s2c = sales_to_capital(snap)
    reinvestment = np.maximum(revenue - prior, 0) / s2c
    fcf = nopat - reinvestment

    # The last fiscal year ended before as_of, so part of year 1 has already happened.
    elapsed = min((snap.as_of - snap.years[-1]).days / 365.25, 1.99)
    ends = np.arange(1, YEARS + 1) - elapsed
    weight = np.clip(ends, 0, 1)
    time = np.maximum(ends - weight / 2, 0)

    g = terminal_growth(rf)
    last = max(nopat[-1], 0) * (1 + g)
    tv = last * (1 - g / (discount + TERMINAL_ROIC_SPREAD)) / (discount - g)
    # Mid-year convention applies to the terminal cash flows too.
    t_term = ends[-1] - 0.5
    ev = float((fcf * weight / (1 + discount) ** time).sum() + tv / (1 + discount) ** t_term)
    equity = ev - snap.debt + snap.cash
    return Valuation(growth, margin, revenue, nopat, reinvestment, fcf, weight, time, t_term, g,
                     tv, discount, s2c, ev, equity, max(equity, 0) / shares)
