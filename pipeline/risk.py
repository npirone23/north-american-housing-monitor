"""Derived indicators and the composite Housing Bubble Risk Index (Phase 1, initial methodology).

Method (documented on the Methodology page):
  1. Each indicator is a level or a rate of change with a declared risk direction.
  2. Its score is its expanding-window historical percentile in the risk direction (0 = least risky
     reading in its own history so far, 100 = most risky). Expanding windows mean each historical
     score only uses observations up to that date (revised data, not real-time vintages).
  3. Category score = mean of available indicator scores in the category.
  4. Composite = weighted mean of available categories, re-normalised by covered weight. The composite
     is NOT published for a month when covered weight < 60%.
  5. On the monthly grid an indicator carries its latest released value forward only up to a staleness
     limit (monthly: 4 months, quarterly: 9 months after the quarter's last month). Older values are treated as missing.
"""
import numpy as np
import pandas as pd

from analytics import sahm_style_gap, to_quarterly

CATEGORIES = {
    "valuation": ("Housing affordability & valuation", 25),
    "supply_demand": ("Supply & demand imbalance", 20),
    "mortgage_credit": ("Mortgage & credit stress", 20),
    "employment": ("Employment & economic growth", 15),
    "momentum": ("Housing price momentum", 10),
    "rental": ("Rental market fundamentals", 10),
}

SUBINDICES = {
    "structural": ("Structural overvaluation", ["valuation", "rental"]),
    "cyclical": ("Cyclical deterioration", ["momentum", "employment"]),
    "mortgage": ("Mortgage stress", ["mortgage_credit"]),
    "household": ("Household financial vulnerability", []),
    "demand": ("Housing demand weakness", ["supply_demand"]),
}

MIN_COVERAGE = 0.60
MIN_HISTORY = {"M": 60, "Q": 20, "A": 15}  # observations before an expanding percentile is considered valid
STALE_MONTHS = {"M": 4, "Q": 9, "A": 15}


def expanding_percentile(s, min_obs):
    s = s.dropna()
    vals = s.values
    out = np.full(len(vals), np.nan)
    for i in range(min_obs - 1, len(vals)):
        w = vals[: i + 1]
        v = vals[i]
        out[i] = (np.sum(w < v) + 0.5 * np.sum(w == v)) / len(w) * 100
    return pd.Series(out, index=s.index).dropna()


def months_earlier(s, months):
    """Each date's value `months` calendar months earlier; NaN when that period is missing from the source.

    Matches on dates, not row counts: s.shift(12) silently compares the wrong months when the data has a gap.
    """
    prior = s.copy()
    prior.index = prior.index + pd.DateOffset(months=months)
    return prior.reindex(s.index)


def yoy(s):
    """Percent change from the same period a year earlier, at any frequency."""
    return (s / months_earlier(s, 12) - 1) * 100


