"""Daily market brief: rule-based commentary generated from dashboard.json.

Every sentence is built from a published number and its observation date. Nothing is
forecast and no language model is used, so the same data always gives the same text.
Each day's brief is archived to site/data/briefs/<date>.json so the page can show history
and so the next run can report what changed since the previous brief.
"""
import json
import os
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("America/Toronto")
except Exception:  # pragma: no cover
    TZ = timezone(timedelta(hours=-5))

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


# ---------- formatting helpers ----------
def ordinal(x):
    n = int(round(x))
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def period(date, freq):
    """Human label for an observation date at the series' frequency."""
    if not date:
        return "n/a"
    y, m = int(date[:4]), int(date[5:7])
    if freq == "Q":
        return f"Q{(m - 1) // 3 + 1} {y}"
    if freq == "A":
        return str(y)
    return f"{MONTHS[m - 1]} {y}"


def num(v, d=1):
    if v is None:
        return "n/a"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:,.{d}f}"


def signed(v, d=1, unit=""):
    return "n/a" if v is None else f"{'+' if v >= 0 else '−'}{abs(v):,.{d}f}{unit}"


def band(score):
    """Words for a risk-direction percentile score (0-100)."""
    if score is None:
        return "unscored"
    if score >= 80:
        return "high"
    if score >= 60:
        return "elevated"
    if score <= 30:
        return "low"
    return "moderate"


class Ctx:
    def __init__(self, D):
        self.D = D
        self.S = D["series"]
        self.stale = set(D["health"].get("stale") or [])

    def st(self, k):
        s = self.S.get(k)
        if not s or k in self.stale:
            return None
        return s.get("stats")

    def meta(self, k):
        return (self.S.get(k) or {}).get("meta") or {}

    def when(self, k):
        s = self.st(k)
        return period(s["latest_date"], self.meta(k).get("freq")) if s else "n/a"

    def v(self, k):
        s = self.st(k)
        return None if s is None else s.get("latest")


# ---------- sections ----------
def key_numbers(c):
    rows = [
        ("ca_policy", "BoC policy rate", "%", 2, "chg"),
        ("ca_mort5", "5-yr conventional mortgage", "%", 2, "chg"),
        ("ca_unrate", "Unemployment rate", "%", 1, "chg"),
        ("ca_real_yoy", "Real house prices, y/y", "%", 1, "level"),
        ("r_ca_nhpi_yoy", "New home prices, y/y", "%", 1, "level"),
        ("r_ca_mos_new", "Months of unsold new homes", " mo", 1, "yoy"),
        ("ca_starts", "Housing starts (SAAR, 000s)", "", 0, "pct"),
        ("ca_mort_arrears", "Mortgage arrears rate", "%", 2, "yoy"),
    ]
    out = []
    for k, label, unit, d, mode in rows:
        s = c.st(k)
        if not s:
            continue
        if mode == "chg" and s.get("chg_prev") is not None:
            ch = f"{signed(s['chg_prev'], d)} vs prior"
        elif mode == "pct" and s.get("pct_prev") is not None:
            ch = f"{signed(s['pct_prev'], 1, '%')} vs prior"
        elif mode == "yoy" and s.get("yoy_chg") is not None:
            ch = f"{signed(s['yoy_chg'], d)} y/y"
        else:
            ch = ""
        out.append(dict(key=k, label=label, value=f"{num(s['latest'], d)}{unit}", change=ch,
                        period=c.when(k), percentile=s.get("percentile")))
    return out


