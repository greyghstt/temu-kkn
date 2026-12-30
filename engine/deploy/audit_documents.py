"""Read-only end-to-end audit. Only expose aggregate counters, never raw links."""
import argparse
from collections import Counter
import hashlib
import json
import sqlite3
from deploy.vision_archive import D, g, sources
from deploy.guide_hermes import MODEL, norm, source_hash, validate


def verify_coverage(record, pages):
    coverage = record.get("coverage")
    if coverage is None:
        return True  # legacy result without coverage metadata remains readable
    if not isinstance(coverage, dict) or coverage.get("status") != "complete":
        return False
    if coverage.get("pages_total") != len(pages):
        return False
    if (
        coverage.get("pages_readable", 0) + coverage.get("pages_unreadable", 0)
        != len(pages)
    ):
        return False
    if coverage.get("pages_covered") != coverage.get("pages_readable"):
        return False
    if coverage.get("chunks_done") != coverage.get("chunks_total"):
        return False
    if coverage.get("chars_covered") != coverage.get("chars_total"):
        return False
    if coverage.get("source_hash") != source_hash(
        {i + 1: text for i, text in enumerate(pages)}
    ):
        return False
    chunks = record.get("chunks")
    if isinstance(chunks, dict):
        done = [
            c
            for c in chunks.values()
            if isinstance(c, dict) and c.get("status") == "done"
        ]
        if len(done) != coverage.get("chunks_total"):
            return False
        if sum(c.get("chars", 0) for c in done) != coverage.get("chars_total"):
            return False
    return True


def verify_quotes(record, pages):
    if not verify_coverage(record, pages):
        return False
    facts = record.get("facts") or []
    if not isinstance(facts, list):
        return False
    page_map = {i + 1: text for i, text in enumerate(pages)}
    payload = dict(route=dict(model=MODEL, provider="routerplus"), facts=facts)
    try:
        kept = validate(payload, page_map)
        return len(kept) == len(facts) and all(
            norm(x["text"]) in norm(pages[x["page"] - 1]) for x in facts
        )
    except (AttributeError, IndexError, KeyError, ValueError, TypeError):
        return False


def audit(check_hash=False, *, legacy_strict=True):
    pdf, images = sources()
    ledger = g.read(g.CACHE / "sources.json")
    evidence = g.read(D / "evidence.json")
    results = g.read(g.CACHE / "hermes/results.json")
    urls = {u for row in g.postings().values() for u in row}
    expected = {f[:-4] for u in urls for f in g.files_for(ledger.get(u, {}))}
    review = Counter()
    counts = Counter()
    issues = Counter()
    legacy_backlog = Counter()
    if expected != set(pdf):
        issues["unindexed_sources"] = len(expected ^ set(pdf))
    for u in urls:
        rec = ledger.get(u, {})
        if not rec.get("file"):
            review[rec.get("reason") or "pending"] += 1
    with sqlite3.connect((D / "archive.sqlite").as_uri() + "?mode=ro", uri=True) as db:
        if db.execute("pragma quick_check").fetchone()[0] != "ok":
            issues["sqlite"] += 1
        for key, (kind, path, size) in {**pdf, **images}.items():
            counts[kind] += 1
            if check_hash:
                if not path.is_file() or path.is_symlink():
                    issues["missing_file"] += 1
                else:
                    with path.open("rb") as f:
                        if hashlib.file_digest(f, "sha256").hexdigest() != key:
                            issues["hash"] += 1
                        else:
                            counts["verified_hash"] += 1
            rows = db.execute(
                "select n,md,model from pages where digest=? order by n", (key,)
            ).fetchall()
            if [x[0] for x in rows] != list(range(1, size + 1)):
                issues[kind + "_pending_pages"] += 1
                continue
            if any(x[2] == "review/unreadable" for x in rows):
                review[kind + "_unreadable"] += 1
            pages = [x[1] for x in rows]
            md = D / "markdown" / kind / (key + ".md")
            body = md.read_bytes().decode("utf-8") if md.is_file() else ""
            if not body or any(
                "## Halaman " + str(n) + "\n\n" + t not in body for n, t, _ in rows
            ):
                issues["markdown"] += 1
            rec = (
                results.get(key + ".pdf", {})
                if kind == "pdf"
                else evidence.get(key, {})
            )
            lc = rec.get("local_coverage")
            if lc is None and not legacy_strict:
                issues[kind+"_local_pending"] += 1
            if lc is not None:
                pm = {n:t for n,t,_ in rows}
                checked = sum(m != "review/unreadable" and bool(t.strip()) and t.strip() != "[tidak terbaca]" for _,t,m in rows)
                lf=rec.get("local_facts")
                try:
                    valid_local = (isinstance(lc,dict) and lc.get("schema")==1 and lc.get("status")=="complete"
                        and lc.get("source_hash")==source_hash(pm) and lc.get("pages_total")==len(rows)
                        and lc.get("pages_checked")==checked and lc.get("pages_unreadable")==len(rows)-checked
                        and isinstance(lf,list) and len(validate(dict(route=dict(model=MODEL,provider="routerplus"),facts=lf),pm))==len(lf))
                except (TypeError,ValueError,KeyError,AttributeError): valid_local=False
                if valid_local:
                    counts[kind+"_local_complete"] += 1
                    counts[kind+"_local_pages"] += checked
                    counts[kind+"_local_facts"] += len(lf)
                else: issues[kind+"_local_mismatch"] += 1
            if (
                rec.get("error")
                or rec.get("engine", rec.get("model")) != MODEL
                or (kind == "pdf" and rec.get("method") != "vision")
            ):
                (issues if legacy_strict else legacy_backlog)[kind + "_analysis_pending"] += 1
            elif (
                isinstance(rec.get("coverage"), dict)
                and rec["coverage"].get("status") != "complete"
            ):
                (issues if legacy_strict else legacy_backlog)[kind+"_coverage_pending"] += 1
                counts[kind+"_partial"] += 1
            elif (
                isinstance(rec.get("coverage"), dict)
                and not verify_coverage(rec, pages)
            ):
                issues[kind+"_coverage_mismatch"] += 1
            elif not verify_quotes(rec, pages):
                issues[kind + "_quote_mismatch"] += 1
            else:
                counts[kind + "_checked"] += 1
                counts[kind + "_quotes"] += len(rec.get("facts", []))
                if isinstance(rec.get("coverage"), dict):
                    counts[kind+"_coverage_complete"] += 1
                    counts[kind+"_chunks"] += rec["coverage"].get("chunks_total", 0)
                else:
                    counts[kind+"_legacy_checked"] += 1
    return dict(
        links=len(urls),
        counts=dict(counts),
        review=dict(review),
        issues=dict(issues),
        legacy_backlog=dict(legacy_backlog),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hash", action="store_true")
    ap.add_argument("--legacy-strict",action="store_true",help="Require retired per-chunk AI extraction, for historical audit only")
    args=ap.parse_args()
    result = audit(args.hash,legacy_strict=args.legacy_strict)
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(bool(result["issues"]))
