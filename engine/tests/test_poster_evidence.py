import hashlib
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy import audit_documents as a
from deploy import guide_hermes as h
from deploy import poster_evidence as p
from deploy.guidebooks import save as save_json
from radar.intelligence import ProviderRateLimit


def response(*facts):
    return {"facts": facts, "route": {"model": h.MODEL, "provider": "routerplus"}}


def env(tmp, posters, legacy=None, done=None):
    vision = Path(tmp) / "vision"
    vision.mkdir(parents=True)
    db = sqlite3.connect(vision / "archive.sqlite")
    db.executescript(
        """
        CREATE TABLE documents(digest TEXT PRIMARY KEY,kind TEXT,total INTEGER,done INTEGER,updated INTEGER);
        CREATE TABLE pages(digest TEXT,n INTEGER,md TEXT NOT NULL,model TEXT,PRIMARY KEY(digest,n));
        """
    )
    for idx, (digest, pages) in enumerate(posters.items()):
        rows = []
        for n, item in enumerate(pages, 1):
            if isinstance(item, tuple):
                md, model = item
            else:
                md, model = item, "vision"
            rows.append((digest, n, md, model))
        total = len(rows)
        db.execute(
            "INSERT INTO documents VALUES(?,?,?,?,?)",
            (
                digest,
                "poster",
                total,
                total if done is None else done.get(digest, total),
                len(posters) - idx,
            ),
        )
        db.executemany("INSERT INTO pages VALUES(?,?,?,?)", rows)
    db.commit()
    db.close()
    if legacy is not None:
        save_json(vision / "evidence.json", legacy)
    return vision