def derive(raw):
    """Build derived series from raw (native-frequency) series. Returns dict key -> (series, meta)."""
    d = {}
    g = raw.get

    def add(key, s, name, units, freq, country, note, higher=None):
        # newest input period for which no value can be calculated (e.g. its year-ago month is missing)
        gap = s.index[-1].strftime("%Y-%m-%d") if len(s) and pd.isna(s.iloc[-1]) else None
        s = s.dropna()
        if len(s):
            d[key] = (s, dict(key=key, name=name, units=units, freq=freq, country=country, notes=note,
                              higher=higher, derived=True, latest_gap=gap))

    # --- Canada ---
    if g("ca_resmort_bal") is not None:
        add("ca_rmcred_yoy", yoy(g("ca_resmort_bal")), "Residential mortgage credit growth, y/y", "% y/y", "M", "CA",
            "Derived from StatCan table 36-10-0639 (seasonally adjusted balances).", None)
    if g("ca_hhcredit_bal") is not None:
        add("ca_hhcred_yoy", yoy(g("ca_hhcredit_bal")), "Household credit growth, y/y", "% y/y", "M", "CA",
            "Derived from StatCan table 36-10-0639.", None)
    if g("ca_bis_nom") is not None and g("ca_hdi") is not None and g("ca_pop") is not None:
        inc_pc = (g("ca_hdi") / g("ca_pop")).dropna()
        ptoi = (g("ca_bis_nom") / inc_pc).dropna()
        ptoi = ptoi / ptoi.mean() * 100
        add("ca_ptoi", ptoi, "Price-to-income index, Canada (BIS nominal prices / disposable income per capita)",
            "long-run avg = 100", "Q", "CA",
            "Derived: BIS nominal residential property price index divided by StatCan household disposable income per person.",
            "risk")
    if g("ca_bis_nom") is not None and g("ca_cpi_rent") is not None:
        rent_q = to_quarterly(g("ca_cpi_rent"), min_obs=3)
        ptr = (g("ca_bis_nom") / rent_q).dropna()
        ptr = ptr / ptr.mean() * 100
        add("ca_ptr", ptr, "Price-to-rent index, Canada (BIS nominal prices / CPI rent)", "long-run avg = 100", "Q",
            "CA", "Derived: BIS nominal property prices divided by the CPI rent component (quarterly average).", "risk")
    if g("ca_bis_real") is not None:
        add("ca_real_yoy", yoy(g("ca_bis_real")), "Real house prices, Canada, y/y", "% y/y", "Q", "CA",
            "Derived from BIS real residential property prices.", "safe")
        dd = (g("ca_bis_real") / g("ca_bis_real").cummax() - 1) * 100
        add("ca_real_dd", dd, "Real house price drawdown from peak, Canada", "% from peak", "Q", "CA",
            "Derived from BIS real residential property prices.", "safe")
    if g("ca_bis_nom") is not None:
        dd = (g("ca_bis_nom") / g("ca_bis_nom").cummax() - 1) * 100
        add("ca_nom_dd", dd, "Nominal house price drawdown from peak, Canada", "% from peak", "Q", "CA",
            "Derived from BIS nominal residential property prices.", "safe")
    if g("ca_unrate") is not None:
        add("ca_sahm", sahm_style_gap(g("ca_unrate")), "Unemployment momentum gap, Canada (3m avg minus prior 12m low)",
            "pp", "M", "CA", "Sahm-style rule applied to Canadian LFS data; not an official recession call.", "risk")
    if g("ca_mort5") is not None:
        m = g("ca_mort5")
        add("ca_mort5_chg24", m - months_earlier(m, 24), "5-year mortgage rate, 24-month change, Canada", "pp", "M", "CA",
            "Proxy for renewal payment shock on 5-year terms.", "risk")
    if g("ca_gdp_real") is not None:
        add("ca_gdp_yoy", yoy(g("ca_gdp_real")), "Real GDP growth, Canada, y/y", "% y/y", "Q", "CA", "", "safe")
    if g("ca_resinv_nom") is not None and g("ca_gdp_nom") is not None:
        add("ca_resinv_share", g("ca_resinv_nom") / g("ca_gdp_nom") * 100,
            "Residential investment share of GDP, Canada", "% of GDP", "Q", "CA", "Current prices.", "risk")
    if g("ca_resinv_real") is not None:
        add("ca_resinv_yoy", yoy(g("ca_resinv_real")), "Real residential investment growth, Canada, y/y",
            "% y/y", "Q", "CA", "", "safe")
    if g("ca_pop") is not None:
        add("ca_pop_yoy", yoy(g("ca_pop")), "Population growth, Canada, y/y", "% y/y", "Q", "CA", "", None)
    if g("ca_starts") is not None and g("ca_pop") is not None:
        pop_m = g("ca_pop").resample("MS").ffill(limit=2)
        spc = (g("ca_starts") * 1000 / pop_m * 1000).dropna()
        add("ca_starts_pc", spc, "Housing starts per 1,000 residents (SAAR), Canada", "per 1,000", "M", "CA",
            "Starts SAAR divided by latest quarterly population estimate (held for the quarter only).", None)
    if g("ca_cpi") is not None:
        add("ca_cpi_yoy", yoy(g("ca_cpi")), "CPI inflation, Canada, y/y", "% y/y", "M", "CA", "", None)
        if g("ca_policy") is not None:
            pr = g("ca_policy")
            add("ca_real_policy", (pr - yoy(g("ca_cpi"))).dropna(), "Real policy rate, Canada (policy minus CPI y/y)",
                "%", "M", "CA", "Ex-post real rate.", None)
    if g("ca_cpi_rent") is not None:
        add("ca_rent_yoy", yoy(g("ca_cpi_rent")), "CPI rent inflation, Canada, y/y", "% y/y", "M", "CA", "", None)
    if g("ca_gov10") is not None and g("ca_gov2") is not None:
        add("ca_10y2y", (g("ca_gov10") - g("ca_gov2")).dropna(), "10-year minus 2-year GoC spread", "pp", "M", "CA",
            "Monthly averages of daily benchmark yields.", "safe")

    # --- United States ---
    if g("us_bis_nom") is not None and g("us_dpi_pc") is not None:
        ptoi = (g("us_bis_nom") / to_quarterly(g("us_dpi_pc"), min_obs=3)).dropna()
        ptoi = ptoi / ptoi.mean() * 100
        add("us_ptoi", ptoi, "Price-to-income index, U.S. (BIS nominal prices / disposable income per capita)",
            "long-run avg = 100", "Q", "US", "Derived: BIS nominal prices divided by BEA nominal disposable income per capita.",
            "risk")
    if g("us_bis_nom") is not None and g("us_cpi_rent") is not None:
        ptr = (g("us_bis_nom") / to_quarterly(g("us_cpi_rent"), min_obs=3)).dropna()
        ptr = ptr / ptr.mean() * 100
        add("us_ptr", ptr, "Price-to-rent index, U.S. (BIS nominal prices / CPI rent of primary residence)",
            "long-run avg = 100", "Q", "US", "Derived.", "risk")
    if g("us_bis_real") is not None:
        add("us_real_yoy", yoy(g("us_bis_real")), "Real house prices, U.S., y/y", "% y/y", "Q", "US",
            "Derived from BIS real residential property prices.", "safe")
        dd = (g("us_bis_real") / g("us_bis_real").cummax() - 1) * 100
        add("us_real_dd", dd, "Real house price drawdown from peak, U.S.", "% from peak", "Q", "US", "", "safe")
    if g("us_cs_nat") is not None and g("us_cpi") is not None:
        real = (g("us_cs_nat") / g("us_cpi")).dropna()
        add("us_cs_real_yoy", yoy(real), "Real Case-Shiller national index, y/y", "% y/y", "M", "US",
            "Case-Shiller national (NSA) deflated by CPI-U.", "safe")
    if g("us_unrate") is not None:
        add("us_sahm", sahm_style_gap(g("us_unrate")), "Unemployment momentum gap, U.S. (3m avg minus prior 12m low)",
            "pp", "M", "US", "Sahm-style rule computed from current-vintage data.", "risk")
    if g("us_mort30") is not None:
        m = g("us_mort30")
        add("us_mort30_chg24", m - months_earlier(m, 24), "30-year mortgage rate, 24-month change, U.S.", "pp", "M", "US", "", "risk")
    if g("us_gdp_real") is not None:
        add("us_gdp_yoy", yoy(g("us_gdp_real")), "Real GDP growth, U.S., y/y", "% y/y", "Q", "US", "", "safe")
    if g("us_resinv") is not None:
        add("us_resinv_yoy", yoy(g("us_resinv")), "Residential investment growth (nominal), U.S., y/y", "% y/y",
            "Q", "US", "", "safe")
    if g("us_cpi") is not None:
        add("us_cpi_yoy", yoy(g("us_cpi")), "CPI inflation, U.S., y/y", "% y/y", "M", "US", "", None)
        if g("us_policy") is not None:
            add("us_real_policy", (g("us_policy") - yoy(g("us_cpi"))).dropna(),
                "Real policy rate, U.S. (fed funds minus CPI y/y)", "%", "M", "US", "Ex-post real rate.", None)
    if g("us_starts") is not None and g("us_pop") is not None:
        add("us_starts_pc", (g("us_starts") / g("us_pop") * 1000).dropna(), "Housing starts per 1,000 residents (SAAR), U.S.",
            "per 1,000", "M", "US", "", None)
    # --- Regional (Phase 2) ---
    from registry import REGIONS
    for code, spec in REGIONS.items():
        k, rname = code.lower(), spec[0]
        nh = g(f"r_{k}_nhpi")
        if nh is not None:
            add(f"r_{k}_nhpi_yoy", yoy(nh), f"New home prices y/y, {rname}", "% y/y", "M", "CA", "NHPI.", "safe")
            add(f"r_{k}_nhpi_dd", (nh / nh.cummax() - 1) * 100, f"New home prices, % from peak, {rname}", "% from peak",
                "M", "CA", "NHPI.", "safe")
        ur = g(f"r_{k}_unrate")
        if ur is not None:
            add(f"r_{k}_ur_chg12", ur - months_earlier(ur, 12), f"Unemployment rate, 12-month change, {rname}", "pp", "M", "CA", "",
                "risk")
        for m, lab in (("start", "starts"), ("compl", "completions")):
            s_ = g(f"r_{k}_{m}")
            if s_ is not None:
                r12 = s_.rolling(12).sum().where(s_.index.to_series().diff().dt.days.rolling(11).max() < 32)
                add(f"r_{k}_{m}_12m", r12, f"Housing {lab}, rolling 12-month total, {rname}", "units", "M", "CA",
                    "Sum of the latest 12 monthly (NSA) observations.", None)
                add(f"r_{k}_{m}_12m_yoy", yoy(r12.dropna()), f"Housing {lab}, 12-month total y/y, {rname}", "% y/y",
                    "M", "CA", "", None)
        un, ab = g(f"r_{k}_unabs"), g(f"r_{k}_absorb")
        if un is not None and ab is not None:
            mos = (un / ab.rolling(12).mean()).dropna()
            add(f"r_{k}_mos_new", mos, f"Months of unsold new inventory, {'all CMAs' if code == 'CA' else rname}",
                "months", "M", "CA", "Unabsorbed completed units divided by average monthly absorptions over the last 12 months.",
                "risk")
            add(f"r_{k}_unabs_yoy", yoy(un.rolling(3).mean().dropna()),
                f"Unabsorbed new inventory (3m avg) y/y, {'all CMAs' if code == 'CA' else rname}", "% y/y", "M", "CA", "", "risk")
        for m, lab, freq in (("rent2", "Average 2-bedroom rent", "A"), ("ask2", "Asking 2-bedroom rent", "Q")):
            s_ = g(f"r_{k}_{m}")
            if s_ is not None:
                add(f"r_{k}_{m}_yoy", yoy(s_), f"{lab} y/y, {'all CMAs' if code == 'CA' and m == 'ask2' else rname}",
                    "% y/y", freq, "CA", "", "safe")
    return d


