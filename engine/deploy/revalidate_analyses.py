#!/usr/bin/env python3
"""Deterministically revalidate stored analyses with the current rules.

No model calls: previously stored model fields are re-checked against the
current source body and rule base. The source database is locked, backed up
with SQLite's backup API, and updated atomically. Outbox/queue state is not
changed and no notifications are sent.
"""
import argparse
import fcntl
import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from radar.intelligence import SCHEMA_KEYS, VERSION, classify, today  # noqa: E402
from radar.store import canonical, now  # noqa: E402

FIELDS = ("year", "period", "kind", "deadline", "tier", "eligibility", "team", "location", "roles", "theme")


def load_config():
    local = PROJECT / "config/local.json"
    path = local if local.is_file() else PROJECT / "config/default.json"
    return json.loads(path.read_text())


def backup_database(db, target):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(target, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
    os.close(fd)
    src = sqlite3.connect(db, timeout=10)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    return {"path": str(target), "sha256": digest, "bytes": target.stat().st_size}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(PROJECT / "data/radar.sqlite"))
    parser.add_argument("--backup")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.apply and not args.backup:parser.error("--apply requires a new --backup file")
    db = Path(args.db)
    cfg = load_config()
    lock = open(str(db) + ".lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    con = sqlite3.connect(db, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        backup = backup_database(db, args.backup) if args.apply and args.backup else None
        rows = con.execute(
            """SELECT a.queue_id, a.result, a.version, q.source_key, q.external_id,
                      q.revision_hash, r.body, r.withdrawn, r.published_at, p.current_hash
               FROM analyses a
               JOIN analysis_queue q ON q.id=a.queue_id
               JOIN revisions r ON r.source_key=q.source_key AND r.external_id=q.external_id
                                AND r.revision_hash=q.revision_hash
               JOIN posts p ON p.source_key=q.source_key AND p.external_id=q.external_id
               ORDER BY a.queue_id"""
        ).fetchall()
        changes = Counter()
        samples = []
        updates = []
        old_years, new_years = Counter(), Counter()
        for row in rows:
            old = json.loads(row["result"])
            old_years[old.get("year")] += 1
            stored = {k: old.get(k) for k in SCHEMA_KEYS if old.get(k) is not None}
            ev = old.get("evidence") if isinstance(old.get("evidence"), dict) else {}
            stored["evidence"] = {
                k: v for k, v in ev.items() if k in SCHEMA_KEYS and isinstance(v, str)
            }
            new = classify(
                row["body"],
                bool(row["withdrawn"]),
                cfg,
                today(),
                lambda body, config: stored,
                published_at=row["published_at"],
            )
            for k in ("poster_notes", "qr_links", "poster_unavailable"):
                if k in old:
                    new[k] = old[k]
            if new.get("poster_unavailable") and new.get("tier") == "high":
                new["tier"] = "review"
            new["mode"] = old.get("mode") or "rules"
            new_years[new.get("year")] += 1
            diffs = []
            for k in FIELDS:
                if old.get(k) != new.get(k):
                    changes[k] += 1
                    diffs.append(k)
            if diffs and len(samples) < 40:
                samples.append(
                    {
                        "queue_id": row["queue_id"],
                        "changed": diffs,
                        "old": {k: old.get(k) for k in diffs},
                        "new": {k: new.get(k) for k in diffs},
                    }
                )
            updates.append((canonical(new), now(), VERSION, row["queue_id"]))
        if args.apply:
            with con:
                con.executemany(
                    "UPDATE analyses SET result=?, evaluated_at=?, version=? WHERE queue_id=?",
                    updates,
                )
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        print(
            json.dumps(
                {
                    "applied": bool(args.apply),
                    "rows": len(rows),
                    "version": VERSION,
                    "backup": backup,
                    "changes": dict(changes),
                    "old_year_counts": {str(k): v for k, v in sorted(old_years.items(), key=lambda x: str(x[0]))},
                    "new_year_counts": {str(k): v for k, v in sorted(new_years.items(), key=lambda x: str(x[0]))},
                    "samples": samples,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        con.close()
        lock.close()


if __name__ == "__main__":
    main()
