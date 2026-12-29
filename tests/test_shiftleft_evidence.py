import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from export_data import _bound_facts, _date_exprs, parse_schedule, WIB
from datetime import datetime
class ShiftLeftEvidenceTest(unittest.TestCase):
    def test_bound_local(self):
        f={"topic":"Jadwal","page":1,"text":"Pendaftaran 31 Desember 2026"}
        h="a"*64
        r={"local_facts":[f],"coverage":{"source_hash":h,"pages_total":2,"pages_readable":2},
           "local_coverage":{"schema":1,"source_hash":h,"pages_total":2,"pages_checked":2,"status":"complete"}}
        self.assertEqual(_bound_facts(r),[f])
        r["local_coverage"]["source_hash"]="b"*64
        self.assertEqual(_bound_facts(r),[])
    def test_explicit_numeric(self):
        for s in ("31/12/2026","31-12-2026","2026-12-31"):
            self.assertEqual(_date_exprs(s)[0]["start"].isoformat(),"2026-12-31")
        self.assertEqual(_date_exprs("31/12"),[])
    def test_non_schedule_fact(self):
        now=datetime(2026,12,30,tzinfo=WIB)
        r=parse_schedule("",now,now,"recruitment",facts=[{"topic":"Profil","text":"Pendaftaran 31 Desember 2026"}])
        self.assertIsNone(r["deadline"])
    def test_screening_not_registration(self):
        now=datetime(2026,12,30,tzinfo=WIB)
        r=parse_schedule("Pendaftaran 25 Desember 2026",now,now,"recruitment",facts=[{"topic":"Jadwal","text":"Pemeriksaan kelengkapan dokumen pendaftaran. Tanggal: 26 Desember 2026"}])
        self.assertEqual(r["deadline"].isoformat(),"2026-12-25")
        self.assertTrue(any(e["kind"]=="screening" for e in r["events"]))
    def test_explicit_extension_recruitment(self):
        now=datetime(2026,12,30,tzinfo=WIB)
        r=parse_schedule("Pendaftaran diperpanjang 31 Desember 2026",now,now,"recruitment",facts=[{"topic":"Jadwal","text":"Pendaftaran 25 Desember 2026"}])
        self.assertEqual(r["deadline"].isoformat(),"2026-12-31")