def breadth(series):
    """Share of the 10 sub-national regions showing each kind of weakness, monthly."""
    from registry import REGIONS
    codes = [c.lower() for c in REGIONS if c != "CA"]
    tests = {
        "nhpi_down": ("New home prices falling y/y", "r_{}_nhpi_yoy", lambda x: x < 0),
        "unemp_up": ("Unemployment up >0.5 pp y/y", "r_{}_ur_chg12", lambda x: x > 0.5),
        "starts_down": ("12-month starts down y/y", "r_{}_start_12m_yoy", lambda x: x < 0),
        "unsold_up": ("Unsold new inventory up y/y (metros)", "r_{}_unabs_yoy", lambda x: x > 0),
    }
    out = {}
    for key, (label, pat, fn) in tests.items():
        cols = {c: series[pat.format(c)] for c in codes if pat.format(c) in series}
        if not cols:
            continue
        df = pd.DataFrame(cols).dropna(how="all")
        df = df[df.notna().sum(axis=1) >= max(3, int(0.7 * len(cols)))]
        share = (df.apply(lambda col: col.map(lambda v: np.nan if pd.isna(v) else float(fn(v)))).mean(axis=1) * 100)
        latest = df.iloc[-1]
        out[key] = dict(label=label, regions=len(cols), dates=[d.strftime("%Y-%m") for d in share.index],
                        values=[round(float(v), 1) for v in share.values],
                        latest_date=share.index[-1].strftime("%Y-%m"),
                        latest_flags={c: (None if pd.isna(latest[c]) else bool(fn(latest[c]))) for c in cols})
    return out


