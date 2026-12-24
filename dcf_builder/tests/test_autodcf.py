"""Checks on small made-up companies with known answers. No market data is used here."""
from datetime import date

import numpy as np
import pytest

from autodcf import edgar, market, model
from autodcf.build import build
from made_up import TREASURY, company, series


def test_no_lookahead():
    f = company()
    s = edgar.snapshot(f, date(2015, 1, 31))
    assert s.years[-1] == date(2013, 12, 31)      # FY2014 was not filed yet
    assert edgar.snapshot(f, date(2015, 2, 15)).years[-1] == date(2014, 12, 31)


def test_later_restatement_is_invisible():
    f = company(restate=2013)
    before = edgar.snapshot(f, date(2014, 6, 30)).revenue[-1]
    after = edgar.snapshot(f, date(2015, 6, 30)).revenue[-2]
    assert after == pytest.approx(2 * before)


def test_deleting_the_future_changes_nothing():
    a = build(company(last=2020), series(), series(), TREASURY, date(2015, 6, 30))[1]
    b = build(company(last=2014), series(), series(), TREASURY, date(2015, 6, 30))[1]
    assert {k: v.per_share for k, v in a.items()} == {k: v.per_share for k, v in b.items()}


def test_steady_company_matches_perpetuity():
    """At ROIC = WACC in every year, value is NOPAT / WACC whatever the growth."""
    s = edgar.snapshot(company(growth=0.0), date(2015, 12, 31))
    s.years[-1] = s.as_of
    s.debt = s.cash = 0
    k = 0.08
    model_spread, model.TERMINAL_ROIC_SPREAD = model.TERMINAL_ROIC_SPREAD, 0.0
    try:
        v = model.value(s, np.zeros(10), np.full(10, .2), k, 0.01, 1e8)
    finally:
        model.TERMINAL_ROIC_SPREAD = model_spread
    nopat = 1e9 * .2 * .75
    # terminal NOPAT steps up by (1+g) once, so rebuild that exactly
    ann = sum(nopat / (1 + k) ** (i - .5) for i in range(1, 11))
    tv = nopat * 1.01 * (1 - .01 / k) / (k - .01) / (1 + k) ** 9.5
    assert v.enterprise_value == pytest.approx(ann + tv)
    assert tv * (1 + k) ** 9.5 == pytest.approx(nopat * 1.01 / k)


def test_market_implied_recovers_price():
    ctx, vals = build(company(), series(), series(), TREASURY, date(2015, 6, 30))
    assert vals["market_implied"].per_share == pytest.approx(ctx["price"], rel=1e-6)


def test_split_does_not_change_upside():
    """A later 4:1 split divides past prices by 4; upside must not move."""
    d = date(2015, 6, 30)
    plain = series()
    split = market.Prices(plain.dates, [c / 4 for c in plain.close], [c / 4 for c in plain.adj],
                          [(date(2018, 1, 5), 4.0)])
    up = lambda p: {k: v.per_share / c["price"] for c, vs in [build(company(), p, series(), TREASURY, d)]
                    for k, v in vs.items()}
    a, b = up(plain), up(split)
    assert all(a[k] == pytest.approx(b[k]) for k in a)


def test_beta_of_index_is_one():
    rng = np.random.default_rng(0)
    base = series()
    p = list(20 * np.exp(np.cumsum(rng.normal(0, .01, len(base.dates)))))
    x = market.Prices(base.dates, p, p, [])
    assert market.beta(x, x, date(2015, 6, 30)) == pytest.approx(1)


def test_workbook_agrees_with_python(tmp_path):
    import shutil, subprocess
    from openpyxl import load_workbook
    from autodcf import workbook
    if not shutil.which("soffice"):
        pytest.skip("LibreOffice is needed to recalculate the workbook")
    ctx, vals = build(company(), series(), series(), TREASURY, date(2015, 6, 30))
    workbook.write(tmp_path / "a.xlsx", "X", ctx, vals)
    subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", tmp_path / "o",
                    tmp_path / "a.xlsx"], check=True, capture_output=True)
    wb = load_workbook(tmp_path / "o" / "a.xlsx", data_only=True)
    for case, v in vals.items():
        ws = wb[case]
        got = {ws.cell(i, 1).value: ws.cell(i, 2).value for i in range(1, 40)}
        assert got["Value per share"] == pytest.approx(v.per_share)
        assert ws["D42"].value == pytest.approx(v.per_share)   # centre of the sensitivity grid
        assert not any(isinstance(c.value, str) and c.value.startswith("#") for r in ws for c in r)


def test_bank_earning_its_cost_of_equity_is_worth_book():
    from autodcf import bank
    s = bank.BankSnapshot(date(2015, 12, 31), [date(2015, 12, 31)], [1e9], [1e8], [0.1], 1e8, date(2015, 12, 31))
    v = bank.value(s, np.full(10, .05), np.full(10, .10), .10, .03, 1e8)
    assert v.per_share == pytest.approx(10)
    g, r = bank.market_implied(bank.BankSnapshot(date(2015, 12, 31), [date(2014, 12, 31), date(2015, 12, 31)],
                               [.95e9, 1e9], [1e8, 1e8], [0.1], 1e8, date(2015, 12, 31)), .03, .10, 1e8, 14.0)
    assert r[0] > .10
