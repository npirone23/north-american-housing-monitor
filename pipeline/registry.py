"""Data registry: every series the monitor ingests.

Each entry is verified against the source at retrieval time: the pipeline records the
title/vector the source itself returns, so an identifier that stops matching is flagged
in system health rather than silently trusted.

Fields
  key        internal id (stable, used by the frontend)
  name       display name
  country    CA | US
  group      dashboard section
  source     BoC Valet | Statistics Canada WDS | FRED
  sid        official identifier (Valet series name, StatCan table + coordinate, FRED id)
  freq       D | W | M | Q
  units      display units
  sa         seasonal adjustment status
  agg        how to collapse daily/weekly data to monthly for charts: mean | last
  scale      multiplier applied to raw values (e.g. StatCan scalar factor is recorded separately)
  higher     'risk' | 'safe' | None  -- which direction of the level indicates more risk
  notes      caveats
"""

VALET = "Bank of Canada Valet API"
STATCAN = "Statistics Canada Web Data Service"
FRED = "FRED (Federal Reserve Bank of St. Louis)"

BOC_TERMS = "https://www.bankofcanada.ca/terms/"
STATCAN_LICENCE = "Statistics Canada Open Licence (https://www.statcan.gc.ca/en/reference/licence)"
FRED_TERMS = "FRED terms of use; underlying source copyright applies (https://fred.stlouisfed.org/legal/)"

def V(key, name, sid, freq, units, group, agg="mean", sa="n/a", higher=None, notes=""):
    return dict(key=key, name=name, country="CA", group=group, source=VALET, sid=sid, freq=freq,
                units=units, sa=sa, agg=agg, higher=higher, notes=notes, licence=BOC_TERMS,
                url=f"https://www.bankofcanada.ca/valet/observations/{sid}/json")

def S(key, name, pid, coord, freq, units, group, sa, higher=None, notes="", country="CA"):
    tbl = f"{str(pid)[:2]}-{str(pid)[2:4]}-{str(pid)[4:8]}-01"
    return dict(key=key, name=name, country=country, group=group, source=STATCAN, sid=f"{tbl} [{coord}]",
                pid=pid, coord=coord, freq=freq, units=units, sa=sa, agg="mean", higher=higher,
                notes=notes, licence=STATCAN_LICENCE,
                url=f"https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid={pid}01")

def F(key, name, sid, freq, units, group, country="US", agg="mean", sa="n/a", higher=None, notes=""):
    return dict(key=key, name=name, country=country, group=group, source=FRED, sid=sid, freq=freq,
                units=units, sa=sa, agg=agg, higher=higher, notes=notes, licence=FRED_TERMS,
                url=f"https://fred.stlouisfed.org/series/{sid}")

