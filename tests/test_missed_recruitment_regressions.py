import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from export_data import (  # noqa: E402
    CHANNEL,
    WIB,
    _parse_source_events,
    heading,
    parse_schedule,
    project,
)

SUKAWATI = """Om Swastyastu, Semeton!
KKN-PPM UGM Menyinari Sukawati 2027 hadir mengajak kamu untuk tumbuh dan belajar.

🗓️ LINIMASA PENDAFTARAN
Pendaftaran dan Pengumpulan Berkas: 29 Desember 2026 - 5 Januari 2027
Pengumuman Seleksi Berkas: 8 Januari 2027
Wawancara: 9 - 10 Januari 2027
Pengumuman Akhir: 12 Januari 2027
Onboarding: 15 Januari 2027

🔗 PENDAFTARAN
https://bit.ly/FixtureRegistration2027
📖 GUIDEBOOK
https://bit.ly/FixtureGuide2027"""


def row(body, published="2026-12-29T03:17:23+00:00", result=None):
    return {
        "external_id": "test",
        "body": body,
        "published_at": published,
        "source_url": CHANNEL,
        "result": json.dumps(result or {"kind": "recruitment"}),
    }


class MissedRecruitmentRegressionTest(unittest.TestCase):
    def test_onboarding_not_merged_into_registration_close(self):
        now = datetime(2026, 12, 30, tzinfo=WIB)
        pub = datetime(2026, 12, 29, 10, 17, tzinfo=WIB)
        result = parse_schedule(SUKAWATI, now, pub, "recruitment")
        self.assertEqual(result["status"], "open")
        self.assertEqual(result["deadline"].isoformat(), "2027-01-05")
        closes = [e["date"] for e in result["events"] if e["kind"] == "registration_close"]
        self.assertEqual(closes, ["2027-01-05"])
        self.assertFalse(any(e["date"] == "2027-01-15" for e in result["events"]))

    def test_unknown_stage_label_does_not_inherit_previous_or_next_kind(self):
        body = (
            "Pendaftaran: 29 Desember 2026 - 5 Januari 2027\n"
            "Onboarding: 15 Januari 2027\n"
            "Focus Group Discussion (FGD): 16 Januari 2027\n"
            "Pengumuman Akhir: 17 Januari 2027"
        )
        events = _parse_source_events(body, "announcement")
        self.assertEqual(
            [(e["kind"], e["date"]) for e in events],
            [
                ("registration_open", "2026-12-29"),
                ("registration_close", "2027-01-05"),
                ("results", "2027-01-17"),
            ],
        )

    def test_multiline_date_before_label_still_parses(self):
        body = "OPREC\n26–31 Desember 2026\n└ Pendaftaran\n1 Januari 2027\n└ Seleksi Berkas"
        now = datetime(2026, 12, 30, tzinfo=WIB)
        pub = datetime(2026, 12, 29, tzinfo=WIB)
        result = parse_schedule(body, now, pub, "recruitment")
        self.assertEqual(result["deadline"].isoformat(), "2026-12-31")

    def test_project_recovers_sukawati_year_and_schedule(self):
        item = project(
            row(SUKAWATI),
            {},
            datetime(2026, 12, 30, tzinfo=WIB),
        )
        self.assertEqual(item["title"], "Menyinari Sukawati")
        self.assertEqual((item["year"], item["period"]), (2027, None))
        self.assertEqual((item["deadline"], item["status"]), ("2027-01-05", "open"))

    def test_project_cycle_fallback_and_non_kkn_guard(self):
        sagara = (
            "*[OPEN RECRUITMENT TIM KKN-PPM UGM PERIODE II: SAGARA PESANGGARAN]*\n"
            "Telah dibuka pendaftaran anggota Tim KKN-PPM UGM Periode 2: Sagara Pesanggaran\n"
            "- 27–30 Desember 2026: Pendaftaran\n- 3 Januari 2027: Pengumuman Seleksi Berkas"
        )
        item = project(
            row(sagara, "2026-12-27T08:33:00+00:00"),
            {},
            datetime(2026, 12, 30, tzinfo=WIB),
        )
        self.assertEqual((item["year"], item["period"], item["deadline"]), (2027, 2, "2026-12-30"))
        general = project(
            row(
                "New year, new me? Let's talk on day one of 2027, over free dinner. "
                "Friday, 1 January, 18.00 WIB",
                "2026-12-30T12:42:00+00:00",
                {"kind": "unknown"},
            ),
            {},
            datetime(2026, 12, 30, tzinfo=WIB),
        )
        self.assertIsNone(general["year"])
        reseller = project(
            row(
                "OPEN RESELLER KEDAI HASIAN! PENDAFTARAN 9 DESEMBER 2026-24 DESEMBER 2026",
                "2026-12-21T06:13:00+00:00",
                {"kind": "sales"},
            ),
            {},
            datetime(2026, 12, 30, tzinfo=WIB),
        )
        self.assertIsNone(reseller)

    def test_heading_extracts_explicit_team_names(self):
        ngablak = "🚨 OPEN CALL !! PENJARINGAN ANGGOTA AWAL TIM KKN-PPM UGM NGABLAK ASKARA 🚨\nHalo semua"
        self.assertEqual(heading(ngablak, None, None), "Ngablak Askara")
        pammasa = "TABE'! MASIH MENCARI TEMPAT KKN? PAMMASA BANTAENG MASIH BUKA KESEMPATAN UNTUKMU\nHalo"
        self.assertEqual(heading(pammasa, None, None), "Pammasa Bantaeng")
        maesa = "🐙 *[LAST DAY OF REGISTRATION – MAESA GANGGA 2027]*\nLAST CALL!"
        self.assertEqual(heading(maesa, None, None), "Maesa Gangga")


if __name__ == "__main__":
    unittest.main()
