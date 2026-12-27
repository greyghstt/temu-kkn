import copy,hashlib,hmac,json,tempfile,unittest
from pathlib import Path
from radar.collector import Waha,normalize
from radar.webhook import event_item,verify
from radar.store import connect,ingest
from radar.operations import analyze
from radar.query import search
from radar.media import waha_path
CFG=json.loads(Path("config/default.json").read_text())
class TestHook(unittest.TestCase):
    def adapter(self):
        c=copy.deepcopy(CFG);c.update(live_access_enabled=True,permission_reference="TEST ONLY",channel_id="123@newsletter");return Waha(c,lambda p,q:None)
    def signed(self,source="123@newsletter",session="default"):
        raw=json.dumps({"event":"message","session":session,"payload":{"id":"x","from":source,"body":"oprec"}}).encode()
        return raw,hmac.new(b"test-secret",raw,hashlib.sha512).hexdigest()
    def test_signed(self):
        raw,sig=self.signed();self.assertEqual(event_item(raw,sig,"sha512","test-secret",self.adapter())["external_id"],"x")
    def test_wrong_signature(self):
        raw,sig=self.signed()
        with self.assertRaises(PermissionError):event_item(raw,"bad","sha512","test-secret",self.adapter())
    def test_other_source(self):
        raw,sig=self.signed("private@c.us");self.assertIsNone(event_item(raw,sig,"sha512","test-secret",self.adapter()))
    def test_media_path(self):
        self.assertEqual(waha_path('http://localhost:3000/api/files/abc.jpg','http://127.0.0.1:3000'),'http://127.0.0.1:3000/api/files/abc.jpg')
        for url in ('https://example.org/api/files/a.jpg','http://localhost:3000/api/files/../a.jpg','http://localhost:3000/api/files/a.jpg?token=x','http://localhost:80/api/files/a.jpg'):
            with self.assertRaises(ValueError):waha_path(url,'http://127.0.0.1:3000')
    def test_read_only_search(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"q.sqlite";c=connect(p,CFG)
            for prov,eid in [("fixture","fixture"),("manual","manual")]:
                ingest(c,CFG,[normalize({"source_key":CFG["source_key"],"external_id":eid,"body":"Oprec KKN Periode II 2027. ELINS."},CFG,prov)])
            analyze(c,CFG);c.close()
            self.assertEqual([x["id"] for x in search(p,"ELINS")],["manual"])
if __name__=="__main__":unittest.main()
