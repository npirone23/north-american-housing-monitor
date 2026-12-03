"""Validate a scheduled analyst note: python pipeline/check_note.py <YYYY-MM-DD>"""
import json
import os
import re
import sys

BRIEFS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site", "data", "briefs")


def check(date):
    n = json.load(open(os.path.join(BRIEFS, f"{date}.note.json")))
    errs = []
    if n.get("date") != date:
        errs.append("date field does not match file name")
    if not os.path.exists(os.path.join(BRIEFS, f"{date}.json")):
        errs.append("no rule-based brief exists for this date")
    if not isinstance(n.get("headline"), str) or not n["headline"].strip():
        errs.append("headline missing")
    paras = n.get("paragraphs")
    if not isinstance(paras, list) or not 1 <= len(paras) <= 6 or not all(isinstance(p, str) and p.strip() for p in paras):
        errs.append("paragraphs must be 1-6 non-empty strings")
    if not isinstance(n.get("watch", []), list) or len(n.get("watch", [])) > 6:
        errs.append("watch must be a list of at most 6 items")
    words = len(re.findall(r"\w+", " ".join([n.get("headline", "")] + (paras or []))))
    if not 60 <= words <= 400:
        errs.append(f"length {words} words is outside 60-400")
    if re.search(r"<\s*script|javascript:", json.dumps(n), re.I):
        errs.append("markup is not allowed")
    return errs


if __name__ == "__main__":
    e = check(sys.argv[1])
    print("OK" if not e else "FAIL: " + "; ".join(e))
    sys.exit(1 if e else 0)
