# North American Housing Monitor

Housing Market Risk, Credit Cycles & Macroeconomic Intelligence. A research terminal for testing whether
the Canadian housing market is deflating from a bubble, and how its cycle compares with the U.S. 2000s cycle.
Canada is the primary focus; the U.S. is monitored for comparison. Every number comes from an official
source and is traceable in the data registry.

## How it works

```
pipeline/registry.py  every series: source, official id, frequency, units, SA status, risk direction, licence
pipeline/fetch.py     Bank of Canada Valet, Statistics Canada WDS, FRED (keyless CSV, or API if FRED_API_KEY set)
pipeline/analytics.py percentiles, z-scores, drawdowns, trend, Sahm-style gap, Canadian mortgage maths
pipeline/risk.py      derived indicators + Housing Bubble Risk Index (CA and U.S.)
pipeline/compare.py   cycle-peak detection and the Canada-today vs U.S.-at-peak table
pipeline/build.py     fetch -> store CSV -> revision log -> validation -> derive -> site/data/dashboard.json
site/                 static front end (vanilla JS + Plotly), served by GitHub Pages
data/series/*.csv     full history of every series (git history = vintage record)
data/revisions.csv    every revised historical observation, with old/new values and detection date
data/fetch_log.csv    every retrieval attempt
.github/workflows/refresh.yml   daily 11:00 UTC: tests -> fetch -> commit data -> deploy Pages
```

## Operating procedures

* **Run locally:** `pip install -r requirements.txt && python pipeline/build.py && python -m http.server -d site 8000`
* **Rebuild without network:** `python pipeline/build.py --offline`
* **Tests:** `python -m pytest -q tests`
* **Manual refresh in production:** Actions -> "Daily data refresh and deploy" -> Run workflow.
* **A source fails:** the last good data is kept, the failure appears on the System Health page and in
  `data/fetch_log.csv`. Nothing is zero-filled or forward-filled to hide it.
* **A series is discontinued:** it shows as stale on System Health. Find the official replacement, verify it,
  update `pipeline/registry.py`, note it in the series' `notes`.
* **Add a series:** add one line to `pipeline/registry.py` (verify the identifier against the source first),
  then reference its key in `site/app.js`.
* **Optional FRED API key:** add a repository secret `FRED_API_KEY` (free at fred.stlouisfed.org). Recommended: the keyless
  endpoint has been slow since 2026-12-11 and has refused many requests since 2026-12-19.

## Methodology (risk index)

Indicator score = expanding-window historical percentile in the risk direction (no look-ahead within the
revised data). Category = mean of indicator scores; composite = weighted mean of covered categories
(valuation 25, supply/demand 20, mortgage/credit 20, employment 15, momentum 10, rental 10). The composite
is withheld when covered weight < 60%. Confidence: high >= 85%, medium >= 70%, low >= 60%. Full notes are on
the Risk Index and Data Sources pages of the site. It is a descriptive measure of how unusual conditions are,
not a crash probability.

## Data licences

Bank of Canada terms of use; Statistics Canada Open Licence; FRED terms of use (underlying copyright of
S&P CoreLogic Case-Shiller, NAR, BIS and others applies).
