import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
from analytics import change_vs_date, drawdown, mortgage_payment, percentile_rank, sahm_style_gap, to_monthly  # noqa
from risk import compute_index, derive, expanding_percentile, yoy  # noqa


def test_percentile_rank_midpoint_ties():
    s = pd.Series([1, 2, 3, 4, 5.0])
    assert percentile_rank(s) == 90.0          # latest=5: 4 below + half of itself
    assert percentile_rank(s, 3) == 50.0


def test_expanding_percentile_has_no_lookahead():
    s = pd.Series([5, 1, 2, 3, 4, 100.0], index=pd.date_range("2000-01-01", periods=6, freq="MS"))
    p = expanding_percentile(s, 3)
    # the value at index 2 (=2) only sees [5,1,2]
    assert p.iloc[0] == pytest.approx((1 + 0.5) / 3 * 100)
    # adding a huge future value does not change earlier scores
    p2 = expanding_percentile(s.iloc[:5], 3)
    assert np.allclose(p.iloc[:3].values, p2.values)


def test_drawdown():
    s = pd.Series([100, 120, 90, 130.0])
    assert list(drawdown(s).round(2)) == [0, 0, -25, 0]


def test_change_vs_date_requires_exact_period():
    idx = pd.date_range("2020-01-01", periods=13, freq="MS")
    s = pd.Series(np.arange(100, 113, dtype=float), index=idx)
    assert change_vs_date(s, 12) == pytest.approx(12.0)
    assert change_vs_date(s.drop(idx[0]), 12) is None   # missing base period is not guessed


def test_canadian_mortgage_payment_semi_annual():
    # $500,000, 5%, 25 years, semi-annual compounding -> $2,908.02/month (standard Canadian result)
    assert mortgage_payment(500_000, 5.0, 25) == pytest.approx(2908.02, abs=0.05)
    assert mortgage_payment(120_000, 0.0, 10) == pytest.approx(1000.0)


def test_sahm_gap():
    u = pd.Series([5.0] * 14 + [5.6, 5.9, 6.2], index=pd.date_range("2000-01-01", periods=17, freq="MS"))
    g = sahm_style_gap(u)
    assert g.iloc[-1] == pytest.approx((5.6 + 5.9 + 6.2) / 3 - 5.0)


def test_to_monthly_does_not_fill():
    s = pd.Series([1.0, 3.0, 10.0], index=pd.to_datetime(["2020-01-02", "2020-01-20", "2020-03-05"]))
    m = to_monthly(s)
    assert list(m.index.strftime("%Y-%m")) == ["2020-01", "2020-03"]
    assert m.iloc[0] == 2.0


def test_index_not_published_below_coverage():
    idx = pd.date_range("1990-01-01", "2020-12-01", freq="MS")
    rng = np.random.default_rng(0)
    only_val = {"ca_ptoi": pd.Series(rng.normal(size=len(idx)), index=idx)}  # 25% of weight
    r = compute_index("CA", only_val)
    assert r["composite"] is None and r["confidence"] == "insufficient"


def test_yoy_matches_calendar_months_across_a_gap():
    idx = pd.date_range("2024-01-01", "2026-11-01", freq="MS")
    s = pd.Series(np.arange(100.0, 100 + len(idx)), index=idx)
    full, y = yoy(s), yoy(s.drop(pd.Timestamp("2025-10-01")))
    assert np.isnan(y["2026-10-01"])                                  # year-ago month missing: no value
    assert y["2026-11-01"] == pytest.approx(full["2026-11-01"])       # Nov vs Nov, not vs Sep
    assert y.drop(pd.Timestamp("2026-10-01")).equals(full.reindex(y.index).drop(pd.Timestamp("2026-10-01")))


def test_yoy_quarterly_and_annual():
    q = pd.Series([100, 1, 1, 1, 110.0], index=pd.date_range("2024-01-01", periods=5, freq="QS"))
    a = pd.Series([100, 105.0], index=pd.to_datetime(["2024-01-01", "2025-01-01"]))
    assert yoy(q).iloc[-1] == pytest.approx(10.0)
    assert yoy(a).iloc[-1] == pytest.approx(5.0)


def test_starts_yoy_missing_when_year_ago_total_is_missing():
    idx = pd.date_range("2023-01-01", "2026-11-01", freq="MS")
    full = pd.Series(100.0, index=idx)
    gappy = full.drop(pd.date_range("2025-07-01", "2025-09-01", freq="MS"))
    d = derive({"r_tor_start": gappy, "r_cgy_start": full})
    s, meta = d["r_tor_start_12m_yoy"]
    assert s.index[-1] == pd.Timestamp("2025-06-01") and meta["latest_gap"] == "2026-11-01"
    assert d["r_tor_start_12m"][0].index[-1] == pd.Timestamp("2026-11-01")   # the total itself is still valid
    s, meta = d["r_cgy_start_12m_yoy"]
    assert s.index[-1] == pd.Timestamp("2026-11-01") and meta["latest_gap"] is None