# indicator definitions: (series key, category, risk direction of the value, label)
INDICATORS = {
    "CA": [
        ("ca_ptoi", "valuation", "risk", "Price-to-income"),
        ("ca_bis_real", "valuation", "risk", "Real house price level"),
        ("ca_mdsr", "mortgage_credit", "risk", "Mortgage debt service ratio"),
        ("ca_mort5_chg24", "mortgage_credit", "risk", "5-yr mortgage rate, 24m change"),
        ("ca_debt_di", "mortgage_credit", "risk", "Household debt to disposable income"),
        ("ca_mort_arrears", "mortgage_credit", "risk", "Mortgage arrears rate (since 2015)"),
        ("ca_sahm", "employment", "risk", "Unemployment momentum gap"),
        ("ca_gdp_yoy", "employment", "safe", "Real GDP growth"),
        ("ca_real_yoy", "momentum", "safe", "Real house price growth"),
        ("r_ca_nhpi_yoy", "momentum", "safe", "New home price growth (NHPI)"),
        ("r_ca_mos_new", "supply_demand", "risk", "Months of unsold new inventory (CMAs)"),
        ("r_ca_unabs_yoy", "supply_demand", "risk", "Unsold new inventory growth (CMAs)"),
        ("ca_ptr", "rental", "risk", "Price-to-rent"),
        ("r_ca_vacancy", "rental", "risk", "Rental vacancy rate (CMAs)"),
    ],
    "US": [
        ("us_ptoi", "valuation", "risk", "Price-to-income"),
        ("us_bis_real", "valuation", "risk", "Real house price level"),
        ("us_new_mos", "supply_demand", "risk", "Months' supply, new homes"),
        ("us_mdsr", "mortgage_credit", "risk", "Mortgage debt service ratio"),
        ("us_mort30_chg24", "mortgage_credit", "risk", "30-yr mortgage rate, 24m change"),
        ("us_delinq", "mortgage_credit", "risk", "Mortgage delinquency rate"),
        ("us_sahm", "employment", "risk", "Unemployment momentum gap"),
        ("us_gdp_yoy", "employment", "safe", "Real GDP growth"),
        ("us_cs_real_yoy", "momentum", "safe", "Real house price growth"),
        ("us_ptr", "rental", "risk", "Price-to-rent"),
        ("us_rent_vac", "rental", "risk", "Rental vacancy rate"),
    ],
}

