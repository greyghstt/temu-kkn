import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from deploy.consolidate import CHANNEL, SOURCE, build, post_id

GUIDE = "a" * 64
POSTER = "b" * 64


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def fixture(root, web):
    (root / "data").mkdir(parents=True)
    db = sqlite3.connect(root / "data/radar.sqlite")
    db.executescript(
        """
        CREATE TABLE sources(source_key TEXT PRIMARY KEY, channel_url TEXT NOT NULL, channel_id TEXT, last_success TEXT, coverage TEXT NOT NULL DEFAULT 'unknown', cursor TEXT);
        CREATE TABLE posts(source_key TEXT NOT NULL, external_id TEXT NOT NULL, current_hash TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, PRIMARY KEY(source_key,external_id));
        CREATE TABLE revisions(source_key TEXT NOT NULL, external_id TEXT NOT NULL, revision_hash TEXT NOT NULL, published_at TEXT, body TEXT NOT NULL, media_json TEXT NOT NULL, source_url TEXT, provenance TEXT NOT NULL, received_at TEXT NOT NULL, withdrawn INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(source_key,external_id,revision_hash));
        CREATE TABLE outbox(event_key TEXT PRIMARY KEY, body TEXT NOT NULL);
        """
    )
    db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?)", (SOURCE, CHANNEL, "123@newsletter", "2026-12-27T00:00:00+00:00", "bounded", None))
    db.execute("INSERT INTO sources VALUES(?,?,?,?,?,?)", ("other", "https://example.org", None, None, "unknown", None))
    for eid, cur in (("post-1", "rev2"), ("post-2", "revB"), ("bad-1", "revX")):
        db.execute("INSERT INTO posts VALUES(?,?,?,?,?)", (SOURCE if eid != "bad-1" else "other", eid, cur, "2026-12-01T00:00:00+00:00", "2026-12-02T00:00:00+00:00"))
    rows = [
        (SOURCE, "post-1", "rev1", "2026-12-01T00:00:00+00:00", "SECRET_BODY_OLD", "[]", CHANNEL, "waha_history", "2026-12-01T00:00:00+00:00", 0),
        (SOURCE, "post-1", "rev2", "2026-12-02T00:00:00+00:00", "SECRET_BODY_CURRENT", "[]", CHANNEL, "waha_history", "2026-12-02T00:00:00+00:00", 0),
        (SOURCE, "post-2", "revB", "2026-12-03T00:00:00+00:00", "SECRET_BODY_WITHDRAWN", "[]", CHANNEL, "waha_event", "2026-12-03T00:00:00+00:00", 1),
        ("other", "bad-1", "revX", "2026-12-03T00:00:00+00:00", "SECRET_BODY_BAD", "[]", "https://example.org", "manual", "2026-12-03T00:00:00+00:00", 0),
    ]
    db.executemany("INSERT INTO revisions VALUES(?,?,?,?,?,?,?,?,?,?)", rows)
    db.execute("INSERT INTO outbox VALUES('k','SECRET_OUTBOX')")
    db.commit()
    db.close()

    cache = root / "data/guidebooks"
    write_json(cache / "sources.json", {"https://bit.ly/guide": {"file": GUIDE + ".pdf", "trail": ["https://secret-trail.example"], "time": 1}})
    write_json(cache / "analysis.json", {GUIDE + ".pdf": {"pages": 2, "method": "text", "evidence": [{"topic": "Prodi", "page": 1, "text": "ELINS diutamakan"}], "error": "SECRET_ERROR"}})
    write_json(cache / "index.json", {post_id("post-1"): {"status": "analyzed", "url": "https://bit.ly/guide", "pages": 2, "method": "text", "evidence": [{"topic": "Prodi", "page": 1, "text": "ELINS diutamakan"}], "updated": "2026-12-27"}})
    write_json(cache / "hermes/results.json", {GUIDE + ".pdf": {"method": "text", "model": "SECRET_MODEL", "facts": [{"topic": "Jadwal", "page": 2, "text": "Pendaftaran 31 Desember 2026"}], "error": "SECRET_HERMES_ERROR"}})
    vision = root / "data/vision"
    write_json(vision / "posters.json", {post_id("post-1"): {"version": "SECRET_VERSION", "meta": {"status": "local_verified", "sha256": POSTER, "filename": POSTER + ".jpg", "mimetype": "image/jpeg"}, "body": hashlib.sha256(b"SECRET_BODY_CURRENT").hexdigest()}})
    write_json(vision / "evidence.json", {POSTER: {"model": "SECRET_MODEL", "facts": [{"topic": "Syarat", "page": 1, "text": "Mahasiswa aktif"}], "error": "SECRET_POSTER_ERROR"}})
    archive = sqlite3.connect(vision / "archive.sqlite")
    archive.executescript(
        """
        CREATE TABLE documents(digest TEXT PRIMARY KEY, kind TEXT, total INTEGER, done INTEGER, updated INTEGER);
        CREATE TABLE pages(digest TEXT, n INTEGER, md TEXT NOT NULL, model TEXT, PRIMARY KEY(digest,n));
        """
    )
    archive.executemany("INSERT INTO documents VALUES(?,?,?,?,?)", [(GUIDE, "pdf", 2, 2, 123), (POSTER, "poster", 1, 1, 124)])
    archive.execute("INSERT INTO pages VALUES(?,?,?,?)", (GUIDE, 1, "SECRET_MARKDOWN", "SECRET_MODEL"))
    archive.commit()
    archive.close()

    write_json(web / "data.json", {
        "generatedAt": "2026-12-27T00:00:00+07:00",
        "items": [{
            "id": post_id("post-1"), "latestId": post_id("post-1"), "repeatCount": 2,
            "title": "Tim Satu", "location": "Desa A", "period": 2, "year": 2027,
            "kind": "recruitment", "kindLabel": "Rekrutmen", "deadline": "2026-12-31",
            "status": "open", "publishedAt": "2026-12-02T00:00:00+07:00",
            "province": "Bali", "region": "Bali & Nusa Tenggara", "hasLink": True,
            "applyUrl": "https://example.org/form", "guideUrl": "https://bit.ly/guide",
            "guideMethod": "text", "guidePages": 2, "guideAnalyzed": True, "hermes": True,
            "programs": ["ELINS"], "excludedPrograms": [], "clusters": ["Saintek"],
            "allPrograms": False, "topics": ["Prodi"],
            "search": "SECRET_SEARCH_BODY", "body": "SECRET_BODY_CURRENT",
            "guideFacts": [{"topic": "Prodi", "text": "SECRET_FACT"}],
        }],
        "aliases": {post_id("post-1-old"): post_id("post-1"), "unknown-alias": "unknown-target"},
    })
    write_json(web / "history.json", [
        {"id": post_id("post-1"), "latestId": post_id("post-1"), "publishedAt": "2026-12-02T00:00:00+07:00", "deadline": "2026-12-31", "title": "Tim Satu", "province": "Bali", "kindLabel": "Rekrutmen"},
        {"id": post_id("post-1-old"), "latestId": post_id("post-1"), "publishedAt": "2026-12-01T00:00:00+07:00", "deadline": "2026-12-31", "title": "Tim Satu", "province": "Bali", "kindLabel": "Rekrutmen"},
        {"id": "history-unknown", "latestId": "unknown-target", "publishedAt": "2026-12-01T00:00:00+07:00", "deadline": None, "title": "Unknown", "province": None, "kindLabel": None},
    ])