class PosterEvidenceTests(unittest.TestCase):
    def test_full_chunk_coverage_multiple_pages_and_sanitization(self):
        digest = "a" * 64
        long_page = "\n".join(
            f"Syarat ke-{i} mahasiswa aktif wajib membawa portofolio."
            for i in range(1, 261)
        )
        long_page += (
            "\nHubungi 081234567890 atau tim@example.com"
            "\nKunjungi https://example.net"
        )
        page2 = "Pendaftaran 31 Desember 2026."
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(tmp, {digest: [long_page, page2]})
            db_path = vision / "archive.sqlite"
            before = hashlib.sha256(db_path.read_bytes()).hexdigest()
            payloads = []

            def fake(payload):
                payloads.append(payload)
                page = next(iter(payload["pages"]))
                text = payload["pages"][page]
                facts = []
                if "Syarat ke-1 mahasiswa" in text:
                    facts.append(
                        {
                            "topic": "Syarat",
                            "page": page,
                            "text": "Syarat ke-1 mahasiswa aktif wajib membawa portofolio.",
                        }
                    )
                if "Syarat ke-260 mahasiswa" in text:
                    facts.append(
                        {
                            "topic": "Syarat",
                            "page": page,
                            "text": "Syarat ke-260 mahasiswa aktif wajib membawa portofolio.",
                        }
                    )
                if "Pendaftaran 31 Desember 2026." in text:
                    facts.append(
                        {
                            "topic": "Jadwal",
                            "page": page,
                            "text": "Pendaftaran 31 Desember 2026.",
                        }
                    )
                return response(*facts)

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run(max_chunks=20)
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["schema"], h.SCHEMA_VERSION)
                self.assertEqual(rec["method"], "vision")
                self.assertEqual(rec["model"], h.MODEL)
                self.assertEqual(rec["engine"], h.MODEL)
                cov = rec["coverage"]
                self.assertEqual(cov["status"], "complete")
                self.assertEqual(cov["pages_total"], 2)
                self.assertEqual(cov["pages_readable"], 2)
                self.assertEqual(cov["pages_unreadable"], 0)
                self.assertEqual(cov["pages_covered"], cov["pages_readable"])
                self.assertEqual(cov["chunks_done"], cov["chunks_total"])
                self.assertEqual(cov["chars_covered"], cov["chars_total"])
                self.assertEqual(
                    cov["source_hash"], h.source_hash({1: long_page, 2: page2})
                )
                self.assertGreater(cov["chars_total"], 12500)
                self.assertGreater(cov["chunks_total"], 2)
                self.assertTrue(
                    all(
                        c["chars"] <= h.MAX_CHUNK_CHARS
                        for c in rec["chunks"].values()
                    )
                )
                texts = [x["text"] for x in rec["facts"]]
                self.assertEqual(len(texts), len(set(texts)))
                self.assertIn(
                    "Syarat ke-1 mahasiswa aktif wajib membawa portofolio.", texts
                )
                self.assertIn(
                    "Syarat ke-260 mahasiswa aktif wajib membawa portofolio.", texts
                )
                self.assertIn("Pendaftaran 31 Desember 2026.", texts)
                self.assertEqual(
                    {x["page"] for x in rec["facts"] if x["topic"] == "Syarat"},
                    {1},
                )
                self.assertEqual(
                    [x["page"] for x in rec["facts"] if x["topic"] == "Jadwal"],
                    [2],
                )
                self.assertEqual(len(payloads), cov["chunks_total"])
                self.assertEqual(
                    len({json.dumps(x, sort_keys=True) for x in payloads}),
                    len(payloads),
                )
                for payload in payloads:
                    self.assertEqual(set(payload), {"operation", "pages"})
                    self.assertEqual(payload["operation"], "guide")
                    self.assertEqual(len(payload["pages"]), 1)
                    body = next(iter(payload["pages"].values()))
                    self.assertNotIn("081234567890", body)
                    self.assertNotIn("tim@example.com", body)
                    self.assertNotIn("https://example.net", body)
                self.assertTrue(a.verify_quotes(rec, [long_page, page2]))
                # Completed schema-3 record is not sent to the model again.
                p.run(max_chunks=20)
                self.assertEqual(len(payloads), cov["chunks_total"])
            self.assertEqual(
                hashlib.sha256(db_path.read_bytes()).hexdigest(), before
            )

    def test_resume_partial_retains_legacy_facts_and_upgrades_once(self):
        digest = "b" * 64
        page1 = "\n".join(
            [
                "Syarat ke-1 mahasiswa aktif wajib membawa portofolio.",
                "Syarat ke-2 mahasiswa aktif wajib membawa portofolio.",
            ]
            + [
                f"Syarat ke-{i} mahasiswa aktif wajib membawa portofolio."
                for i in range(3, 180)
            ]
        )
        page2 = "Pendaftaran 31 Desember 2026."
        old_fact = {
            "topic": "Syarat",
            "page": 1,
            "text": "Syarat ke-2 mahasiswa aktif wajib membawa portofolio.",
        }
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(
                tmp,
                {digest: [page1, page2]},
                legacy={digest: {"model": h.MODEL, "facts": [old_fact]}},
            )
            calls = []

            def fake(payload):
                calls.append(payload)
                page = next(iter(payload["pages"]))
                text = payload["pages"][page]
                facts = []
                if "Syarat ke-1 mahasiswa" in text:
                    facts.append(
                        {
                            "topic": "Syarat",
                            "page": page,
                            "text": "Syarat ke-1 mahasiswa aktif wajib membawa portofolio.",
                        }
                    )
                if "Syarat ke-179 mahasiswa" in text:
                    facts.append(
                        {
                            "topic": "Syarat",
                            "page": page,
                            "text": "Syarat ke-179 mahasiswa aktif wajib membawa portofolio.",
                        }
                    )
                if "Pendaftaran 31 Desember 2026." in text:
                    facts.append(
                        {
                            "topic": "Jadwal",
                            "page": page,
                            "text": "Pendaftaran 31 Desember 2026.",
                        }
                    )
                return response(*facts)

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run(max_chunks=1)
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["schema"], h.SCHEMA_VERSION)
                self.assertEqual(rec["coverage"]["status"], "partial")
                self.assertEqual(rec["coverage"]["chunks_done"], 1)
                self.assertEqual(rec["facts"], [old_fact])
                self.assertEqual(len(calls), 1)
                p.run(max_chunks=1)
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["coverage"]["status"], "partial")
                self.assertEqual(rec["coverage"]["chunks_done"], 2)
                self.assertEqual(rec["facts"], [old_fact])
                self.assertEqual(len(calls), 2)
                for _ in range(10):
                    p.run(max_chunks=1)
                    rec = json.loads((vision / "evidence.json").read_text())[digest]
                    if rec["coverage"]["status"] == "complete":
                        break
                self.assertEqual(rec["coverage"]["status"], "complete")
                self.assertEqual(
                    rec["coverage"]["chunks_done"], rec["coverage"]["chunks_total"]
                )
                self.assertEqual(
                    rec["coverage"]["pages_covered"], rec["coverage"]["pages_readable"]
                )
                self.assertEqual(rec["method"], "vision")
                self.assertEqual(rec["model"], h.MODEL)
                self.assertEqual(rec["engine"], h.MODEL)
                texts = [x["text"] for x in rec["facts"]]
                self.assertEqual(len(texts), len(set(texts)))
                self.assertIn(
                    "Syarat ke-1 mahasiswa aktif wajib membawa portofolio.", texts
                )
                self.assertIn(
                    "Syarat ke-179 mahasiswa aktif wajib membawa portofolio.", texts
                )
                self.assertIn("Pendaftaran 31 Desember 2026.", texts)
                self.assertNotIn(old_fact["text"], texts)
                self.assertEqual(len(calls), rec["coverage"]["chunks_total"])
                self.assertEqual(
                    len({json.dumps(x, sort_keys=True) for x in calls}),
                    len(calls),
                )
                p.run(max_chunks=1)
                self.assertEqual(len(calls), rec["coverage"]["chunks_total"])

    def test_old_schema_record_reprocessed_once(self):
        digest = "c" * 64
        source = "Syarat mahasiswa aktif wajib membawa portofolio."
        old_fact = {"topic": "Syarat", "page": 1, "text": source}
        chunks, base = h.build_chunks({1: source}, total=1)
        states = {
            chunks[0]["id"]: {
                "schema": h.SCHEMA_VERSION - 1,
                "page": 1,
                "index": 0,
                "sha256": chunks[0]["sha256"],
                "chars": chunks[0]["chars"],
                "status": "done",
                "facts": [old_fact],
            }
        }
        cov = h._coverage_update(base, chunks, states, 1)
        old = {
            "schema": h.SCHEMA_VERSION - 1,
            "method": "vision",
            "model": h.MODEL,
            "engine": h.MODEL,
            "facts": [old_fact],
            "coverage": dict(cov, schema=h.SCHEMA_VERSION - 1),
            "chunks": states,
        }
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(tmp, {digest: [source]}, legacy={digest: old})
            calls = []

            def fake(payload):
                calls.append(payload)
                return response(old_fact)

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run(max_chunks=1)
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["schema"], h.SCHEMA_VERSION)
                self.assertEqual(rec["coverage"]["schema"], h.SCHEMA_VERSION)
                self.assertEqual(rec["coverage"]["status"], "complete")
                self.assertEqual(rec["facts"], [old_fact])
                self.assertEqual(len(calls), 1)
                p.run(max_chunks=1)
                self.assertEqual(len(calls), 1)

    def test_error_retains_facts_and_chunks_and_resumes(self):
        digest = "d" * 64
        page1 = "Syarat mahasiswa aktif wajib membawa portofolio."
        page2 = "Pendaftaran 31 Desember 2026."
        old_fact = {"topic": "Syarat", "page": 1, "text": page1}
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(
                tmp,
                {digest: [page1, page2]},
                legacy={digest: {"model": h.MODEL, "facts": [old_fact]}},
            )
            calls = []
            fail = [True]

            def fake(payload):
                calls.append(payload)
                page = next(iter(payload["pages"]))
                text = payload["pages"][page]
                if "Pendaftaran" in text and fail[0]:
                    saved = json.loads((vision / "evidence.json").read_text())[digest]
                    self.assertEqual(saved["coverage"]["chunks_done"], 1)
                    self.assertEqual(saved["facts"], [old_fact])
                    fail[0] = False
                    raise RuntimeError("boom")
                facts = []
                if page1 in text:
                    facts.append({"topic": "Syarat", "page": page, "text": page1})
                if page2 in text:
                    facts.append({"topic": "Jadwal", "page": page, "text": page2})
                return response(*facts)

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run()
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["error"], "RuntimeError")
                self.assertGreater(rec["next"], int(time.time()))
                self.assertEqual(rec["coverage"]["chunks_done"], 1)
                self.assertEqual(rec["facts"], [old_fact])
                self.assertEqual(len(calls), 2)
                results = json.loads((vision / "evidence.json").read_text())
                rec.pop("next", None)
                results[digest] = rec
                save_json(vision / "evidence.json", results)
                p.run()
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["coverage"]["status"], "complete")
                self.assertNotIn("error", rec)
                self.assertNotIn("next", rec)
                self.assertEqual(len(calls), 3)
                self.assertEqual(
                    sum(
                        1
                        for payload in calls
                        if page1 in next(iter(payload["pages"].values()))
                    ),
                    1,
                )
                self.assertEqual(
                    {x["text"] for x in rec["facts"]}, {page1, page2}
                )

    def test_provider_rate_limit_stops_cycle_and_resumes(self):
        first = "e" * 64
        second = "f" * 64
        page1 = "Syarat mahasiswa aktif wajib membawa portofolio."
        page2 = "Pendaftaran 31 Desember 2026."
        other = "Tema KKN tahun ini adalah Digitalisasi Desa."
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(
                tmp,
                {first: [page1, page2], second: [other]},
            )
            calls = []
            limited = [True]

            def fake(payload):
                calls.append(payload)
                page = next(iter(payload["pages"]))
                text = payload["pages"][page]
                if "Pendaftaran" in text and limited[0]:
                    limited[0] = False
                    raise ProviderRateLimit("busy")
                facts = []
                if page1 in text:
                    facts.append({"topic": "Syarat", "page": page, "text": page1})
                if page2 in text:
                    facts.append({"topic": "Jadwal", "page": page, "text": page2})
                if other in text:
                    facts.append({"topic": "Tema", "page": page, "text": other})
                return response(*facts)

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run()
                results = json.loads((vision / "evidence.json").read_text())
                self.assertEqual(len(calls), 2)
                self.assertEqual(set(results), {first})
                rec = results[first]
                self.assertEqual(rec["coverage"]["status"], "partial")
                self.assertEqual(rec["coverage"]["chunks_done"], 1)
                self.assertNotIn("error", rec)
                self.assertNotIn("next", rec)
                p.run()
                results = json.loads((vision / "evidence.json").read_text())
                self.assertEqual(set(results), {first, second})
                self.assertEqual(
                    results[first]["coverage"]["status"], "complete"
                )
                self.assertEqual(
                    results[second]["coverage"]["status"], "complete"
                )
                self.assertEqual(len(calls), 4)
                self.assertEqual(
                    sum(
                        1
                        for payload in calls
                        if page1 in next(iter(payload["pages"].values()))
                    ),
                    1,
                )

    def test_provider_rate_limit_first_call_preserves_legacy_facts(self):
        digest = "1" * 64
        source = "Syarat mahasiswa aktif wajib membawa portofolio."
        old_fact = {"topic": "Syarat", "page": 1, "text": source}
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(
                tmp,
                {digest: [source]},
                legacy={digest: {"model": h.MODEL, "facts": [old_fact]}},
            )
            calls = []

            def fake(payload):
                calls.append(payload)
                raise ProviderRateLimit("busy")

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run()
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec, {"model": h.MODEL, "facts": [old_fact]})
                self.assertEqual(len(calls), 1)
                p.run()
                self.assertEqual(len(calls), 2)

    def test_bounded_per_cycle_and_no_daily_cap(self):
        first = "2" * 64
        second = "3" * 64
        page1 = "Syarat mahasiswa aktif wajib membawa portofolio."
        page2 = "Pendaftaran 31 Desember 2026."
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(tmp, {first: [page1], second: [page2]})
            calls = []

            def fake(payload):
                calls.append(payload)
                page = next(iter(payload["pages"]))
                text = payload["pages"][page]
                facts = []
                if page1 in text:
                    facts.append({"topic": "Syarat", "page": page, "text": page1})
                if page2 in text:
                    facts.append({"topic": "Jadwal", "page": page, "text": page2})
                return response(*facts)

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run(limit=1, max_chunks=5)
                results = json.loads((vision / "evidence.json").read_text())
                self.assertEqual(set(results), {first})
                self.assertEqual(len(calls), 1)
                p.run(limit=1, max_chunks=5)
                results = json.loads((vision / "evidence.json").read_text())
                self.assertEqual(set(results), {first, second})
                self.assertEqual(len(calls), 2)
            # A cycle is bounded by max_chunks, but repeated cycles are not
            # stopped by any global daily call counter.
            long_page = "\n".join(
                f"Syarat ke-{i} mahasiswa aktif wajib membawa portofolio."
                for i in range(1, 260)
            )
            third = "4" * 64
            with tempfile.TemporaryDirectory() as tmp:
                vision = env(tmp, {third: [long_page]})
                calls = []

                def fake_long(payload):
                    calls.append(payload)
                    return response()

                with (
                    patch.object(p, "D", vision),
                    patch.object(p, "_opencode_request", side_effect=fake_long),
                ):
                    p.run(max_chunks=1)
                    rec = json.loads((vision / "evidence.json").read_text())[third]
                    self.assertEqual(rec["coverage"]["status"], "partial")
                    self.assertEqual(len(calls), 1)
                    for _ in range(10):
                        p.run(max_chunks=1)
                        rec = json.loads((vision / "evidence.json").read_text())[third]
                        if rec["coverage"]["status"] == "complete":
                            break
                    self.assertEqual(rec["coverage"]["status"], "complete")
                    self.assertEqual(len(calls), rec["coverage"]["chunks_total"])
                    self.assertGreater(len(calls), 2)

    def test_multiple_pages_unreadable_and_incomplete_poster(self):
        digest = "5" * 64
        incomplete = "6" * 64
        page1 = "Syarat mahasiswa aktif wajib membawa portofolio."
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(
                tmp,
                {
                    digest: [page1, ("[tidak terbaca]", "review/unreadable")],
                    incomplete: [page1],
                },
                done={incomplete: 0},
            )
            calls = []

            def fake(payload):
                calls.append(payload)
                page = next(iter(payload["pages"]))
                return response(
                    {"topic": "Syarat", "page": page, "text": page1}
                )

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run()
                results = json.loads((vision / "evidence.json").read_text())
                self.assertEqual(set(results), {digest})
                rec = results[digest]
                self.assertEqual(rec["coverage"]["status"], "complete")
                self.assertEqual(rec["coverage"]["pages_total"], 2)
                self.assertEqual(rec["coverage"]["pages_readable"], 1)
                self.assertEqual(rec["coverage"]["pages_unreadable"], 1)
                self.assertEqual(rec["coverage"]["pages_covered"], 1)
                self.assertEqual(rec["coverage"]["chunks_total"], 1)
                self.assertEqual(len(calls), 1)
                self.assertEqual(next(iter(calls[0]["pages"])), 1)

    def test_legacy_retry_and_output_backwards_compatibility(self):
        digest = "7" * 64
        source = "Syarat mahasiswa aktif wajib membawa portofolio."
        old_fact = {"topic": "Syarat", "page": 1, "text": source}
        legacy = {
            digest: {
                "model": h.MODEL,
                "facts": [old_fact],
                "retry": int(time.time() + 3600),
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            vision = env(tmp, {digest: [source]}, legacy=legacy)
            calls = []

            def fake(payload):
                calls.append(payload)
                return response(old_fact)

            with (
                patch.object(p, "D", vision),
                patch.object(p, "_opencode_request", side_effect=fake),
            ):
                p.run()
                self.assertEqual(len(calls), 0)
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["facts"], [old_fact])
                self.assertTrue(a.verify_quotes(rec, [source]))
                results = json.loads((vision / "evidence.json").read_text())
                results[digest].pop("retry")
                save_json(vision / "evidence.json", results)
                p.run()
                rec = json.loads((vision / "evidence.json").read_text())[digest]
                self.assertEqual(rec["schema"], h.SCHEMA_VERSION)
                self.assertEqual(rec["coverage"]["status"], "complete")
                self.assertEqual(rec["facts"], [old_fact])
                self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
