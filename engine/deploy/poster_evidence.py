"""Select quoted evidence from bound, private poster Markdown transcripts.

Every readable page of a completed poster is split into bounded chunks with
guide_hermes.build_chunks; chunk state is persisted in evidence.json so cycles
can stop and resume without repeating model calls.  Legacy model-only records
remain readable while they are upgraded to schema version 3.
"""

import fcntl
import os
import sqlite3
import time

from deploy.vision_archive import connect, D, g
from deploy.guide_hermes import (
    DEFAULT_MAX_CHUNKS,
    MODEL,
    RETRY_SECONDS,
    SCHEMA_VERSION,
    ProviderRateLimit,
    _coverage_update,
    _needs_work as _guide_needs_work,
    _opencode_request,
    _prepare_states,
    _record_complete,
    _record_partial,
    build_chunks,
    validate,
)

METHOD = "vision"
SOURCE = "vision_markdown"
_ORIGINAL_CONNECT = connect


def _open_archive():
    path = D / "archive.sqlite"
    if connect is not _ORIGINAL_CONNECT:
        return connect(D)
    if path.is_file():
        return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    return connect(D)


def _poster_documents(con):
    try:
        rows = con.execute(
            "SELECT digest,total,done FROM documents WHERE kind='poster' "
            "ORDER BY updated DESC, digest"
        ).fetchall()
    except sqlite3.OperationalError:
        try:
            rows = con.execute(
                "SELECT digest,total,done FROM documents WHERE kind='poster' "
                "ORDER BY digest"
            ).fetchall()
        except sqlite3.OperationalError:
            return []
    return rows


def _poster_pages(con, key, total):
    try:
        rows = con.execute(
            "SELECT n,md,model FROM pages WHERE digest=? ORDER BY n", (key,)
        ).fetchall()
    except sqlite3.OperationalError:
        rows = [
            (n, md, "vision")
            for n, md in con.execute(
                "SELECT n,md FROM pages WHERE digest=? ORDER BY n", (key,)
            ).fetchall()
        ]
    if [row[0] for row in rows] != list(range(1, total + 1)):
        raise ValueError("incomplete vision pages")
    pages = {n: md for n, md, _ in rows}
    unreadable = {n for n, _, model in rows if model == "review/unreadable"}
    return pages, unreadable


def _needs_work(rec, now):
    if isinstance(rec, dict):
        retry = rec.get("retry", 0)
        if isinstance(retry, (int, float)) and retry > now:
            return False
    return _guide_needs_work(rec, {"method": METHOD}, now)


def _clean_record(rec):
    rec.pop("retry", None)
    return rec


def run(limit=6, max_chunks=DEFAULT_MAX_CHUNKS, seconds=180):
    db = _open_archive()
    out = D / "evidence.json"
    results = g.read(out)
    if not isinstance(results, dict):
        results = {}
    now = int(time.time())
    try:
        todo = []
        for digest, total, done in _poster_documents(db):
            if not isinstance(digest, str) or not digest:
                continue
            if type(total) is not int or type(done) is not int:
                continue
            if total < 1 or done != total:
                continue
            if _needs_work(results.get(digest), now):
                todo.append((digest, total))
        budget = max(0, int(max_chunks))
        until = time.monotonic() + seconds if seconds is not None else None
        selected = todo if limit is None else todo[: max(0, int(limit))]
        stop = False
        for digest, total in selected:
            if budget <= 0 or (until is not None and time.monotonic() > until):
                break
            old = results.get(digest, {})
            meta = {"method": METHOD}
            try:
                pages, unreadable = _poster_pages(db, digest, total)
                chunks, base = build_chunks(
                    pages,
                    total=total,
                    source=SOURCE,
                    unreadable=unreadable,
                )
                old_chunks = old.get("chunks") if isinstance(old, dict) else {}
                states = _prepare_states(chunks, old_chunks)
                coverage = _coverage_update(base, chunks, states, int(time.time()))
                rec = _clean_record(
                    _record_partial(old, meta, coverage, states, int(time.time()))
                )
                results[digest] = rec
                pending = [
                    c for c in chunks if states[c["id"]].get("status") != "done"
                ]
                if not pending:
                    coverage = _coverage_update(base, chunks, states, int(time.time()))
                    results[digest] = _clean_record(
                        _record_complete(
                            old, meta, coverage, states, chunks, int(time.time())
                        )
                    )
                    g.save(out, results)
                    print(
                        "validated",
                        METHOD,
                        len(results[digest]["facts"]),
                        flush=True,
                    )
                    continue
                for chunk in pending:
                    if budget <= 0 or (
                        until is not None and time.monotonic() > until
                    ):
                        stop = True
                        break
                    budget -= 1
                    data = _opencode_request(
                        {
                            "operation": "guide",
                            "pages": {chunk["page"]: chunk["text"]},
                        }
                    )
                    facts = validate(
                        data,
                        {chunk["page"]: chunk["text"]},
                        sources={chunk["page"]: pages[chunk["page"]]},
                    )
                    states[chunk["id"]].update(
                        status="done",
                        facts=facts,
                        at=int(time.time()),
                        attempts=states[chunk["id"]].get("attempts", 0) + 1,
                    )
                    states[chunk["id"]].pop("error", None)
                    states[chunk["id"]].pop("next", None)
                    coverage = _coverage_update(
                        base, chunks, states, int(time.time())
                    )
                    rec = _clean_record(
                        _record_partial(old, meta, coverage, states, int(time.time()))
                    )
                    results[digest] = rec
                    g.save(out, results)
                coverage = _coverage_update(base, chunks, states, int(time.time()))
                if coverage["status"] == "complete":
                    results[digest] = _clean_record(
                        _record_complete(
                            old, meta, coverage, states, chunks, int(time.time())
                        )
                    )
                    print(
                        "validated",
                        METHOD,
                        len(results[digest]["facts"]),
                        flush=True,
                    )
                else:
                    results[digest] = _clean_record(
                        _record_partial(old, meta, coverage, states, int(time.time()))
                    )
                    print(
                        "partial",
                        METHOD,
                        coverage["chunks_done"],
                        "/",
                        coverage["chunks_total"],
                        flush=True,
                    )
                g.save(out, results)
                if stop:
                    break
            except ProviderRateLimit:
                print("ProviderRateLimit: retry on next cycle", flush=True)
                break
            except Exception as exc:
                rec = results.get(digest)
                if not isinstance(rec, dict):
                    rec = dict(old) if isinstance(old, dict) else {}
                    results[digest] = rec
                if not isinstance(rec.get("facts"), list):
                    rec["facts"] = []
                rec.update(
                    method=METHOD,
                    engine=MODEL,
                    error=type(exc).__name__,
                    next=int(time.time() + RETRY_SECONDS),
                )
                rec.pop("retry", None)
                print("deferred", type(exc).__name__, flush=True)
                g.save(out, results)
                break
    finally:
        db.close()


if __name__ == "__main__":
    os.umask(0o077)
    with (D / "poster-evidence.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()
