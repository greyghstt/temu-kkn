"""Focused shell, filter-ID, status and snapshot-boundary checks."""

from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import build_site as b  # noqa: E402


def item(**overrides):
    base = {
        "id": "c1",
        "latestId": "c1",
        "title": "Tim Contoh",
        "location": "Sleman",
        "province": "DI Yogyakarta",
        "region": "Jawa",
        "period": 2,
        "year": 2027,
        "kind": "recruitment",
        "kindLabel": "Rekrutmen",
        "status": "open",
        "starts": "2026-12-23",
        "deadline": "2026-12-29",
        "deadlineAt": None,
        "clusters": ["Agro"],
        "roles": ["Konsumsi"],
        "topics": ["Prodi"],
        "repeatCount": 1,
        "allPrograms": True,
        "eligibilityRules": [],
        "requiredPrograms": [],
        "preferredPrograms": [],
        "excludedPrograms": [],
    }
    base.update(overrides)
    return base


class NextShellTest(unittest.TestCase):
    def setUp(self):
        self.saved = {
            k: getattr(b, k)
            for k in ("today", "items", "opened", "out", "css", "js", "urls")
            if hasattr(b, k)
        }
        self.temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self.temp.name)
        b.today = "2026-12-27"
        b.items = [item()]
        b.opened = list(b.items)
        b.out = self.tmp / "site"
        b.css = "site.css"
        b.js = "site.js"
        b.urls = []

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(b, k, v)
        for k in ("today", "items", "opened", "out", "css", "js", "urls"):
            if k not in self.saved and hasattr(b, k):
                delattr(b, k)
        self.temp.cleanup()

    def test_hero_and_footer_are_concise(self):
        b.page("/", "Cari tim", b.directory_home(), "search")
        html = (b.out / "index.html").read_text()
        self.assertNotIn("Direktori independen", html)
        self.assertNotIn("bukan situs resmi UGM", html)
        self.assertNotIn('class="edition"', html)
        self.assertIn("<title>Temu KKN</title>", html)
        self.assertNotIn("data otomatis", html)
        self.assertIn('<footer class="wrap"><a href="/tentang/">Tentang Temu KKN</a></footer>', html)
        self.assertIn("1 tim dan peluang KKN-PPM UGM 2027", html)
        for label in ("Dibuka", "Tenggat hari ini", "Tenggat 7 hari", "Provinsi"):
            self.assertIn(f"<dt>{label}</dt>", html)

    def test_home_filter_ids_match_site_js(self):
        html = b.toolbar_home() + b.filters_home()
        ids = re.findall(r'id="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)), "duplicate id in home shell")
        script = (ROOT / "assets/site.js").read_text()
        match = re.search(
            r"const names = atlas\s*\?\s*\[[^\]]*\]\s*:\s*\[(.*?)\];",
            script,
            re.S,
        )
        self.assertIsNotNone(match)
        names = set(re.findall(r'"([a-z]+)"', match.group(1)))
        structural = {
            "filters",
            "fh",
            "programs",
            "toggle",
            "reset",
            "done",
            "statuses",
            "chips",
            "compare",
            "matches",
            "count",
            "list",
            "more",
        }
        filter_ids = set(ids) - structural
        self.assertTrue(filter_ids <= names, filter_ids - names)
        self.assertTrue({"eligibility", "degree", "schedule"} <= set(ids))
        self.assertIn('data-degree="S1"', html)
        self.assertIn('data-degree="D4"', html)
        self.assertNotIn("cost", names)
        self.assertNotIn('id="cost"', html)
        from saved_view import render
        self.assertNotIn('id="cost"', render(vars(b)))
        self.assertNotIn('["Biaya",', (ROOT / "assets/saved.js").read_text())
        self.assertNotIn("v.cost", script)

    def test_status_date_only_and_future_logic(self):
        future = item(starts="2026-12-28", deadline="2027-01-02")
        self.assertEqual(b.status(future), "future")
        self.assertEqual(b.deadline_label(dict(future, status="future")), "Mulai 28 Des 2026")
        starts_today = item(starts="2026-12-27", deadline="2027-01-02")
        self.assertEqual(b.status(starts_today), "open")
        self.assertEqual(
            b.deadline_label(dict(starts_today, status="open")),
            "Tenggat 2 Jan 2027",
        )
        date_only_today = item(deadline="2026-12-27", deadlineAt=None)
        self.assertEqual(b.status(date_only_today), "open")
        self.assertEqual(
            b.deadline_label(dict(date_only_today, status="open")),
            "Tenggat 27 Des 2026",
        )
        timed = item(deadline="2026-12-29", deadlineAt="2026-12-29T23:59:00+07:00")
        self.assertEqual(
            b.deadline_label(dict(timed, status="open")),
            "Tenggat 29 Des 2026 · 23:59 WIB",
        )
        self.assertEqual(b.status(item(status="verify")), "unknown")
        self.assertEqual(b.status(item(status="closed")), "closed")
        self.assertEqual(future["starts"], "2026-12-28")
        self.assertEqual(future["deadline"], "2027-01-02")

    def test_snapshot_must_be_outside_output_and_private(self):
        out = self.tmp / "site"
        with self.assertRaises(ValueError):
            b._validate_snapshot_path(out, out / "snap.sqlite")
        with self.assertRaises(ValueError):
            b._validate_snapshot_path(out / "nested", self.tmp / "site")
        (self.tmp / "snap-dir").mkdir()
        with self.assertRaises(ValueError):
            b._validate_snapshot_path(out, self.tmp / "snap-dir")
        snap = self.tmp / "private" / "snap.sqlite"
        snap.parent.mkdir(mode=0o700)
        b._validate_snapshot_path(out, snap)
        out.mkdir()
        (out / "index.html").write_text("ok")
        snap.write_bytes(b"x")
        snap.chmod(0o600)
        b._assert_no_private_snapshot(out, snap)
        snap.chmod(0o644)
        with self.assertRaises(ValueError):
            b._assert_no_private_snapshot(out, snap)
        snap.chmod(0o600)
        (out / "data.sqlite").write_bytes(b"x")
        with self.assertRaises(ValueError):
            b._assert_no_private_snapshot(out, snap)


if __name__ == "__main__":
    unittest.main()
