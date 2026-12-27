import hashlib
import json
import sqlite3
from datetime import datetime, timezone

def now():
    return datetime.now(timezone.utc).isoformat()

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
 source_key TEXT PRIMARY KEY, channel_url TEXT NOT NULL,
 channel_id TEXT, last_success TEXT, coverage TEXT NOT NULL DEFAULT 'unknown',
 cursor TEXT
);
CREATE TABLE IF NOT EXISTS posts (
 source_key TEXT NOT NULL REFERENCES sources(source_key), external_id TEXT NOT NULL,
 current_hash TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
 PRIMARY KEY(source_key, external_id)
);
CREATE TABLE IF NOT EXISTS revisions (
 source_key TEXT NOT NULL, external_id TEXT NOT NULL, revision_hash TEXT NOT NULL,
 published_at TEXT, body TEXT NOT NULL, media_json TEXT NOT NULL, source_url TEXT,
 provenance TEXT NOT NULL, received_at TEXT NOT NULL, withdrawn INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(source_key, external_id, revision_hash),
 FOREIGN KEY(source_key,external_id) REFERENCES posts(source_key,external_id)
);
CREATE TABLE IF NOT EXISTS analysis_queue (
 id INTEGER PRIMARY KEY, source_key TEXT NOT NULL, external_id TEXT NOT NULL,
 revision_hash TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
 attempts INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
 UNIQUE(source_key,external_id,revision_hash),
 FOREIGN KEY(source_key,external_id,revision_hash)
 REFERENCES revisions(source_key,external_id,revision_hash)
);
CREATE TABLE IF NOT EXISTS runs (
 id INTEGER PRIMARY KEY, source_key TEXT NOT NULL REFERENCES sources(source_key),
 started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL,
 accepted INTEGER NOT NULL DEFAULT 0, duplicates INTEGER NOT NULL DEFAULT 0,
 detail TEXT
);
"""

def connect(path, cfg):
    conn=sqlite3.connect(path, timeout=10)
    conn.row_factory=sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    v=conn.execute("PRAGMA user_version").fetchone()[0]
    if v not in (0,1):
        conn.close()
        raise ValueError("Unsupported schema version")
    conn.executescript(SCHEMA)
    conn.execute("PRAGMA user_version=1")
    conn.execute("INSERT OR IGNORE INTO sources(source_key,channel_url,channel_id) VALUES(?,?,?)",
                 (cfg["source_key"],cfg["channel_url"],cfg.get("channel_id")))
    row=conn.execute("SELECT channel_url,channel_id FROM sources WHERE source_key=?",(cfg["source_key"],)).fetchone()
    if row[0]!=cfg["channel_url"] or (row[1] and row[1]!=cfg.get("channel_id")):
        conn.close()
        raise ValueError("Source binding mismatch")
    if cfg.get("channel_id") and not row[1]:
        conn.execute("UPDATE sources SET channel_id=? WHERE source_key=?",(cfg["channel_id"],cfg["source_key"]))
    conn.commit()
    return conn

def ingest(conn,cfg,items,coverage="manual_sample",cursor=None):
    key=cfg["source_key"]
    started=now()
    with conn:
        run=conn.execute("INSERT INTO runs(source_key,started,status) VALUES(?,?,'running')",(key,started)).lastrowid
    added=duplicates=0
    try:
        with conn:
            for item in items:
                if item["source_key"]!=key:
                    raise ValueError("Source not allowlisted")
                content={k:item[k] for k in ("body","media","withdrawn")}
                digest=hashlib.sha256(canonical(content).encode()).hexdigest()
                eid=item["external_id"]
                seen=now()
                conn.execute("INSERT OR IGNORE INTO posts VALUES(?,?,?,?,?)",(key,eid,digest,seen,seen))
                changed=conn.execute("""INSERT OR IGNORE INTO revisions
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                   (key,eid,digest,item["published_at"],item["body"],canonical(item["media"]),
                    item["source_url"],item["provenance"],seen,int(item["withdrawn"]))).rowcount
                if changed:
                    conn.execute("UPDATE posts SET current_hash=?,last_seen=? WHERE source_key=? AND external_id=?",
                                 (digest,seen,key,eid))
                    conn.execute("INSERT OR IGNORE INTO analysis_queue(source_key,external_id,revision_hash,created_at) VALUES(?,?,?,?)",
                                 (key,eid,digest,seen))
                    added+=1
                else:
                    conn.execute("UPDATE posts SET last_seen=? WHERE source_key=? AND external_id=?",(seen,key,eid))
                    duplicates+=1
            conn.execute("UPDATE sources SET last_success=?,coverage=?,cursor=COALESCE(?,cursor) WHERE source_key=?",
                         (now(),coverage,cursor,key))
            conn.execute("UPDATE runs SET finished=?,status='ok',accepted=?,duplicates=? WHERE id=?",
                         (now(),added,duplicates,run))
    except Exception as e:
        with conn:
            conn.execute("UPDATE runs SET finished=?,status='failed',detail=? WHERE id=?",(now(),type(e).__name__,run))
        raise
    return {"run_id":run,"new_revisions":added,"duplicates":duplicates,"coverage":coverage}
