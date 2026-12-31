"""Run via python3 -m unittest discover -s tests; no network or production writes."""

from datetime import datetime
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from export_data import CHANNEL, WIB, academic, geo, project, safe_url, scrub


class ExportTest(unittest.TestCase):
    def test_contact_variants(self):
        for value in ("0812/4567_1234","0812—4567—1234","@tester","https://t.me/test"):
            self.assertNotIn(value,scrub(value))
    def item(self, body, cache=None):
        return project(
            dict(
                external_id="123",
                body=body,
                source_url=CHANNEL,
                result="{}",
                published_at="2026-12-25T12:40:00Z",
            ),
            cache or {},
            datetime(2026, 12, 26, 21, tzinfo=WIB),
        )

    def test_extended(self):
        i = self.item(
            "OPEN RECRUITMENT P2 2027\nPendaftaran: 22-25 Des 2026\nExtended: 26-27 Desember 2026"
        )
        self.assertEqual(
            (i["status"], i["deadline"], i["period"], i["kind"]),
            ("open", "2026-12-27", 2, "extension"),
        )

    def test_no_extend(self):
        i = self.item("NO EXTEND! Tanpa perpanjangan\nPendaftaran 23-26 Desember 2026")
        self.assertEqual(i["kind"], "recruitment")

    def test_close_clock(self):
        i = self.item("Pendaftaran 22-26 Desember 2026, 21.30 WITA")
        self.assertTrue(i["deadlineAt"].endswith("20:30:00+07:00"))
        self.assertEqual(i["status"], "closed")

    def test_no_registration(self):
        i = self.item(
            "Wawancara 28 Desember 2026\nPengumuman hasil seleksi: 30 Desember 2026"
        )
        self.assertIsNone(i["deadline"])

    def test_multiline(self):
        i = self.item(
            "OPREC\n26–31 Desember 2026\n└ Pendaftaran\n1 Januari 2027\n└ Seleksi Berkas"
        )
        self.assertEqual(i["deadline"], "2026-12-31")

    def test_conflict(self):
        self.assertEqual(
            self.item("Pendaftaran 26 Desember 2026\nPendaftaran 27 Desember 2026")[
                "status"
            ],
            "verify",
        )

    def test_allow_exclude(self):
        programs, excl, clusters, broad = academic(
            "Semua prodi kecuali ELINS\nSaintek: Teknik Sipil"
        )
        self.assertTrue(broad)
        self.assertEqual(programs, ["Teknik Sipil"])
        self.assertEqual(clusters, ["Saintek"])
        self.assertEqual(excl, ["Elektronika dan Instrumentasi"])

    def test_cluster_not_all(self):
        self.assertFalse(academic("Semua klaster, mahasiswa Saintek")[3])

    def test_redaction(self):
        for s in (
            "wa.me/6281111111111",
            "+62 812.111.111.11",
            "example@example.com",
            "０８１２３４５６７８９",
        ):
            self.assertNotIn(s, scrub(s))
            self.assertIn("disamarkan", scrub(s))

    def test_no_unsafe_url(self):
        for u in (
            "http://example.com",
            "javascript:alert(1)",
            "https://wa.me/628123456789",
            "https://u:p@example.com/",
            "https://example.com?token=abc",
            "https://localhost/",
            "https://127.0.0.1/",
        ):
            self.assertIsNone(safe_url(u))

    def test_apply_not_first(self):
        i = self.item(
            "Guidebook: bit.ly/OprecA\nLink Pendaftaran: https://forms.gle/form"
        )
        self.assertEqual(i["applyUrl"], "https://forms.gle/form")
        self.assertEqual(i["guideUrl"], "https://bit.ly/OprecA")

    def test_guide(self):
        s = "Guidebook: https://bit.ly/GuidebookA"
        i = self.item(s)
        g = dict(
            url=i["guideUrl"],
            pages=11,
            status="analyzed",
            evidence=[
                dict(topic="Prodi", page=4, text="ELINS prioritas"),
                dict(topic="Divisi", page=5, text="Kontak 08123456789"),
            ],
        )
        j = self.item(s, {i["id"]: g})
        self.assertEqual(len(j["guideFacts"]), 1)
        self.assertTrue(j["guideAnalyzed"])
        self.assertIn("elins", j["search"])
        self.assertNotIn("08123456789", json.dumps(j))
        self.assertFalse(self.item(s + "2", {i["id"]: g})["guideAnalyzed"])

    def test_sales(self):
        self.assertIsNone(self.item("OPEN PO BENDERA MERAH PUTIH UNTUK PENERJUNAN KKN"))
        self.assertIsNone(self.item("  "))

    def test_it_role_not_english_pronoun(self):
        for body in (
            "OPEN RECRUITMENT KKN 2027\nONE MORE CHANCE, DON'T MISS IT!",
            "OPEN RECRUITMENT KKN 2027\nit is fine",
            "OPEN RECRUITMENT KKN 2027\nSaintek: Teknologi Informasi, Elektro",
        ):
            self.assertNotIn("Teknologi informasi", self.item(body)["roles"])
        for body in (
            "OPEN RECRUITMENT KKN 2027\nDivisi: Media Kreatif dan IT",
            "OPEN RECRUITMENT KKN 2027\nDivisi: IT",
            "OPEN RECRUITMENT KKN 2027\nHumas, Publikasi, dan IT",
            "OPEN RECRUITMENT KKN 2027\nDivisi: informasi dan teknologi",
        ):
            self.assertIn("Teknologi informasi", self.item(body)["roles"])

    def test_geo(self):
        self.assertEqual(geo("Kabupaten Banyuwangi"), "Jawa Timur")
        self.assertEqual(geo("Kecamatan Belakang Padang, Kota Batam, Kep. Riau"), "Kepulauan Riau")
        self.assertEqual(geo("Kota Batam, Kep Riau"), "Kepulauan Riau")
        self.assertEqual(geo("Kota Batam"), "Kepulauan Riau")
        self.assertEqual(geo("Provinsi Riau"), "Riau")
        self.assertEqual(geo("Kabupaten Bima, NTB"), "Nusa Tenggara Barat")
        self.assertIsNone(geo("Kabupaten tidak diketahui"))

    def test_negative_scope(self):
        self.assertFalse(academic("Tidak terbuka untuk semua prodi")[3])
        self.assertTrue(academic("Terbuka untuk seluruh program studi")[3])
        self.assertEqual(academic("Selain sektor pertanian dan pariwisata, desa ini juga dikenal sebagai sentra buah")[1], [])
        self.assertEqual(academic("Semua prodi selain Pariwisata")[1], ["Pariwisata"])

    def test_no_unsafe_guide_snippet(self):
        text = "Guidebook: https://bit.ly/GuidebookA"
        i = self.item(text)
        cached = {
            "url": i["guideUrl"],
            "status": "analyzed",
            "evidence": [dict(topic="Prodi", page=3, text="Hubungi abc@example.org")],
        }
        self.assertFalse(self.item(text, {i["id"]: cached})["guideAnalyzed"])

    def test_ocr_context(self):
        from export_data import useful_fact

        self.assertFalse(useful_fact("Prodi", "Kegiatan Desa Wisata Agro"))
        self.assertFalse(useful_fact("Biaya", "Mengelola kas dan iuran anggota"))
        self.assertFalse(useful_fact("Divisi", "Berkoordinasi bersama divisi humas"))
        self.assertTrue(useful_fact("Biaya", "Biaya transportasi dari Yogyakarta"))
        self.assertTrue(useful_fact("Prodi", "Terbuka bagi mahasiswa ELINS"))

    def test_pdf_join_checks_current_file_and_pages(self):
        import tempfile
        from export_data import enrich_guides

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "hermes").mkdir()
            url = "https://bit.ly/guidebook"
            pdf = "a" * 64 + ".pdf"
            g = {"url": url, "pages": 12}
            (path / "sources.json").write_text(json.dumps({url: {"file": pdf}}))
            result = {
                "model": "gpt-6.2-sol",
                "method": "text",
                "facts": [
                    dict(topic="Berkas", page=3, text="Wajib membawa portofolio."),
                    dict(topic="Berkas", page=13, text="Halaman di luar PDF."),
                ],
            }
            (path / "hermes/results.json").write_text(json.dumps({pdf: result}))
            enrich_guides({"one": g}, path)
            self.assertTrue(g["hermes"])
            self.assertEqual(len(g["evidence"]), 1)
            (path / "sources.json").write_text(
                json.dumps({url: {"file": "b" * 64 + ".pdf"}})
            )
            new = {"url": url, "pages": 12}
            enrich_guides({"one": new}, path)
            self.assertNotIn("hermes", new)