def sec_overall(c, prev):
    ca, us = c.D["risk"]["CA"], c.D["risk"]["US"]
    if ca.get("composite") is None:
        return dict(title="Where things stand", tone="neutral", paragraphs=[
            "The Canadian composite is not published today because fewer than 60% of its indicators have current data."])
    cats = sorted([x for x in ca["categories"] if x.get("score") is not None], key=lambda x: -x["score"])
    top = ", ".join(f"{x['label'].lower()} ({x['score']:.0f})" for x in cats[:2])
    low = cats[-1]
    p = [f"Canada's Housing Bubble Risk Index stands at {ca['composite']:.1f} out of 100, classified "
         f"{ca['classification'].lower()}, with {round(ca['coverage'] * 100)}% data coverage. "
         f"The highest category risk scores are {top}; the lowest is "
         f"{low['label'].lower()} ({low['score']:.0f}). Scores are percentiles of each category's own history "
         f"in the risk direction (100 = most risky reading on record)."]
    bits = []
    for ref, lab in (("prev_month", "month"), ("prev_year", "year")):
        if ca.get(ref) is not None:
            dd = ca["composite"] - ca[ref]
            bits.append(f"unchanged on the {lab}" if abs(dd) < 0.05 else f"{signed(dd)} points on the {lab}")
    if prev and prev.get("snapshot", {}).get("_ca_composite") is not None:
        dd = ca["composite"] - prev["snapshot"]["_ca_composite"]
        bits.insert(0, "unchanged since the previous brief" if abs(dd) < 0.05
                    else f"{signed(dd)} since the previous brief")
    if bits:
        p.append("The index is " + ", ".join(bits) + ".")
    if us.get("composite") is not None:
        p.append(f"The U.S. index, built the same way from U.S. data, reads {us['composite']:.1f} "
                 f"({us['classification'].lower()}).")
    tone = "risk" if ca["composite"] >= 60 else "calm" if ca["composite"] < 40 else "mixed"
    return dict(title="Where things stand", tone=tone, paragraphs=p)


def sec_rates(c):
    p, sig = [], 0
    pol, m5 = c.st("ca_policy"), c.st("ca_mort5")
    if pol:
        y = pol.get("yoy_chg")
        txt = f"The Bank of Canada policy rate is {pol['latest']:.2f}%"
        if y is not None and abs(y) >= 0.01:
            txt += f", {'down' if y < 0 else 'up'} {abs(y):.2f} points from a year earlier"
            sig += -1 if y < 0 else 1
        p.append(txt + ".")
    if m5:
        ch24 = c.v("ca_mort5_chg24")
        txt = (f"The 5-year conventional mortgage rate was {m5['latest']:.2f}% in {c.when('ca_mort5')}"
               f" ({signed(m5.get('chg_prev'), 2)} on the month)")
        if ch24 is not None:
            txt += (f"; that is {abs(ch24):.2f} points {'higher' if ch24 > 0 else 'lower'} than two years earlier, "
                    f"which is roughly what a borrower renewing a 2-year-old mortgage faces")
            sig += 1 if ch24 > 0.25 else -1 if ch24 < -0.25 else 0
        p.append(txt + ".")
    md, arr = c.st("ca_mdsr"), c.st("ca_mort_arrears")
    if md:
        p.append(f"Households spent {md['latest']:.2f}% of disposable income on mortgage payments in {c.when('ca_mdsr')}, "
                 f"the {ordinal(md['percentile'])} percentile of its history"
                 + (f" ({signed(md['yoy_chg'], 2)} points y/y)." if md.get("yoy_chg") is not None else "."))
        sig += 1 if md["percentile"] >= 80 else 0
    if arr:
        y = arr.get("yoy_chg")
        p.append(f"The mortgage arrears rate is {arr['latest']:.2f}% ({c.when('ca_mort_arrears')}), "
                 f"{'up' if (y or 0) > 0 else 'down' if (y or 0) < 0 else 'flat'} "
                 f"{abs(y or 0):.2f} points from a year earlier. Arrears are low by historical standards but are a lagging signal.")
        sig += 1 if (y or 0) > 0.02 else 0
    return dict(title="Rates and mortgage credit", tone="risk" if sig >= 2 else "calm" if sig <= -1 else "mixed",
                paragraphs=p, keys=["ca_policy", "ca_mort5", "ca_mdsr", "ca_mort_arrears"])


