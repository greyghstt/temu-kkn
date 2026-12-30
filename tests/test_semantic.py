import sys,unittest,tempfile,json
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from semantic import name_ok,validate,local_profile,save_record,cached,fingerprint,SCHEMA,DATABASE,merge_groups
from export_data import parse_schedule,WIB,geo
from profile import _deadline_phrase,_event_time_html,_divisi_section
class SemanticTest(unittest.TestCase):
    def test_invalid_identity(self):
        for s in ('Program Studi Prioritas','Memiliki kemampuan di salah satu bidang berikut','Salam Cinta','Terimakasih','Rahajeng, teman-teman','Hingga 18.00','Hanya Hari Inidi 23.59','Calling Out Yang Mau Di Kaki Ijen'):
            self.assertFalse(name_ok(s),s)
        self.assertTrue(name_ok('Krida Kranggan'))
        self.assertEqual(geo('DI Yogyakarta'),'DI Yogyakarta')
    def test_evidence_binding(self):
        sources={'post:a':'KKN Krida Kranggan. Pendaftaran 26–30 Desember 2026.'}
        p=validate({'name':{'text':'Krida Kranggan','ref':'post:a','quote':'KKN Krida Kranggan'},'summary':[{'text':'Biaya 500 ribu','ref':'post:a','quote':'KKN Krida Kranggan'}]},sources)
        self.assertEqual(p['name']['text'],'Krida Kranggan')
        self.assertFalse(p['summary'])
    def test_private_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);group=[{"id":"1234567890","body":"KKN Krida Kranggan"}]
            profile={"name":{"text":"Krida Kranggan"}}
            save_record(root,group[0]["id"],{"schema":SCHEMA,"fingerprint":fingerprint(group),"model":"test","time":1,"profile":profile})
            self.assertEqual(cached(group,root),profile)
            self.assertEqual((root/DATABASE).stat().st_mode & 0o077,0)
            group[0]["body"]="different"
            self.assertIsNone(cached(group,root))
    def test_canonical_record_preserves_initial_identity_and_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            one={"id":"1234567890","body":"KKN Tim A"}
            two={"id":"1234567891","body":"Pendaftaran diperpanjang"}
            base={"name":{"text":"Tim A"}}
            complete={"name":{"text":"Tim A"},"requirements":[{"text":"Mahasiswa UGM"}]}
            save_record(root,one["id"],{"schema":SCHEMA,"fingerprint":fingerprint([one]),"model":"test","time":1,"profile":base})
            save_record(root,one["id"],{"schema":SCHEMA,"fingerprint":fingerprint([one,two]),"model":"test","time":2,"profile":complete},canonical=True)
            self.assertEqual(cached([one],root),base)
            self.assertEqual(cached([one,two],root,canonical=True),complete)
            self.assertIsNone(cached([one,two],root))
    def test_same_team_extension(self):
        first={"id":"a","title":"Toba Nabasa","year":2027,"period":2,"province":"Sumatera Utara","kind":"recruitment","publishedAt":"2026-12-01","deadline":"2026-12-25","applyUrl":"https://forms.gle/a"}
        second=dict(first,id="b",kind="extension",publishedAt="2026-12-26",deadline="2026-12-31",applyUrl="https://forms.gle/b")
        groups=merge_groups({"a":[first],"b":[second]})
        self.assertEqual(list(groups),["b"])
        self.assertEqual(first["latestId"],"b")
        self.assertEqual(second["deadline"],"2026-12-31")
        self.assertEqual(second["applyUrl"],"https://forms.gle/b")
    def test_dates(self):
        now=datetime(2026,12,30,12,tzinfo=WIB)
        self.assertEqual(parse_schedule('Pendaftaran 26–30 Desember',now,now,'recruitment')['deadline'].isoformat(),'2026-12-30')
        self.assertEqual(parse_schedule('Pendaftaran ditutup hari ini',now,now,'recruitment')['deadline'].isoformat(),'2026-12-30')
        r=parse_schedule('Pendaftaran 26–31 Desember 2026',now,now,'recruitment',[{'topic':'Jadwal','text':'Pendaftaran 26–29 Desember 2026'}])
        self.assertEqual(r['deadline'].isoformat(),'2026-12-31')
        self.assertEqual(_event_time_html({'at':None}),'')
        self.assertNotIn('Jam belum',_deadline_phrase('2026-12-30',None,{}))
    def test_flattened_poster_timeline(self):
        now=datetime(2026,12,30,12,tzinfo=WIB)
        text="Pendaftaran 26-30 Desember 2026 Pengumuman Lolos Berkas 2 Januari 2027 Wawancara 3-5 Januari 2027 Pengumuman Lolos Final 6 Januari 2027"
        result=parse_schedule(text,now,now,"recruitment")
        self.assertEqual(result["deadline"].isoformat(),"2026-12-30")
        self.assertEqual({(e["date"],e["endDate"]) for e in result["events"] if e["kind"]=="interview"},{("2027-01-03","2027-01-05")})
        self.assertEqual({e["date"] for e in result["events"] if e["kind"]=="results"},{"2027-01-02","2027-01-06"})
    def test_original_heading_recovery(self):
        from unittest.mock import patch
        root=Path(".")
        with patch("semantic.load_sources",return_value={"page:x:9":"# 10 DD\n\n## TUPOKSI\n1. Dokumentasi foto dan video","page:x:9:original":"D DD\nT UPOKSI\n1. Dokumentasi foto dan video\nK RITERIA\n1. Memiliki portofolio desain"}):
            p=local_profile([],root,ledger={},posters={})
        self.assertEqual([d["name"]["text"] for d in p["divisions"]],["DDD"])
        self.assertEqual(len(p["divisions"][0]["duties"]),1)
        self.assertEqual(len(p["divisions"][0]["requirements"]),1)
    def test_divisions(self):
        d={'name':{'text':'Medis'},'duties':[{'text':'Menyiapkan P3K'}],'requirements':[{'text':'Menguasai pertolongan pertama'}]}
        s=_divisi_section({'semanticProfile':{'divisions':[d]}},{'Divisi':[{'text':'RAW ORPHAN'}]})
        self.assertIn('<summary>Medis</summary>',s)
        self.assertIn('Syarat divisi',s)
        self.assertNotIn('RAW ORPHAN',s)
if __name__=='__main__':unittest.main()
