"""Read-only end-to-end audit. Only expose aggregate counters, never raw links."""
import argparse
from collections import Counter
import hashlib
import json
import sqlite3
from deploy.vision_archive import D, g, sources
from deploy.guide_hermes import MODEL, norm, select_passages, validate


def verify_quotes(record, pages):
    facts = record.get("facts") or []
    if not isinstance(facts, list) or len(facts) > 8:
        return False
    passages = select_passages(pages, len(pages))
    payload = dict(route=dict(model=MODEL, provider="routerplus"), facts=facts)
    try:
        kept = validate(payload, passages)
        return len(kept) == len(facts) and all(
            norm(x["text"]) in norm(pages[x["page"]-1]) for x in facts
        )
    except (AttributeError, IndexError, KeyError, ValueError, TypeError):
        return False


def audit(check_hash=False):
    pdf, images = sources()
    ledger = g.read(g.CACHE/"sources.json")
    evidence = g.read(D/"evidence.json")
    results = g.read(g.CACHE/"hermes/results.json")
    urls = {u for row in g.postings().values() for u in row}
    expected = {f[:-4] for u in urls for f in g.files_for(ledger.get(u, {}))}
    review = Counter()
    counts = Counter()
    issues = Counter()
    if expected != set(pdf):
        issues["unindexed_sources"] = len(expected ^ set(pdf))
    for u in urls:
        rec = ledger.get(u, {})
        if not rec.get("file"):
            review[rec.get("reason") or "pending"] += 1
    with sqlite3.connect((D/"archive.sqlite").as_uri()+"?mode=ro",uri=True) as db:
        if db.execute("pragma quick_check").fetchone()[0] != "ok":
            issues["sqlite"] += 1
        for key, (kind, path, size) in {**pdf, **images}.items():
            counts[kind] += 1
            if check_hash:
                if not path.is_file() or path.is_symlink():
                    issues["missing_file"] += 1
                else:
                    with path.open("rb") as f:
                        if hashlib.file_digest(f,"sha256").hexdigest()!=key:
                            issues["hash"] += 1
                        else:
                            counts["verified_hash"] += 1
            rows = db.execute("select n,md,model from pages where digest=? order by n",(key,)).fetchall()
            if [x[0] for x in rows]!=list(range(1,size+1)):
                issues[kind+"_pending_pages"] += 1
                continue
            if any(x[2]=="review/unreadable" for x in rows):
                review[kind+"_unreadable"] += 1
            pages = [x[1] for x in rows]
            md = D/"markdown"/kind/(key+".md")
            body=md.read_bytes().decode("utf-8") if md.is_file() else ""
            if not body or any("## Halaman "+str(n)+"\n\n"+t not in body for n,t,_ in rows):
                issues["markdown"] += 1
            rec = results.get(key+".pdf",{}) if kind=="pdf" else evidence.get(key,{})
            if rec.get("error") or rec.get("engine",rec.get("model"))!=MODEL or (kind=="pdf" and rec.get("method")!="vision"):
                issues[kind+"_analysis_pending"] += 1
            elif not verify_quotes(rec,pages):
                issues[kind+"_quote_mismatch"] += 1
            else:
                counts[kind+"_checked"] += 1
                counts[kind+"_quotes"] += len(rec.get("facts",[]))
    return dict(links=len(urls),counts=dict(counts),review=dict(review),issues=dict(issues))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--hash", action="store_true")
    result=audit(ap.parse_args().hash)
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(bool(result["issues"]))
