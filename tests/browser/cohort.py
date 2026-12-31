"""Reject invalid counts and orphan groups before promotion."""

import json, sys
from pathlib import Path
from collections import Counter

root = Path(sys.argv[1])


def read(file):
    return json.loads((root / file).read_text())


meta = read("healthz")
items = read("data.json")["items"]
history = read("history.json")
provinces = {i["name"] for i in read("provinces.json")}
counts = Counter(i["latestId"] for i in history)
catalog = json.loads((Path(__file__).resolve().parents[2] / "assets/catalog.json").read_text())
valid_targets = {"program":{p["name"] for p in catalog},"faculty":{p["faculty"] for p in catalog},"cluster":{"Agro","Medika","Saintek","Soshum"}}
assert len(history) == meta["total"] == len(set(i["id"] for i in history))
assert len(counts) == meta["entries"] == len(items) > 0
assert sum(i["status"] == "open" for i in items) == meta["open"]
assert len(provinces) == 38
if "quality" in meta:
    q=meta["quality"]
    assert sum(q.get(k,0) for k in ("fullProfiles","identityOnly","provisionalProfiles","localFallback")) == len(items)
    assert q["deadlineUnknown"] == sum(i["status"]=="unknown" for i in items)
for i in items:
    assert i["year"] == 2027 and counts[i["id"]] == i["repeatCount"]
    assert not i["province"] or i["province"] in provinces
    assert i["status"] in ["open", "future", "unknown", "closed", "contact", "info"]
    assert (i["status"] == "open") == (root / "oprec" / (i["id"] + ".ics")).exists()
    assert all(r.get("order") is None for r in i.get("eligibilityRules", []))
    for r in i.get("eligibilityRules", []):
        if r["scope"] in valid_targets and r.get("target"):
            assert r["target"] in valid_targets[r["scope"]], (i["id"],r["scope"],r["target"])
    if i["status"] in ("contact","info"):
        assert not i["deadline"]
    if i["status"] == "future":
        assert i["starts"] or (i.get("recruitmentMode") == "upcoming" and not i["deadline"])
for i in history:
    assert (root / "oprec" / i["id"] / "index.html").exists()
print("cohort ok", dict(Counter(i["status"] for i in items)))
