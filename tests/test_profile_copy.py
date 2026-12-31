"""Regression fixtures for semantic-model presentation, not source data."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from profile_copy import division_label, format_divisions, format_facts, program_label
from semantic import validate
from profile import _divisi_section, _program_section


def fact(text, quote=None):
    return {"text": text, "ref": "post:test", "quote": quote or text}


class ProfileCopyTest(unittest.TestCase):
    def test_model_heading_is_a_name_not_a_sentence(self):
        for raw, expected in [
            ("Nama divisi adalah Bendahara.", "Bendahara"),
            ("Nama divisi: Desain, Dokumentasi, Dekorasi.", "Desain, Dokumentasi, Dekorasi"),
            ("Divisi ini bernama LokoTrans.", "LokoTrans"),
            ("Divisi Sponsorship & Fundraising.", "Sponsorship & Fundraising"),
            ("Divisi 1", "Divisi 1"),
            ("Safety, Health, and Environment (SHE)", "Safety, Health, and Environment (SHE)"),
            ("Nama divisi adalah Divisi DDD.", "DDD"),
            ("Nama divisi adalah", ""),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(division_label(raw), expected)
                self.assertEqual(division_label(expected), expected)

    def test_programs_are_concise_and_not_invented(self):
        for raw, expected in [
            ("Fokus program kerja mencakup sektor pariwisata.", "Pariwisata"),
            ("Fokus program kerja mencakup digitalisasi ekonomi.", "Digitalisasi ekonomi"),
            ("Fokus program kerja mencakup bidang kesehatan.", "Kesehatan"),
            ("Program kerja mencakup penguatan ekonomi lokal.", "Penguatan ekonomi lokal"),
            ("Fokus program: Pengembangan Agroindustri Berbasis Konservasi Lingkungan.", "Pengembangan Agroindustri Berbasis Konservasi Lingkungan"),
            ("Sektor Agro dan Maritim mendorong pengembangan produktivitas pertanian.", "Sektor Agro dan Maritim mendorong pengembangan produktivitas pertanian"),
            ("Fokus Klaster Agro: pengembangan pertanian", "Fokus Klaster Agro: pengembangan pertanian"),
        ]:
            self.assertEqual(program_label(raw), expected)
            self.assertEqual(program_label(expected), expected)

    def test_model_and_old_cached_facts_are_normalized_with_evidence(self):
        source = "Bendahara. Sekretaris. Mengelola keuangan. Menyusun laporan. Pariwisata dan digitalisasi ekonomi. Memiliki pengalaman."
        profile = {
            "divisions": [
                {"name": fact("Nama divisi adalah Bendahara.", "Bendahara"), "duties": [fact("Tugas: mengelola keuangan.", "Mengelola keuangan.")], "requirements": [fact("Kriteria khusus: memiliki pengalaman.", "Memiliki pengalaman.")]},
                {"name": fact("Divisi Bendahara.", "Bendahara"), "duties": [fact("Menyusun laporan.")], "requirements": []},
                {"name": fact("Nama divisi adalah Sekretaris.", "Sekretaris"), "duties": [], "requirements": []},
            ],
            "programs": [fact("Fokus program kerja mencakup sektor pariwisata.", "Pariwisata dan digitalisasi ekonomi."), fact("Pariwisata", "Pariwisata dan digitalisasi ekonomi.")],
        }
        p = validate(profile, {"post:test": source})
        self.assertEqual([d["name"]["text"] for d in p["divisions"]], ["Bendahara", "Sekretaris"])
        self.assertEqual([f["text"] for f in p["divisions"][0]["duties"]], ["Mengelola keuangan.", "Menyusun laporan."])
        self.assertEqual(p["divisions"][0]["requirements"][0]["text"], "Memiliki pengalaman.")
        self.assertEqual(p["divisions"][0]["name"]["quote"], "Bendahara")
        self.assertEqual(p["programs"], [fact("Pariwisata", "Pariwisata dan digitalisasi ekonomi.")])
        self.assertEqual(validate(p, {"post:test": source}), p)
        # Older records render correctly even before a new model call.
        h = _divisi_section({"semanticProfile": profile}, {})
        self.assertEqual(h.count("<summary>Bendahara</summary>"), 1)
        self.assertIn("Sekretaris", h)
        self.assertNotIn("Nama divisi adalah", h)
        self.assertNotIn("Kriteria khusus:", h)
        h = _program_section({}, {"Program kerja": profile["programs"]})
        self.assertEqual(h.count("<p>Pariwisata</p>"), 1)
        self.assertNotIn("Fokus program kerja mencakup", h)
        self.assertEqual(profile["divisions"][0]["name"]["text"], "Nama divisi adalah Bendahara.")

    def test_distinct_roles_stay_separate_and_requirements_preserve_negation(self):
        roles = [{"name":fact(x)} for x in ("Desain", "Dokumentasi", "Desain, Dokumentasi, Dekorasi")]
        self.assertEqual(len(format_divisions(roles)), 3)
        self.assertEqual(format_facts("requirements", [fact("Kriteria khusus: tidak wajib memiliki kamera.")])[0]["text"], "Tidak wajib memiliki kamera.")
