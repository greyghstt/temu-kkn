import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from contacts import (  # noqa: E402
    extract_contacts,
    normalize_phone,
    public_contacts,
    wa_url,
)
from export_data import CHANNEL, WIB, project  # noqa: E402
from profile import _contacts_group  # noqa: E402


class ContactExtractionTest(unittest.TestCase):
    def test_same_line_name_and_phone_variants(self):
        body = (
            "📞 Narahubung:\n"
            "Chika – 0812-2870-7485\n"
            "0811 2653 955 (Tirza)\n"
            "- Medika (wa.me/6285811780076 - Felicia)\n"
            "Soshum & Medika: Mita [wa.me/6282242233022]\n"
            "Agro & Soshum (Harry)\n"
            "https://wa.me/6282193176859\n"
        )
        self.assertEqual(
            extract_contacts(body),
            [
                {"name": "Chika", "role": None, "wa": "6281228707485"},
                {"name": "Tirza", "role": None, "wa": "628112653955"},
                {"name": "Felicia", "role": "Medika", "wa": "6285811780076"},
                {"name": "Mita", "role": "Soshum & Medika", "wa": "6282242233022"},
                {"name": "Harry", "role": "Agro & Soshum", "wa": "6282193176859"},
            ],
        )

    def test_previous_line_names_clusters_and_plus62(self):
        body = (
            "📞 CONTACT PERSON\n"
            "• Farel — Soshum & saintek\n"
            "wa.me/6285700475554\n"
            "• Huma — Agro & medika\n"
            "wa.me/6281329095043\n"
            "☎️ +62 895-0103-3234\n"
        )
        self.assertEqual(
            extract_contacts(body),
            [
                {"name": "Farel", "role": "Soshum & Saintek", "wa": "6285700475554"},
                {"name": "Huma", "role": "Agro & Medika", "wa": "6281329095043"},
                {"name": None, "role": None, "wa": "6289501033234"},
            ],
        )

    def test_multi_contact_line_and_unicode_dash(self):
        body = (
            "Narahubung:\n"
            "Andien: wa.me/6287831689949 (Saintek & Agro) "
            "Aqeela: wa.me/6287773337537 (Soshum & Medika)\n"
            "📞 Dita - 0821‑3885‑9656\n"
        )
        self.assertEqual(
            extract_contacts(body),
            [
                {"name": "Andien", "role": "Saintek & Agro", "wa": "6287831689949"},
                {"name": "Aqeela", "role": "Soshum & Medika", "wa": "6287773337537"},
                {"name": "Dita", "role": None, "wa": "6282138859656"},
            ],
        )

    def test_local_wame_link_and_generic_cp_number(self):
        body = (
            "Narahubung: Adelia wa.me/081917921967\n"
            "📞 Contact Person:\n"
            "083831397618\n"
        )
        self.assertEqual(
            extract_contacts(body),
            [
                {"name": "Adelia", "role": None, "wa": "6281917921967"},
                {"name": None, "role": None, "wa": "6283831397618"},
            ],
        )

    def test_non_cp_numbers_and_times_are_not_published(self):
        body = (
            "Pendaftaran dibuka 08.00 - 11.00 WIB.\n"
            "Nomor peserta 081234567890 tersedia di formulir.\n"
            "Biaya pendaftaran Rp20.000.\n"
        )
        self.assertEqual(extract_contacts(body), [])

    def test_deduplicate_and_validate_public_payload(self):
        body = (
            "CP: Chika – 0812-2870-7485\n"
            "CP: Chika – wa.me/6281228707485\n"
        )
        contacts = extract_contacts(body)
        self.assertEqual(contacts, [{"name": "Chika", "role": None, "wa": "6281228707485"}])
        self.assertEqual(
            public_contacts(contacts), [{"role": None, "wa": "6281228707485"}]
        )
        self.assertEqual(
            public_contacts(
                [{"name": "Chika", "role": "Medika", "wa": "6281228707485"}]
            ),
            [{"role": "Medika", "wa": "6281228707485"}],
        )
        self.assertEqual(wa_url("6281228707485"), "https://wa.me/6281228707485")
        self.assertEqual(normalize_phone("+62 812-2870-7485"), "081228707485")
        with self.assertRaises(ValueError):
            public_contacts([{"name": "X", "role": None, "wa": "081228707485"}])
        with self.assertRaises(ValueError):
            public_contacts([{"name": None, "role": "Medika; drop", "wa": "6281228707485"}])

    def test_project_scrubs_body_but_keeps_structured_contacts(self):
        body = (
            "OPEN RECRUITMENT TIM KKN-PPM UGM SIKKA BERSUA PERIODE IV 2027\n"
            "Lokasi: Kecamatan Waigete, Kabupaten Sikka, Nusa Tenggara Timur\n"
            "📞 NARAHUBUNG\nNaufal Nawwaf: wa.me/6289612366234\n"
            "Pendaftaran: 28 Desember 2026 - 5 Januari 2027"
        )
        row = {
            "external_id": "contact-fixture",
            "body": body,
            "published_at": "2026-12-28T02:36:14+00:00",
            "source_url": CHANNEL,
            "result": json.dumps({"kind": "recruitment"}),
        }
        item = project(row, {}, datetime(2026, 12, 30, tzinfo=WIB))
        self.assertEqual(
            item["contacts"],
            [{"name": "Naufal Nawwaf", "role": None, "wa": "6289612366234"}],
        )
        self.assertNotIn("6289612366234", item["body"])
        self.assertNotIn("wa.me", item["body"])


