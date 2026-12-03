"""Pure calculation helpers (unit-tested in tests/test_analytics.py)."""
import math

import numpy as np
import pandas as pd

PERIODS_PER_YEAR = {"D": 12, "W": 12, "M": 12, "Q": 4}  # D/W are collapsed to monthly first


def to_monthly(s, agg="mean"):
    """Collapse a daily/weekly series to calendar months (month-start index). No filling."""
    if s.empty:
        return s
    g = s.groupby(s.index.to_period("M"))
    m = g.last() if agg == "last" else g.mean()
    m.index = m.index.to_timestamp()
    return m


def to_quarterly(s, agg="mean", min_obs=1):
    """Collapse to quarters. For monthly input pass min_obs=3 so a partial quarter is not treated as data."""
    if s.empty:
        return s
    g = s.groupby(s.index.to_period("Q"))
    q = g.last() if agg == "last" else g.mean()
    q = q[g.count() >= min_obs]
    q.index = q.index.to_timestamp()
    return q


def pct_change_periods(s, n):
    """Percent change versus n observations earlier, only when the earlier date is exactly n periods back."""
    if len(s) <= n:
        return None
    return (s.iloc[-1] / s.iloc[-1 - n] - 1) * 100 if s.iloc[-1 - n] not in (0, None) else None


def change_vs_date(s, months, pct=True):
    """Change from the observation `months` calendar months before the latest one (exact date match)."""
    if s.empty:
        return None
    last_d = s.index[-1]
    prev_d = last_d - pd.DateOffset(months=months)
    if prev_d not in s.index:
        return None
    a, b = s.iloc[-1], s.loc[prev_d]
    if pct:
        return None if b == 0 else (a / b - 1) * 100
    return a - b


def percentile_rank(s, value=None):
    """Share of historical observations (inclusive) at or below `value` (default: latest), 0-100."""
    x = s.dropna().values
    if len(x) == 0:
        return None
    v = x[-1] if value is None else value
    return float((np.sum(x < v) + 0.5 * np.sum(x == v)) / len(x) * 100)


def zscore(s):
    x = s.dropna()
    if len(x) < 8 or x.std(ddof=0) == 0:
        return None
    return float((x.iloc[-1] - x.mean()) / x.std(ddof=0))


def drawdown(s):
    """Percent below running peak, series."""
    return (s / s.cummax() - 1) * 100


def trend(s, freq):
    """Direction over ~3 months (monthly) or 1 quarter, using the change in a short moving average."""
    if len(s) < 4:
        return "n/a"
    if freq in ("Q", "A"):
        d = s.iloc[-1] - s.iloc[-2]
        ref = s.diff().abs().tail(20).median()
    else:
        ma = s.rolling(3).mean()
        d = ma.iloc[-1] - ma.iloc[-4]
        ref = ma.diff(3).abs().tail(60).median()
    if ref is None or (isinstance(ref, float) and math.isnan(ref)) or ref == 0:
        ref = abs(s.iloc[-1]) * 1e-3 or 1e-9
    if abs(d) < 0.25 * ref:
        return "flat"
    return "up" if d > 0 else "down"


def risk_class(pctile, higher):
    """Classify the latest level's historical percentile in the risk direction."""
    if pctile is None or higher not in ("risk", "safe"):
        return "neutral"
    r = pctile if higher == "risk" else 100 - pctile
    if r >= 80:
        return "high"
    if r >= 60:
        return "elevated"
    if r <= 30:
        return "low"
    return "moderate"


def describe(s, freq, higher=None):
    s = s.dropna()
    if s.empty:
        return None
    out = {
        "latest": float(s.iloc[-1]),
        "latest_date": s.index[-1].strftime("%Y-%m-%d"),
        "previous": float(s.iloc[-2]) if len(s) > 1 else None,
        "previous_date": s.index[-2].strftime("%Y-%m-%d") if len(s) > 1 else None,
        "chg_prev": float(s.iloc[-1] - s.iloc[-2]) if len(s) > 1 else None,
        "pct_prev": (float((s.iloc[-1] / s.iloc[-2] - 1) * 100) if len(s) > 1 and s.iloc[-2] != 0 else None),
        "yoy_pct": change_vs_date(s, 12, True),
        "yoy_chg": change_vs_date(s, 12, False),
        "hist_avg": float(s.mean()),
        "hist_start": s.index[0].strftime("%Y-%m-%d"),
        "percentile": percentile_rank(s),
        "z": zscore(s),
        "trend": trend(s, freq),
        "n": int(len(s)),
    }
    out["risk"] = risk_class(out["percentile"], higher)
    for k, v in list(out.items()):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            out[k] = None
    return out


def sahm_style_gap(unrate):
    """3-month average unemployment minus its minimum over the prior 12 months (pp)."""
    if len(unrate) < 15:
        return None
    ma = unrate.rolling(3).mean()
    gap = ma - ma.shift(1).rolling(12).min()
    return gap.dropna()


def mortgage_payment(principal, annual_rate_pct, years, canadian=True):
    """Monthly payment. Canadian fixed mortgages compound semi-annually by law (Interest Act)."""
    n = round(years * 12)
    if n <= 0:
        return None
    if annual_rate_pct == 0:
        return principal / n
    if canadian:
        r = (1 + annual_rate_pct / 100 / 2) ** (2 / 12) - 1
    else:
        r = annual_rate_pct / 100 / 12
    return principal * r / (1 - (1 + r) ** -n)
