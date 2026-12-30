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
