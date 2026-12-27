import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy import guidebooks as g
from deploy import reconcile_channel as r


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cache = self.root / "cache"
        self.cache.mkdir()
        ctx = patch.object(g, "CACHE", self.cache)
        ctx.start()
        self.addCleanup(ctx.stop)

    def write(self, name, obj):
        (self.cache / name).write_text(json.dumps(obj), encoding="utf-8")

    def backfill(self, items):
        path = self.root / "backfill.jsonl"
        path.write_text("\n".join(json.dumps(x) for x in items) + "\n", encoding="utf-8")
        return path

    def test_text_counts_and_no_leak(self):
        rows = [("id-1", "SECRET A"), ("id-2", "SECRET B"), ("id-3", "")]
        path = self.backfill([
            {"external_id": "b1", "body": "SECRET A"},
            {"external_id": "b2", "body": "SECRET A"},
            {"external_id": "b3", "body": "SECRET C"},
            {"external_id": "b4", "body": ""},
        ])
        waha = [{"external_id": "w1", "body": "SECRET B"}, {"external_id": "w2", "body": "SECRET X"}]
        out = r.reconcile(rows, path, waha)
        self.assertEqual(out["current"], {"rows": 3, "texts": 2})
        self.assertEqual(out["baileys"], {"rows": 4, "texts": 2, "matched": 1, "unmatched": 1, "matched_rows": 2, "missing": 1})
        self.assertEqual(out["waha"], {"rows": 2, "texts": 2, "matched": 1, "unmatched": 1, "matched_rows": 1, "missing": 1})
        text = json.dumps(out)
        for secret in ("SECRET", "id-1", "b1", "w1", "http"):
            self.assertNotIn(secret, text)

    def test_links_and_reasons(self):
        rows = [("p1", "Guidebook https://bit.ly/GuideA and guide https://bit.ly/GuideB"),
                ("p2", "Panduan https://bit.ly/GuideC"),
                ("p3", "no link")]
        self.write("sources.json", {
            "https://bit.ly/GuideA": {"file": "a" * 64 + ".pdf"},
            "https://bit.ly/GuideB": {"reason": "http-404", "errors": 1},
        })
        self.write("analysis.json", {"a" * 64 + ".pdf": {"evidence": [{"topic": "Prodi"}]}})
        out = r.reconcile(rows, self.root / "missing.jsonl", [])
        self.assertEqual(out["links"]["posts"], 2)
        self.assertEqual(out["links"]["posted"], 3)
        self.assertEqual(out["links"]["unique"], 3)
        self.assertEqual(out["links"]["status"], {"analyzed": 1, "downloaded": 0, "link": 1, "pending": 1, "error": 0})
        self.assertEqual(out["links"]["unresolved"], {"http-404": 1, "pending": 1})
        self.assertEqual(out["baileys"], {"error": "FileNotFoundError"})
        text = json.dumps(out)
        for secret in ("bit.ly", "Guide", "p1", "a" * 64):
            self.assertNotIn(secret, text)

    def test_allowlist_and_waha_error(self):
        with self.assertRaises(ValueError):
            r.validate_config({"source_key": "other", "channel_url": r.CHANNEL})
        cfg = {"source_key": g.SOURCE, "channel_url": r.CHANNEL}
        with patch.object(r, "Waha", side_effect=PermissionError("secret-url")):
            out = r.reconcile([], self.root / "missing.jsonl", None, cfg=cfg)
        self.assertEqual(out["waha"], {"error": "PermissionError"})
        self.assertNotIn("secret-url", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
