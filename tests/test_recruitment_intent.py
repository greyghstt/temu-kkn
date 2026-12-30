"""Regression fixtures for teaser, direct recruitment, ambiguous dates and reviewed evidence."""
import sys, unittest, tempfile, json, hashlib, sqlite3
from pathlib import Path
from datetime import datetime,date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from export_data import parse_schedule,WIB,reviewed_poster_facts,archive_schedule_facts
from recruitment import private_keys
from semantic import merge_groups
class RecruitmentIntent(unittest.TestCase):
    def parse(self,text,kind="recruitment",facts=None):
        return parse_schedule(text,datetime(2026,12,30,17,tzinfo=WIB),datetime(2026,12,10,11,tzinfo=WIB),kind,facts)
    def test_teaser_not_a_recruitment(self):
        self.assertEqual(self.parse("COMING SOON KKN-PPM UGM Tim Pulau Damai\nNantikan perjalanan kami",kind="unknown")["status"],"info")
        self.assertEqual(self.parse("COMING SOON OPEN RECRUITMEN TIM KKN\nNantikan informasi",facts=[{"topic":"Jadwal","text":"Tidak ada tanggal"}])["status"],"future")
        self.assertEqual(self.parse("COMING SOON KKN-PPM UGM\nKesempatan untuk menjadi bagian dari perjalanan ini sebentar lagi akan dibuka!")["status"],"future")
    def test_direct_not_closed_or_verified_open(self):
        for body in ("Kami sedang mencari mahasiswa untuk bergabung. Hubungi Contact Person: [kontak disamarkan]", "Tim Pengusung KKN sedang membuka kesempatan untuk melengkapi tim. Formulir pendaftaran https://bit.ly/TimContoh\nNarahubung: [kontak disamarkan]", "Kami membuka close recruitment tambahan khusus Agro. Jika tertarik bergabung silakan hubungi CP."):
            r=self.parse(body)
            self.assertEqual(r["status"],"contact",body);self.assertIsNone(r["deadline"])
    def test_no_inference_from_contact_alone(self):
        self.assertEqual(self.parse("Info tim KKN. Contact Person: [kontak disamarkan]")["status"],"unknown")
    def test_confirmation_and_last_day(self):
        self.assertEqual(self.parse("Terima kasih telah mendaftarkan diri. Nantikan informasi kelolosan melalui email.",kind="unknown")["status"],"closed")
        r=self.parse("HARI TERAKHIR\nOPEN RECRUITMENT TIM PENGUSUNG KKN")
        self.assertEqual((r["status"],r["deadline"]),("closed",date(2026,12,10)))
    def test_mismatched_year_last_call_only_status(self):
        r=self.parse("EXTENDED TIM INTI PENGUSUNG\nLast Call\nPendaftaran diperpanjang sampai 10 Desember 2027. Pukul 22.00 WIB\nPengumpulan berkas: 7-9 Desember 2026\nPengumuman seleksi berkas: 10 Desember 2026","extension")
        self.assertEqual(r["status"],"closed");self.assertIsNone(r["deadline"]);self.assertTrue(r["scheduleNote"])
    def test_poster_schedule_cross_year(self):
        r=parse_schedule("OPEN RECRUITMENT Tim Contoh",datetime(2026,12,30,17,tzinfo=WIB),datetime(2026,12,29,17,tzinfo=WIB),"recruitment",[{"topic":"Jadwal","source":"poster","text":"Pendaftaran: 29 Desember 2026 - 5 Januari 2027"},{"topic":"Jadwal","source":"poster","text":"Wawancara: 9 - 11 Januari 2027"}])
        self.assertEqual((r["status"],r["deadline"],r["starts"]),("open",date(2027,1,5),date(2026,12,29)))
    def test_reviewed_evidence_is_bound_to_post_and_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"reviewed").mkdir(); file=root/"reviewed"/"poster.webp";file.write_bytes(b"synthetic fixture")
            body="OPEN RECRUITMENT TIM CONTOH https://bit.ly/GuideContoh"; ext="fictional";uid=hashlib.sha256(ext.encode()).hexdigest()[:10]
            rec={"file":file.name,"sha256":hashlib.sha256(file.read_bytes()).hexdigest(),"body":hashlib.sha256(body.encode()).hexdigest(),"link":"https://bit.ly/GuideContoh","schedule":["Pendaftaran: 29 Desember 2026 - 5 Januari 2027"]}
            ledger=root/"reviewed"/"schedule.json";ledger.write_text(json.dumps({uid:rec}))
            item={"id":uid,"body":body,"links":[rec["link"]],"kind":"recruitment","publishedAt":"2026-12-29T17:00:00+07:00","posterFacts":[]}
            review_now=datetime(2026,12,30,17,tzinfo=WIB)
            reviewed_poster_facts(root,[item],[{"external_id":ext,"body":body+" changed"}],review_now)
            self.assertFalse(item["posterFacts"])
            reviewed_poster_facts(root,[item],[{"external_id":ext,"body":body}],review_now)
            self.assertEqual(item["deadline"],"2027-01-05")
    def test_teaser_merges_using_shared_account_not_conflicting_period(self):
        keys,_=private_keys("Instagram: @timcontoh")
        base={"id":"a","title":"Tim Teluk Damai","year":2027,"period":2,"province":"Jawa Timur","kind":"recruitment","status":"closed","publishedAt":"2026-12-20","deadline":"2026-12-19","recruitmentMode":"scheduled","_social":keys}
        teaser=dict(base,id="b",title="KKN · Teluk",province=None,publishedAt="2026-12-01",deadline=None,status="info",recruitmentMode="info")
        self.assertEqual(len(merge_groups({"a":[dict(base)],"b":[dict(teaser)]})),1)
        self.assertEqual(len(merge_groups({"a":[dict(base)],"b":[dict(teaser,period=4)]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(base)],"b":[dict(teaser,_social=[])]})),2)
    def test_social_identity_is_not_used_for_unrelated_direct_recruitments(self):
        base={"id":"a","title":"KKN · Wilayah","year":2027,"period":2,"province":"Jawa Timur","location":"Wilayah A","kind":"recruitment","status":"contact","publishedAt":"2026-12-20","recruitmentMode":"direct","_contacts":["same"],"body":"Kami sedang mencari mahasiswa. "+"Bekerja sama dengan tim dalam kegiatan pengabdian masyarakat. "*5}
        other=dict(base,id="b",title="KKN · Wilayah lain",publishedAt="2026-12-19",body=base["body"]+" khusus Agro")
        self.assertEqual(len(merge_groups({"a":[dict(base)],"b":[dict(other)]})),1)
        self.assertEqual(len(merge_groups({"a":[dict(base)],"b":[dict(other,location="Wilayah B")]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(base)],"b":[dict(other,_contacts=["different"])]})),2)

    def test_archive_timeline_omission_and_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"vision").mkdir(); (root/"guidebooks").mkdir()
            digest="a"*64; link="https://example.org/guide.pdf"
            ledger=root/"guidebooks/sources.json"
            ledger.write_text(json.dumps({link:{"file":digest+".pdf"}}))
            with sqlite3.connect(root/"vision/archive.sqlite") as db:
                db.execute("CREATE TABLE pages(digest TEXT,n INTEGER,md TEXT)")
                db.execute("INSERT INTO pages VALUES (?,?,?)",(digest,5,"Lini Masa Pendaftaran\nPendaftaran: 29 Desember 2026 - 5 Januari 2027\nBatas pendaftaran pada tanggal 5 Januari 2027 pukul 23.59 WIB\nWawancara: 9 - 11 Januari 2027"))
            item={"guideUrl":link,"body":"OPEN RECRUITMENT TIM CONTOH","kind":"recruitment","publishedAt":"2026-12-29T10:00:00+07:00","status":"unknown","guideFacts":[]}
            now=datetime(2026,12,30,17,tzinfo=WIB)
            archive_schedule_facts(root,[item],now)
            self.assertEqual((item["status"],item["deadline"],item["deadlineAt"]),("open","2027-01-05","2027-01-05T23:59:00+07:00"))
            self.assertEqual(item["guideFacts"],[])
            self.assertTrue(item["timelineFacts"])
            conflict=dict(item,deadline="2027-01-06",guideFacts=[],timelineFacts=[])
            archive_schedule_facts(root,[conflict],now)
            self.assertEqual(conflict["timelineFacts"],[])
            ledger.write_text(json.dumps({link:{"file":digest+".pdf","variants":["b"*64+".pdf"]}}))
            ambiguous=dict(item,status="unknown",deadline=None,guideFacts=[],timelineFacts=[])
            archive_schedule_facts(root,[ambiguous],now)
            self.assertEqual(ambiguous["timelineFacts"],[])

    def test_teaser_missing_period_in_same_precise_location(self):
        formal={"id":"a","title":"Tim Teluk Damai","year":2027,"period":2,"province":"Jawa Timur","location":"Kecamatan Teluk, Kabupaten Damai, Provinsi Jawa Timur","kind":"recruitment","status":"closed","publishedAt":"2026-12-24","deadline":"2026-12-24","recruitmentMode":"scheduled"}
        teaser=dict(formal,id="b",period=None,status="future",deadline=None,publishedAt="2026-12-19",location="Kec. Teluk, Kab. Damai, Prov. Jawa Timur",recruitmentMode="upcoming")
        result=merge_groups({"a":[dict(formal)],"b":[dict(teaser)]})
        self.assertEqual(len(result),1);self.assertEqual(result["a"][0]["status"],"closed")
        self.assertEqual(len(merge_groups({"a":[dict(formal)],"b":[dict(teaser,location="Jawa Timur")]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(formal)],"b":[dict(teaser,period=4)]})),2)
