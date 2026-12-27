import json, re, unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "assets/catalog.json").read_text(encoding="utf-8"))
EXPECTED_ALIASES = {
    "Elektronika dan Instrumentasi": {"ELINS", "Elektronika & Instrumentasi"},
    "Teknologi Rekayasa Perangkat Lunak": {"TRPL"},
    "Teknologi Rekayasa Instrumentasi dan Kontrol": {"TRI", "Teknologi Rekayasa Instrumentasi"},
    "Ilmu Komputer": {"Ilkom", "Ilkomp"},
    "Kartografi dan Penginderaan Jauh": {"KPJ"},
    "Perencanaan Wilayah dan Kota": {"PWK"},
    "Ilmu Aktuaria": {"Aktuaria"},
    "Kedokteran": {"Pendidikan Dokter"},
    "Ilmu Keperawatan": {"Keperawatan"},
    "Gizi": {"Gizi Kesehatan"},
    "Manajemen Informasi Kesehatan": {"MIK"},
    "Manajemen": {"Manajemen Bisnis"},
    "Ilmu Hubungan Internasional": {"Hubungan Internasional"},
    "Ilmu dan Industri Peternakan": {"Peternakan"},
    "Teknologi Pangan dan Hasil Pertanian": {"Teknologi Pangan", "TPHP"},
    "Bahasa dan Sastra Indonesia": {"Sastra Indonesia"},
    "Bahasa, Sastra, dan Budaya Jawa": {"Sastra Jawa"},
    "Ekonomi Pertanian dan Agribisnis": {"Agribisnis", "EPAP"},
}


class CatalogTest(unittest.TestCase):
    def test_shape_count_degree(self):
        self.assertIsInstance(CATALOG, list)
        self.assertEqual(len(CATALOG), 93)
        for x in CATALOG:
            self.assertEqual(set(x), {"name", "faculty", "degree", "aliases"})
            self.assertTrue(x["name"] and x["faculty"] and x["degree"])
            self.assertIsInstance(x["aliases"], list)
            self.assertTrue(all(isinstance(a, str) and a.strip() for a in x["aliases"]))
        self.assertEqual(len({x["name"] for x in CATALOG}), 93)
        self.assertEqual(Counter(x["degree"] for x in CATALOG), {"S1": 71, "D4": 22})

    def test_faculty_matches_katalog(self):
        md = (ROOT / "docs/KATALOG.md").read_text(encoding="utf-8")
        expected, faculty = {}, None
        for line in md.splitlines():
            m = re.match(r"## (.+?) · \d+ (S1|D4)", line)
            if m:
                faculty = m.group(1)
                continue
            m = re.match(r"\| \d+ \| (.+?) \|", line)
            if m:
                expected[m.group(1)] = faculty
        self.assertEqual({x["name"]: x["faculty"] for x in CATALOG}, expected)
        self.assertEqual(len(set(expected.values())), 19)

    def test_official_snapshot(self):
        p = ROOT / "qa-local/research/ugm"
        if not p.exists():
            self.skipTest("official snapshot not present")
        html = p.read_text(encoding="utf-8")
        table = re.search(r"<table.*?</table>", html, re.S).group(0)
        rows = []
        for row in re.findall(r"<tr.*?</tr>", table, re.S):
            cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<t[dh].*?</t[dh]>", row, re.S)]
            if cells and cells[0].isdigit():
                rows.append((" ".join(cells[1].split()), cells[2]))
        self.assertEqual(len(rows), 93)
        self.assertEqual({(x["name"], "Sarjana" if x["degree"] == "S1" else "Sarjana Terapan") for x in CATALOG}, set(rows))

    def test_aliases_unique_and_unambiguous(self):
        names = {x["name"].casefold() for x in CATALOG}
        seen = {}
        for x in CATALOG:
            for a in x["aliases"]:
                key = a.casefold()
                self.assertNotIn(key, names)
                self.assertNotIn(key, seen, f"duplicate alias {a}")
                seen[key] = x["name"]
                for other in CATALOG:
                    if other["name"] != x["name"]:
                        self.assertNotIn(a, other["name"], f"alias {a} is substring of {other['name']}")
        for name, expected in EXPECTED_ALIASES.items():
            entry = next(x for x in CATALOG if x["name"] == name)
            self.assertTrue(expected <= set(entry["aliases"]), name)
        for bad in {"TI", "Ekonomi", "Pertanian", "Perikanan", "Geografi", "Kebidanan", "Teknologi Pertanian"}:
            self.assertNotIn(bad.casefold(), seen)
        tri = next(x for x in CATALOG if x["name"] == "Teknologi Rekayasa Instrumentasi dan Kontrol")["aliases"]
        self.assertIn("TRI", tri)
        self.assertNotIn("tri", tri)
        self.assertEqual(len({x["name"] for x in CATALOG if x["name"] in {"Teknik Elektro", "Teknologi Rekayasa Elektro", "Elektronika dan Instrumentasi"}}), 3)
        self.assertEqual(len({x["name"] for x in CATALOG if x["name"] in {"Ilmu Komputer", "Ilmu Komunikasi"}}), 2)


if __name__ == "__main__":
    unittest.main()