def sec_prices(c):
    p, sig = [], 0
    ry, dd, pti, ptr = c.st("ca_real_yoy"), c.st("ca_real_dd"), c.st("ca_ptoi"), c.st("ca_ptr")
    if ry and dd:
        p.append(f"Real (inflation-adjusted) house prices were {signed(ry['latest'])}% year over year in "
                 f"{c.when('ca_real_yoy')} and sit {abs(dd['latest']):.1f}% below their peak (BIS index).")
        sig += 1 if ry["latest"] < 0 else 0
    nh = c.st("r_ca_nhpi_yoy")
    if nh:
        p.append(f"New home prices (StatCan NHPI) were {signed(nh['latest'])}% y/y in {c.when('r_ca_nhpi_yoy')}.")
        sig += 1 if nh["latest"] < 0 else 0
    if pti:
        txt = (f"Even after the decline, price-to-income is at the {ordinal(pti['percentile'])} percentile of its history "
               f"since {pti['hist_start'][:4]}")
        if ptr:
            txt += f" and price-to-rent at the {ordinal(ptr['percentile'])}"
        p.append(txt + ", so valuations remain stretched relative to incomes and rents.")
        sig += 1 if pti["percentile"] >= 80 else 0
    return dict(title="Prices and valuation", tone="risk" if sig >= 2 else "mixed",
                paragraphs=p, keys=["ca_real_yoy", "r_ca_nhpi_yoy", "ca_ptoi", "ca_ptr"])


def sec_supply(c):
    p, sig = [], 0
    stt, mos, un = c.st("ca_starts"), c.st("r_ca_mos_new"), c.st("r_ca_unabs_yoy")
    if stt:
        p.append(f"Housing starts ran at {num(stt['latest'], 0)} thousand units (SAAR) in {c.when('ca_starts')}, "
                 f"{signed(stt.get('pct_prev'))}% on the month and {signed(stt.get('yoy_pct'))}% on the year.")
    if mos:
        p.append(f"Unsold completed new homes across the CMAs equal {mos['latest']:.1f} months of recent absorptions, "
                 f"the {ordinal(mos['percentile'])} percentile of the series"
                 + (f", with the unsold stock {signed(un['latest'])}% y/y." if un else "."))
        sig += 1 if mos["percentile"] >= 80 else 0
    cmas = [("tor", "Toronto"), ("van", "Vancouver"), ("cgy", "Calgary"), ("edm", "Edmonton"), ("mtl", "Montréal"), ("ott", "Ottawa")]
    st12, no_base = [], []
    for k, n in cmas:
        key = f"r_{k}_start_12m_yoy"
        if c.v(key) is None:
            continue
        if c.meta(key).get("latest_gap"):  # the last calculable value is old; do not present it as current
            no_base.append(n)
        else:
            st12.append((n, c.v(key)))
    if st12:
        lo = min(st12, key=lambda x: x[1])
        hi = max(st12, key=lambda x: x[1])
        where = "the six largest metros" if len(st12) == len(cmas) else ", ".join(n for n, _ in st12)
        p.append(f"Across {where}, 12-month starts range from {signed(lo[1], 0)}% y/y in {lo[0]} "
                 f"to {signed(hi[1], 0)}% in {hi[0]}.")
    if no_base:
        p.append(f"No year-over-year figure for 12-month starts in {', '.join(no_base)}: "
                 "the source data is missing months needed for the comparison.")
    p.append("Resale listings and sales (CREA) are not included; see Data sources.")
    return dict(title="Supply and new-home inventory", tone="risk" if sig else "mixed", paragraphs=p,
                keys=["ca_starts", "r_ca_mos_new", "r_ca_unabs_yoy"])


