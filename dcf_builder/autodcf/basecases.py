"""Competing ways to set the base case. Each sees only the point-in-time snapshot."""
import numpy as np

from .model import YEARS, terminal_growth, value


def _cagr(rev, n):
    n = min(n, len(rev) - 1)
    return (rev[-1] / rev[-1 - n]) ** (1 / n) - 1


def _margins(snap):
    return np.array(snap.ebit) / np.array(snap.revenue)


def _clip(g):
    return float(np.clip(g, -0.15, 0.40))


def _fade(start, end):
    return np.linspace(start, end, YEARS)


def momentum(snap, rf):
    """Last year's growth holds for five years, then fades. Last year's margin holds."""
    g, gt = _clip(_cagr(snap.revenue, 1)), terminal_growth(rf)
    return (np.concatenate([np.full(5, g), np.linspace(g, gt, 6)[1:]]),
            np.full(YEARS, _margins(snap)[-1]))


def trend(snap, rf):
    """Three-year growth holds for five years, then fades. Three-year average margin."""
    g, gt = _clip(_cagr(snap.revenue, 3)), terminal_growth(rf)
    return (np.concatenate([np.full(5, g), np.linspace(g, gt, 6)[1:]]),
            np.full(YEARS, _margins(snap)[-3:].mean()))


def fade(snap, rf):
    """Three-year growth starts fading at once. Margin drifts to its five-year average."""
    m = _margins(snap)
    g, gt = _clip(_cagr(snap.revenue, 3)), terminal_growth(rf)
    return _fade(g, gt), _fade(m[-1], m[-5:].mean())


def steady(snap, rf):
    """The company grows only as fast as the long-run economy. Last margin holds."""
    return np.full(YEARS, terminal_growth(rf)), np.full(YEARS, _margins(snap)[-1])


def market_implied(snap, rf, discount, shares, price):
    """The starting growth rate, fading over ten years, that justifies the market price.

    Returns None when no rate from -30% to +80% does.
    """
    gt, m = terminal_growth(rf), _margins(snap)
    margin = _fade(m[-1], m[-5:].mean())
    f = lambda g: value(snap, _fade(g, gt), margin, discount, rf, shares).per_share - price
    lo, hi = -0.30, 0.80
    if f(lo) > 0 or f(hi) < 0:
        return None
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
    return _fade((lo + hi) / 2, gt), margin


CASES = {"momentum": momentum, "trend": trend, "fade": fade, "steady": steady}
