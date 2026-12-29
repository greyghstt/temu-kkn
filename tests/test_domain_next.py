"""Focused domain-next tests for schedule, identity, guides and posters."""

from datetime import date, datetime
from pathlib import Path
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from export_data import (  # noqa: E402
    CHANNEL,
    WIB,
    enrich_guides,
    export,
    heading,
    is_known_name,
    parse_schedule,
    poster_quotes,
    project,
)

EVENT_KEYS = {
    "kind",
    "date",
    "endDate",
    "at",
    "timezone",
    "precision",
    "source",
    "revised",
}


def parse(text, now=None, pub=None, kind="recruitment", facts=None):
    return parse_schedule(
        text,
        now or datetime(2026, 12, 24, 10, tzinfo=WIB),
        pub or datetime(2026, 12, 20, 10, tzinfo=WIB),
        kind,
        facts=facts,
    )


def row(external_id, body, result="{}", published_at="2026-12-20T10:00:00Z"):
    return dict(
        external_id=external_id,
        body=body,
        source_url=CHANNEL,
        result=result,
        published_at=published_at,
    )


def make_db(path, rows):
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE sources(source_key TEXT, last_success TEXT);
        CREATE TABLE posts(source_key TEXT, external_id TEXT, current_hash TEXT);
        CREATE TABLE revisions(source_key TEXT, external_id TEXT, revision_hash TEXT,
          body TEXT, published_at TEXT, source_url TEXT, withdrawn INTEGER);
        CREATE TABLE analysis_queue(id INTEGER PRIMARY KEY, source_key TEXT,
          external_id TEXT, revision_hash TEXT);
        CREATE TABLE analyses(queue_id INTEGER, result TEXT);
        """
    )
    con.execute(
        "INSERT INTO sources VALUES(?,?)", ("biro-jodoh-kkn-ugm", "2026-12-25T00:00:00Z")
    )
    for idx, r in enumerate(rows, 1):
        h = f"h{idx}"
        con.execute(
            "INSERT INTO posts VALUES(?,?,?)",
            ("biro-jodoh-kkn-ugm", r["external_id"], h),
        )
        con.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?,?,0)",
            (
                "biro-jodoh-kkn-ugm",
                r["external_id"],
                h,
                r["body"],
                r["published_at"],
                r["source_url"],
            ),
        )
        con.execute(
            "INSERT INTO analysis_queue VALUES(?,?,?,?)",
            (idx, "biro-jodoh-kkn-ugm", r["external_id"], h),
        )
        con.execute("INSERT INTO analyses VALUES(?,?)", (idx, r["result"]))
    con.commit()
    con.close()


class DomainNextTest(unittest.TestCase):
    def test_range_dec23_27_and_cross_year_contract(self):
        r = parse("Pendaftaran 23–27 Desember 2026")
        self.assertEqual(r["starts"], date(2026, 12, 23))
        self.assertEqual(r["deadline"], date(2026, 12, 27))
        self.assertIsNone(r["deadlineAt"])
        self.assertEqual(r["status"], "open")
        pairs = [(e["kind"], e["date"], e["endDate"]) for e in r["events"]]
        self.assertIn(("registration_open", "2026-12-23", "2026-12-27"), pairs)
        self.assertIn(("registration_close", "2026-12-27", None), pairs)
        for event in r["events"]:
            self.assertEqual(set(event), EVENT_KEYS)
        cross = parse("Pendaftaran 29 Des 2026 - 2 Jan 2027")
        self.assertEqual(cross["starts"], date(2026, 12, 29))
        self.assertEqual(cross["deadline"], date(2027, 1, 2))

    def test_explicit_dec29_2359_wib(self):
        text = "Pendaftaran 29 Desember 2026 23.59 WIB"
        before = parse(text, now=datetime(2026, 12, 29, 23, 58, tzinfo=WIB))
        self.assertEqual(before["deadline"], date(2026, 12, 29))
        self.assertEqual(
            before["deadlineAt"], datetime(2026, 12, 29, 23, 59, tzinfo=WIB)
        )
        self.assertEqual(before["status"], "open")
        close = [
            e for e in before["events"] if e["kind"] == "registration_close"
        ][0]
        self.assertEqual(close["at"], "2026-12-29T23:59:00+07:00")
        self.assertEqual(close["timezone"], "WIB")
        self.assertEqual(close["precision"], "minute")
        at_time = parse(text, now=datetime(2026, 12, 29, 23, 59, tzinfo=WIB))
        self.assertEqual(at_time["status"], "closed")

    def test_extension_does_not_borrow_old_clock(self):
        text = (
            "Pendaftaran 22-26 Desember 2026, 21.30 WITA\n"
            "Extended: 29 Desember 2026"
        )
        r = parse(text, now=datetime(2026, 12, 27, 10, tzinfo=WIB), kind="extension")
        self.assertEqual(r["deadline"], date(2026, 12, 29))
        self.assertIsNone(r["deadlineAt"])
        self.assertEqual(r["status"], "open")
        revised = [
            e
            for e in r["events"]
            if e["kind"] == "registration_close" and e["revised"]
        ]
        self.assertEqual(len(revised), 1)
        self.assertEqual(revised[0]["date"], "2026-12-29")
        self.assertIsNone(revised[0]["at"])
        self.assertFalse(
            any(e["at"] and e["date"] == "2026-12-29" for e in r["events"])
        )
        same_line = parse(
            "Pendaftaran 22-26 Desember 2026 21.30 WITA, "
            "diperpanjang sampai 29 Desember 2026",
            now=datetime(2026, 12, 27, 10, tzinfo=WIB),
            kind="extension",
        )
        self.assertEqual(same_line["deadline"], date(2026, 12, 29))
        self.assertIsNone(same_line["deadlineAt"])

    def test_generic_titles_and_corroborated_location(self):
        for generic in ("Progress", "LAST DAY", "COMING SOON", "Bidding"):
            self.assertEqual(
                heading(generic + "\nDesa Wisata", None, "Banyuwangi"),
                "Desa Wisata",
            )
            self.assertEqual(heading(generic, None, "Banyuwangi"), "KKN · Banyuwangi")
        item = project(
            row(
                "generic",
                "Progress\nDesa Wisata\nBanyuwangi\nPendaftaran 23-27 Desember 2026",
                json.dumps(
                    {
                        "team": "Tim Palsu",
                        "location": "Lokasi Palsu",
                        "period": 2,
                        "year": 2027,
                    }
                ),
            ),
            {},
            datetime(2026, 12, 24, 10, tzinfo=WIB),
        )
        self.assertEqual(item["title"], "Desa Wisata")
        self.assertEqual(item["location"], "Banyuwangi")
        self.assertEqual(item["province"], "Jawa Timur")
        self.assertNotIn("rahasia", item["search"])

    def test_identity_grouping_campaigns_and_generic_guides(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "radar.sqlite"
            rows = [
                row(
                    "a",
                    "Desa Wisata\nBanyuwangi\nGuidebook: https://bit.ly/GuideA\n"
                    "Link Pendaftaran: https://forms.gle/formA\n"
                    "Pendaftaran 23-27 Desember 2026",
                    json.dumps(
                        {
                            "team": "Desa Wisata",
                            "location": "Banyuwangi",
                            "period": 2,
                            "year": 2027,
                        }
                    ),
                    "2026-12-20T10:00:00Z",
                ),
                row(
                    "b",
                    "Progress\nJepara\nGuidebook: https://bit.ly/GuideA\n"
                    "Link Pendaftaran: https://forms.gle/formA\n"
                    "Pendaftaran 23-27 Desember 2026",
                    json.dumps(
                        {
                            "team": "Progress",
                            "location": "Jepara",
                            "period": 2,
                            "year": 2027,
                        }
                    ),
                    "2026-12-21T10:00:00Z",
                ),
                row(
                    "c",
                    "Pantai Indah\nJepara\nGuidebook: https://bit.ly/GuideA\n"
                    "Pendaftaran 23-27 Desember 2026",
                    json.dumps(
                        {
                            "team": "Pantai Indah",
                            "location": "Jepara",
                            "period": 2,
                            "year": 2027,
                        }
                    ),
                    "2026-12-22T10:00:00Z",
                ),
                row(
                    "d",
                    "LAST DAY\nJepara\nGuidebook: https://bit.ly/GuideA\n"
                    "Pendaftaran 24-27 Desember 2026",
                    json.dumps(
                        {
                            "team": "LAST DAY",
                            "location": "Jepara",
                            "period": 2,
                            "year": 2027,
                        }
                    ),
                    "2026-12-23T10:00:00Z",
                ),
                row(
                    "e",
                    "Desa Wisata\nBanyuwangi\nGuidebook: https://bit.ly/GuideA\n"
                    "Pendaftaran 23-27 Desember 2026",
                    json.dumps(
                        {
                            "team": "Desa Wisata",
                            "location": "Banyuwangi",
                            "period": 3,
                            "year": 2027,
                        }
                    ),
                    "2026-12-24T10:00:00Z",
                ),
            ]
            make_db(db, rows)
            data = export(db)
            items = {i["id"]: i for i in data["items"]}
            self.assertEqual(len(items), 5)
            id_a = hashlib.sha256(b"a").hexdigest()[:10]
            id_b = hashlib.sha256(b"b").hexdigest()[:10]
            id_c = hashlib.sha256(b"c").hexdigest()[:10]
            id_d = hashlib.sha256(b"d").hexdigest()[:10]
            id_e = hashlib.sha256(b"e").hexdigest()[:10]
            self.assertEqual(items[id_a]["latestId"], id_b)
            self.assertEqual(items[id_b]["latestId"], id_b)
            self.assertEqual(items[id_a]["repeatCount"], 2)
            self.assertEqual(items[id_b]["repeatCount"], 2)
            self.assertEqual(items[id_b]["title"], "Desa Wisata")
            self.assertEqual(items[id_b]["location"], "Jepara")
            for other in (id_c, id_d, id_e):
                self.assertEqual(items[other]["latestId"], other)
                self.assertEqual(items[other]["repeatCount"], 1)
            self.assertNotIn("rahasia", items[id_b]["search"])

    def test_guide_variants_shared_facts_only_no_truncation_or_raw_body_search(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "hermes").mkdir()
            url = "https://bit.ly/GuideA"
            pdf1 = "a" * 64 + ".pdf"
            pdf2 = "b" * 64 + ".pdf"
            bad = "../evil.pdf"
            long_text = "Pendaftaran 23–27 Desember 2026 " + "x" * 260
            (root / "sources.json").write_text(
                json.dumps({url: {"variants": [pdf1, pdf2, bad]}})
            )
            results = {
                pdf1: {
                    "model": "gpt-6.2-sol",
                    "method": "text",
                    "facts": [
                        {"topic": "Jadwal", "page": 2, "text": long_text},
                        {
                            "topic": "Prodi",
                            "page": 3,
                            "text": "Terbuka untuk mahasiswa ELINS",
                        },
                    ],
                },
                pdf2: {
                    "model": "deepseek-flash-1214",
                    "method": "ocr",
                    "facts": [
                        {"topic": "Jadwal", "page": 2, "text": long_text},
                        {
                            "topic": "Berkas",
                            "page": 4,
                            "text": "Wajib membawa portofolio dan KTP",
                        },
                    ],
                },
                bad: {
                    "model": "gpt-6.2-sol",
                    "method": "text",
                    "facts": [
                        {"topic": "Prodi", "page": 1, "text": "Tidak boleh dipakai"}
                    ],
                },
            }
            (root / "hermes/results.json").write_text(json.dumps(results))
            guide = {"url": url, "pages": 5}
            enrich_guides({"one": guide}, root)
            self.assertTrue(guide["hermes"])
            texts = [f["text"] for f in guide["evidence"]]
            self.assertIn(long_text, texts)
            self.assertEqual(len(guide["evidence"]), 1)
            self.assertNotIn("Tidak boleh dipakai", texts)
            uid = hashlib.sha256(b"guide-post").hexdigest()[:10]
            item = project(
                row(
                    "guide-post",
                    "Desa Wisata\nRahasia body unik XYZ\n"
                    "Guidebook: https://bit.ly/GuideA\n"
                    "Pendaftaran 23-27 Desember 2026",
                    json.dumps(
                        {
                            "team": "Desa Wisata",
                            "location": "Banyuwangi",
                            "period": 2,
                            "year": 2027,
                        }
                    ),
                ),
                {uid: guide},
                datetime(2026, 12, 24, 10, tzinfo=WIB),
            )
            self.assertIn(long_text, [f["text"] for f in item["guideFacts"]])
            self.assertNotIn("rahasia body unik xyz", item["search"])
            self.assertNotIn("elins", item["search"])

    def test_poster_facts_no_cap_and_schedule_rerun(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            body = "Pendaftaran 29 Desember 2026"
            uid = hashlib.sha256(b"poster1").hexdigest()[:10]
            (root / "posters.json").write_text(
                json.dumps(
                    {
                        uid: {
                            "body": hashlib.sha256(body.encode()).hexdigest(),
                            "meta": {"sha256": "digest"},
                        }
                    }
                )
            )
            facts = [
                {"topic": "Jadwal", "text": "Pendaftaran 29 Desember 2026 23.59 WIB"}
            ] + [
                {
                    "topic": "Syarat",
                    "text": f"Wajib membawa dokumen nomor {i} yang lengkap",
                }
                for i in range(7)
            ] + [
                {
                    "topic": "Berkas",
                    "text": "Wajib membawa portofolio " + "y" * 240,
                }
            ]
            (root / "evidence.json").write_text(
                json.dumps(
                    {"digest": {"model": "gpt-6.2-sol", "facts": facts}}
                )
            )
            now = datetime(2026, 12, 28, 10, tzinfo=WIB)
            item = project(
                row(
                    "poster1",
                    body,
                    json.dumps(
                        {
                            "team": "Desa Wisata",
                            "location": "Banyuwangi",
                            "period": 2,
                            "year": 2027,
                        }
                    ),
                ),
                {},
                now,
            )
            self.assertEqual(item["deadline"], "2026-12-29")
            self.assertIsNone(item["deadlineAt"])
            poster_quotes(root, [item], [row("poster1", body)], now)
            self.assertEqual(len(item["posterFacts"]), len(facts))
            self.assertTrue(any(len(f["text"]) > 230 for f in item["posterFacts"]))
            self.assertEqual(item["deadlineAt"], "2026-12-29T23:59:00+07:00")
            self.assertEqual(item["status"], "open")

    def test_samboja_guide_range_fallback_under_last_day_headline(self):
        r = parse(
            "LAST DAY\nPendaftaran 27 Desember 2026",
            now=datetime(2026, 12, 27, 10, tzinfo=WIB),
            facts=[
                {
                    "text": "Pendaftaran dan pengumpulan berkas | 23 Desember 2026 - 27 Desember 2026",
                    "source": "guide",
                }
            ],
        )
        self.assertEqual(r["status"], "open")
        self.assertEqual(r["starts"], date(2026, 12, 23))
        self.assertEqual(r["deadline"], date(2026, 12, 27))
        self.assertIsNone(r["deadlineAt"])
        self.assertTrue(all(e["at"] is None for e in r["events"]))

    def test_seltim_extension_range_overrides_old_guide_clock(self):
        text = (
            "[ EXTENDED OPEN RECRUITMENT ANGGOTA TIM KKN-PPM UGM SELTIM "
            "BERMUKIM PERIODE II 2027]\n"
            "* Pendaftaran & Pengumpulan Berkas: 23–27 Desember 2026"
        )
        facts = [
            {
                "text": "Batas pendaftaran pada tanggal 25 Desember 2026 pukul 23.59 WIB",
                "source": "guide",
            }
        ]
        r = parse(
            text,
            now=datetime(2026, 12, 27, 10, tzinfo=WIB),
            kind="extension",
            facts=facts,
        )
        self.assertEqual(r["status"], "open")
        self.assertEqual(r["starts"], date(2026, 12, 23))
        self.assertEqual(r["deadline"], date(2026, 12, 27))
        self.assertIsNone(r["deadlineAt"])
        closes = [
            (e["date"], e["source"], e["revised"], e["at"])
            for e in r["events"]
            if e["kind"] == "registration_close"
        ]
        self.assertIn(("2026-12-27", "announcement", True, None), closes)
        self.assertIn(
            ("2026-12-25", "guide", False, "2026-12-25T23:59:00+07:00"),
            closes,
        )
        closed = parse(
            text,
            now=datetime(2026, 12, 28, 10, tzinfo=WIB),
            kind="extension",
            facts=facts,
        )
        self.assertEqual(closed["status"], "closed")

    def test_seltim_extension_survives_prose_and_overrides_guide(self):
        text = (
            "*[ !!️EXTENDED!!️OPEN RECRUITMENT ANGGOTA TIM KKN-PPM UGM SELTIM "
            "BERMUKIM PERIODE II 2027]*\n"
            "Halo sobat KKN, open recruitment anggota tim KKN-PPM UGM SELTIM "
            "kembali dibuka.\n"
            "Kegiatan ini merupakan program pengabdian masyarakat di Seltim.\n"
            "Pendaftaran terbuka untuk mahasiswa aktif UGM.\n"
            "Berkas dikumpulkan melalui formulir pendaftaran.\n"
            "Seleksi akan dilakukan oleh tim KKN.\n"
            "Info lebih lanjut mengenai recruitment KKN dapat dilihat di "
            "timeline.\n"
            "🗓️ TIMELINE OPEN RECRUITMENT\n"
            "* Pendaftaran & Pengumpulan Berkas: 23–27 Desember 2026"
        )
        facts = [
            {
                "text": "Batas pendaftaran pada tanggal 25 Desember 2026 pukul 23.59 WIB",
                "source": "guide",
            }
        ]
        r = parse(
            text,
            now=datetime(2026, 12, 27, 10, tzinfo=WIB),
            kind="extension",
            facts=facts,
        )
        self.assertEqual(r["status"], "open")
        self.assertEqual(r["starts"], date(2026, 12, 23))
        self.assertEqual(r["deadline"], date(2026, 12, 27))
        self.assertIsNone(r["deadlineAt"])
        closes = [
            (e["date"], e["source"], e["revised"], e["at"])
            for e in r["events"]
            if e["kind"] == "registration_close"
        ]
        self.assertIn(("2026-12-27", "announcement", True, None), closes)
        self.assertIn(
            ("2026-12-25", "guide", False, "2026-12-25T23:59:00+07:00"),
            closes,
        )

    def test_contradictory_announcement_closes_do_not_override(self):
        text = (
            "[EXTENDED OPEN RECRUITMENT KKN]\n"
            "Pendaftaran 27 Desember 2026\n"
            "Pendaftaran 29 Desember 2026"
        )
        r = parse(
            text,
            now=datetime(2026, 12, 27, 10, tzinfo=WIB),
            kind="extension",
            facts=[
                {
                    "text": "Batas pendaftaran pada tanggal 25 Desember 2026 pukul 23.59 WIB",
                    "source": "guide",
                }
            ],
        )
        self.assertEqual(r["status"], "verify")
        self.assertIsNone(r["deadline"])

    def test_real_source_heading_titles(self):
        self.assertEqual(
            heading(
                "🌊*[ OPEN RECRUITMEN KKN PPM UGM BUTON UTARA PERIODE II 2027]*🪸\n"
                "Tabea, kawan sabangka kulisoraa",
                None,
                None,
            ),
            "Buton Utara",
        )
        self.assertEqual(
            heading(
                "⏳!!️3 HOURS LEFT [EXTENDED OPEN RECRUITMENT KKN-PPM UGM "
                "SANJUNG RIUNG 2027] 🌾🚨",
                None,
                None,
            ),
            "Sanjung Riung",
        )
        waigete = (
            "[REKRUTMEN ANGGOTA TIM KKN-PPM UGM PERIODE IV 2027]\n"
            "Kecamatan Waigete, Kabupaten Sikka, Nusa Tenggara Timur\n"
            "PROGRESS TIM:\n"
            "1. Sudah berkoordinasi dengan Pemda Sikka"
        )
        title = "KKN · Kecamatan Waigete, Kabupaten Sikka, Nusa Tenggara Timur"
        self.assertEqual(heading(waigete, None, "Nusa Tenggara Timur"), title)
        item = project(
            row("waigete", waigete),
            {},
            datetime(2026, 12, 24, 10, tzinfo=WIB),
        )
        self.assertEqual(item["title"], title)
        self.assertNotIn("Sudah berkoordinasi", item["title"])
        waigete_actual = (
            "[REKRUTMEN ANGGOTA TIM KKN-PPM UGM PERIODE IV 2027]\n"
            "Dicari mahasiswa aktif UGM yang berkomitmen dan berencana untuk "
            "melaksanakan KKN-PPM UGM Periode IV 2027 di Kecamatan Waigete, "
            "Kabupaten Sikka, Nusa Tenggara Timur.\n"
            "PROGRESS TIM:\n"
            "1. Sudah berkoordinasi dengan Pemda Sikka\n"
            "Narahubung:\n"
            "Kontak disamarkan"
        )
        loc = "Kecamatan Waigete, Kabupaten Sikka, Nusa Tenggara Timur"
        self.assertEqual(
            heading(waigete_actual, "KKN-PPM UGM Periode IV 2027", loc),
            "KKN · " + loc,
        )
        self.assertEqual(
            heading(
                "Narahubung\nContact Person\nPROGRESS TIM",
                "KKN-PPM UGM Periode IV 2027",
                loc,
            ),
            "KKN · " + loc,
        )
        for bad in ("Narahubung", "Contact Person", "Hubungi Kami", "CP"):
            self.assertFalse(is_known_name(bad))
        self.assertEqual(
            heading(
                waigete_actual,
                "KKN-PPM UGM Periode IV 2027",
                "Nusa Tenggara Timur",
            ),
            "KKN · " + loc,
        )

    def test_grouping_contact_candidate_does_not_override_title(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "radar.sqlite"
            loc = "Kecamatan Waigete, Kabupaten Sikka, Nusa Tenggara Timur"
            meta = json.dumps(
                {
                    "team": "KKN-PPM UGM Periode IV 2027",
                    "location": loc,
                    "period": 4,
                    "year": 2027,
                }
            )
            rows = [
                row(
                    "waigete-main",
                    "[REKRUTMEN ANGGOTA TIM KKN-PPM UGM PERIODE IV 2027]\n"
                    "Dicari mahasiswa aktif UGM yang berkomitmen dan berencana "
                    "untuk melaksanakan KKN-PPM UGM Periode IV 2027 di "
                    "Kecamatan Waigete, Kabupaten Sikka, Nusa Tenggara Timur.\n"
                    "PROGRESS TIM:\n"
                    "1. Sudah berkoordinasi dengan Pemda Sikka\n"
                    "Link Pendaftaran: https://forms.gle/formW\n"
                    "Pendaftaran 23-27 Desember 2026",
                    meta,
                    "2026-12-20T10:00:00Z",
                ),
                row(
                    "waigete-contact",
                    "Narahubung\nContact Person\n"
                    "Link Pendaftaran: https://forms.gle/formW\n"
                    "Pendaftaran 23-27 Desember 2026",
                    meta,
                    "2026-12-21T10:00:00Z",
                ),
            ]
            make_db(db, rows)
            data = export(db)
            items = {i["id"]: i for i in data["items"]}
            id_main = hashlib.sha256(b"waigete-main").hexdigest()[:10]
            id_contact = hashlib.sha256(b"waigete-contact").hexdigest()[:10]
            expected = "KKN · " + loc
            self.assertEqual(items[id_main]["title"], expected)
            self.assertEqual(items[id_contact]["title"], expected)
            self.assertEqual(items[id_contact]["latestId"], id_contact)
            self.assertEqual(items[id_main]["repeatCount"], 2)
            self.assertNotIn("narahubung", items[id_contact]["title"].casefold())
            self.assertNotIn("contact", items[id_contact]["title"].casefold())


if __name__ == "__main__":
    unittest.main()