def sec_rental(c):
    p, sig = [], 0
    vac, ask, rent = c.st("r_ca_vacancy"), c.st("r_ca_ask2_yoy"), c.st("ca_rent_yoy")
    if rent:
        p.append(f"CPI rent was {signed(rent['latest'])}% y/y in {c.when('ca_rent_yoy')}.")
    if ask:
        p.append(f"Asking rents for 2-bedroom units across the CMAs were {signed(ask['latest'])}% y/y in {c.when('r_ca_ask2_yoy')}.")
        sig += 1 if ask["latest"] < 0 else 0
    if vac:
        p.append(f"The purpose-built rental vacancy rate was {vac['latest']:.1f}% in the {c.when('r_ca_vacancy')} survey "
                 f"({signed(vac.get('yoy_chg'))} points y/y; CMHC surveys once a year in October).")
        sig += 1 if (vac.get("yoy_chg") or 0) > 0 else 0
    if sig >= 2:
        p.append("Softer rents and rising vacancy weaken the investor case for owning versus renting.")
    return dict(title="Rental market", tone="risk" if sig >= 2 else "mixed", paragraphs=p,
                keys=["ca_rent_yoy", "r_ca_ask2_yoy", "r_ca_vacancy"])


def sec_labour(c):
    p, sig = [], 0
    ur, sahm, gdp = c.st("ca_unrate"), c.st("ca_sahm"), c.st("ca_gdp_yoy")
    if ur:
        p.append(f"Unemployment was {ur['latest']:.1f}% in {c.when('ca_unrate')} ({signed(ur.get('chg_prev'))} points on the month, "
                 f"{signed(ur.get('yoy_chg'))} on the year).")
    if sahm:
        g = sahm["latest"]
        p.append(f"The unemployment momentum gap is {g:.2f} points; 0.5 is the level often associated with recessions"
                 + (", so the labour market is not signalling a downturn." if g < 0.3 else
                    ", and it is approaching that level." if g < 0.5 else ", and it is above that level."))
        sig += 1 if g >= 0.3 else -1
    if gdp:
        p.append(f"Real GDP {'grew' if gdp['latest'] >= 0 else 'shrank'} {abs(gdp['latest']):.1f}% y/y in {c.when('ca_gdp_yoy')}.")
        sig += 1 if gdp["latest"] < 0.5 else -1 if gdp["latest"] >= 1.5 else 0
    return dict(title="Jobs and the economy", tone="risk" if sig >= 1 else "calm" if sig <= -2 else "mixed",
                paragraphs=p, keys=["ca_unrate", "ca_sahm", "ca_gdp_yoy"])


def sec_breadth(c):
    b = c.D.get("breadth") or {}
    p, sig = [], 0
    parts = []
    for k, v in b.items():
        if not v.get("values"):
            continue
        last = v["values"][-1]
        n = sum(1 for f in (v.get("latest_flags") or {}).values() if f is not None)
        prev = v["values"][-2] if len(v["values"]) > 1 else None
        txt = f"{v['label'].lower()} in {last:.0f}% of {n} regions"
        if prev is not None and abs(last - prev) >= 1:
            txt += f" ({'up' if last > prev else 'down'} from {prev:.0f}%)"
        parts.append(txt)
        sig += 1 if last >= 60 else 0
    if parts:
        ld = max(v["latest_date"] for v in b.values() if v.get("latest_date"))
        p.append(f"As of {period(ld + '-01', 'M')}: " + "; ".join(parts) + ".")
        p.append("Breadth shows how widespread weakness is; a national average can hide a few markets doing most of the moving.")
    return dict(title="Regional breadth", tone="risk" if sig >= 2 else "mixed", paragraphs=p)


def sec_us(c):
    comp = c.D.get("compare") or {}
    rows = comp.get("rows") or []
    if not rows:
        return None
    less = [r["label"] for r in rows if r.get("vs_stage") == "less vulnerable"]
    more = [r["label"] for r in rows if r.get("vs_stage") == "more vulnerable"]
    p = [f"Aligning each country's price peak (U.S. {comp['us_peak'][:7]}, Canada {comp['ca_peak'][:7]}), Canada is "
         f"{comp['stage_months']} months past its peak. Compared with the U.S. at the same stage, Canada looks more "
         f"vulnerable on {len(more)} indicators and less vulnerable on {len(less)}."]
    if more:
        p.append("More vulnerable: " + "; ".join(more[:4]) + ".")
    if less:
        p.append("Less vulnerable: " + "; ".join(less[:4]) + ".")
    p.append("Similar readings do not mean the same outcome: mortgage structure, recourse and underwriting differ.")
    return dict(title="Canada versus the U.S. 2000s cycle", tone="mixed", paragraphs=p)


