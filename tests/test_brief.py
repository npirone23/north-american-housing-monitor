import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import brief  # noqa: E402

DASH = os.path.join(os.path.dirname(__file__), "..", "site", "data", "dashboard.json")


def _dash():
    return json.load(open(DASH))


def test_brief_reports_new_and_revised_since_previous():
    D = _dash()
    now = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
    first = brief.build(D, None, now)
    prev = json.loads(json.dumps(first))
    prev["date"] = "2026-12-02"
    k_new, k_rev = "ca_unrate", "ca_mort5"
    prev["snapshot"][k_new][0] = "2026-09-01"           # older period -> counts as new
    prev["snapshot"][k_rev][1] = prev["snapshot"][k_rev][1] + 0.5  # same period, different value -> revision
    b = brief.build(D, prev, now)
    kinds = {x["key"]: x["kind"] for x in b["changes"]["items"]}
    assert kinds.get(k_new) == "new" and kinds.get(k_rev) == "revised"
    assert len(kinds) == 2
    assert "unchanged from the previous brief" in b["lede"]


def test_brief_sentences_have_no_missing_values():
    b = brief.build(_dash(), None, datetime(2026, 12, 3, 12, tzinfo=timezone.utc))
    text = " ".join(p for s in b["sections"] for p in s["paragraphs"])
    assert "None" not in text and "nan" not in text.lower()
    assert b["sections"][0]["title"] == "Where things stand"


def test_brief_does_not_present_an_old_starts_figure_as_current():
    D = _dash()
    for k in ("tor", "van", "cgy", "edm", "mtl", "ott"):
        D["series"][f"r_{k}_start_12m_yoy"]["meta"]["latest_gap"] = "2026-11-01" if k == "tor" else None
    text = " ".join(brief.sec_supply(brief.Ctx(D))["paragraphs"])
    assert "Across Vancouver, Calgary, Edmonton, Montréal, Ottawa, 12-month starts" in text
    assert "No year-over-year figure for 12-month starts in Toronto:" in text
