"""Canada vs U.S. comparison: cycle peaks and the 'Canada today vs U.S. at peak' table."""
import numpy as np
import pandas as pd

# default search windows for the national real house price peak (verified from data each run)
PEAK_WINDOWS = {"US": ("2004-01-01", "2008-12-31"), "CA": ("2019-01-01", "2024-12-31")}


def find_peak(s, country):
    a, b = PEAK_WINDOWS[country]
    w = s.loc[a:b].dropna()
    if w.empty:
        return None
    return w.idxmax()


# (label, CA key, US key, risk direction, comparable?, note)
TABLE = [
    ("Real house price, % from peak", "ca_real_dd", "us_real_dd", "safe", "yes",
     "BIS real residential property prices for both countries."),
    ("Real house prices, y/y %", "ca_real_yoy", "us_real_yoy", "safe", "yes", "BIS real prices."),
    ("Price-to-income index (own long-run avg = 100)", "ca_ptoi", "us_ptoi", "risk", "partly",
     "Each country's ratio is normalised to its own history; income definitions differ (StatCan household DI vs BEA DPI)."),
    ("Price-to-rent index (own long-run avg = 100)", "ca_ptr", "us_ptr", "risk", "partly",
     "CPI rent definitions differ between countries."),
    ("Household credit, % of GDP (BIS)", "ca_hh_credit_gdp", "us_hh_credit_gdp", "risk", "yes",
     "BIS total credit statistics, harmonised."),
    ("Mortgage debt service ratio, % of income", "ca_mdsr", "us_mdsr", "risk", "no",
     "StatCan includes principal and interest on all mortgages; Fed MDSP uses a different income base and estimation. Compare trends, not levels."),
    ("Unemployment rate, %", "ca_unrate", "us_unrate", "risk", "no",
     "Canadian LFS rate runs roughly 1 pp above a U.S.-concept rate because of definitional differences."),
    ("Unemployment momentum gap, pp", "ca_sahm", "us_sahm", "risk", "yes", "Same calculation on each country's rate."),
    ("Policy rate, %", "ca_policy", "us_policy", None, "yes", "BoC target overnight rate vs effective fed funds."),
    ("Real policy rate, %", "ca_real_policy", "us_real_policy", "risk", "yes", "Policy rate minus headline CPI y/y."),
    ("Real GDP growth, y/y %", "ca_gdp_yoy", "us_gdp_yoy", "safe", "yes", ""),
    ("Residential investment growth, y/y %", "ca_resinv_yoy", "us_resinv_yoy", "safe", "partly",
     "Canada real (chained) vs U.S. nominal PRFI."),
    ("Mortgage arrears / delinquency rate, %", "ca_mort_arrears", "us_delinq", "risk", "no",
     "Canada: TransUnion mortgages in arrears (BoC FVI, since 2015). U.S.: 30+ day delinquency at commercial banks. Different definitions."),
]


def value_at(s, date):
    """Latest observation at or before date."""
    if s is None or date is None:
        return None, None
    x = s.dropna().loc[:date]
    if x.empty:
        return None, None
    return float(x.iloc[-1]), x.index[-1].strftime("%Y-%m-%d")


def assess(ca, us, direction, comparable):
    if ca is None or us is None:
        return "insufficient data"
    if comparable == "no":
        return "not directly comparable"
    if direction is None:
        return "context only"
    scale = max(abs(us), 1.0)
    diff = (ca - us) / scale
    if abs(diff) <= 0.10:
        return "similar"
    worse = diff > 0 if direction == "risk" else diff < 0
    return "more vulnerable" if worse else "less vulnerable"


def build_table(all_series):
    us_ref = all_series.get("us_bis_real")
    ca_ref = all_series.get("ca_bis_real")
    us_peak = find_peak(us_ref, "US") if us_ref is not None else None
    ca_peak = find_peak(ca_ref, "CA") if ca_ref is not None else None
    stage = None
    if ca_peak is not None and ca_ref is not None:
        last = ca_ref.dropna().index[-1]
        stage = (last.year - ca_peak.year) * 12 + last.month - ca_peak.month
    rows = []
    for label, ck, uk, direction, comp, note in TABLE:
        cs = all_series.get(ck) if ck else None
        us = all_series.get(uk) if uk else None
        ca_now, ca_d = value_at(cs, pd.Timestamp.max) if cs is not None else (None, None)
        cols = {}
        for tag, off in (("peak", 0), ("p12", 12), ("p24", 24), ("stage", stage or 0)):
            d = us_peak + pd.DateOffset(months=off) + pd.offsets.MonthEnd(0) if us_peak is not None else None
            cols[tag] = value_at(us, d)
        rows.append(dict(label=label, ca_key=ck, us_key=uk, ca_today=ca_now, ca_date=ca_d,
                         us_peak=cols["peak"][0], us_peak_date=cols["peak"][1],
                         us_p12=cols["p12"][0], us_p12_date=cols["p12"][1],
                         us_p24=cols["p24"][0], us_p24_date=cols["p24"][1],
                         us_stage=cols["stage"][0], us_stage_date=cols["stage"][1],
                         comparable=comp, direction=direction, note=note,
                         vs_peak=assess(ca_now, cols["peak"][0], direction, comp),
                         vs_stage=assess(ca_now, cols["stage"][0], direction, comp)))
    return dict(us_peak=us_peak.strftime("%Y-%m-%d") if us_peak is not None else None,
                ca_peak=ca_peak.strftime("%Y-%m-%d") if ca_peak is not None else None,
                peak_series="BIS real residential property prices (quarterly)", stage_months=stage, rows=rows)
