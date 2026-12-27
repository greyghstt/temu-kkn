"""Offline integration tests: no live source, model, or Telegram calls."""
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from radar import kkn_context as ctx, operations as ops
from radar.collector import normalize
from radar.kkn_view import view
from radar.query import search
from radar.store import connect, ingest

CFG = json.loads(Path("config/default.json").read_text())
DATE = date(2026, 11, 25)
BODY = "SYNTHETIC QA ONLY. Lembaran Bayan. Oprec KKN Periode II 2027. Prodi yang dibutuhkan ELINS. Pendaftaran 25–27 November 2026. Divisi IoT."
TABLE = """# Status
| Unit | Pilihan divisi | Status terakhir yang didukung bukti | Langkah berikutnya |
|---|---|---|---|
| [Lembaran Bayan](../02_applications/lembaran-bayan/README.md), Lombok Utara | Logistik | DRAF QA | Periksa bukti |
| [Sekala Wongsorejo](../02_applications/sekala-wongsorejo/README.md), Banyuwangi | Logistik | UNKNOWN QA | Periksa formulir |

Status only.
"""

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)/"academic"
        self.root.mkdir()
        self.db = Path(self.tmp.name)/"qa.sqlite"
        self.write(ctx.STATUS,TABLE)
        self.write("03_programs/IDE_PROKER.md","| Ide | Catatan |\n| ★ IoT | prioritas QA |\n| Website | lainnya |\n")
        for slug in ("lembaran-bayan","sekala-wongsorejo"):
            self.write(f"02_applications/{slug}/README.md","# Profile QA\n")
            (self.root/f"02_applications/{slug}/sources").mkdir()
        self.write("02_applications/lembaran-bayan/sources/guidebook-2027.pdf","QA placeholder, path only; not a genuine PDF")
        self.write("private/form.md","PRIVATE_SENTINEL_MUST_NOT_APPEAR")
        self.c = connect(self.db,CFG)
        ops.init(self.c)
    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()
    def write(self,rel,content):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding="utf-8")
    def add(self,body=BODY,eid="qa-post",prov="manual"):
        ingest(self.c,CFG,[normalize({"source_key":CFG["source_key"],"external_id":eid,"body":body},CFG,prov)])
    def model(self,body,cfg):
        return {"team":"Lembaran Bayan","eligibility":"explicit","roles":["IoT"],
                "evidence":{"team":"Lembaran Bayan","eligibility":"Prodi yang dibutuhkan ELINS","roles":"Divisi IoT"}}
    def registry(self):return ctx.load(self.root)
    def analyze(self,notify=False):
        with patch.object(ctx,"optional",return_value=self.registry()):
            return ops.analyze(self.c,CFG,as_of=DATE,model=self.model,notify=notify)
    def test_empty_view_and_paths(self):
        v=view(self.db,self.root)
        self.assertEqual(len(v["units"]),2)
        self.assertEqual(v["opportunities"],[])
        self.assertEqual(v["radar"]["stored_nonfixture_posts"],0)
        self.assertEqual(v["priority_program_interests"],["IoT"])
        self.assertEqual(v["units"][0]["guidebooks"],["02_applications/lembaran-bayan/sources/guidebook-2027.pdf"])
    def test_full_pipeline_no_duplicate_storage(self):
        self.add()
        self.assertEqual(self.analyze(True)["analyzed"],1)
        v=view(self.db,self.root,post="qa-post")
        o=v["opportunities"][0]
        self.assertEqual(o["application"]["unit_id"],"lembaran-bayan")
        self.assertEqual(o["application"]["matched_by"],"exact_name_period")
        self.assertIn("DRAF QA",o["application"]["application_status"])
        self.assertEqual(len(o["revision_hash"]),64)
        # Prior state is absent in persisted analysis; generated outbox is a timestamped-context snapshot.
        raw=self.c.execute("SELECT result FROM analyses").fetchone()[0]
        self.assertNotIn("DRAF QA",raw)
        message=self.c.execute("SELECT body FROM outbox").fetchone()[0]
        self.assertIn("DRAF QA",message)
        self.assertNotIn("PRIVATE_SENTINEL",message+json.dumps(v))
        self.assertEqual(self.c.execute("SELECT count(*) FROM outbox").fetchone()[0],1)
        self.add();self.assertEqual(self.analyze(True)["analyzed"],0)
        self.assertEqual(self.c.execute("SELECT count(*) FROM outbox").fetchone()[0],1)
    def test_status_change_visible_without_reanalysis(self):
        self.add();self.analyze()
        before=self.c.execute("SELECT result FROM analyses").fetchone()[0]
        self.write(ctx.STATUS,TABLE.replace("DRAF QA","BUKTI QA BARU"))
        v=view(self.db,self.root,post="qa-post")
        self.assertEqual(v["opportunities"][0]["application"]["application_status"],"BUKTI QA BARU")
        self.assertEqual(self.c.execute("SELECT result FROM analyses").fetchone()[0],before)
        with patch.object(ctx,"optional",return_value=self.registry()):
            self.assertIn("BUKTI QA BARU",ops.digest(self.c,CFG,DATE)[0])
    def test_period_and_name_guard(self):
        r=self.registry();a={"team":"Lembaran Bayan 2027","period":2,"year":2027}
        self.assertIsNotNone(r.match(a,"test"))
        for bad in ({"period":1},{"year":2026},{"period":None},{"team":"Bayan"},{"team":"Lembaran Bayan Selatan"}):
            self.assertIsNone(r.match({**a,**bad},"test"))
        self.assertIsNone(r.match(a,"test","other"))
    def test_explicit_link(self):
        self.write("02_applications/lembaran-bayan/README.md","# Profile\n- Radar post ID: `alias-qa`\n")
        r=self.registry()
        self.assertEqual(r.match({"team":None,"period":None,"year":None},"alias-qa")["matched_by"],"manual_post_id")
        self.assertIsNone(r.match({"team":"Lembaran Bayan","period":1,"year":2027},"alias-qa"))
    def test_duplicate_binding_rejected(self):
        for slug in ("lembaran-bayan","sekala-wongsorejo"):
            self.write(f"02_applications/{slug}/README.md","- Radar post ID: `same-qa`\n")
        with self.assertRaises(ValueError):self.registry()
    def test_traversal_and_symlink_rejected(self):
        self.write(ctx.STATUS,TABLE.replace("lembaran-bayan/README.md","../private/README.md"))
        with self.assertRaises(ValueError):self.registry()
        self.write(ctx.STATUS,TABLE)
        target=self.root/"02_applications/lembaran-bayan/README.md";target.unlink()
        target.symlink_to(self.root/"private/form.md")
        with self.assertRaises(ValueError):self.registry()
    def test_fixture_and_shortlist_separate(self):
        self.add(eid="fixture-post",prov="fixture");self.add(eid="qa-post");self.analyze()
        ops.mark(self.c,CFG["source_key"],"qa-post","applied")
        v=view(self.db,self.root,unit="lembaran-bayan",as_of=DATE)
        self.assertEqual([o["id"] for o in v["opportunities"]],["qa-post"])
        self.assertEqual(v["opportunities"][0]["radar_shortlist"],"applied")
        self.assertEqual(v["opportunities"][0]["application"]["application_status"],"DRAF QA")
        self.assertEqual(set(search(self.db,include_archive=True)[0]),{"id","source","analysis"})
    def test_optional_registry_does_not_break_radar(self):
        self.add()
        with patch.object(ctx,"optional",return_value=None):
            result=ops.analyze(self.c,CFG,as_of=DATE,model=self.model,notify=True)
        self.assertEqual(result["analyzed"],1)
        self.assertNotIn("Workspace KKN",self.c.execute("SELECT body FROM outbox").fetchone()[0])
    def test_readonly_view_preserves_database_and_sources(self):
        self.add();self.analyze()
        self.c.close()
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in [self.db,*[p for p in self.root.rglob("*") if p.is_file()]]}
        view(self.db,self.root,post="qa-post");view(self.db,self.root,unit="lembaran-bayan")
        self.assertTrue(all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in before.items()))
        self.c=connect(self.db,CFG)
if __name__=="__main__":unittest.main()
