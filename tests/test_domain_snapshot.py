"""Synthetic tests for the private domain snapshot writer."""

import os
from pathlib import Path
import sqlite3
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from domain_snapshot import SCHEMA_VERSION, write_snapshot


def item(**overrides):
    base = {
        "id": "c1",
        "latestId": "c1",
        "title": "Tim Contoh",
        "year": 2027,
        "period": 1,
        "province": "Jawa Timur",
        "status": "open",
        "starts": "2027-01-02",
        "events": [
            {
                "kind": "registration_close",
                "date": "2027-01-10",
                "endDate": None,
                "at": "2027-01-10T23:59:00+07:00",
                "timezone": "WIB",
                "precision": "minute",
                "source": "announcement",
                "revised": False,
            }
        ],
        "eligibilityRules": [
            {
                "scope": "program",
                "target": "Teknik Sipil",
                "rule": "required",
                "order": None,
                "evidence": {
                    "quote": "Terbuka untuk Teknik Sipil",
                    "topic": "Prodi",
                    "source": "announcement",
                    "page": None,
                },
            }
        ],
    }
    base.update(overrides)
    return base


class DomainSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.path = self.dir / "snapshot.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def test_roundtrip_schema_rows_and_privacy(self):
        items = [
            item(
                body="RAW BODY https://evil.example 081234567890",
                markdown="# raw markdown",
                sourceUrl="https://evil.example/source",
                links=["https://evil.example"],
                eligibilityRules=[
                    {
                        "scope": "program",
                        "target": "Teknik Sipil",
                        "rule": "required",
                        "order": 1,
                        "evidence": {
                            "quote": "Hubungi 081234567890 atau https://evil.example",
                            "topic": "Prodi",
                            "source": "announcement",
                            "page": 2,
                        },
                    }
                ],
            ),
            item(
                id="a1",
                latestId="c1",
                title="Alias Lama",
                events=None,
                eligibilityRules=None,
            ),
            item(
                id="c2",
                latestId="c2",
                title="Tim Lain",
                year=None,
                period=None,
                province=None,
                status=None,
                starts=None,
                events=None,
                eligibilityRules=None,
            ),
        ]
        write_snapshot(items, self.path)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        raw = self.path.read_bytes()
        for forbidden in (
            b"RAW BODY",
            b"raw markdown",
            b"081234567890",
            b"evil.example",
        ):
            self.assertNotIn(forbidden, raw)

        con = sqlite3.connect(self.path)
        try:
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(con.execute("PRAGMA quick_check").fetchall(), [("ok",)])
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            meta = dict(con.execute("SELECT key, value FROM metadata").fetchall())
            self.assertEqual(meta["schema_version"], str(SCHEMA_VERSION))
            self.assertEqual(meta["announcements"], "3")
            self.assertEqual(meta["campaigns"], "2")
            self.assertEqual(meta["aliases"], "1")
            self.assertEqual(meta["events"], "1")
            self.assertEqual(meta["eligibility_rules"], "1")
            self.assertEqual(meta["evidence"], "1")
            self.assertEqual(
                con.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0], 2
            )
            self.assertEqual(
                con.execute("SELECT COUNT(DISTINCT team_id) FROM campaigns").fetchone()[0],
                2,
            )
            self.assertEqual(
                con.execute("SELECT alias_id, campaign_id FROM aliases").fetchall(),
                [("a1", "c1")],
            )
            self.assertEqual(
                con.execute(
                    "SELECT status, year, period, province, starts FROM announcements "
                    "WHERE id = 'c2'"
                ).fetchone(),
                ("unknown", None, None, None, None),
            )
            self.assertEqual(
                con.execute(
                    "SELECT kind, date, precision, revised FROM events"
                ).fetchone(),
                ("registration_close", "2027-01-10", "minute", 0),
            )
            self.assertEqual(
                con.execute(
                    "SELECT scope, target, rule, sort_order FROM eligibility_rules"
                ).fetchone(),
                ("program", "Teknik Sipil", "required", 1),
            )
            quote = con.execute("SELECT quote FROM evidence").fetchone()[0]
            self.assertNotIn("081234567890", quote)
            self.assertNotIn("evil.example", quote)
        finally:
            con.close()

    def test_unknown_eligibility_and_missing_latest_defaults(self):
        write_snapshot(
            [
                item(
                    id="x",
                    latestId=None,
                    status="",
                    eligibilityRules=[
                        {"scope": None, "target": None, "rule": None, "evidence": None}
                    ],
                )
            ],
            self.path,
        )
        con = sqlite3.connect(self.path)
        try:
            self.assertEqual(
                con.execute(
                    "SELECT scope, target, rule, sort_order, evidence_id "
                    "FROM eligibility_rules"
                ).fetchone(),
                ("unknown", None, "unknown", None, None),
            )
            self.assertEqual(
                con.execute("SELECT status FROM announcements").fetchone()[0],
                "unknown",
            )
            self.assertEqual(
                con.execute("SELECT COUNT(*) FROM aliases").fetchone()[0], 0
            )
        finally:
            con.close()

    def assert_preserved(self, bad_items):
        write_snapshot([item()], self.path)
        before = self.path.read_bytes()
        before_mode = stat.S_IMODE(self.path.stat().st_mode)
        with self.assertRaises(ValueError):
            write_snapshot(bad_items, self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), before_mode)
        self.assertEqual(
            sorted(p.name for p in self.dir.iterdir()), [self.path.name]
        )

    def test_duplicate_id_fails_closed_preserves_existing(self):
        self.assert_preserved([item(), item(title="Duplikat")])

    def test_alias_missing_or_noncanonical_fails_closed(self):
        self.assert_preserved([item(id="a", latestId="missing")])
        self.assert_preserved(
            [
                item(id="a", latestId="b"),
                item(id="b", latestId="c"),
                item(id="c", latestId="c"),
            ]
        )

    def test_malformed_input_fails_closed_preserves_existing(self):
        self.assert_preserved("not a list")
        self.assert_preserved([item(events=[{"kind": "x", "date": "not-a-date"}])])
        self.assert_preserved(
            [item(eligibilityRules=[{"scope": "bogus", "rule": "required"}])]
        )
        self.assert_preserved([item(year=True)])
        self.assert_preserved([item(id="")])

    def test_empty_snapshot_counts(self):
        write_snapshot([], self.path)
        con = sqlite3.connect(self.path)
        try:
            meta = dict(con.execute("SELECT key, value FROM metadata").fetchall())
            self.assertEqual(meta["announcements"], "0")
            self.assertEqual(meta["campaigns"], "0")
            self.assertEqual(con.execute("PRAGMA quick_check").fetchall(), [("ok",)])
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
