import unittest
from deploy.vision_review import needs_review,acceptable
class VisionReviewTest(unittest.TestCase):
    def test_selective(self):
        self.assertTrue(needs_review("poster","teks","RapidOCR"))
        self.assertTrue(needs_review("pdf","[tidak terbaca]","review/unreadable"))
        self.assertFalse(needs_review("pdf","Jadwal 1 Desember","Poppler/native"))
        self.assertTrue(needs_review("poster","teks","DeepSeek/RouterPlus-high-vision"))
        self.assertFalse(needs_review("poster","teks","VansRouter/gpt-6-luna-vision"))
        self.assertFalse(needs_review("poster","teks","VansRouter/gpt-6-luna-vision#high"))
    def test_sanity(self):
        self.assertFalse(acceptable("Pendafataran wajib mahasiswa aktif universitas","unrelated invented stuff"))
        self.assertTrue(acceptable("Pendaftaran wajib mahasiswa aktif universitas","Pendaftaran wajib mahasiswa aktif universitas"))
        self.assertTrue(acceptable("[tidak terbaca]","KKN Krida Kranggan"))

class ProvenanceTest(unittest.TestCase):
    def test_no_fabricated_capability(self):
        from unittest.mock import patch
        from radar.opencode_bridge import ask
        with patch("radar.opencode_bridge._load_provider",return_value={"models":{"deepseek-flash-1214":{"capabilities":{"input":["text"]}}}}):
            with self.assertRaisesRegex(RuntimeError,"text-only"):
                ask("read",{},images=[b"fake"])
    def test_repair_restores_lookup_and_is_idempotent(self):
        import tempfile
        from pathlib import Path
        from deploy.vision_archive import connect
        from deploy.repair_vision_provenance import repair
        with tempfile.TemporaryDirectory() as td, connect(Path(td)) as db:
            db.executescript("CREATE TABLE page_revisions(digest,n,original_md,original_model,reviewed_at);CREATE TABLE vision_review_retry(digest,n,after,reason);")
            db.execute("insert into documents values('d','poster',1,1,0)")
            db.execute("insert into pages values('d',1,'incorrect','DeepSeek/RouterPlus-high-vision')")
            db.execute("insert into page_revisions values('d',1,'original','RapidOCR',0)")
            self.assertEqual(repair(db),1)
            self.assertEqual(db.execute("select md, model from pages").fetchone(),("original","RapidOCR"))
            self.assertEqual(db.execute("select md from lookup").fetchone(),("original",))
            self.assertEqual(repair(db),0)
