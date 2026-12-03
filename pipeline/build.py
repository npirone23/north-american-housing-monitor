"""Daily pipeline: fetch -> store (with revision log) -> validate -> derive -> risk index -> JSON for the site.

Usage:  python pipeline/build.py            (fetch from sources)
        python pipeline/build.py --offline  (rebuild JSON from stored CSVs only)
"""
import datetime as dt
import json
import math
import os
import sys
import traceback

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from analytics import describe, to_monthly  # noqa: E402
from compare import build_table, find_peak  # noqa: E402
from fetch import fetch  # noqa: E402
from registry import SERIES  # noqa: E402
import risk  # noqa: E402
import brief  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SERIES_DIR = os.path.join(DATA, "series")
SITE_DATA = os.path.join(ROOT, "site", "data")
NOW = dt.datetime.now(dt.timezone.utc)
STALE_KEYS = []

# days after the END of the latest reference period before a series is flagged stale
STALE_DAYS = {"D": 10, "W": 21, "M": 75, "Q": 270, "A": 450}


def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if (math.isnan(o) or math.isinf(o)) else round(float(o), 6)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (pd.Timestamp, dt.date)):
        return o.strftime("%Y-%m-%d")
    return o


def load_csv(key):
    p = os.path.join(SERIES_DIR, f"{key}.csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, parse_dates=["date"])
    return pd.Series(df["value"].values, index=df["date"]).astype(float)


def save_csv(key, s):
    os.makedirs(SERIES_DIR, exist_ok=True)
    pd.DataFrame({"date": s.index.strftime("%Y-%m-%d"), "value": s.values}).to_csv(
        os.path.join(SERIES_DIR, f"{key}.csv"), index=False)


def diff_revisions(key, old, new, tol=1e-9):
    """Return (new observation dates, list of revisions)."""
    if old is None:
        return list(new.index), []
    added = [d for d in new.index if d not in old.index]
    common = old.index.intersection(new.index)
    revs = []
    for d in common:
        a, b = old.loc[d], new.loc[d]
        if abs(a - b) > tol * max(1, abs(a)):
            revs.append(dict(series=key, ref_date=d.strftime("%Y-%m-%d"), old=float(a), new=float(b),
                             detected=NOW.strftime("%Y-%m-%d")))
    return added, revs


def validate(entry, s):
    issues = []
    if s.index.duplicated().any():
        issues.append("duplicate dates")
    if not s.index.is_monotonic_increasing:
        issues.append("dates not sorted")
    # missing periods over the last 10 years for monthly/quarterly data
    if entry["freq"] in ("M", "Q") and len(s) > 4:
        rng = pd.date_range(max(s.index[0], s.index[-1] - pd.DateOffset(years=10)), s.index[-1],
                            freq="MS" if entry["freq"] == "M" else "QS")
        miss = rng.difference(s.index)
        if len(miss):
            issues.append(f"{len(miss)} missing period(s) in last 10y (e.g. {miss[0].strftime('%Y-%m')})")
    # abnormal latest change: |z| > 4 vs history of changes
    m = to_monthly(s, entry.get("agg", "mean")) if entry["freq"] in ("D", "W") else s
    ch = m.diff().dropna()
    if len(ch) > 24 and ch.std() > 0:
        z = (ch.iloc[-1] - ch.mean()) / ch.std()
        if abs(z) > 4:
            issues.append(f"abnormal latest change (z={z:.1f}) - verify against source")
    end = s.index[-1] + (pd.DateOffset(months=12) if entry["freq"] == "A" else
                         pd.DateOffset(months=3) if entry["freq"] == "Q" else
                         pd.DateOffset(months=1) if entry["freq"] == "M" else pd.DateOffset(days=0))
    age = (NOW.replace(tzinfo=None) - end.to_pydatetime()).days
    stale = age > STALE_DAYS[entry["freq"]]
    if stale:
        issues.append(f"stale: latest period {s.index[-1].strftime('%Y-%m-%d')} ended {age} days ago")
    return issues, stale


def main(offline=False):
    os.makedirs(SITE_DATA, exist_ok=True)
    rev_path = os.path.join(DATA, "revisions.csv")
    log_path = os.path.join(DATA, "fetch_log.csv")
    meta_path = os.path.join(DATA, "source_meta.json")
    source_meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    raw, status, all_revs, log_rows = {}, [], [], []

    for e in SERIES:
        key = e["key"]
        old = load_csv(key)
        st = dict(key=key, name=e["name"], source=e["source"], sid=e["sid"], ok=True, error=None, new_obs=0,
                  revisions=0)
        if not offline:
            try:
                s, meta = fetch(e)
                if s.empty:
                    raise RuntimeError("source returned no observations")
                s = s[~s.index.duplicated(keep="last")].sort_index()
                added, revs = diff_revisions(key, old, s)
                # only count additions after the first load as "new observations"
                st["new_obs"] = len(added) if old is not None else 0
                st["revisions"] = len(revs)
                all_revs += revs
                save_csv(key, s)
                m = source_meta.get(key, {})
                m.update({k: v for k, v in meta.items() if v is not None})
                m["last_success"] = NOW.strftime("%Y-%m-%dT%H:%MZ")
                if st["new_obs"] or old is None:
                    m["last_new_data"] = NOW.strftime("%Y-%m-%dT%H:%MZ")
                source_meta[key] = m
            except Exception as ex:  # keep last good data, record failure
                st["ok"] = False
                st["error"] = f"{type(ex).__name__}: {ex}"[:300]
                traceback.print_exc()
        s = load_csv(key)
        if s is None or s.empty:
            st["ok"] = False
            st["error"] = st["error"] or "no stored data"
            status.append(st)
            continue
        raw[key] = s
        issues, stale = validate(e, s)
        st.update(issues=issues, stale=stale, last_obs=s.index[-1].strftime("%Y-%m-%d"),
                  first_obs=s.index[0].strftime("%Y-%m-%d"), n_obs=int(len(s)))
        st["last_success"] = source_meta.get(key, {}).get("last_success")
        status.append(st)
        log_rows.append(dict(run=NOW.strftime("%Y-%m-%dT%H:%MZ"), series=key, ok=st["ok"], new_obs=st["new_obs"],
                             revisions=st["revisions"], error=st["error"] or ""))

    json.dump(source_meta, open(meta_path, "w"), indent=1, sort_keys=True)
    if all_revs:
        df = pd.DataFrame(all_revs)
        df.to_csv(rev_path, mode="a", header=not os.path.exists(rev_path), index=False)
    if log_rows and not offline:
        df = pd.DataFrame(log_rows)
        df.to_csv(log_path, mode="a", header=not os.path.exists(log_path), index=False)

    # ---------- derived series ----------
    # rates used in derived calcs: monthly versions of daily/weekly series
    native = {}
    for e in SERIES:
        if e["key"] in raw:
            s = raw[e["key"]]
            native[e["key"]] = to_monthly(s, e["agg"]) if e["freq"] in ("D", "W") else s
    derived = risk.derive(native)
    allser = dict(native)
    for k, (s, _) in derived.items():
        allser[k] = s

    # ---------- series payload ----------
    reg_by_key = {e["key"]: e for e in SERIES}
    series_out, registry_out = {}, []
    for e in SERIES:
        k = e["key"]
        if k not in native:
            registry_out.append(dict(e, status="unavailable"))
            continue
        s = native[k]
        fq = "M" if e["freq"] in ("D", "W") else e["freq"]
        stats = describe(s, fq, e.get("higher"))
        series_out[k] = dict(meta=dict(key=k, name=e["name"], country=e["country"], group=e["group"],
                                       units=e["units"], freq=e["freq"], chart_freq=fq, source=e["source"],
                                       sid=e["sid"], url=e["url"], sa=e["sa"], higher=e.get("higher"),
                                       notes=e.get("notes", ""), derived=False,
                                       release=source_meta.get(k, {}).get("release_time")),
                             stats=stats, dates=[d.strftime("%Y-%m-%d") for d in s.index],
                             values=[round(float(v), 4) for v in s.values])
        sm = source_meta.get(k, {})
        registry_out.append(dict(
            key=k, name=e["name"], country=e["country"], group=e["group"], source=e["source"], sid=e["sid"],
            vector=sm.get("vector"), source_title=sm.get("source_title"), url=e["url"], freq=e["freq"],
            units=e["units"], sa=e["sa"], start=raw[k].index[0].strftime("%Y-%m-%d"),
            latest=raw[k].index[-1].strftime("%Y-%m-%d"), release=sm.get("release_time"),
            last_success=sm.get("last_success"), method="API" if "FRED" not in e["source"] else "FRED CSV endpoint",
            licence=e["licence"], notes=e.get("notes", ""),
            quality=next((("stale" if x["stale"] else ("warning" if x["issues"] else "ok"))
                          for x in status if x["key"] == k), "unknown"),
        ))
    for k, (s, m) in derived.items():
        stats = describe(s, m["freq"], m.get("higher"))
        series_out[k] = dict(meta=dict(m, group="derived", source="Derived (see notes)", sid="derived",
                                       chart_freq=m["freq"], url=None, sa="as inputs"),
                             stats=stats, dates=[d.strftime("%Y-%m-%d") for d in s.index],
                             values=[round(float(v), 4) for v in s.values])

    # ---------- risk indices ----------
    idx = {c: risk.compute_index(c, allser) for c in ("CA", "US")}

    # ---------- comparison ----------
    comp = build_table(allser)

    # ---------- policy-rate events (data-derived, no manual entry) ----------
    events = []
    for k, lab in (("ca_policy", "BoC"), ("us_policy", "Fed")):
        if k in raw and k == "ca_policy":
            s = raw[k]
            ch = s.diff()
            for d, v in ch[ch.abs() > 0].items():
                events.append(dict(date=d.strftime("%Y-%m-%d"), country="CA",
                                   label=f"BoC {'cut' if v < 0 else 'hike'} {abs(v)*100:.0f} bp to {s.loc[d]:.2f}%"))

    # ---------- government interventions ----------
    pol = json.load(open(os.path.join(DATA, "policies.json")))
    policies = pol["policies"]
    for pp in policies:
        for fld, lab in (("announced", "announced"), ("effective", "in effect"), ("expires", "expires")):
            if pp.get(fld):
                events.append(dict(date=pp[fld], country="CA", kind="policy", id=pp["id"],
                                   label=f"{pp['name'][:60]}: {lab}"))
    study = event_study(policies, allser)
    brd = risk.breadth(allser)

    # ---------- executive summary ----------
    global STALE_KEYS
    STALE_KEYS = [x["key"] for x in status if x.get("stale")]
    summary = make_summary(series_out, idx, comp)

    # ---------- health ----------
    ok = sum(1 for x in status if x["ok"])
    health = dict(
        run_time=NOW.strftime("%Y-%m-%dT%H:%MZ"), offline=offline, series_total=len(SERIES), series_ok=ok,
        failed=[x for x in status if not x["ok"]], stale=[x["key"] for x in status if x.get("stale")],
        warnings=[dict(key=x["key"], issues=x["issues"]) for x in status if x.get("issues")],
        new_obs=sum(x["new_obs"] for x in status), revisions=sum(x["revisions"] for x in status),
        next_refresh="Daily at 11:00 UTC (GitHub Actions schedule)", status=status,
        recent_revisions=(pd.read_csv(rev_path).tail(50).to_dict("records") if os.path.exists(rev_path) else []),
    )

    out = dict(generated=NOW.strftime("%Y-%m-%dT%H:%MZ"), series=series_out, risk=idx, compare=comp,
               events=events, summary=summary, health=health, registry=registry_out,
               policies=dict(note=pol["_note"], items=policies, study=study), breadth=brd,
               peaks=dict(US=comp["us_peak"], CA=comp["ca_peak"]))
    with open(os.path.join(SITE_DATA, "dashboard.json"), "w") as f:
        json.dump(clean(out), f, separators=(",", ":"), allow_nan=False)
    try:  # the daily brief must never block the data refresh; a failure shows as an old brief date on the site
        with open(os.path.join(SITE_DATA, "dashboard.json")) as f:
            b = brief.write(json.load(f), SITE_DATA)
        print("brief:", b["lede"])
    except Exception:
        traceback.print_exc()
    print(f"built: {ok}/{len(SERIES)} series ok, {len(derived)} derived, CA index={idx['CA']['composite']} "
          f"US index={idx['US']['composite']}")
    return out


STUDY_INDICATORS = [
    ("r_ca_nhpi", "New home prices (NHPI), Canada", "yoy"),
    ("r_on_nhpi", "New home prices (NHPI), Ontario", "yoy"),
    ("r_tor_nhpi", "New home prices (NHPI), Toronto", "yoy"),
    ("ca_starts", "Housing starts SAAR, Canada", "yoy"),
    ("r_on_start_12m", "Starts, 12-month total, Ontario", "yoy"),
    ("r_ca_absorb", "Absorptions of new homes (3m avg), all CMAs", "yoy3"),
    ("r_tor_absorb", "Absorptions of new homes (3m avg), Toronto", "yoy3"),
    ("r_ca_unabs", "Unsold new inventory, all CMAs", "yoy"),
    ("r_tor_unabs", "Unsold new inventory, Toronto", "yoy"),
    ("ca_rmcred_yoy", "Residential mortgage credit growth, y/y %", "level"),
    ("ca_policy", "Control: BoC policy rate, %", "level"),
    ("ca_mort5", "Control: 5-year posted mortgage rate, %", "level"),
    ("ca_unrate", "Control: unemployment rate, %", "level"),
    ("ca_pop_yoy", "Control: population growth y/y, %", "level"),
]
OFFSETS = [-12, -6, -3, 0, 1, 3, 6, 12]


def event_study(policies, S):
    """Indicator readings around each policy's effective date. Descriptive only: y/y growth is used for
    not-seasonally-adjusted series so seasonal patterns don't masquerade as policy effects."""
    out = []
    for p in policies:
        if not p.get("effective"):
            continue
        t0 = pd.Timestamp(p["effective"]).to_period("M").to_timestamp()
        rows = []
        for key, label, mode in STUDY_INDICATORS:
            s = S.get(key)
            if s is None:
                continue
            s = s.dropna()
            if mode == "yoy3":
                s = s.rolling(3).mean().dropna()
            if mode in ("yoy", "yoy3"):
                s = ((s / s.shift(12 if len(s) > 2 and (s.index[1] - s.index[0]).days < 40 else 4)) - 1) * 100
                s = s.dropna()
            vals = []
            for o in OFFSETS:
                d = t0 + pd.DateOffset(months=o)
                if d > s.index[-1] + pd.DateOffset(days=1):
                    vals.append(None)  # not yet observed
                    continue
                x = s.loc[:d + pd.offsets.MonthEnd(0)]
                vals.append(None if x.empty or (d - x.index[-1]).days > 100 else round(float(x.iloc[-1]), 2))
            rows.append(dict(key=key, label=label, unit="y/y %" if mode != "level" else "level", values=vals))
        out.append(dict(id=p["id"], effective=p["effective"], offsets=OFFSETS, rows=rows))
    return out


def fmt(v, units=""):
    if v is None:
        return "n/a"
    if abs(v) >= 1000:
        return f"{v:,.0f}{units}"
    return f"{v:,.2f}{units}"


def ordinal(x):
    n = int(round(x))
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def make_summary(S, idx, comp):
    """Rule-based, fact-first summary. Observations and interpretation are kept separate."""
    facts, support, against = [], [], []

    def st(k):
        return S.get(k, {}).get("stats") or {}

    def changed(k, label, unit="", pct=False):
        s = st(k)
        if not s or s.get("previous") is None or k in STALE_KEYS:
            return
        if pct:
            facts.append(f"{label}: {fmt(s['latest'])}{unit} in {s['latest_date'][:7]} "
                         f"({'+' if (s['pct_prev'] or 0) >= 0 else ''}{fmt(s['pct_prev'])}% vs prior; "
                         f"{'n/a' if s.get('yoy_pct') is None else ('+' if s['yoy_pct']>=0 else '') + fmt(s['yoy_pct']) + '% y/y'}).")
        else:
            facts.append(f"{label}: {fmt(s['latest'])}{unit} in {s['latest_date'][:7]}, "
                         f"{'up' if s['chg_prev'] > 0 else 'down' if s['chg_prev'] < 0 else 'unchanged'} "
                         f"{fmt(abs(s['chg_prev']))} from {fmt(s['previous'])}{unit} "
                         f"(historical percentile {s['percentile']:.0f}).")

    changed("ca_policy", "Bank of Canada policy rate", "%")
    changed("ca_mort5", "5-year conventional mortgage rate", "%")
    changed("ca_unrate", "Canadian unemployment rate", "%")
    changed("ca_starts", "Housing starts (SAAR, thousands)", "", pct=True)
    changed("ca_nhpi", "New Housing Price Index", "", pct=True)
    changed("ca_debt_di", "Household credit-market debt to disposable income", "%")
    changed("ca_mdsr", "Mortgage debt service ratio", "%")
    changed("ca_bis_real", "Real residential property prices (BIS index)", "", pct=True)
    changed("ca_mort_arrears", "Mortgage arrears rate", "%")

    stale = set(STALE_KEYS)

    def p(k):
        return None if k in stale else st(k).get("percentile")

    def lv(k):
        return None if k in stale else st(k).get("latest")

    def put(cond_support, cond_against, text):
        (support if cond_support else against if cond_against else mixed).append(text)

    mixed = []
    if p("ca_ptoi") is not None:
        put(p("ca_ptoi") >= 80, p("ca_ptoi") <= 50,
            f"Price-to-income is at the {ordinal(p('ca_ptoi'))} percentile of its history since {st('ca_ptoi')['hist_start'][:4]}.")
    if lv("ca_real_dd") is not None:
        put(lv("ca_real_dd") <= -10, lv("ca_real_dd") > -5,
            f"Real house prices are {abs(lv('ca_real_dd')):.1f}% below their peak.")
    if lv("ca_sahm") is not None:
        put(lv("ca_sahm") >= 0.5, lv("ca_sahm") < 0.3,
            f"Unemployment momentum gap is {lv('ca_sahm'):.2f} pp (0.5 pp is the level often associated with recessions).")
    if st("ca_mdsr").get("yoy_chg") is not None and "ca_mdsr" not in stale:
        c = st("ca_mdsr")["yoy_chg"]
        put(c > 0.1, c < -0.1, f"Mortgage debt service ratio {'rose' if c > 0 else 'fell'} {abs(c):.2f} pp over the past year "
                                f"to {st('ca_mdsr')['latest']:.2f}% ({ordinal(p('ca_mdsr'))} percentile).")
    if p("ca_debt_di") is not None:
        put(p("ca_debt_di") >= 80, p("ca_debt_di") <= 50,
            f"Household debt-to-income is {lv('ca_debt_di'):.1f}%, the {ordinal(p('ca_debt_di'))} percentile since 1990.")
    if lv("ca_mort_arrears") is not None:
        c = st("ca_mort_arrears").get("yoy_chg")
        put(c is not None and c > 0.02, c is not None and c <= 0,
            f"Mortgage arrears rate is {lv('ca_mort_arrears'):.2f}% "
            f"({'n/a' if c is None else f'{c:+.2f} pp'} y/y; history since 2015).")
    if lv("ca_rmcred_yoy") is not None:
        g_ = lv("ca_rmcred_yoy")
        put(g_ < 3, g_ >= 5, f"Residential mortgage credit is growing {g_:.1f}% y/y.")
    if lv("ca_gdp_yoy") is not None:
        g_ = lv("ca_gdp_yoy")
        put(g_ < 0.5, g_ >= 1.5, f"Real GDP is growing {g_:.1f}% y/y.")
    if lv("ca_resinv_yoy") is not None:
        g_ = lv("ca_resinv_yoy")
        put(g_ < -5, g_ > 2, f"Real residential investment is {g_:+.1f}% y/y.")

    ci = idx["CA"]
    headline = (f"Canadian Housing Bubble Risk Index: {ci['composite']} ({ci['classification']}), "
                f"data coverage {round(ci['coverage']*100)}%, confidence {ci['confidence']}."
                if ci["composite"] is not None else "Canadian composite index not published: insufficient coverage.")
    if ci.get("prev_month") is not None and ci["composite"] is not None:
        headline += f" Change vs prior month: {ci['composite'] - ci['prev_month']:+.1f}."
    return dict(headline=headline, facts=facts, supports_thesis=support, contradicts_thesis=against, mixed=mixed,
                caveat="Automatically generated from the latest official releases. Facts are observations; the two "
                       "evidence lists are rule-based interpretations, not forecasts.")


if __name__ == "__main__":
    main(offline="--offline" in sys.argv)
