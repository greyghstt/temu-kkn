"""Shift-left fixtures for typed eligibility, actual destination and recruitment intent."""
import sys, unittest
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from geography import location_province, destination_hint
from semantic import validate
from cohort import prepare
from export_data import parse_schedule, WIB

class FilterQuality(unittest.TestCase):
    def test_typed_scope_repair(self):
        quote="Klaster Medika (diutamakan Kedokteran Gigi dan Gizi)"
        facts=[dict(text="Diutamakan "+x,ref="post:x",quote=quote,scope="cluster",target=x,rule="preferred") for x in ["Gizi Kesehatan","Kedokteran Gigi","Pariwisata"]]
        rules=validate({"eligibility":facts},{"post:x":quote})["eligibility"]
        self.assertEqual({(r["scope"],r["target"]) for r in rules},{("program","Gizi"),("program","Kedokteran Gigi")})

    def test_partial_model_cannot_erase_current_explicit_programs(self):
        body="Prodi diutamakan: ELINS dan Teknik Sipil."
        profile={"eligibility":[dict(scope="program",target="Teknik Sipil",rule="preferred",ref="post:x",quote=body)]}
        item=dict(body=body,semanticProfile=profile)
        prepare(item)
        self.assertIn("Elektronika dan Instrumentasi",item["preferredPrograms"])
        self.assertIn("Teknik Sipil",item["preferredPrograms"])

    def test_location_resolution_and_conflicts(self):
        pairs={"Daerah Bangka":"Kepulauan Bangka Belitung","ujung timur Pulau Sumba":"Nusa Tenggara Timur","Benteng, Kepulauan Selayar":"Sulawesi Selatan","Tana Lia":"Kalimantan Utara","Maratua":"Kalimantan Timur","Mandeh":"Sumatera Barat","Gunungwungkal":"Jawa Tengah","Togean":"Sulawesi Tengah"}
        for place,province in pairs.items():self.assertEqual(location_province(place),province,place)
        self.assertIsNone(location_province("Maratua atau Sumba"))
        self.assertEqual(destination_hint(["berkontribusi bersama masyarakat Sumba Barat Daya"]),"Sumba Barat Daya")
        self.assertIsNone(destination_hint(["OPEN RECRUITMENT EKSPEDISI TOGEAN"]))
        self.assertIsNone(destination_hint(["Mahasiswa asal Maratua diutamakan"]))
        self.assertIsNone(destination_hint(["KKN di Sumba atau KKN di Maratua"]))

    def test_initiator_without_deadline_is_direct(self):
        body="REKRUTMEN TIM PENGUSUNG KKN-PPM UGM PERIODE IV 2027\nDaftarkan dirimu melalui tautan berikut: https://s.id/rekrutmencontoh\nPelaksanaan KKN: Desember 2027 - Februari 2028\nNarahubung: Tim"
        out=parse_schedule(body,datetime(2026,12,31,12,tzinfo=WIB),datetime(2026,12,28,12,tzinfo=WIB),"initiator")
        self.assertEqual(out["status"],"contact")
        self.assertIsNone(out["deadline"])
        self.assertEqual(parse_schedule(body,datetime(2026,12,31,12,tzinfo=WIB),datetime(2026,12,28,12,tzinfo=WIB),"closing")["status"],"closed")
