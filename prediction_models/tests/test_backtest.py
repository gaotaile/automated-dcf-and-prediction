"""Checks on made-up companies. No market data is used here."""
import math
from datetime import date

import pytest

import backtest
from autodcf import edgar
from made_up import TREASURY, company, series


def test_actuals_are_first_reported():
    f = company(restate=2013)
    before = edgar.snapshot(f, date(2014, 6, 30)).revenue[-1]
    assert backtest.actuals(f, date(2021, 6, 30))[date(2013, 12, 31)][0] == pytest.approx(before)


def test_perfect_forecast_scores_zero():
    rows = backtest.score("X", company(), series(), series(), TREASURY, [date(2014, 6, 30)], date(2021, 6, 30))
    m = next(r for r in rows if r["case"] == "momentum")
    for h in (1, 3, 5):
        assert m[f"rev_err_{h}y"] == pytest.approx(0, abs=1e-9)
        assert m[f"margin_err_{h}y"] == pytest.approx(0, abs=1e-9)
        assert m[f"excess_{h}y"] == pytest.approx(0)
    s = next(r for r in rows if r["case"] == "steady")
    assert s["rev_err_3y"] == pytest.approx(3 * math.log(1.03 / 1.10))
