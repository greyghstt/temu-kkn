import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy import audit_documents as a
from deploy import guide_hermes as h
from deploy import guidebooks as g


class EvidenceTests(unittest.TestCase):
    def test_require_text_on_correct_page(self):
        text = "Mahasiswa wajib mengikuti seluruh rangkaian seleksi."
        fact = dict(page=2, text=text, topic="Syarat")
        self.assertTrue(a.verify_quotes({"facts": [fact]}, ["Awal", text]))
        self.assertFalse(a.verify_quotes({"facts": [fact]}, [text, "Akhir"]))
        self.assertFalse(
            a.verify_quotes({"facts": [fact]}, ["Awal", text.replace("wajib", "boleh")])
        )
        self.assertFalse(a.verify_quotes({"facts": [fact] * 9}, ["Awal", text]))

    def test_no_total_eight_cap(self):
        lines = [f"Mahasiswa wajib mengikuti seleksi tahap {i}." for i in range(1, 10)]
        facts = [dict(page=1, topic="Syarat", text=line) for line in lines]
        self.assertTrue(a.verify_quotes({"facts": facts}, ["\n".join(lines)]))

    def test_negation_and_statement_boundary(self):
        source = "Tidak wajib membawa portofolio."
        bad = dict(page=1, topic="Berkas", text="wajib membawa portofolio.")
        self.assertFalse(a.verify_quotes({"facts": [bad]}, [source]))
        good = dict(page=1, topic="Berkas", text=source)
        self.assertTrue(a.verify_quotes({"facts": [good]}, [source]))
        for wrapped, bad_text in [
            ("Tidak wajib\nmembawa portofolio desain.", "membawa portofolio desain."),
            ("Tidak wajib membawa: portofolio desain.", "portofolio desain."),
        ]:
            bad = dict(page=1, topic="Berkas", text=bad_text)
            self.assertFalse(a.verify_quotes({"facts": [bad]}, [wrapped]))

    def test_partial_coverage_not_complete_and_legacy_readable(self):
        source = "Syarat mahasiswa aktif."
        fact = dict(page=1, topic="Syarat", text=source)
        chunks, base = h.build_chunks({1: source}, total=1)
        done = {
            chunks[0]["id"]: {
                "status": "done",
                "sha256": chunks[0]["sha256"],
                "chars": chunks[0]["chars"],
                "facts": [fact],
            }
        }
        pending = {
            chunks[0]["id"]: {
                "status": "pending",
                "sha256": chunks[0]["sha256"],
                "chars": chunks[0]["chars"],
                "facts": [],
            }
        }
        cov_done = h._coverage_update(base, chunks, done, 1)
        cov_pending = h._coverage_update(base, chunks, pending, 1)
        self.assertTrue(
            a.verify_quotes(
                {"facts": [fact], "coverage": cov_done, "chunks": done}, [source]
            )
        )
        self.assertFalse(
            a.verify_quotes(
                {"facts": [fact], "coverage": cov_pending, "chunks": pending}, [source]
            )
        )
        self.assertTrue(a.verify_quotes({"facts": [fact]}, [source]))


class AuditCoverageTests(unittest.TestCase):
    def test_audit_legacy_partial_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "data/guidebooks"
            out = cache / "hermes"
            out.mkdir(parents=True)
            vision = root / "data/vision"
            vision.mkdir(parents=True)
            docs = {
                "a" * 64: ("Syarat mahasiswa aktif.", "legacy"),
                "b" * 64: ("Pendaftaran 31 Desember 2026.", "partial"),
                "c" * 64: ("Wajib membawa portofolio desain.", "complete"),
            }
            db = sqlite3.connect(vision / "archive.sqlite")
            db.executescript(
                """
                CREATE TABLE documents(digest TEXT PRIMARY KEY,kind TEXT,total INTEGER,done INTEGER,updated INTEGER);
                CREATE TABLE pages(digest TEXT,n INTEGER,md TEXT NOT NULL,model TEXT,PRIMARY KEY(digest,n));
                """
            )
            ledger = {}
            results = {}
            pdf = {}
            for key, (md, kind) in docs.items():
                db.execute(
                    "INSERT INTO documents VALUES(?,?,?,?,?)", (key, "pdf", 1, 1, 1)
                )
                db.execute(
                    "INSERT INTO pages VALUES(?,?,?,?)", (key, 1, md, "vision")
                )
                mdpath = vision / "markdown/pdf" / (key + ".md")
                mdpath.parent.mkdir(parents=True, exist_ok=True)
                mdpath.write_text(f"# pdf · 1/1\n\n## Halaman 1\n\n{md}\n\n")
                url = f"https://bit.ly/{key[:4]}"
                ledger[url] = {"file": key + ".pdf"}
                pdf[key] = ("pdf", cache / (key + ".pdf"), 1)
                fact = {"topic": "Syarat", "page": 1, "text": md}
                if kind == "legacy":
                    results[key + ".pdf"] = {
                        "method": "vision",
                        "model": h.MODEL,
                        "engine": h.MODEL,
                        "facts": [fact],
                    }
                else:
                    chunks, base = h.build_chunks({1: md}, total=1)
                    status = "done" if kind == "complete" else "pending"
                    states = {
                        chunks[0]["id"]: {
                            "status": status,
                            "sha256": chunks[0]["sha256"],
                            "chars": chunks[0]["chars"],
                            "facts": [fact] if status == "done" else [],
                        }
                    }
                    cov = h._coverage_update(base, chunks, states, 1)
                    results[key + ".pdf"] = {
                        "method": "vision",
                        "model": h.MODEL,
                        "engine": h.MODEL,
                        "facts": [fact],
                        "coverage": cov,
                        "chunks": states,
                    }
            db.commit()
            db.close()
            g.save(cache / "sources.json", ledger)
            g.save(out / "results.json", results)
            g.save(vision / "evidence.json", {})
            with (
                patch.object(a, "sources", return_value=(pdf, {})),
                patch.object(a, "D", vision),
                patch.object(g, "CACHE", cache),
                patch.object(g, "postings", return_value={"post": list(ledger)}),
            ):
                result = a.audit()
            self.assertEqual(result["issues"].get("pdf_coverage_pending"), 1)
            self.assertEqual(result["counts"].get("pdf_partial"), 1)
            self.assertEqual(result["counts"].get("pdf_legacy_checked"), 1)
            self.assertEqual(result["counts"].get("pdf_coverage_complete"), 1)
            self.assertEqual(result["counts"].get("pdf_checked"), 2)
            self.assertEqual(result["counts"].get("pdf_quotes"), 2)


if __name__ == "__main__":
    unittest.main()
