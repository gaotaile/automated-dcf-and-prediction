"""Score every base case each June 30.  Usage: python prediction_models/run_backtest.py"""
import pathlib
import sys
from datetime import date

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dcf_builder"))

import backtest  # noqa: E402
from autodcf import edgar, market  # noqa: E402
from autodcf.companies import COMPANIES  # noqa: E402

FIRST, LAST = 2010, 2025      # structured SEC filings start in 2009


def main():
    out = ROOT / "prediction_models" / "out"
    out.mkdir(exist_ok=True)
    today = date.today()
    dates = [date(y, 6, 30) for y in range(FIRST, LAST + 1)]
    index, treasury = market.load_prices("SPY"), market.load_treasury()
    rows = []
    for ticker, (cik, is_bank) in COMPANIES.items():
        rows += backtest.score(ticker, edgar.load(cik), market.load_prices(ticker), index,
                               treasury, dates, today, is_bank)
    df = pd.DataFrame(rows)
    df.to_csv(out / "backtest_rows.csv", index=False)
    summary = backtest.summarize(df)
    summary.to_csv(out / "backtest_summary.csv", index=False)
    print(summary.round(3).to_string())


if __name__ == "__main__":
    main()
