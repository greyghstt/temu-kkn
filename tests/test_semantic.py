import sys,unittest,tempfile,json
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from semantic import name_ok,validate,local_profile,save_record,cached,fingerprint,SCHEMA,DATABASE,merge_groups,bind_inputs,load_sources,verified_previous,recruitment_schedule_fact,text_route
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
    def test_actual_page_revision_invalidates_cache_and_poster_without_snippets(self):
        import sqlite3
        from pathlib import Path
        d="a"*64
        group=[{"id":"1234567890","body":"Tim KKN","_posterDigest":d}]
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE pages(digest,n,md,model)")
            db.execute("INSERT INTO pages values(?,?,?,?)",(d,1,"Pendaftaran 5 Januari 2027","OCR"))
            bind_inputs(group,db,{})
            first=fingerprint(group)
            self.assertIn("Pendaftaran 5 Januari 2027",load_sources(group,Path("."),db,{},{}).values())
            bind_inputs(group,db,{})
            self.assertEqual(fingerprint(group),first)
            db.execute("UPDATE pages SET md='Pendaftaran 6 Januari 2027'")
            bind_inputs(group,db,{})
            self.assertNotEqual(fingerprint(group),first)
    def test_provisional_cache_drops_removed_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            group=[dict(id="1234567890",body="Tim KKN Teladan. Pendaftaran 1 Januari 2027")]
            fact=dict(text="Tim Teladan",ref="post:1234567890",quote="Tim KKN Teladan")
            schedule=dict(text="Pendaftaran 1 Januari 2027",ref="post:1234567890",quote="Pendaftaran 1 Januari 2027")
            save_record(root,group[0]["id"],dict(schema=SCHEMA,fingerprint=fingerprint(group),model="test",time=1,profile=dict(name=fact,schedule=[schedule])))
            group[0]["body"]="Tim KKN Teladan. Pendaftaran 5 Januari 2027"
            old=verified_previous(group,root,(None,{},{}))
            self.assertFalse(old)  # name is not contiguous and prior date removed
    def test_composition_not_required(self):
        source="Anggota tim terdiri dari Klaster Agro."
        p=validate({"eligibility":[dict(scope="cluster",target="Agro",rule="required",text="Agro wajib",ref="post:x",quote=source)]},{"post:x":source})
        self.assertEqual(p["eligibility"][0]["rule"],"mentioned")
    def test_institutional_deadline_not_student_registration(self):
        self.assertFalse(recruitment_schedule_fact({"text":"Deadline administrasi Mekanisme Usulan Tema dan Lokasi DPkM: 9 Januari 2027","quote":"deadline 9 Januari 2027"}))
        self.assertFalse(recruitment_schedule_fact({"text":"Pendaftaran 9 Januari 2027","quote":"deadline 9 Januari 2027"}))
        self.assertTrue(recruitment_schedule_fact({"text":"Pendaftaran 26 Desember 2026 - 1 Januari 2027","quote":"Pendaftaran 26 Desember 2026 - 1 Januari 2027"}))
    def test_balance_routes_and_fallback(self):
        self.assertEqual(text_route("routerplus",1000),"routerplus")
        self.assertEqual(text_route("routerplus",20000),"routerplus")
        self.assertEqual(text_route("routerplus",20000,"vansrouter:rate_limit"),"routerplus")
        self.assertEqual(text_route("routerplus",1000,"routerplus:timeout"),"vansrouter")
    def test_generic_temporal_word_not_a_team_name(self):
        self.assertFalse(name_ok("Saat"))

    def test_luna_sentence_wrapper_is_normalized_only_when_name_supported(self):
        source="KKN Sagara Sintetis Periode II 2027, Kabupaten Banyuwangi, Jawa Timur."
        profile={"name":dict(text="Nama tim adalah Sagara Sintetis.",ref="post:x",quote="KKN Sagara Sintetis Periode II 2027"),
                 "location":dict(text="Kabupaten Banyuwangi, Provinsi Jawa Timur; desa dan kecamatan tidak disebutkan.",ref="post:x",quote="Kabupaten Banyuwangi, Jawa Timur")}
        p=validate(profile,{"post:x":source})
        self.assertEqual(p["name"]["text"],"Sagara Sintetis")
        self.assertEqual(p["location"]["text"],"Kabupaten Banyuwangi, Provinsi Jawa Timur")
        profile["name"]["text"]="Nama tim adalah Bukan Tim Ini."
        self.assertIsNone(validate(profile,{"post:x":source})["name"])

    def test_location_does_not_publish_model_commentary_or_unsupported_province(self):
        from semantic import anonymous_title
        quote="Berlokasi di Provinsi Bali; desa, kecamatan, dan kabupaten tidak disebut"
        p=validate({"location":dict(text=quote,ref="post:x",quote=quote)},{"post:x":quote})
        self.assertEqual(p["location"]["text"],"Provinsi Bali")
        p=validate({"location":dict(text="Jawa Tengah",ref="post:x",quote=quote)},{"post:x":quote})
        self.assertIsNone(p["location"])
        self.assertEqual(anonymous_title("Desa Menggala dan Desa Pemenang Barat, Kecamatan Pemenang, Kabupaten Lombok Utara, Nusa Tenggara Barat"),"KKN · Lombok Utara")

    def test_quote_cannot_join_distinct_numeric_tokens(self):
        p=validate({"schedule":[dict(text="Pendaftaran 12 Januari 2027",ref="post:x",quote="Pendaftaran 12 Januari 2027")]},{"post:x":"Pendaftaran 1-2 Januari 2027"})
        self.assertEqual(p["schedule"],[])

    def test_archive_snapshot_does_not_block_writer_or_change_mid_read(self):
        import sqlite3
        from semantic import source_context
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/"vision").mkdir()
            with sqlite3.connect(root/"vision/archive.sqlite") as db:
                db.execute("CREATE TABLE pages(md)");db.execute("INSERT INTO pages VALUES('old')")
            archive,*_=source_context(root)
            with sqlite3.connect(root/"vision/archive.sqlite",timeout=.1) as db:db.execute("UPDATE pages SET md='new'")
            self.assertEqual(archive.execute("SELECT md FROM pages").fetchone()[0],"old")
            archive.close()

    def test_scope_and_preference_require_real_evidence(self):
        for quote,rule,scope,target,expected in (
            ("Semua prodi klaster Agro boleh mendaftar","all","program",None,[]),
            ("Anggota tim terdiri dari Klaster Agro","preferred","cluster","Agro",["mentioned"]),
            ("Klaster Agro diutamakan","preferred","cluster","Agro",["preferred"]),
            ("Terbuka untuk semua program studi","all","program",None,["all"]),
        ):
            result=validate({"eligibility":[dict(scope=scope,target=target,rule=rule,text=quote,ref="post:x",quote=quote)]},{"post:x":quote})
            self.assertEqual([f["rule"] for f in result["eligibility"]],expected,quote)

    def test_model_exclusion_requires_directional_admission_evidence(self):
        for quote,scope,target,expected in (
            ("Selain sektor pertanian dan pariwisata, desa ini juga dikenal sebagai sentra nanas.", "program", "Pariwisata", False),
            ("Untuk Kluster Lainnya Selain Medika (Agro, Soshum, Saintek)", "cluster", "Medika", True),
            ("Untuk Kluster Lainnya Selain Medika (Agro, Soshum, Saintek)", "cluster", "Agro", False),
            ("Semua prodi kecuali Pariwisata", "program", "Pariwisata", True),
            ("Gizi tidak diutamakan", "program", "Gizi", False),
            ("Tidak menerima prodi Pariwisata", "program", "Pariwisata", True),
        ):
            result=validate({"eligibility":[dict(scope=scope,target=target,rule="excluded",text=quote,ref="post:x",quote=quote)]},{"post:x":quote})
            self.assertEqual(bool(result["eligibility"]),expected,quote+" "+target)

    def test_source_named_missing_location_and_period_merge(self):
        a=dict(id="a",title="Amerta Lincara",year=2027,period=None,province=None,
               publishedAt="2026-12-12",body="Terima kasih telah mendaftar Amerta Lincara",status="closed")
        b=dict(a,id="b",province="Jawa Timur",location="Kecamatan Licin, Kabupaten Banyuwangi, Jawa Timur",
               publishedAt="2026-12-30",body="Open recruitment AMERTA LINCARA 2027",deadline="2026-12-30")
        c=dict(b,id="c",title="Marga Amerta",body="Marga Amerta 2027")
        result=merge_groups({"a":[dict(a)],"b":[dict(b)],"c":[dict(c)]})
        self.assertEqual(set(result),{"b","c"})
        self.assertEqual({i["latestId"] for i in result["b"]},{"b"})
        self.assertEqual(result["b"][0]["deadline"],"2026-12-30")
        self.assertEqual(len(merge_groups({"a":[dict(a,body="Pendaftaran selesai")],"b":[dict(b)]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(a,province="Bali")],"b":[dict(b)]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(a,period=4)],"b":[dict(b,period=2)]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(a,location="Kabupaten Karangasem")],"b":[dict(b)]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(a,year=2028)],"b":[dict(b)]})),2)

    def test_single_word_identity_requires_shared_contact_and_recruitment_link(self):
        a=dict(id="a",title="Samosir",year=2027,province="Sumatera Utara",period=None,publishedAt="2026-11-30",body="Open recruitment Samosir https://bit.ly/SamosirForm",_contacts=["contact"])
        b=dict(a,id="b",publishedAt="2026-12-02",body="Last call Samosir https://bit.ly/SamosirForm")
        self.assertEqual(len(merge_groups({"a":[dict(a)],"b":[dict(b)]})),1)
        self.assertEqual(len(merge_groups({"a":[dict(a)],"b":[dict(b,_contacts=["other"])]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(a)],"b":[dict(b,body="Samosir https://bit.ly/OtherForm")]})),2)
        self.assertEqual(len(merge_groups({"a":[dict(a)],"b":[dict(b,province="Bali")]})),2)

    def test_incomplete_identity_cannot_bridge_different_provinces(self):
        a=dict(id="a",title="Tim Langit Biru",year=2027,period=2,province="Bali",body="Tim Langit Biru 2027",publishedAt="2026-12-10")
        b=dict(a,id="b",province="Jawa Timur")
        c=dict(a,id="c",province=None,period=None,publishedAt="2026-12-11")
        self.assertEqual(len(merge_groups({"a":[dict(a)],"b":[dict(b)],"c":[dict(c)]})),3)

    def test_newest_incomplete_post_retains_stable_location_not_old_deadline(self):
        a=dict(id="a",title="Amerta Lincara",year=2027,period=2,province="Jawa Timur",location="Kabupaten Banyuwangi, Jawa Timur",body="Amerta Lincara 2027",publishedAt="2026-12-01",status="open",deadline="2026-12-20")
        b=dict(a,id="b",province=None,location=None,period=None,publishedAt="2026-12-12",status="closed",deadline=None)
        result=merge_groups({"a":[a],"b":[b]})["b"][0]
        self.assertEqual(result["province"],"Jawa Timur")
        self.assertEqual(result["location"],"Kabupaten Banyuwangi, Jawa Timur")
        self.assertEqual(result["period"],2)
        self.assertEqual(result["status"],"closed")
        self.assertIsNone(result["deadline"])

    def test_merged_profile_is_not_current_until_consolidated(self):
        a=dict(id="a",title="Toba Nabasa",year=2027,period=2,province="Sumatera Utara",kind="recruitment",publishedAt="2026-12-01",semanticStatus="model")
        b=dict(a,id="b",publishedAt="2026-12-02")
        merged=merge_groups({"a":[a],"b":[b]})
        self.assertEqual(merged["b"][0]["semanticStatus"],"provisional")

    def test_legacy_import_does_not_overwrite_newer_record_or_retry(self):
        from semantic import save_record,open_store
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            current=dict(schema=SCHEMA,fingerprint="current",profile={"name":None},model="test",time=20)
            save_record(root,"id",current)
            with open_store(root) as db:db.execute("INSERT INTO retries VALUES(?,?,?,?,?)",("id","fresh",1,99,"routerplus:timeout"))
            save_record(root,"id",dict(current,fingerprint="old",time=10),legacy=True)
            with open_store(root) as db:
                self.assertEqual(db.execute("SELECT fingerprint FROM profiles WHERE team_id='id'").fetchone()[0],"current")
                self.assertEqual(db.execute("SELECT fingerprint FROM retries WHERE team_id='id'").fetchone()[0],"fresh")

    def test_stale_snippet_cannot_override_current_archive(self):
        import sqlite3
        d="b"*64
        g=[dict(id="1234567890",body="Tim KKN",_posterDigest=d,posterFacts=[{"text":"Pendaftaran 1 Januari 2027"}])]
        with sqlite3.connect(":memory:") as c:
            c.execute("create table pages(digest,n,md,model)")
            c.execute("insert into pages values(?,?,?,?)",(d,1,"Pendaftaran 5 Januari 2027","OCR"))
            values=load_sources(g,Path("."),c,{},{}).values()
            self.assertNotIn("Pendaftaran 1 Januari 2027",values)
            self.assertIn("Pendaftaran 5 Januari 2027",values)
    def test_invalid_shape(self):
        self.assertFalse(validate({"divisions":42,"eligibility":"garbage"}, {})["divisions"])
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
