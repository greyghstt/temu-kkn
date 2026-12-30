import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location("semantic_worker",Path(__file__).resolve().parents[1]/"deploy/semantic_profiles.py")
worker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)

class WorkerContractTest(unittest.TestCase):
    def test_partial_batch_allowed_but_duplicate_and_foreign_id_rejected(self):
        self.assertEqual(set(worker.decode_profiles({"profiles":[{"id":"a"}]},{"a","b"})),{"a"})
        for entries in ([{"id":"a"},{"id":"a"}],[{"id":"outside"}],[{"id":[]}],{},[None]):
            with self.subTest(entries=entries),self.assertRaises(ValueError):
                worker.decode_profiles({"profiles":entries},{"a","b"})

    def test_failure_categories(self):
        for message,reason in (("HTTP 429","rate_limit"),("403 forbidden","authentication"),("request timed out","timeout"),("invalid JSON","invalid_json"),("unavailable","provider_error")):
            self.assertEqual(worker.provider_failure(message),reason)

    def test_repost_dedup_keeps_newest_and_distinct_updates(self):
        sources={"post:z":"Pendaftaran 30 Desember","post:a":"Pendaftaran 30 Desember","post:b":"Diperpanjang 5 Januari","page:1":"Pendaftaran 30 Desember"}
        self.assertEqual(list(worker.prompt_sources(sources)),["post:z","post:b","page:1"])
        self.assertIn("post:a",sources)

    def test_immediate_alternative_and_persistent_provider_cooldown(self):
        import json,sys,tempfile,os
        from unittest.mock import patch
        from semantic import open_store
        self.addCleanup(os.umask,os.umask(0o077))
        for error in ("HTTP 429 rate limit","request timed out"):
            with self.subTest(error=error),tempfile.TemporaryDirectory() as td:
                root=Path(td);db=root/"radar.sqlite";db.touch()
                uid="1234567890";cache=root/"export.json"
                cache.write_text(json.dumps({"items":[{"id":uid,"latestId":uid,"year":2027,"body":"Tim KKN Teluk Lestari","title":"Teluk Lestari","publishedAt":"2026-12-29"}]}))
                args=["worker","--db",str(db),"--export-cache",str(cache),"--provider","routerplus","--fallback","--identity-only","--workers","1"]
                response={"profiles":[{"id":uid,"name":{"text":"Teluk Lestari","ref":"post:"+uid,"quote":"Tim KKN Teluk Lestari"}}]}
                with patch.object(sys,"argv",args),patch.object(worker,"ask",side_effect=[RuntimeError(error),response]) as ask:
                    self.assertEqual(worker.main(),0)
                    self.assertEqual([x.kwargs["provider_id"] for x in ask.call_args_list],["routerplus","vansrouter"])
                with open_store(root) as c:
                    self.assertEqual(c.execute("select count(*) from retries").fetchone()[0],0)
                    self.assertEqual(c.execute("select count(*) from provider_cooldowns").fetchone()[0],1 if "429" in error else 0)
