import hashlib, json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_site as b
from export_data import poster_quotes


class Atlas(unittest.TestCase):
    def test_explicit(self):
        i = dict(
            kind="recruitment",
            body="Pendaftaran dibuka mulai 2 Januari 2027",
            deadline="2027-01-12",
            status="open",
        )
        i["starts"] = b.opening(i)
        self.assertEqual(i["starts"], "2027-01-02")
        b.today = "2026-12-29"
        self.assertEqual(b.status(i), "future")
        b.today = i["starts"]
        self.assertEqual(b.status(i), "open")
        self.assertIsNone(b.opening(dict(i, body="Pelaksanaan KKN 9 Juni 2027")))
        self.assertIsNone(b.opening(dict(i, deadline="2026-12-01")))

    def test_poster(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            uid = hashlib.sha256(b"x").hexdigest()[:10]
            (root / "posters.json").write_text(
                json.dumps(
                    {
                        uid: dict(
                            body=hashlib.sha256(b"y").hexdigest(), meta=dict(sha256="a")
                        )
                    }
                )
            )
            (root / "evidence.json").write_text(
                json.dumps(
                    {
                        "a": dict(
                            model="gpt-6.2-sol",
                            facts=[
                                dict(topic="Syarat", text="Wajib mengirim portofolio"),
                                dict(topic="Berkas", text="Hubungi admin 081234567890"),
                            ],
                        )
                    }
                )
            )
            for body, n in [("y", 1), ("other", 0)]:
                i = dict(id=uid, search="")
                poster_quotes(root, [i], [dict(external_id="x", body=body)])
                self.assertEqual(len(i["posterFacts"]), n)

    def test_map(self):
        data = json.loads((b.ROOT / "assets/provinces.json").read_text())
        self.assertEqual(len(set(x["name"] for x in data)), 38)
        for x in data:
            self.assertTrue(
                x["d"].startswith("M") and 0 < x["xy"][0] < 960 and 0 < x["xy"][1] < 390
            )
