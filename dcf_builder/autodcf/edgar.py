"""Point-in-time fundamentals from SEC company facts.

Every fact carries the date it was filed. `snapshot(facts, as_of)` uses only facts
filed on or before `as_of`, so later restatements and later years cannot leak in.
"""
import json
from dataclasses import dataclass, field
from datetime import date

from . import net

REVENUE = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
           "SalesRevenueGoodsNet"]
NET_REVENUE = ["RevenueFromContractWithCustomerExcludingAssessedTax"]
# Some companies report sales before excise taxes they only collect. Netting these off keeps
# revenue on one definition when the reporting rules changed in 2018.
EXCISE = ["ExciseAndSalesTaxes"]
EBIT = ["OperatingIncomeLoss"]
PRETAX = ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"]
INTEREST = ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"]
TAX = ["IncomeTaxExpenseBenefit"]
CFO = ["NetCashProvidedByUsedInOperatingActivities",
       "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"]
CAPEX = ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"]
CASH = ["CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"]
ST_INVEST = ["ShortTermInvestments", "MarketableSecuritiesCurrent",
             "AvailableForSaleSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"]
LT_INVEST = ["MarketableSecuritiesNoncurrent", "AvailableForSaleSecuritiesNoncurrent"]
LT_DEBT_NC = ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"]
LT_DEBT_C = ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"]
DEBT_CURRENT = ["DebtCurrent"]   # already includes short-term borrowings
LT_DEBT = ["LongTermDebt"]
ST_DEBT = ["ShortTermBorrowings", "CommercialPaper"]
EQUITY = ["StockholdersEquity",
          "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]
SHARES_WTD = ["WeightedAverageNumberOfDilutedSharesOutstanding",
              "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"]


@dataclass
class Snapshot:
    as_of: date
    years: list            # fiscal year-end dates, oldest first
    revenue: list
    ebit: list
    tax_rate: float
    cash: float
    debt: float
    equity: float
    shares: float
    shares_filed: date     # needed to adjust the count for later splits
    fcf: list = field(default_factory=list)   # reported CFO less capex, None when missing


def load(cik: int) -> dict:
    return json.loads(net.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"))


def _rows(facts, tag, unit, as_of, ns="us-gaap"):
    rows = facts.get("facts", {}).get(ns, {}).get(tag, {}).get("units", {}).get(unit, [])
    return [r for r in rows if date.fromisoformat(r["filed"]) <= as_of]


def annual(facts, tags, as_of, combine="first", unit="USD") -> dict:
    """{fiscal year end: value} using, for each year, the newest filing known at as_of.

    combine="first" takes the first tag that has the year; "max" takes the largest,
    which picks total revenue over one of its components.
    """
    out = {}
    for tag in tags:
        best = {}
        for r in _rows(facts, tag, unit, as_of):
            if "start" not in r or not r["form"].startswith(("10-K", "20-F", "40-F")):
                continue
            end = date.fromisoformat(r["end"])
            if 350 <= (end - date.fromisoformat(r["start"])).days <= 380:
                if end not in best or r["filed"] >= best[end][0]:
                    best[end] = (r["filed"], r["val"])
        for end, (_, v) in best.items():
            if end not in out:
                out[end] = v
            elif combine == "max":
                out[end] = max(out[end], v)
    return dict(sorted(out.items()))


def revenue(facts, as_of) -> dict:
    gross, net_only = annual(facts, REVENUE, as_of, "max"), annual(facts, NET_REVENUE, as_of)
    excise = annual(facts, EXCISE, as_of)
    return {y: v - excise.get(y, 0) if y in excise and net_only.get(y) != v else v
            for y, v in gross.items()}


def operating_income(facts, as_of) -> dict:
    """Reported operating income, else pre-tax income plus interest."""
    out = annual(facts, EBIT, as_of)
    interest = annual(facts, INTEREST, as_of)
    for y, p in annual(facts, PRETAX, as_of).items():
        out.setdefault(y, p + interest.get(y, 0))
    return out


def balance(facts, tags, as_of, on=None):
    """(date, value) of the newest balance known at as_of, or the one dated `on`."""
    for tag in tags:
        rows = [r for r in _rows(facts, tag, "USD", as_of) if on is None or r["end"] == on]
        if rows:
            r = max(rows, key=lambda r: (r["end"], r["filed"]))
            return r["end"], r["val"]
    return None, None


def _shares(facts, as_of):
    # Weighted diluted shares cover all share classes; the cover-page count does not.
    for ns, tags in (("us-gaap", SHARES_WTD), ("dei", ["EntityCommonStockSharesOutstanding"])):
        for tag in tags:
            rows = [r for r in _rows(facts, tag, "shares", as_of, ns)
                    if r["val"] > 0 and (as_of - date.fromisoformat(r["end"])).days <= 400]
            if rows:
                r = max(rows, key=lambda r: (r["end"], r["filed"], r.get("start", "")))
                return r["val"], date.fromisoformat(r["filed"])
    return None, None


def snapshot(facts, as_of: date, min_years: int = 3) -> Snapshot | None:
    """Everything the DCF needs, or None when too little was filed by as_of."""
    rev, ebit = revenue(facts, as_of), operating_income(facts, as_of)
    pretax = annual(facts, PRETAX, as_of)
    years = [y for y in rev if y in ebit and rev[y] > 0]
    if len(years) < min_years or (as_of - years[-1]).days > 550:
        return None
    # Keep only the unbroken run of fiscal years that ends with the latest.
    run = [years[-1]]
    for y in reversed(years[:-1]):
        if not 350 <= (run[0] - y).days <= 380:
            break
        run.insert(0, y)
    if len(run) < min_years:
        return None

    tax = annual(facts, TAX, as_of)
    recent = [y for y in run[-3:] if y in tax and pretax.get(y, 0) > 0]
    rate = (sum(tax[y] for y in recent) / sum(pretax[y] for y in recent)) if recent else 0.21
    cfo, capex = annual(facts, CFO, as_of), annual(facts, CAPEX, as_of)
    shares, filed = _shares(facts, as_of)
    sheet, equity = balance(facts, EQUITY, as_of)
    if not shares or equity is None:
        return None
    # Read cash and debt off one balance sheet, so old notes are never mixed with new totals.
    item = lambda tags: balance(facts, tags, as_of, sheet)[1]
    current = item(DEBT_CURRENT)
    if current is None:
        current = (item(LT_DEBT_C) or 0) + (item(ST_DEBT) or 0)
    noncurrent = item(LT_DEBT_NC)
    if noncurrent is not None:
        debt = noncurrent + current
    else:
        debt = (item(LT_DEBT) or 0) + (item(ST_DEBT) or 0)
    cash = sum(item(tags) or 0 for tags in (CASH, ST_INVEST, LT_INVEST))
    return Snapshot(
        as_of=as_of, years=run, revenue=[rev[y] for y in run], ebit=[ebit[y] for y in run],
        tax_rate=min(max(rate, 0.10), 0.40),
        cash=cash, debt=debt, equity=equity, shares=shares, shares_filed=filed,
        fcf=[cfo[y] - capex.get(y, 0) if y in cfo else None for y in run])
