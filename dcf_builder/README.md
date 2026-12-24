# DCF builder

Builds a DCF for a company as of any date from mid-2010 on, using only what it had filed by then,
and writes an Excel workbook with live formulas and one sheet per base case.

```
pip install -r requirements.txt
python dcf_builder/build_dcfs.py AAPL --as-of 2015-06-30
python -m pytest dcf_builder/tests
```

Workbooks go to `dcfs/`. The assumptions are under review and may change.

| File in `autodcf/` | Does |
| --- | --- |
| `edgar.py` | Reads filings from the SEC, keeping only those filed by the valuation date |
| `market.py` | Prices, splits, beta and Treasury yields |
| `basecases.py` | The base cases: momentum, trend, fade, steady, and the market-implied growth |
| `model.py` | Free cash flow model |
| `bank.py` | Excess-return model for banks |
| `build.py` | Runs every base case for one company and date |
| `workbook.py` | Writes the Excel file |

Data is downloaded when the script runs and cached in `~/.cache/autodcf`; none is stored in this
repository. The SEC asks automated clients to identify themselves: set `AUTODCF_USER_AGENT`.
Sources: SEC company facts, Yahoo Finance, FRED (series DGS10).
