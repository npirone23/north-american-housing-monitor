"""Retrieval from official sources. Each fetcher returns (pandas.Series, meta dict).

Nothing here fills, interpolates or fabricates values: missing observations stay missing.
"""
import io
import os
import time

import pandas as pd
import requests

UA = {"User-Agent": "north-american-housing-monitor/1.0 (open-source research dashboard)"}
SCALAR = {0: 1, 1: 10, 2: 100, 3: 1e3, 4: 1e4, 5: 1e5, 6: 1e6, 7: 1e7, 8: 1e8, 9: 1e9}

# FRED's keyless endpoint can answer slowly and refuse (HTTP 403) most requests. Without a cap,
# retrying all of its series outlasts the workflow's 30-minute limit and the whole day is lost.
FRED_BUDGET_S = 15 * 60
_fred_spent = 0.0


def _get(url, method="GET", tries=4, headers=UA, **kw):
    last = None
    for i in range(tries):
        try:
            r = requests.request(method, url, headers=headers, timeout=45, **kw)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} from {url}")
        except requests.RequestException as e:  # network error, retry with backoff
            last = e
        if i < tries - 1:
            time.sleep(2 ** i)
    raise last


def fetch_valet(sid):
    url = f"https://www.bankofcanada.ca/valet/observations/{sid}/json"
    try:
        r = _get(url, tries=2)
    except RuntimeError as e:
        # The Bank's web firewall sometimes answers 403 to cloud runners sending an unfamiliar
        # User-Agent; retry once with the library's default User-Agent before giving up.
        if "HTTP 403" not in str(e):
            raise
        r = _get(url, tries=2, headers=None)
    j = r.json()
    det = j["seriesDetail"][sid]
    rows = []
    for o in j["observations"]:
        v = o.get(sid, {}).get("v")
        if v in (None, ""):
            continue
        rows.append((o["d"], float(v)))
    s = pd.Series({pd.Timestamp(d): v for d, v in rows}, dtype=float).sort_index()
    meta = {"source_title": det.get("label"), "source_description": det.get("description"),
            "source_unit": det.get("metadata", {}).get("unit") if isinstance(det.get("metadata"), dict) else None,
            "release_time": None}
    return s, meta


def _pad_coord(coord):
    parts = coord.split(".")
    return ".".join(parts + ["0"] * (10 - len(parts)))


def fetch_statcan(pid, coord):
    c = _pad_coord(coord)
    r = _get("https://www150.statcan.gc.ca/t1/wds/rest/getDataFromCubePidCoordAndLatestNPeriods",
             method="POST", json=[{"productId": pid, "coordinate": c, "latestN": 20000}])
    res = [x for x in r.json() if x.get("status") == "SUCCESS" and x["object"].get("coordinate") == c]
    if not res:
        raise RuntimeError(f"StatCan returned no data for {pid} [{c}]")
    o = res[0]["object"]
    pts = o["vectorDataPoint"]
    data, rel = {}, None
    for p in pts:
        if p.get("value") is None:
            continue  # suppressed / not available: kept missing
        data[pd.Timestamp(p["refPer"])] = float(p["value"])
        rel = max(rel or "", p.get("releaseTime") or "")
    s = pd.Series(data, dtype=float).sort_index()
    title = None
    try:
        info = _get("https://www150.statcan.gc.ca/t1/wds/rest/getSeriesInfoFromVector", method="POST",
                    json=[{"vectorId": o["vectorId"]}]).json()[0]["object"]
        title = info.get("SeriesTitleEn")
    except Exception:
        pass
    scalar = pts[-1].get("scalarFactorCode", 0) if pts else 0
    return s, {"vector": f"v{o['vectorId']}", "source_title": title, "release_time": rel,
               "scalar_factor": SCALAR.get(scalar, 1)}


def fetch_fred(sid):
    """Fetch one FRED series, within a time budget shared by all FRED series in the run."""
    global _fred_spent
    if _fred_spent >= FRED_BUDGET_S:
        raise RuntimeError(f"skipped {sid}: FRED time budget for this run is used up")
    start = time.monotonic()
    try:
        return _fetch_fred(sid)
    finally:
        _fred_spent += time.monotonic() - start


def _fetch_fred(sid):
    key = os.environ.get("FRED_API_KEY")
    if key:  # official API (preferred when a free key is configured as a secret)
        j = _get("https://api.stlouisfed.org/fred/series/observations",
                 params={"series_id": sid, "api_key": key, "file_type": "json"}).json()
        obs = [(o["date"], o["value"]) for o in j["observations"] if o["value"] not in (".", "")]
        s = pd.Series({pd.Timestamp(d): float(v) for d, v in obs}, dtype=float).sort_index()
        return s, {"source_title": None, "release_time": None}
    # keyless public CSV endpoint; it stalls requests carrying unfamiliar custom User-Agents,
    # so the library's default User-Agent is used here
    r = _get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", tries=2, headers=None)
    if not r.text.startswith("observation_date"):
        raise RuntimeError(f"FRED did not return CSV for {sid}")
    df = pd.read_csv(io.StringIO(r.text), na_values=["."])
    df.columns = ["date", "value"]
    df = df.dropna()
    s = pd.Series(df["value"].astype(float).values, index=pd.to_datetime(df["date"])).sort_index()
    return s, {"source_title": None, "release_time": None}


def fetch(entry):
    if entry["source"].startswith("Bank of Canada"):
        return fetch_valet(entry["sid"])
    if entry["source"].startswith("Statistics Canada"):
        return fetch_statcan(entry["pid"], entry["coord"])
    return fetch_fred(entry["sid"])