def sec_policy(c, today):
    items = (c.D.get("policies") or {}).get("items") or []
    p = []
    t = today.isoformat()
    soon = sorted([x for x in items if x.get("expires") and t < x["expires"] <= (today + timedelta(days=120)).isoformat()],
                  key=lambda x: x["expires"])
    for x in soon:
        days = (datetime.fromisoformat(x["expires"]).date() - today).days
        p.append(f"{x['name']} expires {x['expires']} ({days} days).")
    recent = sorted([x for x in items if x.get("announced") and x["announced"] >= (today - timedelta(days=45)).isoformat()],
                    key=lambda x: x["announced"], reverse=True)
    for x in recent:
        p.append(f"Announced {x['announced']}: {x['name']}. Status: {x.get('status') or x.get('legislated') or 'n/a'}")
    if not p:
        p.append("No tracked measure expires in the next 120 days and none was announced in the past 45 days.")
    return dict(title="Policy watch", tone="neutral", paragraphs=p)


def watchlist(c, today):
    w = []
    for i in c.D["risk"]["CA"]["indicators"]:
        if i.get("score") is not None and 75 <= i["score"] < 80:
            w.append(f"{i['label']} risk score is {i['score']:.0f}, close to the 80 'high' threshold.")
    g = c.v("ca_sahm")
    if g is not None and 0.3 <= g < 0.5:
        w.append(f"Unemployment momentum gap at {g:.2f}, approaching 0.5.")
    for k in sorted(c.stale):
        w.append(f"{c.meta(k).get('name', k)} is overdue for an update.")
    for x in (c.D.get("policies") or {}).get("items") or []:
        if x.get("expires") and today.isoformat() < x["expires"] <= (today + timedelta(days=45)).isoformat():
            w.append(f"{x['name']} expires {x['expires']}.")
    return w


def snapshot(c):
    snap = {}
    for k, s in c.S.items():
        if s["meta"].get("derived"):
            continue
        st = s.get("stats")
        if st:
            snap[k] = [st["latest_date"], st["latest"], st.get("previous")]
    snap["_ca_composite"] = c.D["risk"]["CA"].get("composite")
    snap["_us_composite"] = c.D["risk"]["US"].get("composite")
    return snap


def changes(c, prev, today):
    out = []
    if prev and prev.get("snapshot"):
        ps = prev["snapshot"]
        for k, s in c.S.items():
            if s["meta"].get("derived") or not s.get("stats") or k not in ps:
                continue
            st, old = s["stats"], ps[k]
            if st["latest_date"] > old[0]:
                kind = "new"
            elif st["latest_date"] == old[0] and old[1] is not None and abs(st["latest"] - old[1]) > 1e-9:
                kind = "revised"
            else:
                continue
            out.append(dict(key=k, name=s["meta"]["name"], kind=kind, period=period(st["latest_date"], s["meta"].get("freq")),
                            value=st["latest"], units=s["meta"].get("units", ""), prev_value=old[1] if kind == "revised" else st.get("previous"),
                            source=s["meta"].get("source", "")))
        basis = f"since the previous brief ({prev['date']})"
    else:
        lim = (today - timedelta(days=7)).isoformat()
        for k, s in c.S.items():
            r = s["meta"].get("release")
            if s["meta"].get("derived") or not s.get("stats") or not r or r[:10] < lim:
                continue
            st = s["stats"]
            out.append(dict(key=k, name=s["meta"]["name"], kind="new", period=period(st["latest_date"], s["meta"].get("freq")),
                            value=st["latest"], units=s["meta"].get("units", ""), prev_value=st.get("previous"),
                            source=s["meta"].get("source", "")))
        basis = "released in the past 7 days (Statistics Canada release dates; first brief, no earlier brief to compare)"
    # The BoC policy rate and daily yields roll into a month-to-date average; drop pure daily noise.
    out = [x for x in out if not (x["kind"] == "revised" and (c.meta(x["key"]).get("freq") == "D"))]
    out.sort(key=lambda x: (x["kind"] != "new", x["name"]))
    return dict(basis=basis, items=out)