class ConsolidateTests(unittest.TestCase):
    def test_snapshot_joins_redacts_and_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, web = Path(tmp) / "radar", Path(tmp) / "web"
            fixture(root, web)
            radar_hash = hashlib.sha256((root / "data/radar.sqlite").read_bytes()).hexdigest()
            vision_hash = hashlib.sha256((root / "data/vision/archive.sqlite").read_bytes()).hexdigest()
            result = build(root, web)
            self.assertEqual(result["checks"], "ok")
            out = root / "data/consolidated.sqlite"
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
            self.assertEqual(hashlib.sha256((root / "data/radar.sqlite").read_bytes()).hexdigest(), radar_hash)
            self.assertEqual(hashlib.sha256((root / "data/vision/archive.sqlite").read_bytes()).hexdigest(), vision_hash)
            raw = out.read_bytes()
            for secret in (b"SECRET_BODY", b"SECRET_MARKDOWN", b"SECRET_SEARCH", b"SECRET_ERROR", b"SECRET_MODEL", b"SECRET_VERSION", b"SECRET_OUTBOX", b"secret-trail", b"SECRET_FACT"):
                self.assertNotIn(secret, raw)
            con = sqlite3.connect(out)
            try:
                self.assertEqual(con.execute("PRAGMA quick_check").fetchone(), ("ok",))
                self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertEqual(con.execute("SELECT count(*) FROM posts").fetchone()[0], 2)
                self.assertEqual(con.execute("SELECT count(*) FROM revisions").fetchone()[0], 3)
                self.assertEqual(con.execute("SELECT count(*) FROM revisions WHERE withdrawn=1").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT count(*) FROM revisions WHERE is_current=1").fetchone()[0], 2)
                self.assertEqual(con.execute("SELECT count(*) FROM documents").fetchone()[0], 2)
                self.assertEqual(con.execute("SELECT count(*) FROM post_documents").fetchone()[0], 2)
                self.assertEqual(con.execute("SELECT count(*) FROM evidence").fetchone()[0], 3)
                self.assertEqual(con.execute("SELECT count(*) FROM post_evidence").fetchone()[0], 3)
                self.assertEqual(con.execute("SELECT count(*) FROM events").fetchone()[0], 3)
                self.assertEqual(con.execute("SELECT count(*) FROM aliases").fetchone()[0], 3)
                self.assertEqual(con.execute("SELECT count(*) FROM web_items").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT known FROM web_ids WHERE id='unknown-target'").fetchone()[0], 0)
                self.assertEqual(con.execute("SELECT count(*) FROM reconciliation WHERE ok=0").fetchone()[0], 0)
                self.assertEqual(con.execute("SELECT count(*) FROM meta WHERE key IN ('foreign_key_check','quick_check') AND value='ok'").fetchone()[0], 2)
            finally:
                con.close()

    def test_processing_and_schedule_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,web=Path(tmp)/"radar",Path(tmp)/"web"
            fixture(root,web)
            p=root/"data/guidebooks/hermes/results.json"
            rec=json.loads(p.read_text())
            r=rec[GUIDE+".pdf"]
            hh="c"*64
            r["coverage"]={"schema":3,"source_hash":hh,"status":"partial","pages_total":2,"pages_readable":2,"pages_covered":1,"chunks_done":1,"chunks_total":2}
            r["local_coverage"]={"schema":1,"status":"complete","source_hash":hh,"pages_total":2,"pages_checked":2}
            r["local_facts"]=[{"topic":"Jadwal","page":1,"text":"Pendaftaran 31 Desember 2026"}]
            write_json(p,rec)
            data=json.loads((web/"data.json").read_text())
            data["items"][0]["events"]=[{"kind":"registration_close","date":"2026-12-31","source":"guide","revised":False}]
            write_json(web/"data.json",data)
            build(root,web)
            with sqlite3.connect(root/"data/consolidated.sqlite") as con:
                self.assertEqual(con.execute("select local_status,ai_status,local_facts from document_processing where digest=?",(GUIDE,)).fetchone(),("complete","partial",1))
                self.assertEqual(con.execute("select kind,date from schedule_events").fetchall(),[("registration_close","2026-12-31")])
                self.assertEqual(con.execute("select count(*) from evidence where source='guide_local'").fetchone()[0],1)

    def test_cli_stable_ids_and_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, web = Path(tmp) / "radar", Path(tmp) / "web"
            fixture(root, web)
            script = Path(__file__).resolve().parents[1] / "deploy/consolidate.py"
            for _ in range(2):
                proc = subprocess.run([sys.executable, str(script), "--root", str(root), "--web", str(web)], capture_output=True, text=True, check=True)
                self.assertEqual(json.loads(proc.stdout)["checks"], "ok")
            out = root / "data/consolidated.sqlite"
            self.assertEqual(list((root / "data").glob(".consolidated.*.tmp")), [])
            con = sqlite3.connect(out)
            try:
                ids = [tuple(r) for r in con.execute("SELECT post_id, revision_id FROM revisions ORDER BY revision_id")]
                ev = [r[0] for r in con.execute("SELECT evidence_id FROM evidence ORDER BY evidence_id")]
                self.assertEqual(len(ids), 3)
                self.assertEqual(len(ev), 3)
            finally:
                con.close()
            # Missing optional guide/vision files still produce a valid snapshot retaining unknowns.
            minimal_root, minimal_web = Path(tmp) / "min", Path(tmp) / "minweb"
            (minimal_root / "data").mkdir(parents=True)
            db = sqlite3.connect(minimal_root / "data/radar.sqlite")
            db.executescript("CREATE TABLE sources(source_key TEXT PRIMARY KEY, channel_url TEXT NOT NULL, last_success TEXT, coverage TEXT); CREATE TABLE posts(source_key TEXT, external_id TEXT, current_hash TEXT, first_seen TEXT, last_seen TEXT); CREATE TABLE revisions(source_key TEXT, external_id TEXT, revision_hash TEXT, published_at TEXT, source_url TEXT, provenance TEXT, received_at TEXT, withdrawn INTEGER);")
            db.execute("INSERT INTO sources VALUES(?,?,?,?)", (SOURCE, CHANNEL, None, "unknown"))
            db.execute("INSERT INTO posts VALUES(?,?,?,?,?)", (SOURCE, "p", "r", None, None))
            db.execute("INSERT INTO revisions VALUES(?,?,?,?,?,?,?,?)", (SOURCE, "p", "r", None, CHANNEL, "manual", None, 0))
            db.commit(); db.close()
            write_json(minimal_web / "data.json", {"items": [{"id": post_id("p"), "latestId": post_id("p"), "status": None}], "aliases": {"a": "missing-target"}})
            write_json(minimal_web / "history.json", [])
            res = build(minimal_root, minimal_web)
            self.assertEqual(res["documents"], 0)
            con = sqlite3.connect(minimal_root / "data/consolidated.sqlite")
            try:
                self.assertEqual(con.execute("SELECT count(*) FROM web_items WHERE status IS NULL").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT known FROM web_ids WHERE id='missing-target'").fetchone()[0], 0)
                self.assertEqual(con.execute("SELECT count(*) FROM reconciliation WHERE ok=0").fetchone()[0], 0)
            finally:
                con.close()


if __name__ == "__main__":
    unittest.main()