class ContactGroupTest(unittest.TestCase):
    def render(self, contacts, year=2027):
        return _contacts_group(
            {"year": year, "contacts": contacts},
            {"icon": lambda _: "<svg></svg>"},
        )

    def test_single_generic_and_single_cluster(self):
        generic = self.render([{"role": None, "wa": "628111111111"}])
        self.assertIn('data-cp-layout="single"', generic)
        self.assertIn('<span class="cp-label">1 CP</span>', generic)
        self.assertIn('aria-label="Chat CP via WhatsApp"', generic)
        self.assertIn("<span>Chat</span>", generic)
        role = self.render([{"role": "Medika", "wa": "628111111111"}])
        self.assertIn('<span class="cp-label">1 CP</span>', role)
        self.assertIn('aria-label="Chat CP Medika via WhatsApp"', role)
        self.assertIn("<span>Medika</span>", role)

    def test_generic_pair_and_triple_are_numbered(self):
        pair = self.render(
            [
                {"role": None, "wa": "628111111111"},
                {"role": None, "wa": "628222222222"},
            ]
        )
        self.assertIn('data-cp-layout="generic"', pair)
        self.assertIn('<span class="cp-label">2 CP</span>', pair)
        self.assertIn('aria-label="Chat CP 1 via WhatsApp"', pair)
        self.assertIn('aria-label="Chat CP 2 via WhatsApp"', pair)
        self.assertIn("<span>CP 1</span>", pair)
        self.assertIn("<span>CP 2</span>", pair)
        triple = self.render(
            [
                {"role": None, "wa": "628111111111"},
                {"role": None, "wa": "628222222222"},
                {"role": None, "wa": "628333333333"},
            ]
        )
        self.assertIn('<span class="cp-label">3 CP</span>', triple)
        self.assertIn("<span>CP 3</span>", triple)

    def test_cluster_pair_and_triple_are_labelled_per_cluster(self):
        pair = self.render(
            [
                {"role": "Saintek & Medika", "wa": "628111111111"},
                {"role": "Soshum & Agro", "wa": "628222222222"},
            ]
        )
        self.assertIn('data-cp-layout="cluster"', pair)
        self.assertIn('<span class="cp-label">2 CP per klaster</span>', pair)
        self.assertIn("<span>Saintek &amp; Medika</span>", pair)
        self.assertIn("<span>Soshum &amp; Agro</span>", pair)
        self.assertIn('aria-label="Chat CP Saintek &amp; Medika via WhatsApp"', pair)
        triple = self.render(
            [
                {"role": "Saintek", "wa": "628111111111"},
                {"role": "Agro", "wa": "628222222222"},
                {"role": "Medika", "wa": "628333333333"},
            ]
        )
        self.assertIn('<span class="cp-label">3 CP per klaster</span>', triple)
        self.assertIn("<span>Agro</span>", triple)

    def test_mixed_duplicate_roles_and_other_years(self):
        mixed = self.render(
            [
                {"role": None, "wa": "628111111111"},
                {"role": "Agro & Saintek", "wa": "628222222222"},
            ]
        )
        self.assertIn('data-cp-layout="mixed"', mixed)
        self.assertIn('<span class="cp-label">2 CP</span>', mixed)
        self.assertIn("<span>Tim</span>", mixed)
        self.assertIn('aria-label="Chat CP Tim via WhatsApp"', mixed)
        self.assertIn("<span>Agro &amp; Saintek</span>", mixed)
        duplicate = self.render(
            [
                {"role": "Saintek", "wa": "628111111111"},
                {"role": "Saintek", "wa": "628222222222"},
            ]
        )
        self.assertIn("<span>Saintek 1</span>", duplicate)
        self.assertIn("<span>Saintek 2</span>", duplicate)
        self.assertIn('aria-label="Chat CP Saintek 2 via WhatsApp"', duplicate)
        self.assertEqual(self.render([{"role": None, "wa": "628111111111"}], 2026), "")


if __name__ == "__main__":
    unittest.main()
