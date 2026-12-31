"""Timeline classification and retry routing regressions (synthetic sources)."""
from datetime import date, datetime
from pathlib import Path
import json, os, sqlite3, sys, tempfile, unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from export_data import parse_schedule,WIB
from semantic import retry_provider

class ScheduleRelaxationTest(unittest.TestCase):
    def parse(self,text,day=20,kind="recruitment",facts=None):
        return parse_schedule(text,datetime(2026,12,30,14,tzinfo=WIB),datetime(2026,12,day,tzinfo=WIB),kind,facts)
    def test_explicit_registration_labels(self):
        for label in ("Rekrutmen Terbuka","Pendaftaran dan Seleksi Berkas","Pendaftaran & Pengumpulan Berkas"):
            r=self.parse(label+": 17-21 Desember 2026\nWawancara: 23 Desember 2026")
            self.assertEqual(r["deadline"],date(2026,12,21),label)
            self.assertEqual(r["status"],"closed")
    def test_markup_unyearmarked_timeline(self):
        r=self.parse("*Pendaftaran*: 2- *8* Desember (EXTENDED!)\nPengumuman Berkas: 10 Desember\nWawancara: 11-13 Desember",day=8,kind="extension")
        self.assertEqual(r["deadline"],date(2026,12,8))
        self.assertEqual(r["status"],"closed")
    def test_revision_beats_header_and_original(self):
        r=self.parse("INFO EXTENDED\nPendaftaran: 21 - 25 Desember 2026\nEXTENDED: 26 - 27 Desember 2026\nPengumuman Seleksi Berkas: 28 Desember 2026",day=26,kind="extension")
        self.assertEqual(r["deadline"],date(2026,12,27))
        self.assertEqual([e["date"] for e in r["events"] if e["kind"]=="registration_close" and e["revised"]],["2026-12-27"])
    def test_past_conflicting_dates_closed_but_no_invented_deadline(self):
        r=self.parse("Pendaftaran: 21 Desember 2026\nPendaftaran: 24 Desember 2026")
        self.assertEqual(r["status"],"closed")
        self.assertIsNone(r["deadline"])
    def test_active_conflict_remains_uncertain(self):
        r=self.parse("Pendaftaran: 29 Desember 2026\nPendaftaran: 31 Desember 2026")
        self.assertEqual(r["status"],"verify")
        self.assertIsNone(r["deadline"])
    def test_downstream_elapsed_not_a_registration_date(self):
        r=self.parse("Seleksi berkas: 20 Desember 2026\nWawancara: 25 Desember 2026\nPengumuman hasil: 28 Desember 2026")
        self.assertEqual(r["status"],"closed")
        self.assertIsNone(r["deadline"])
        r=self.parse("Seleksi berkas: 20 Desember 2026\nWawancara: 2 Januari 2027")
        self.assertEqual(r["status"],"unknown")
    def test_invalid_year_does_not_create_calendar_event(self):
        r=self.parse("Pendaftaran anggota diperpanjang hingga 7 Desember 2027\nExtended: 6-7 Desember 2026\nPengumuman seleksi berkas: 10 Desember 2026",day=6,kind="extension")
        self.assertEqual(r["deadline"],date(2026,12,7))
        self.assertFalse(any(e["date"]=="2027-12-07" for e in r["events"]))
    def test_teaser_without_date(self):
        self.assertEqual(self.parse("SEGERA HADIR: OPEN RECRUITMENT TIM KKN")["status"],"future")
        self.assertEqual(self.parse("OPEN RECRUITMENT TIM KKN")["status"],"unknown")
    def test_new_closed_state_not_overridden_by_old_deadline(self):
        from semantic import merge_groups
        old={"id":"a","title":"Tim Lestari","year":2027,"period":2,"province":"Jawa Tengah","kind":"recruitment","publishedAt":"2026-12-20","deadline":"2026-12-31","status":"open"}
        new=dict(old,id="b",publishedAt="2026-12-29",deadline=None,status="closed")
        merged=merge_groups({"a":[old],"b":[new]})
        self.assertEqual(merged["b"][0]["status"],"closed")
        self.assertIsNone(merged["b"][0]["deadline"])

    def test_same_form_and_specific_location_merge_missing_period(self):
        from semantic import merge_groups
        new={"id":"a","title":"Lentera Samparaja","year":2027,"period":2,"province":"Nusa Tenggara Barat","location":"Desa Buncu dan Desa Lamere, Kecamatan Sape","kind":"recruitment","publishedAt":"2026-12-21","applyUrl":"https://example.org/form","status":"closed"}
        old=dict(new,id="b",period=None,publishedAt="2026-12-15")
        self.assertEqual(len(merge_groups({"a":[dict(new)],"b":[dict(old)]})),1)
        self.assertEqual(len(merge_groups({"a":[dict(new)],"b":[dict(old,location="Desa lain")]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(new)],"b":[dict(old,period=4)]})),2)
        latest=dict(old,id="c",publishedAt="2026-12-22")
        # Incomplete period fits two distinct confirmed periods: do not pick arbitrarily.
        self.assertEqual(len(merge_groups({"a":[dict(new)],"b":[dict(old,period=4)],"c":[latest]})),3)

    def test_provider_alternation(self):
        self.assertEqual(retry_provider("vansrouter"),"vansrouter")
        self.assertEqual(retry_provider("vansrouter","vansrouter:timeout"),"routerplus")
        self.assertEqual(retry_provider("vansrouter","routerplus:invalid_json"),"vansrouter")
        self.assertEqual(retry_provider("vansrouter","invalid_json"),"routerplus")
    def test_transient_source_read_failure_recovers(self):
        from deploy import semantic_profiles as worker
        with patch.object(worker,"export",side_effect=[sqlite3.OperationalError("unable to open database file"),{"items":[]}]) as read, patch.object(worker.time,"sleep") as sleep:
            self.assertEqual(worker.export_with_retry(Path("fixture.sqlite")),{"items":[]})
            self.assertEqual(read.call_count,2)
            sleep.assert_called_once_with(1)

    def test_worker_fallback_uses_real_queue_contract(self):
        self.addCleanup(os.umask,os.umask(0o077))
        from deploy import semantic_profiles as worker
        from semantic import open_store
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/"radar.sqlite"; db.touch()
            cached=root/"export.json"; uid="1234567890"
            cached.write_text(json.dumps({"items":[{"id":uid,"latestId":uid,"year":2027,"body":"Tim KKN Teluk Lestari","title":"Teluk Lestari","publishedAt":"2026-12-29"}]}))
            args=["semantic_profiles.py","--db",str(db),"--export-cache",str(cached),"--provider","vansrouter","--fallback","--identity-only","--workers","1"]
            calls=[]
            def fake_ask(prompt,payload,**kwargs):
                provider=kwargs["provider_id"];calls.append(provider)
                if len(calls)<3:raise RuntimeError("OpenCode returned invalid JSON")
                return {"profiles":[{"id":uid,"name":{"text":"Teluk Lestari","ref":"post:"+uid,"quote":"Tim KKN Teluk Lestari"}}]}
            with patch.object(sys,"argv",args),patch.object(worker,"ask",side_effect=fake_ask):
                self.assertEqual(worker.main(),1)
                for expected in ("vansrouter:invalid_json","routerplus:invalid_json"):
                    with open_store(root) as c:
                        self.assertEqual(c.execute("select reason from retries").fetchone()[0],expected)
                        c.execute("update retries set next_at=0")
                    second=worker.main()
                self.assertEqual(second,0)
                self.assertEqual(worker.main(),0)
            self.assertEqual(calls,["vansrouter","routerplus","vansrouter"])
            with open_store(root) as c:
                self.assertEqual(c.execute("select count(*) from retries").fetchone()[0],0)
                self.assertEqual(c.execute("select model from identities").fetchone()[0],"vansrouter/gpt-6-luna#high")
if __name__=="__main__":unittest.main()