HOUSEHOLD = {
    "CA": [("ca_debt_di", "risk"), ("ca_dsr", "risk"), ("ca_equity_re", "safe"), ("ca_hh_credit_gdp", "risk"),
           ("ca_fin_stress", "risk")],
    "US": [("us_dsr", "risk"), ("us_saving", "safe"), ("us_hh_credit_gdp", "risk")],
}

MISSING_NOTES = {
    "CA": {
        "supply_demand": "Uses CMHC new-home inventory only. Resale sales, listings and SNLR (CREA) cannot be "
                         "republished without CREA's written consent, so the resale side is not represented.",
    },
    "US": {},
}


def _freq_of(s):
    if len(s) < 3:
        return "M"
    gap = (s.index[-1] - s.index[-3]).days / 2
    return "A" if gap > 200 else "Q" if gap > 60 else "M"


def compute_index(country, series, weights=None):
    """series: dict key -> native-frequency Series (raw + derived). Returns dict for JSON."""
    weights = weights or {k: v[1] for k, v in CATEGORIES.items()}
    end = max(s.index[-1] for s in series.values() if len(s))
    grid = pd.date_range("1980-01-01", end, freq="MS")
    ind_out, ind_scores = [], {}
    for key, cat, direction, label in INDICATORS[country]:
        s = series.get(key)
        if s is None or s.dropna().empty:
            ind_out.append(dict(key=key, category=cat, label=label, status="missing"))
            continue
        s = s.dropna()
        f = _freq_of(s)
        p = expanding_percentile(s, MIN_HISTORY[f])
        if direction == "safe":
            p = 100 - p
        # as-of alignment onto month grid with a staleness limit
        m = p.copy()
        m.index = m.index.to_period("M").to_timestamp()
        m = m[~m.index.duplicated(keep="last")]
        if f == "Q":
            m.index = m.index + pd.DateOffset(months=2)  # quarter is known no earlier than its last month
        if f == "A":
            m.index = m.index + pd.DateOffset(months=9)  # CMHC October survey; treat as known from October
        aligned = m.reindex(grid.union(m.index)).ffill(limit=STALE_MONTHS[f]).reindex(grid)
        ind_scores[key] = (cat, aligned)
        latest_val = float(s.iloc[-1])
        ind_out.append(dict(key=key, category=cat, label=label, direction=direction, status="ok",
                            latest=latest_val, latest_date=s.index[-1].strftime("%Y-%m-%d"),
                            score=None if np.isnan(aligned.iloc[-1]) else round(float(aligned.iloc[-1]), 1),
                            stale=bool(np.isnan(aligned.iloc[-1])), history_start=s.index[0].strftime("%Y-%m-%d")))
    cat_frame = {}
    for cat in CATEGORIES:
        cols = [a for k, (c, a) in ind_scores.items() if c == cat]
        if cols:
            cat_frame[cat] = pd.concat(cols, axis=1).mean(axis=1, skipna=True)
        else:
            cat_frame[cat] = pd.Series(np.nan, index=grid)
    cf = pd.DataFrame(cat_frame)
    w = pd.Series(weights, dtype=float)
    covered = cf.notna().mul(w, axis=1).sum(axis=1) / w.sum()
    comp = (cf.fillna(0).mul(w, axis=1).sum(axis=1) / cf.notna().mul(w, axis=1).sum(axis=1)).where(covered >= MIN_COVERAGE)
    hist = pd.DataFrame({"composite": comp, "coverage": covered}).dropna(subset=["composite"])
    latest_cov = float(covered.iloc[-1])
    latest_comp = None if np.isnan(comp.iloc[-1]) else round(float(comp.iloc[-1]), 1)
    conf = "high" if latest_cov >= 0.85 else "medium" if latest_cov >= 0.7 else "low" if latest_cov >= MIN_COVERAGE else "insufficient"
    cats = []
    for cat, (label, wt) in CATEGORIES.items():
        v = cf[cat].iloc[-1]
        cats.append(dict(key=cat, label=label, weight=wt, score=None if np.isnan(v) else round(float(v), 1),
                         note=MISSING_NOTES[country].get(cat)))
    # month-ago and year-ago composite for change reporting
    def at(n):
        if len(comp) > n and not np.isnan(comp.iloc[-1 - n]):
            return round(float(comp.iloc[-1 - n]), 1)
        return None
    subs = []
    for k, (label, cats_in) in SUBINDICES.items():
        if k == "household":
            vals, used = [], []
            for key, direction in HOUSEHOLD[country]:
                s = series.get(key)
                if s is None or len(s.dropna()) < MIN_HISTORY[_freq_of(s.dropna())]:
                    continue
                p = expanding_percentile(s.dropna(), MIN_HISTORY[_freq_of(s.dropna())]).iloc[-1]
                vals.append(p if direction == "risk" else 100 - p)
                used.append(key)
            subs.append(dict(key=k, label=label, score=round(float(np.mean(vals)), 1) if vals else None,
                             indicators=used))
            continue
        vals = [cf[c].iloc[-1] for c in cats_in if c in cf and not np.isnan(cf[c].iloc[-1])]
        subs.append(dict(key=k, label=label, score=round(float(np.mean(vals)), 1) if vals else None,
                         categories=cats_in))
    subs.append(dict(key="intervention", label="Government intervention dependency (experimental)", score=None,
                     note="Requires the policy database and new-home sales data (Phase 2/3). Not estimated."))
    return dict(
        country=country, as_of=grid[-1].strftime("%Y-%m"), composite=latest_comp, coverage=round(latest_cov, 3),
        confidence=conf, prev_month=at(1), prev_year=at(12), categories=cats, indicators=ind_out,
        subindices=subs, classification=classify(latest_comp),
        history=dict(dates=[d.strftime("%Y-%m") for d in hist.index], composite=[round(x, 1) for x in hist.composite],
                     coverage=[round(x, 3) for x in hist.coverage]),
        category_history={c: [None if np.isnan(x) else round(float(x), 1) for x in cf[c].loc[hist.index]]
                          for c in CATEGORIES},
    )


def classify(v):
    if v is None:
        return "Not published (insufficient data)"
    if v <= 20:
        return "Low risk"
    if v <= 40:
        return "Moderate risk"
    if v <= 60:
        return "Elevated risk"
    if v <= 80:
        return "High risk"
    return "Extreme risk"