def lede(c, ch, prev):
    ca = c.D["risk"]["CA"]
    n_new = sum(1 for x in ch["items"] if x["kind"] == "new")
    n_rev = sum(1 for x in ch["items"] if x["kind"] == "revised")
    if ca.get("composite") is None:
        head = "Canadian composite withheld (insufficient data coverage)."
    else:
        head = f"Canada's housing risk index is {ca['composite']:.1f} ({ca['classification'].lower()})"
        if prev and prev.get("snapshot", {}).get("_ca_composite") is not None:
            dd = ca["composite"] - prev["snapshot"]["_ca_composite"]
            head += ", unchanged from the previous brief" if abs(dd) < 0.05 else f", {signed(dd)} since the previous brief"
        head += "."
    news = (f" {n_new} new official data point{'s' if n_new != 1 else ''}" if n_new else " No new official data")
    news += f" and {n_rev} revision{'s' if n_rev != 1 else ''}" if n_rev else ""
    news += f" {ch['basis'].split(' (')[0]}."
    return head + news


def build(D, prev=None, now=None):
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(TZ).date()
    c = Ctx(D)
    ch = changes(c, prev, today)
    secs = [sec_overall(c, prev), sec_prices(c), sec_rates(c), sec_supply(c), sec_rental(c), sec_labour(c),
            sec_breadth(c), sec_us(c), sec_policy(c, today)]
    secs = [s for s in secs if s and s.get("paragraphs")]
    return dict(
        date=today.isoformat(), generated=now.strftime("%Y-%m-%dT%H:%MZ"), data_generated=D.get("generated"),
        previous=prev["date"] if prev else None, lede=lede(c, ch, prev), key_numbers=key_numbers(c),
        changes=ch, sections=secs, watch=watchlist(c, today),
        method=("Generated automatically from the official series on this site by fixed rules: each sentence states a "
                "published value and its period. It is descriptive, not a forecast or advice. Indicators moving together "
                "does not show that one causes another. Monthly and quarterly data change only when agencies publish, so "
                "many days show no change."),
        snapshot=snapshot(c),
    )


def write(D, site_data, now=None):
    """Build today's brief, archive it, and refresh the archive index. Returns the brief."""
    bdir = os.path.join(site_data, "briefs")
    os.makedirs(bdir, exist_ok=True)
    ipath = os.path.join(bdir, "index.json")
    index = json.load(open(ipath)) if os.path.exists(ipath) else []
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(TZ).date().isoformat()
    prior = [e for e in index if e["date"] < today]
    prev = None
    if prior:
        pd_ = max(prior, key=lambda e: e["date"])["date"]
        try:
            prev = json.load(open(os.path.join(bdir, f"{pd_}.json")))
        except Exception:
            prev = None
    b = build(D, prev, now)
    with open(os.path.join(bdir, f"{b['date']}.json"), "w") as f:
        json.dump(b, f, separators=(",", ":"), allow_nan=False)
    index = [e for e in index if e["date"] != b["date"]]
    index.append(dict(date=b["date"], lede=b["lede"], ca=D["risk"]["CA"].get("composite"),
                      n_new=sum(1 for x in b["changes"]["items"] if x["kind"] == "new")))
    index.sort(key=lambda e: e["date"], reverse=True)
    with open(ipath, "w") as f:
        json.dump(index, f, separators=(",", ":"))
    return b


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    sd = os.path.join(here, "..", "site", "data")
    D = json.load(open(os.path.join(sd, "dashboard.json")))
    b = write(D, sd)
    print(b["lede"])
    for s in b["sections"]:
        print("\n##", s["title"], f"[{s['tone']}]")
        for p in s["paragraphs"]:
            print(" ", p)
    print("\nWatch:", b["watch"])
    print("\nChanges:", len(b["changes"]["items"]), b["changes"]["basis"])
