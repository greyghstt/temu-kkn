"""Synthetic eligibility tests; run via python3 -m unittest discover -s tests."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cohort import prepare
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
    {"name": "Gizi", "faculty": "Kedokteran, Kesehatan Masyarakat, dan Keperawatan", "degree": "S1", "aliases": ["Gizi Kesehatan"]},
    {"name": "Kedokteran Gigi", "faculty": "Kedokteran Gigi", "degree": "S1", "aliases": []},
    {"name": "Farmasi", "faculty": "Farmasi", "degree": "S1", "aliases": []},
    {"name": "Kehutanan", "faculty": "Kehutanan", "degree": "S1", "aliases": []},
    {"name": "Pariwisata", "faculty": "Ilmu Budaya", "degree": "S1", "aliases": []},
    {"name": "Akuntansi", "faculty": "Ekonomika dan Bisnis", "degree": "S1", "aliases": []},
    {"name": "Psikologi", "faculty": "Psikologi", "degree": "S1", "aliases": []},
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
            "Semua prodi selain ELINS",
            "ELINS tidak diterima",
            "ELINS dikecualikan",
        ):
            r = run(text)
            self.assertEqual(r["excludedPrograms"], [ELINS], text)
            self.assertEqual(r["requiredPrograms"], [], text)

    def test_exclusion_requires_admission_not_descriptive_conjunction(self):
        for topic, text in (
            ("Profil", "Selain sektor pertanian dan pariwisata, Kecamatan Contoh juga dikenal sebagai sentra produksi buah."),
            ("Divisi", "Selain itu, divisi Humas juga memiliki tanggung jawab untuk memberikan informasi."),
            ("Berkas", "Bagi pendaftar divisi selain Divisi DDE yang hendak mengirimkan portofolio tetap dipersilahkan."),
            ("Prodi", "Selain ELINS"),
            ("Prodi", "ELINS tidak diutamakan"),
            ("Profil", "Semua sektor kecuali pariwisata memiliki fasilitas yang baik."),
        ):
            item={"guideFacts":[{"topic":topic,"text":text,"page":3}]}
            rules=enrich(item)["eligibilityRules"]
            self.assertFalse([r for r in rules if r["rule"]=="excluded"], text)

    def test_exclusion_target_does_not_leak_into_positive_parenthesized_list(self):
        items=(
            ("Untuk Kluster Lainnya Selain Medika (Agro, Soshum, Saintek)", {"Medika"}),
            ("Dicari mahasiswa dari jurusan apapun (selain Medika) yang punya skill editing", {"Medika"}),
            ("Tidak menerima prodi ELINS, Teknik Elektro", {ELINS, "Teknik Elektro"}),
        )
        for text,expected in items:
            result=run(text)
            self.assertEqual({r["target"] for r in result["eligibilityRules"] if r["rule"]=="excluded"},expected,text)

    def test_old_exclusion_never_overrides_verified_open_all(self):
        item={"body":"Terbuka untuk semua prodi", "excludedPrograms":["Pariwisata"],
              "guideFacts":[{"topic":"Profil","page":3,"text":"Selain sektor pertanian dan pariwisata, desa ini juga menghasilkan nanas."}],
              "semanticProfile":{"eligibility":[{"scope":"program","target":"Pariwisata","rule":"excluded","text":"Pariwisata tidak diterima","ref":"page:x:3","quote":"Selain sektor pertanian dan pariwisata, desa ini juga menghasilkan nanas."}]}}
        prepare(item)
        self.assertTrue(item["allPrograms"])
        self.assertEqual(item["excludedPrograms"], [])
        self.assertFalse(any(r["rule"]=="excluded" for r in item["eligibilityRules"]))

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

    def test_saga_ranked_preferences_multiline(self):
        for text in (
            "Semua prodi dapat mendaftar.\nDiutamakan: 1. ELINS 2. Teknik Elektro",
            "Semua prodi boleh daftar\nPrioritas prodi:\n1. ELINS\n2. Teknik Elektro",
        ):
            r = run(text)
            self.assertTrue(r["allPrograms"], text)
            self.assertEqual(r["requiredPrograms"], [], text)
            self.assertEqual(r["excludedPrograms"], [], text)
            self.assertEqual(r["preferredPrograms"], sorted([ELINS, "Teknik Elektro"]), text)
            ordered = [
                (x["target"], x["order"])
                for x in r["eligibilityRules"]
                if x["scope"] == "program" and x["rule"] == "preferred"
            ]
            self.assertEqual(ordered, [(ELINS, None), ("Teknik Elektro", None)], text)

    def test_bhuana_other_programs_open(self):
        r = run("Prodi: ELINS\nProdi lain boleh daftar")
        self.assertTrue(r["allPrograms"])
        self.assertEqual(r["requiredPrograms"], [])
        self.assertEqual(r["preferredPrograms"], [])
        self.assertEqual(r["excludedPrograms"], [])
        self.assertEqual(r["mentionedPrograms"], [ELINS])
        self.assertTrue(
            any(
                x["scope"] == "program" and x["target"] is None and x["rule"] == "all"
                for x in r["eligibilityRules"]
            )
        )
        r = run("Mahasiswa ELINS diutamakan. Prodi lain boleh daftar.")
        self.assertTrue(r["allPrograms"])
        self.assertEqual(r["preferredPrograms"], [ELINS])
        self.assertEqual(r["requiredPrograms"], [])

    def test_medika_gizi_fkg_required_other_clusters_open(self):
        for text in (
            "Medika: Gizi, Kedokteran Gigi wajib. Klaster lain terbuka.",
            "Medika dibatasi untuk Gizi dan Kedokteran Gigi. Klaster lain terbuka.",
        ):
            r = run(text)
            self.assertEqual(r["requiredPrograms"], ["Gizi", "Kedokteran Gigi"], text)
            self.assertEqual(r["preferredPrograms"], [], text)
            self.assertFalse(r["allPrograms"], text)
            clusters = {
                x["target"]: x["rule"]
                for x in r["eligibilityRules"]
                if x["scope"] == "cluster"
            }
            self.assertEqual(clusters.get("Medika"), "required", text)
            for name in ("Saintek", "Soshum", "Agro"):
                self.assertEqual(clusters.get(name), "all", text)

    def test_langkara_scoped_clusters(self):
        r = run("Terbuka untuk klaster Medika dan Agro")
        self.assertFalse(r["allPrograms"])
        self.assertEqual(r["requiredPrograms"], [])
        self.assertEqual(r["preferredPrograms"], [])
        self.assertEqual(r["excludedPrograms"], [])
        self.assertEqual(r["mentionedClusters"], ["Agro", "Medika"])
        clusters = {
            x["target"]: x["rule"]
            for x in r["eligibilityRules"]
            if x["scope"] == "cluster"
        }
        self.assertEqual(clusters, {"Medika": "required", "Agro": "required"})
        self.assertTrue(
            any(
                x["scope"] == "program" and x["target"] is None and x["rule"] == "unspecified"
                for x in r["eligibilityRules"]
            )
        )

    def test_jepara_composition_not_demand(self):
        for text in (
            "Komposisi tim: 4 klaster lengkap",
            "Tim terdiri dari empat klaster: Saintek, Soshum, Medika, Agro",
        ):
            r = run(text)
            self.assertEqual(r["requiredPrograms"], [], text)
            self.assertEqual(r["preferredPrograms"], [], text)
            self.assertEqual(r["excludedPrograms"], [], text)
            self.assertEqual(r["mentionedPrograms"], [], text)
            self.assertFalse(r["allPrograms"], text)
            self.assertEqual(r["mentionedClusters"], [], text)
            self.assertEqual(
                [(x["scope"], x["target"], x["rule"]) for x in r["eligibilityRules"]],
                [("program", None, "unspecified")],
                text,
            )

    def test_scopes_and_distinct_rules(self):
        r = run("Terbuka untuk mahasiswa ELINS")
        self.assertEqual(r["requiredPrograms"], [ELINS])
        r = run("ELINS diutamakan")
        self.assertEqual(r["preferredPrograms"], [ELINS])
        r = run("Tidak menerima mahasiswa ELINS")
        self.assertEqual(r["excludedPrograms"], [ELINS])
        r = run("ELINS disebut.")
        self.assertEqual(r["mentionedPrograms"], [ELINS])
        self.assertEqual(r["requiredPrograms"], [])
        r = run("Semua prodi")
        self.assertTrue(r["allPrograms"])
        self.assertTrue(
            any(
                x["scope"] == "program" and x["target"] is None and x["rule"] == "all"
                for x in r["eligibilityRules"]
            )
        )
        r = run("Prodi belum disebutkan")
        self.assertEqual(
            [(x["scope"], x["target"], x["rule"]) for x in r["eligibilityRules"]],
            [("program", None, "unspecified")],
        )
        r = run("Prodi belum ditentukan")
        self.assertEqual(
            [(x["scope"], x["target"], x["rule"]) for x in r["eligibilityRules"]],
            [("program", None, "unknown")],
        )
        r = run("Fakultas Teknik diutamakan")
        self.assertEqual(r["requiredPrograms"], [])
        self.assertTrue(
            any(
                x["scope"] == "faculty" and x["target"] == "Teknik" and x["rule"] == "preferred"
                for x in r["eligibilityRules"]
            )
        )
        r = run("Klaster Medika dibatasi")
        self.assertTrue(
            any(
                x["scope"] == "cluster" and x["target"] == "Medika" and x["rule"] == "required"
                for x in r["eligibilityRules"]
            )
        )
        r = run("Divisi: Humas & publikasi diutamakan")
        self.assertTrue(
            any(
                x["scope"] == "division"
                and x["target"] == "Humas & publikasi"
                and x["rule"] == "preferred"
                for x in r["eligibilityRules"]
            )
        )
        r = run("Putaran 2: mahasiswa ELINS")
        self.assertTrue(
            any(
                x["scope"] == "round" and x["target"] == "Putaran 2" and x["rule"] == "required"
                for x in r["eligibilityRules"]
            )
        )
        r = run("Angkatan 2027: mahasiswa ELINS")
        self.assertTrue(
            any(
                x["scope"] == "cohort" and x["target"] == "2027" and x["rule"] == "required"
                for x in r["eligibilityRules"]
            )
        )

    def test_latest_explicit_exclusion_survives_partial_semantic_profile(self):
        item={"body":"Tidak menerima prodi Teknik Elektro. Gizi diutamakan.",
              "semanticProfile":{"eligibility":[{"scope":"program","target":"Gizi","rule":"preferred","text":"Gizi diutamakan","ref":"post:x","quote":"Gizi diutamakan"}]}}
        prepare(item)
        self.assertIn("Teknik Elektro",item["excludedPrograms"])
        self.assertIn("Gizi",item["preferredPrograms"])

    def test_latest_exclusion_overrides_old_semantic_preference(self):
        item={"body":"Tidak menerima prodi Teknik Elektro.",
              "semanticProfile":{"eligibility":[{"scope":"program","target":"Teknik Elektro","rule":"preferred","text":"Teknik Elektro diutamakan","ref":"post:old","quote":"Teknik Elektro diutamakan"}]}}
        prepare(item)
        self.assertIn("Teknik Elektro",item["excludedPrograms"])
        self.assertNotIn("Teknik Elektro",item["preferredPrograms"])

    def test_cohort_prepare_preserves_safe_flags_and_no_raw_body(self):
        item = {
            "body": "Kami bekerja sama dengan ELINS. Komposisi tim: 4 klaster lengkap. bodyonlyxyz",
            "programs": ["ELINS", "Teknik Sipil"],
            "excludedPrograms": ["Teknik Elektro"],
            "requiredPrograms": ["Ilmu Komputer"],
            "preferredPrograms": ["ELINS"],
            "mentionedPrograms": ["Geografi"],
            "allPrograms": False,
            "roles": ["Humas"],
            "clusters": ["Medika"],
            "topics": ["Prodi"],
            "title": "Tim Uji",
            "location": "Sleman",
            "province": "DI Yogyakarta",
            "theme": "Pendidikan",
            "region": "Jawa",
            "posterFacts": [{"text": "Poster"}],
        }
        prepare(item)
        # An ungrounded legacy exclusion must not survive raw source validation.
        self.assertEqual(item["excludedPrograms"], [])
        self.assertEqual(item["requiredPrograms"], ["Ilmu Komputer"])
        self.assertEqual(item["preferredPrograms"], [ELINS])
        self.assertEqual(item["programs"], sorted([ELINS, "Ilmu Komputer"]))
        self.assertEqual(
            item["mentionedPrograms"], sorted([ELINS, "Geografi", "Teknik Sipil"])
        )
        self.assertFalse(item["allPrograms"])
        self.assertTrue(item["hasPoster"])
        self.assertIn("elins", item["search"])
        self.assertIn("ilkom", item["search"])
        self.assertNotIn("bodyonlyxyz", item["search"])
        self.assertNotIn("komposisi", item["search"])

        composition = {
            "body": "Komposisi tim: 4 klaster lengkap",
            "programs": ["ELINS"],
            "excludedPrograms": [],
            "roles": [],
            "clusters": [],
            "topics": [],
        }
        prepare(composition)
        self.assertEqual(composition["programs"], [])
        self.assertEqual(composition["requiredPrograms"], [])
        self.assertEqual(composition["preferredPrograms"], [])
        self.assertEqual(composition["mentionedPrograms"], [ELINS])
        self.assertFalse(composition["allPrograms"])
        self.assertNotIn("komposisi", composition["search"])

    def test_saga_ekor_borneo_exact_announcement_and_guide_fact(self):
        body = (
            "Terbuka untuk seluruh prodi, diutamakan dari:\n"
            "🩺 Medika: Kedokteran Gigi, Gizi, Farmasi\n"
            "🌾 Agro: Kehutanan, Pertanian, Teknologi Pertanian, Perikanan\n"
            "🏛️ Soshum: Pariwisata, Akuntansi, Psikologi\n"
            "🔧 Saintek: Ilmu Komputer, TI\n\n"
            "💢 POIN PLUS KALO KAMU: 💢\n"
            "🩺 Klaster Medika\n\n"
            "📅 Timeline:"
        )
        r = enrich(
            {
                "body": body,
                "guideFacts": [
                    {
                        "text": "Berasal dari beberapa jurusan berikut: MEDIKA: Kedokteran Gigi, Gizi, Farmasi",
                        "topic": "Prodi",
                        "page": 1,
                    }
                ],
            },
            CATALOG,
        )
        self.assertTrue(r["allPrograms"])
        self.assertEqual(r["requiredPrograms"], [])
        self.assertEqual(
            r["preferredPrograms"],
            sorted(
                [
                    "Kedokteran Gigi",
                    "Gizi",
                    "Farmasi",
                    "Kehutanan",
                    "Pariwisata",
                    "Akuntansi",
                    "Psikologi",
                    "Ilmu Komputer",
                ]
            ),
        )
        self.assertEqual(r["mentionedClusters"], ["Agro", "Medika", "Saintek", "Soshum"])
        for invented in ("Pertanian", "Teknologi Pertanian", "Perikanan", "TI", "Teknologi Informasi", "Teknik Industri"):
            self.assertNotIn(invented, r["mentionedPrograms"])
        self.assertFalse(
            any(
                x["scope"] == "program" and x["rule"] == "required"
                for x in r["eligibilityRules"]
            )
        )
        self.assertTrue(
            any(
                x["scope"] == "program" and x["target"] is None and x["rule"] == "all"
                for x in r["eligibilityRules"]
            )
        )
        clusters = {
            x["target"]: x["rule"]
            for x in r["eligibilityRules"]
            if x["scope"] == "cluster"
        }
        self.assertEqual(
            clusters,
            {"Medika": "preferred", "Agro": "preferred", "Soshum": "preferred", "Saintek": "preferred"},
        )

        guide_only = run(
            "Berasal dari beberapa jurusan berikut: MEDIKA: Kedokteran Gigi, Gizi, Farmasi"
        )
        self.assertEqual(guide_only["requiredPrograms"], [])
        self.assertEqual(
            guide_only["mentionedPrograms"],
            sorted(["Kedokteran Gigi", "Gizi", "Farmasi"]),
        )

    def test_sanjung_riung_priority_clusters_scoped(self):
        r = run(
            "PRIORITAS KLASTER\n"
            "👥 Soshum — semua prodi\n"
            "🪴 Agro — semua prodi\n"
            "⚕️ Medika — Gizi dan FKG\n"
            "🧫 Saintek — semua prodi"
        )
        self.assertFalse(r["allPrograms"])
        self.assertEqual(r["requiredPrograms"], [])
        self.assertEqual(r["preferredPrograms"], sorted(["Gizi", "Kedokteran Gigi"]))
        self.assertEqual(r["mentionedClusters"], ["Agro", "Medika", "Saintek", "Soshum"])
        self.assertFalse(
            any(
                x["scope"] == "program" and x["rule"] in ("all", "required")
                for x in r["eligibilityRules"]
            )
        )
        clusters = {
            x["target"]: x["rule"]
            for x in r["eligibilityRules"]
            if x["scope"] == "cluster"
        }
        self.assertEqual(
            clusters,
            {"Soshum": "preferred", "Agro": "preferred", "Medika": "preferred", "Saintek": "preferred"},
        )

    def test_cohort_prepare_overrides_legacy_all_for_scoped_sanjung_riung(self):
        item = {
            "body": (
                "PRIORITAS KLASTER\n"
                "👥 Soshum — semua prodi\n"
                "🪴 Agro — semua prodi\n"
                "⚕️ Medika — Gizi dan FKG\n"
                "🧫 Saintek — semua prodi"
            ),
            "allPrograms": True,
            "programs": [],
            "excludedPrograms": [],
            "requiredPrograms": [],
            "preferredPrograms": [],
            "mentionedPrograms": [],
            "roles": [],
            "clusters": [],
            "topics": [],
        }
        prepare(item)
        self.assertFalse(item["allPrograms"])
        self.assertEqual(item["requiredPrograms"], [])
        self.assertEqual(item["preferredPrograms"], sorted(["Gizi", "Kedokteran Gigi"]))
        self.assertEqual(item["mentionedClusters"], ["Agro", "Medika", "Saintek", "Soshum"])
        clusters = {
            x["target"]: x["rule"]
            for x in item["eligibilityRules"]
            if x["scope"] == "cluster"
        }
        self.assertEqual(
            clusters,
            {"Soshum": "preferred", "Agro": "preferred", "Medika": "preferred", "Saintek": "preferred"},
        )

    def test_cohort_prepare_keeps_saga_broad_all(self):
        item = {
            "body": (
                "Terbuka untuk seluruh prodi, diutamakan dari:\n"
                "🩺 Medika: Kedokteran Gigi, Gizi, Farmasi\n"
                "🌾 Agro: Kehutanan, Pertanian, Teknologi Pertanian, Perikanan\n"
                "🏛️ Soshum: Pariwisata, Akuntansi, Psikologi\n"
                "🔧 Saintek: Ilmu Komputer, TI\n\n"
                "💢 POIN PLUS KALO KAMU: 💢\n"
                "🩺 Klaster Medika\n\n"
                "📅 Timeline:"
            ),
            "allPrograms": False,
            "programs": [],
            "excludedPrograms": [],
            "requiredPrograms": [],
            "preferredPrograms": [],
            "mentionedPrograms": [],
            "roles": [],
            "clusters": [],
            "topics": [],
        }
        prepare(item)
        self.assertTrue(item["allPrograms"])
        self.assertEqual(item["requiredPrograms"], [])
        self.assertIn("Gizi", item["preferredPrograms"])
        self.assertIn("Kedokteran Gigi", item["preferredPrograms"])

    def test_cohort_prepare_preserves_legacy_all_without_raw_source(self):
        item = {
            "allPrograms": True,
            "programs": [],
            "excludedPrograms": [],
            "roles": [],
            "clusters": [],
            "topics": [],
        }
        prepare(item)
        self.assertTrue(item["allPrograms"])


if __name__ == "__main__":
    unittest.main()
