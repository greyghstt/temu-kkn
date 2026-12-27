import copy
import json
import sqlite3
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from radar.store import connect,ingest
from radar.collector import normalize, Waha, timestamp, read_jsonl

CFG=json.loads(Path("config/default.json").read_text())
def row(eid="1",body="oprec",**kw):
    return dict(source_key=CFG["source_key"],external_id=eid,body=body,**kw)
class TestIngest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite"
        self.c=connect(self.path,CFG)
    def tearDown(self):
        self.c.close(); self.tmp.cleanup()
    def count(self,t):
        return self.c.execute("SELECT count(*) FROM "+t).fetchone()[0]
    def ingest(self,*r):
        return ingest(self.c,CFG,(normalize(x,CFG,"fixture") for x in r))
    def test_replay(self):
        self.assertEqual(self.ingest(row())["new_revisions"],1)
        self.assertEqual(self.ingest(row())["duplicates"],1)
        self.assertEqual(self.count("analysis_queue"),1)
    def test_revision_and_old_replay(self):
        self.ingest(row()); self.ingest(row(body="extend")); self.ingest(row())
        self.assertEqual(self.count("posts"),1)
        self.assertEqual(self.count("revisions"),2)
        body=self.c.execute("SELECT r.body FROM posts p JOIN revisions r ON p.source_key=r.source_key AND p.external_id=r.external_id AND p.current_hash=r.revision_hash").fetchone()[0]
        self.assertEqual(body,"extend")
    def test_atomic_rollback_wrong_source(self):
        wrong=row("2");wrong["source_key"]="other"
        with self.assertRaises(ValueError): self.ingest(row(),wrong)
        self.assertEqual(self.count("posts"),0)
        self.assertEqual(self.c.execute("SELECT status FROM runs").fetchone()[0],"failed")
    def test_restart(self):
        self.ingest(row());self.c.close();self.c=connect(self.path,CFG)
        self.assertEqual(self.ingest(row())["duplicates"],1)
        self.assertEqual(self.c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
    def test_withdrawal(self):
        self.ingest(row());self.ingest(row(body="",withdrawn=True))
        self.assertEqual(self.count("revisions"),2)
    def test_failure_checkpoint(self):
        ingest(self.c,CFG,[normalize(row(),CFG)],"manual_sample","a")
        with self.assertRaises(ValueError):
            ingest(self.c,CFG,(normalize(x,CFG) for x in [row("2"),{"source_key":"other"}]),cursor="b")
        self.assertEqual(self.c.execute("SELECT cursor FROM sources").fetchone()[0],"a")
    def test_fixture(self):
        r=ingest(self.c,CFG,read_jsonl("fixtures/sample.jsonl",CFG,"fixture"),"fixture")
        self.assertEqual(r["new_revisions"],3)
        self.assertEqual(self.count("analysis_queue"),3)
    def test_source_binding(self):
        c=copy.deepcopy(CFG);c["channel_url"]="https://example.org"
        with self.assertRaises(ValueError):connect(self.path,c)

class TestAdapter(unittest.TestCase):
    def cfg(self):
        c=copy.deepcopy(CFG);c.update(live_access_enabled=True,permission_reference="SYNTHETIC TEST ONLY",channel_id="123@newsletter")
        return c
    def test_disabled(self):
        with self.assertRaises(PermissionError):Waha(CFG)
    def test_nonlocal(self):
        c=self.cfg();c["waha_base"]="http://example.org"
        with self.assertRaises(ValueError):Waha(c)
    def test_mock_pagination(self):
        def fake(path,q):
            if "/messages/preview" not in path:return {"id":"123@newsletter"}
            return [{"message":{"id":"a","from":"123@newsletter","body":"test","timestamp":1}},{"message":None,"reactions":{}},{"message":{"id":"a","from":"123@newsletter","body":"test","timestamp":1}},{"message":{"id":"b","from":"123@newsletter","body":"","hasMedia":True,"media":{"mimetype":"image/png","url":"http://private.test"}}}]
        result=list(Waha(self.cfg(),fake).history(1,2))
        self.assertEqual([r["external_id"] for r in result],["a","b"])
        self.assertNotIn("url",result[1]["media"][0])
    def test_wrong_sender(self):
        def fake(path,q):
            return {"id":"123@newsletter"} if "/messages/preview" not in path else [{"message":{"id":"a","from":"other","body":"test"}}]
        with self.assertRaises(ValueError):list(Waha(self.cfg(),fake).history())
    def test_wrong_binding(self):
        with self.assertRaises(ValueError):list(Waha(self.cfg(),lambda p,q:{"id":"999@newsletter"}).history())
    def test_event_matches_history(self):
        c=self.cfg(); a=Waha(c,lambda p,q:None)
        payload={"id":"a","from":"123@newsletter","body":"event","timestamp":1}
        event=a.event({"session":"default","event":"message","payload":payload})
        self.assertEqual(event["external_id"],a.message(payload)["external_id"])
        self.assertEqual(event["provenance"],"waha_event")
        with self.assertRaises(ValueError):a.event({"session":"other","event":"message","payload":payload})
    def test_loopback_http(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                result={"id":"123@newsletter"} if "/messages/preview" not in self.path else [{"message":{"id":"a","from":"123@newsletter","body":"HTTP fixture","timestamp":1}}]
                raw=json.dumps(result).encode();self.send_response(200);self.send_header("Content-Type","application/json");self.end_headers();self.wfile.write(raw)
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler); thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            c=self.cfg();c["waha_base"]=f"http://127.0.0.1:{server.server_port}"
            self.assertEqual(list(Waha(c).history(1,1))[0]["body"],"HTTP fixture")
        finally:
            server.shutdown();server.server_close();thread.join()
    def test_bad_timestamp(self):
        with self.assertRaises(ValueError):timestamp("2026-11-24T16:00:00")
    def test_hash_fallback(self):
        self.assertEqual(normalize(row(None),CFG)["external_id"],normalize(row(None),CFG)["external_id"])
    def test_invalid_url(self):
        with self.assertRaises(ValueError):normalize(row(source_url="https://example.org"),CFG)
    def test_malformed(self):
        with self.assertRaises(ValueError):normalize(row(body=""),CFG)
if __name__=="__main__":unittest.main()
