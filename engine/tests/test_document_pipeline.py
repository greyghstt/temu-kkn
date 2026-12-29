import unittest
from deploy import document_pipeline as p
from deploy import guide_hermes as h

class PipelineTest(unittest.TestCase):
    def test_local_schedule_evidence(self):
        source="Pendaftaran\n20 - 25 Desember 2026\nHubungi 081234567890\nTidak wajib mengikuti seleksi."
        found=p.local_facts({1:source})
        self.assertIn({"topic":"Jadwal","page":1,"text":"Pendaftaran 20 - 25 Desember 2026"},found)
        self.assertFalse(any("081234567890" in f["text"] for f in found))
        self.assertTrue(any("Tidak wajib" in f["text"] for f in found))
    def test_batch_identity_and_hallucination(self):
        a="Pendaftaran 25 Desember 2026."
        b="Wawancara 27 Desember 2026."
        ca,_=h.build_chunks({1:a});cb,_=h.build_chunks({1:b})
        batch=[("a",ca[0],{1:a}),("b",cb[0],{1:b})]
        def reply(prompt,payload):
            self.assertEqual(payload,{1:a,2:b})
            return {"checked":[1,2],"facts":[{"page":1,"topic":"Jadwal","text":a},{"page":2,"topic":"Jadwal","text":a}]}
        result=p.infer(batch,reply)
        self.assertEqual(result[0][2],[{"page":1,"topic":"Jadwal","text":a}])
        self.assertEqual(result[1][2],[])
        self.assertEqual(result[1][3],1)
        with self.assertRaises(ValueError):p.infer(batch,lambda *_:{"checked":[1],"facts":[]})
    def test_batch_size(self):
        chunks,_=h.build_chunks({1:"Pendaftaran 25 Desember 2026.",2:"Wawancara 27 Desember 2026."})
        pending=[("a",c,{}) for c in chunks]
        self.assertEqual(len(list(p.batchify(pending,count=1))),2)
    def test_merge_dedup(self):
        a={"page":1,"topic":"Jadwal","text":"Pendaftaran 25 Desember 2026."}
        self.assertEqual(p.merge_facts([a],[a]),[a])
