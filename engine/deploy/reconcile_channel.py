#!/usr/bin/python3
"""Read-only channel reconciliation. Emits aggregate counts only; no content/URL/ID."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

from deploy import guidebooks as g
from radar.collector import Waha

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = "https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D"
BACKFILL = ROOT / "deploy/baileys-backfill/backfill.jsonl"
SAFE = re.compile(r"(?:[a-z][a-z0-9_-]{0,23}|[A-Z][A-Za-z0-9_]{0,23})")
HEX = re.compile(r"[0-9a-f]{8,}")


def label(value, default="other"):
    if isinstance(value, str) and SAFE.fullmatch(value) and not HEX.fullmatch(value):
        return value
    return default


def body(row):
    if isinstance(row, dict):
        value = row.get("body")
    elif isinstance(row, (tuple, list)) and len(row) > 1:
        value = row[1]
    else:
        value = None
    return value if isinstance(value, str) else ""


def validate_config(cfg):
    if not isinstance(cfg, dict) or cfg.get("source_key") != g.SOURCE or cfg.get("channel_url") != CHANNEL:
        raise ValueError("Unexpected source configuration")
    return cfg


def load_config(path):
    return validate_config(json.loads(Path(path).read_text(encoding="utf-8")))


def load_backfill(path):
    rows, texts = 0, Counter()
    try:
        with Path(path).open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                item = json.loads(line)
                rows += 1
                text = body(item)
                if text.strip():
                    texts[text] += 1
    except (OSError, ValueError) as exc:
        return {"error": label(type(exc).__name__, "Error")}
    return {"rows": rows, "texts": texts}


def load_waha(cfg):
    try:
        adapter = Waha(cfg)
        rows, texts = 0, Counter()
        for item in adapter.history(limit=100, pages=3):
            rows += 1
            text = body(item)
            if text.strip():
                texts[text] += 1
        return {"rows": rows, "texts": texts}
    except Exception as exc:
        return {"error": label(type(exc).__name__, "Error")}


def text_counts(source, current_texts):
    if "error" in source:
        return source
    texts = source["texts"]
    return {
        "rows": source["rows"],
        "texts": len(texts),
        "matched": sum(1 for text in texts if text in current_texts),
        "unmatched": sum(1 for text in texts if text not in current_texts),
        "matched_rows": sum(count for text, count in texts.items() if text in current_texts),
        "missing": sum(1 for text in current_texts if text not in texts),
    }


def link_summary(rows, cache):
    posts = g.postings(rows)
    posted = [url for urls in posts.values() for url in urls]
    unique = set(posted)
    ledger = g.read(Path(cache) / "sources.json")
    analysis = g.read(Path(cache) / "analysis.json")
    ledger = ledger if isinstance(ledger, dict) else {}
    analysis = analysis if isinstance(analysis, dict) else {}
    status, reasons = Counter(), Counter()
    for url in unique:
        rec = ledger.get(url)
        if not isinstance(rec, dict):
            status["pending"] += 1
            reasons["pending"] += 1
            continue
        if rec.get("variants"):
            status["downloaded"]+=1
            reasons["version-review"]+=1
            continue
        file = rec.get("file")
        res = analysis.get(file) if isinstance(file, str) else None
        if isinstance(res, dict):
            if res.get("evidence"):
                status["analyzed"] += 1
                continue
            if res.get("error") or res.get("method") == "ocr-error":
                status["error"] += 1
                reasons[label(res.get("error") or res.get("method"), "analysis_error")] += 1
                continue
            status["downloaded"] += 1
            reasons["no_evidence"] += 1
            continue
        if isinstance(file, str) and file:
            status["downloaded"] += 1
            reasons["analysis_pending"] += 1
            continue
        status["link"] += 1
        reasons[label(rec.get("reason"), "unknown")] += 1
    return {
        "posts": len(posts),
        "posted": len(posted),
        "unique": len(unique),
        "status": {key: status.get(key, 0) for key in ("analyzed", "downloaded", "link", "pending", "error")},
        "unresolved": dict(sorted(reasons.items())),
    }


def reconcile(rows, backfill_path, waha=None, cfg=None, cache=None):
    current_texts = {body(row) for row in rows if body(row).strip()}
    if waha is None:
        waha = load_waha(cfg)
    elif not (isinstance(waha, dict) and "error" in waha):
        texts, count = Counter(), 0
        for item in waha:
            count += 1
            text = body(item)
            if text.strip():
                texts[text] += 1
        waha = {"rows": count, "texts": texts}
    return {
        "current": {"rows": len(rows), "texts": len(current_texts)},
        "baileys": text_counts(load_backfill(backfill_path), current_texts),
        "waha": text_counts(waha, current_texts),
        "links": link_summary(rows, cache or g.CACHE),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    local = ROOT / "config/local.json"
    parser.add_argument("--config", type=Path, default=local if local.exists() else ROOT / "config/default.json")
    parser.add_argument("--backfill", type=Path, default=BACKFILL)
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    rows = g.current_rows()
    print(json.dumps(reconcile(rows, args.backfill, cfg=cfg), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
