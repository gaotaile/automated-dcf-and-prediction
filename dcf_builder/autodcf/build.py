"""Build every base case for one company at one date."""
from datetime import date

from . import bank, edgar, market
from .basecases import CASES, market_implied
from .model import value, wacc


def build(facts, prices, index, treasury, as_of: date, is_bank=False):
    """(context, {case: Valuation}) at as_of, or None when the data was not there yet."""
    snap = (bank if is_bank else edgar).snapshot(facts, as_of)
    price = prices.at(as_of) if prices else None
    if snap is None or price is None:
        return None
    rf = market.rate_at(treasury, as_of)
    # Prices are in today's shares, so the filed count is moved to today's shares as well.
    shares = snap.shares * prices.split_factor(snap.shares_filed)
    b = market.beta(prices, index, as_of)
    if is_bank:
        k = bank.cost_of_equity(b, rf)
        run = lambda c: bank.value(snap, *c, k, rf, shares)
        cases = bank.cases(snap, rf)
        implied = bank.market_implied(snap, rf, k, shares, price)
    else:
        k = wacc(snap, shares * price, b, rf)
        run = lambda c: value(snap, *c, k, rf, shares)
        cases = {name: case(snap, rf) for name, case in CASES.items()}
        implied = market_implied(snap, rf, k, shares, price)
    if implied:
        cases["market_implied"] = implied
    ctx = dict(snap=snap, price=price, rf=rf, beta=b, wacc=k, shares=shares, run=run)
    return ctx, {name: run(c) for name, c in cases.items()}
