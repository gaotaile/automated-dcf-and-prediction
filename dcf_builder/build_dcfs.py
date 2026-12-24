"""Build DCF workbooks.

    python dcf_builder/build_dcfs.py AAPL JPM --as-of 2015-06-30

With no tickers it builds every company; with no date it uses today.
"""
import argparse
import pathlib
from datetime import date

from autodcf import edgar, market, workbook
from autodcf.build import build
from autodcf.companies import COMPANIES

DCFS = pathlib.Path(__file__).resolve().parents[1] / "dcfs"


def main():
    p = argparse.ArgumentParser(description="Build DCF workbooks.")
    p.add_argument("tickers", nargs="*", default=[], metavar="TICKER")
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    p.add_argument("--out", type=pathlib.Path, default=DCFS)
    a = p.parse_args()
    unknown = set(a.tickers) - set(COMPANIES)
    if unknown:
        p.error(f"add {', '.join(sorted(unknown))} to autodcf/companies.py first")
    index, treasury = market.load_prices("SPY"), market.load_treasury()
    for ticker in a.tickers or COMPANIES:
        cik, is_bank = COMPANIES[ticker]
        built = build(edgar.load(cik), market.load_prices(ticker), index, treasury, a.as_of, is_bank)
        if built is None:
            print(f"{ticker}: not enough data on file at {a.as_of}")
            continue
        folder = a.out / ticker
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{ticker}_{a.as_of}.xlsx"
        workbook.write(path, ticker, *built)
        print(f"{ticker}: wrote {path}")


if __name__ == "__main__":
    main()
