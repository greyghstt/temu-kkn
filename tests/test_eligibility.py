"""Synthetic eligibility tests; run via python3 -m unittest discover -s tests."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from eligibility import enrich

CATALOG = [
    {"name": "Elektronika dan Instrumentasi", "faculty": "FMIPA", "degree": "S1", "aliases": ["ELINS", "Elektronika & Instrumentasi"]},
    {"name": "Teknik Elektro", "faculty": "Teknik", "degree": "S1", "aliases": []},
    {"name": "Teknologi Rekayasa Elektro", "faculty": "Sekolah Vokasi", "degree": "D4", "aliases": []},
    {"name": "Teknologi Informasi", "faculty": "Teknik", "degree": "S1", "aliases": ["TI"]},
    {"name": "Teknik Industri", "faculty": "Teknik", "degree": "S1", "aliases": ["TI"]},
    {"name": "Manajemen", "faculty": "FEB", "degree": "S1", "aliases": ["Manajemen Bisnis"]},
    {"name": "Ilmu Komputer", "faculty": "FMIPA", "degree": "S1", "aliases": ["Ilkom"]},
    {"name": "Ilmu Komunikasi", "faculty": "FISIP", "degree": "S1", "aliases": []},
    {"name": "Teknik Sipil", "faculty": "Teknik", "degree": "S1", "aliases": []},
    {"name": "Geografi", "faculty": "Geografi", "degree": "S1", "aliases": []},
    {"name": "Geografi Lingkungan", "faculty": "Geografi", "degree": "S1", "aliases": []},
    {"name": "Kimia", "faculty": "FMIPA", "degree": "S1", "aliases": []},
    {"name": "Teknik Kimia", "faculty": "Teknik", "degree": "S1", "aliases": []},
]
ELINS = "Elektronika dan Instrumentasi"


def run(text):
    return enrich({"body": text}, CATALOG)


class EligibilityTest(unittest.TestCase):
    def test_explicit_required_and_elins(self):
        r = run("Terbuka untuk mahasiswa ELINS dan Teknik Sipil.")
        self.assertEqual(r["requiredPrograms"], [ELINS, "Teknik Sipil"])
        self.assertEqual(r["mentionedPrograms"], [ELINS, "Teknik Sipil"])
        self.assertEqual(r["preferredPrograms"], [])
        self.assertEqual(r["excludedPrograms"], [])

    def test_preferred(self):
        r = run("ELINS diutamakan\nProdi: Teknik Elektro")
        self.assertEqual(r["preferredPrograms"], [ELINS])
        self.assertEqual(r["requiredPrograms"], ["Teknik Elektro"])

    def test_excluded_and_all(self):
        r = run("Semua prodi kecuali ELINS")
        self.assertEqual(r["excludedPrograms"], [ELINS])
        self.assertEqual(r["requiredPrograms"], [])

    def test_negative_all_not_broad(self):
        r = run("Tidak terbuka untuk semua prodi")
        self.assertEqual(r["requiredPrograms"], [])
        self.assertEqual(r["mentionedPrograms"], [])

    def test_negative_exception(self):
        r = run("Tidak terbuka untuk semua prodi kecuali ELINS")
        self.assertEqual(r["requiredPrograms"], [ELINS])
        self.assertEqual(r["excludedPrograms"], [])

    def test_negative_clauses(self):
        for text in (
            "Tidak menerima mahasiswa ELINS",
            "Bukan untuk ELINS",
            "Selain ELINS",
            "ELINS tidak diterima",
            "ELINS dikecualikan",
        ):
            r = run(text)
            self.assertEqual(r["excludedPrograms"], [ELINS], text)
            self.assertEqual(r["requiredPrograms"], [], text)

    def test_negative_scope_per_clause(self):
        r = run("ELINS diutamakan, kecuali Teknik Elektro")
        self.assertEqual(r["preferredPrograms"], [ELINS])
        self.assertEqual(r["excludedPrograms"], ["Teknik Elektro"])

    def test_all_programs(self):
        r = run("Terbuka untuk seluruh program studi")
        self.assertEqual(r["requiredPrograms"], [])

    def test_no_faculty_expansion(self):
        r = run("Mahasiswa Fakultas Teknik diutamakan. Mahasiswa Saintek diprioritaskan.")
        self.assertEqual(r["requiredPrograms"], [])
        self.assertEqual(r["preferredPrograms"], [])
        self.assertEqual(r["mentionedPrograms"], [])

    def test_false_positives(self):
        for text in (
            "Mahasiswa wajib memiliki manajemen waktu yang baik",
            "Program kerja Manajemen diutamakan",
            "Lokasi: Geografi",
            "Tema: Teknologi Pangan",
            "Kegiatan Desa Wisata Agro",
        ):
            r = run(text)
            self.assertEqual(r["requiredPrograms"], [], text)
            self.assertEqual(r["preferredPrograms"], [], text)
            self.assertEqual(r["excludedPrograms"], [], text)
            self.assertEqual(r["mentionedPrograms"], [], text)

    def test_ambiguity_and_distinct_names(self):
        r = run("Mahasiswa TI, Ilmu Komputer, Ilmu Komunikasi, Teknik Elektro, Teknologi Rekayasa Elektro, dan ELINS")
        self.assertEqual(
            r["requiredPrograms"],
            sorted(["Ilmu Komputer", "Ilmu Komunikasi", "Teknik Elektro", "Teknologi Rekayasa Elektro", ELINS]),
        )
        self.assertNotIn("Teknologi Informasi", r["mentionedPrograms"])
        self.assertNotIn("Teknik Industri", r["mentionedPrograms"])

    def test_longest_match_and_mention_only(self):
        r = run("Kami bekerja sama dengan Geografi Lingkungan. ELINS disebut.")
        self.assertEqual(r["mentionedPrograms"], [ELINS, "Geografi Lingkungan"])
        self.assertEqual(r["requiredPrograms"], [])
        self.assertEqual(r["preferredPrograms"], [])

    def test_manajemen_bisnis_alias(self):
        r = run("Prodi: Manajemen Bisnis")
        self.assertEqual(r["requiredPrograms"], ["Manajemen"])

    def test_required_preferred_disjoint(self):
        r = run("Semua prodi, ELINS diutamakan")
        self.assertIn(ELINS, r["preferredPrograms"])
        self.assertNotIn(ELINS, r["requiredPrograms"])
        self.assertNotIn("Teknik Sipil", r["requiredPrograms"])


if __name__ == "__main__":
    unittest.main()