SERIES = [
    # ---------------- Canada: rates & credit (Bank of Canada) ----------------
    V("ca_policy", "Bank of Canada policy rate (target overnight)", "V39079", "D", "%", "rates", agg="last"),
    V("ca_mort5_boc", "5-year conventional mortgage rate (chartered banks, weekly)", "V80691335", "W", "%", "rates",
      notes="Posted rate; typical contracted rates are lower."),
    V("ca_gov2", "Government of Canada 2-year benchmark yield", "BD.CDN.2YR.DQ.YLD", "D", "%", "rates"),
    V("ca_gov5", "Government of Canada 5-year benchmark yield", "BD.CDN.5YR.DQ.YLD", "D", "%", "rates"),
    V("ca_gov10", "Government of Canada 10-year benchmark yield", "BD.CDN.10YR.DQ.YLD", "D", "%", "rates"),
    V("ca_mort_arrears", "Mortgages in arrears, share of loans (TransUnion / BoC)", "FVI_LOANS_ARR_MTG", "Q", "%", "credit",
      higher="risk", notes="Bank of Canada Financial Vulnerability Indicators, from TransUnion credit-bureau data; history from 2015 only."),
    V("ca_cc_arrears", "Credit cards in arrears, share of loans (TransUnion / BoC)", "FVI_LOANS_ARR_CC", "Q", "%", "credit",
      higher="risk", notes="History from 2015 only."),
    V("ca_fin_stress", "Indebted households 60+ days behind on any credit (TransUnion / BoC)", "FVI_FIN_STRESS", "Q", "%",
      "credit", higher="risk", notes="History from 2015 only."),
    V("ca_cpi_trim", "CPI-trim (y/y)", "CPI_TRIM", "M", "% y/y", "macro"),
    V("ca_cpi_median", "CPI-median (y/y)", "CPI_MEDIAN", "M", "% y/y", "macro"),

    # ---------------- Canada: Statistics Canada ----------------
    S("ca_unrate", "Unemployment rate, Canada", 14100287, "1.7.1.1.1.1", "M", "%", "labour", "SA", higher="risk"),
    S("on_unrate", "Unemployment rate, Ontario", 14100287, "7.7.1.1.1.1", "M", "%", "labour", "SA", higher="risk"),
    S("ca_emp", "Employment, Canada", 14100287, "1.3.1.1.1.1", "M", "thousands", "labour", "SA"),
    S("ca_ft_emp", "Full-time employment, Canada", 14100287, "1.4.1.1.1.1", "M", "thousands", "labour", "SA"),
    S("ca_part", "Participation rate, Canada", 14100287, "1.8.1.1.1.1", "M", "%", "labour", "SA"),
    S("ca_cpi", "Consumer Price Index, all-items", 18100004, "2.2", "M", "index 2002=100", "macro", "NSA"),
    S("ca_cpi_rent", "CPI rent component", 18100004, "2.81", "M", "index 2002=100", "rental", "NSA"),
    S("ca_cpi_shelter", "CPI shelter component", 18100004, "2.79", "M", "index 2002=100", "rental", "NSA"),
    S("ca_nhpi", "New Housing Price Index, total (house and land)", 18100205, "1.1", "M", "index Dec 2016=100",
      "valuation", "NSA", notes="Builders' prices for new homes; not resale prices."),
    S("ca_starts", "Housing starts, all areas (SAAR)", 34100158, "1", "M", "thousand units SAAR", "supply", "SAAR",
      notes="CMHC data published via StatCan table 34-10-0158."),
    S("ca_permits_units", "Residential building permits, dwelling units created", 34100292, "1.4.1.2.2", "M",
      "units", "supply", "SA", notes="Table begins 2018; earlier history is in an archived table."),
    S("ca_mort5", "5-year conventional mortgage lending rate (CMHC)", 34100145, "1", "M", "%", "rates", "n/a",
      higher="risk", notes="Posted rate, monthly, history from 1951."),
    S("ca_resmort_bal", "Residential mortgage credit outstanding (households)", 36100639, "1.2.18", "M", "$ millions",
      "credit", "SA", notes="Replaces the Bank of Canada E2 credit measures discontinued in 2020."),
    S("ca_hhcredit_bal", "Total household credit liabilities", 36100639, "1.2.33", "M", "$ millions", "credit", "SA"),
    S("ca_debt_di", "Household credit market debt to disposable income", 38100235, "1.1.3", "Q", "%", "household",
      "n/a", higher="risk"),
    S("ca_debt_gdp", "Household debt to GDP", 38100235, "1.1.1", "Q", "%", "household", "n/a", higher="risk"),
    S("ca_equity_re", "Owners' equity as % of real estate", 38100235, "1.1.13", "Q", "%", "household", "n/a",
      higher="safe"),
    S("ca_dsr", "Household debt service ratio", 11100065, "1.1.22", "Q", "% of disposable income", "household",
      "SA", higher="risk"),
    S("ca_mdsr", "Household mortgage debt service ratio", 11100065, "1.1.23", "Q", "% of disposable income",
      "household", "SA", higher="risk"),
    S("ca_gdp_real", "Real GDP (chained 2017 $)", 36100104, "1.1.1.30", "Q", "$ millions SAAR", "macro", "SAAR"),
    S("ca_resinv_real", "Real residential investment (chained 2017 $)", 36100104, "1.1.1.12", "Q",
      "$ millions SAAR", "macro", "SAAR"),
    S("ca_resinv_nom", "Residential investment, current prices", 36100104, "1.2.1.12", "Q", "$ millions SAAR",
      "macro", "SAAR"),
    S("ca_gdp_nom", "GDP, current prices", 36100104, "1.2.1.30", "Q", "$ millions SAAR", "macro", "SAAR"),
    S("ca_cons_real", "Real household consumption (chained 2017 $)", 36100104, "1.1.1.2", "Q", "$ millions SAAR",
      "macro", "SAAR"),
    S("ca_hdi", "Household disposable income, current prices", 36100112, "1.1.29", "Q", "$ millions SAAR",
      "household", "SAAR"),
    S("ca_pop", "Population, Canada (quarterly estimate)", 17100009, "1", "Q", "persons", "macro", "n/a"),

    # ---------------- Cross-country standardized (BIS via FRED) ----------------
    F("ca_bis_real", "Real residential property prices, Canada (BIS)", "QCAR628BIS", "Q", "index 2010=100",
      "valuation", country="CA", sa="NSA",
      notes="BIS selected property price series; deflated by CPI. Used for Canada-U.S. comparisons."),
    F("ca_bis_nom", "Nominal residential property prices, Canada (BIS)", "QCAN628BIS", "Q", "index 2010=100",
      "valuation", country="CA", sa="NSA"),
    F("ca_hh_credit_gdp", "Credit to households, % of GDP, Canada (BIS)", "QCAHAM770A", "Q", "% of GDP",
      "household", country="CA", higher="risk", notes="BIS total credit statistics, adjusted for breaks."),
    F("us_bis_real", "Real residential property prices, U.S. (BIS)", "QUSR628BIS", "Q", "index 2010=100",
      "valuation", sa="NSA"),
    F("us_bis_nom", "Nominal residential property prices, U.S. (BIS)", "QUSN628BIS", "Q", "index 2010=100",
      "valuation", sa="NSA"),
    F("us_hh_credit_gdp", "Credit to households, % of GDP, U.S. (BIS)", "QUSHAM770A", "Q", "% of GDP",
      "household", higher="risk"),

    # ---------------- United States (FRED) ----------------
    F("us_cs_nat", "S&P CoreLogic Case-Shiller U.S. National Home Price Index", "CSUSHPINSA", "M",
      "index Jan 2000=100", "valuation", sa="NSA"),
    F("us_cs20", "S&P CoreLogic Case-Shiller 20-City Composite", "SPCS20RSA", "M", "index Jan 2000=100",
      "valuation", sa="SA"),
    F("us_fhfa", "FHFA All-Transactions House Price Index", "USSTHPI", "Q", "index 1980Q1=100", "valuation", sa="NSA"),
    F("us_exist_sales", "Existing home sales (NAR)", "EXHOSLUSM495S", "M", "units SAAR", "demand", sa="SAAR",
      notes="FRED only carries the most recent ~13 months due to NAR licensing; no long history."),
    F("us_new_sales", "New single-family home sales", "HSN1F", "M", "thousands SAAR", "demand", sa="SAAR"),
    F("us_new_inv", "New homes for sale (inventory)", "HNFSEPUSSA", "M", "thousands", "supply", sa="SA",
      higher="risk"),
    F("us_new_mos", "Months' supply of new houses", "MSACSR", "M", "months", "supply", sa="SA", higher="risk"),
    F("us_starts", "Housing starts, total", "HOUST", "M", "thousands SAAR", "supply", sa="SAAR"),
    F("us_permits", "Building permits, total", "PERMIT", "M", "thousands SAAR", "supply", sa="SAAR"),
    F("us_completions", "Housing completions, total", "COMPUTSA", "M", "thousands SAAR", "supply", sa="SAAR"),
    F("us_median_price", "Median sales price of houses sold (Census/HUD)", "MSPUS", "Q", "$", "valuation", sa="NSA",
      notes="Prompt listed MSPUS as 'median new-home price'; FRED defines it as median sales price of houses sold (new homes, Census/HUD)."),
    F("us_mort30", "30-year fixed mortgage rate (Freddie Mac PMMS)", "MORTGAGE30US", "W", "%", "rates", higher="risk"),
    F("us_mort15", "15-year fixed mortgage rate (Freddie Mac PMMS)", "MORTGAGE15US", "W", "%", "rates"),
    F("us_policy", "Federal funds effective rate", "FEDFUNDS", "M", "%", "rates"),
    F("us_gov2", "2-year Treasury yield", "DGS2", "D", "%", "rates"),
    F("us_gov10", "10-year Treasury yield", "DGS10", "D", "%", "rates"),
    F("us_10y2y", "10-year minus 2-year Treasury spread", "T10Y2Y", "D", "pp", "rates", higher="safe"),
    F("us_unrate", "Unemployment rate", "UNRATE", "M", "%", "labour", sa="SA", higher="risk"),
    F("us_claims", "Initial unemployment claims", "ICSA", "W", "claims", "labour", sa="SA"),
    F("us_payems", "Nonfarm payrolls", "PAYEMS", "M", "thousands", "labour", sa="SA"),
    F("us_cons_emp", "Construction employment", "USCONS", "M", "thousands", "labour", sa="SA"),
    F("us_gdp_real", "Real GDP", "GDPC1", "Q", "$ billions (2017) SAAR", "macro", sa="SAAR"),
    F("us_gdp_pc", "Real GDP per capita", "A939RX0Q048SBEA", "Q", "$ (2017)", "macro", sa="SAAR"),
    F("us_cpi", "CPI-U, all items", "CPIAUCSL", "M", "index 1982-84=100", "macro", sa="SA"),
    F("us_cpi_rent", "CPI-U rent of primary residence", "CUSR0000SEHA", "M", "index 1982-84=100", "rental", sa="SA"),
    F("us_dsr", "Household debt service ratio", "TDSP", "Q", "% of disposable income", "household", sa="SA",
      higher="risk"),
    F("us_mdsr", "Mortgage debt service ratio", "MDSP", "Q", "% of disposable income", "household", sa="SA",
      higher="risk"),
    F("us_saving", "Personal saving rate", "PSAVERT", "M", "%", "household", sa="SAAR", higher="safe"),
    F("us_dpi_real", "Real disposable personal income", "DSPIC96", "M", "$ billions (2017) SAAR", "household", sa="SAAR"),
    F("us_dpi_pc", "Disposable personal income per capita (nominal)", "A229RC0", "M", "$ SAAR", "household", sa="SAAR"),
    F("us_pop", "Population (monthly)", "POPTHM", "M", "thousands", "macro", sa="n/a"),
    F("us_delinq", "Single-family mortgage delinquency rate, commercial banks", "DRSFRMACBS", "Q", "%", "credit",
      sa="SA", higher="risk"),
    F("us_re_loans", "Real estate loans: residential, commercial banks", "RREACBW027SBOG", "W", "$ billions",
      "credit", sa="SA"),
    F("us_rent_vac", "Rental vacancy rate", "RRVRUSQ156N", "Q", "%", "rental", sa="NSA"),
    F("us_homeown", "Homeownership rate", "RHORUSQ156N", "Q", "%", "supply", sa="NSA"),
    F("us_resinv", "Private residential fixed investment", "PRFI", "Q", "$ billions SAAR", "macro", sa="SAAR"),
    F("us_fsi", "St. Louis Fed Financial Stress Index", "STLFSI4", "W", "index", "credit", higher="risk"),
    F("us_rec", "NBER recession indicator", "USREC", "M", "0/1", "macro",
      notes="Used only for recession shading on U.S. charts."),
]

BY_KEY = {s["key"]: s for s in SERIES}
