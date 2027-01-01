"""Reject invalid counts and orphan groups before promotion."""

import html, json, re, sys
from pathlib import Path
from collections import Counter

root = Path(sys.argv[1])


def contact_expectation(contacts):
    total = len(contacts)
    roles = [c.get("role") for c in contacts]
    cluster_layout = total > 1 and all(roles)
    has_cluster = any(roles)
    if total == 1:
        layout, caption = "single", "1 CP"
    elif cluster_layout:
        layout, caption = "cluster", f"{total} CP per klaster"
    elif not has_cluster:
        layout, caption = "generic", f"{total} CP"
    else:
        layout, caption = "mixed", f"{total} CP"
    role_counts = Counter(role for role in roles if role)
    role_seen = Counter()
    generic_total = sum(1 for role in roles if not role)
    generic_index = 0
    pairs = []
    for role in roles:
        if role:
            role_seen[role] += 1
            label = f"{role} {role_seen[role]}" if role_counts[role] > 1 else role
            aria = f"Chat CP {label} via WhatsApp"
        elif total == 1:
            label, aria = "Chat", "Chat CP via WhatsApp"
        else:
            generic_index += 1
            if has_cluster:
                label = "Tim" if generic_total == 1 else f"Tim {generic_index}"
                aria = f"Chat CP {label} via WhatsApp"
            else:
                label = f"CP {generic_index}"
                aria = f"Chat CP {generic_index} via WhatsApp"
        pairs.append((label, aria))
    return layout, caption, pairs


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
contact_teams = 0
for i in items:
    contacts = i.get("contacts")
    assert isinstance(contacts, list) and len(contacts) <= 6, i["id"]
    seen_wa = set()
    page = (root / "oprec" / i["id"] / "index.html").read_text()
    for c in contacts:
        assert set(c) == {"role", "wa"} and "name" not in c, (i["id"], c)
        assert isinstance(c["wa"], str) and re.fullmatch(r"628[1-9]\d{7,10}", c["wa"]), (i["id"], c)
        assert c["wa"] not in seen_wa, (i["id"], c)
        seen_wa.add(c["wa"])
        assert c["role"] is None or re.fullmatch(r"(?:Saintek|Agro|Medika|Soshum|Umum|Agrokompleks)(?: & (?:Saintek|Agro|Medika|Soshum|Umum|Agrokompleks))*", c["role"])
        assert f'href="https://wa.me/{c["wa"]}"' in page, (i["id"], c["wa"])
    assert 'id="kontak"' not in page, i["id"]
    if contacts:
        contact_teams += 1
        layout, caption, pairs = contact_expectation(contacts)
        assert f'data-cp-layout="{layout}"' in page, (i["id"], layout)
        assert f'<span class="cp-label">{html.escape(caption)}</span>' in page, (i["id"], caption)
        assert page.count('class="action-divider"') == 1, i["id"]
        assert page.count('class="cp-button"') == len(contacts), i["id"]
        assert page.count('https://wa.me/') == len(contacts), i["id"]
        found = [
            (html.unescape(label), html.unescape(aria))
            for aria, label in re.findall(
                r'<a class="cp-button"[^>]*aria-label="([^"]*)"[^>]*>.*?<span>(.*?)</span></a>',
                page,
                re.S,
            )
        ]
        assert found == [(label, aria) for label, aria in pairs], (i["id"], found, pairs)
    else:
        assert 'class="cp-group"' not in page and 'class="action-divider"' not in page, i["id"]
        assert "https://wa.me/" not in page, i["id"]
for i in history:
    assert (root / "oprec" / i["id"] / "index.html").exists()
print("cohort ok", dict(Counter(i["status"] for i in items)), "contacts", contact_teams)
