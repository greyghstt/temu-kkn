import unittest
from deploy.vision_review import needs_review,acceptable
class VisionReviewTest(unittest.TestCase):
    def test_selective(self):
        self.assertTrue(needs_review("poster","teks","RapidOCR"))
        self.assertTrue(needs_review("pdf","[tidak terbaca]","review/unreadable"))
        self.assertFalse(needs_review("pdf","Jadwal 1 Desember","Poppler/native"))
        self.assertFalse(needs_review("poster","teks","DeepSeek/RouterPlus-high-vision"))
    def test_sanity(self):
        self.assertFalse(acceptable("Pendafataran wajib mahasiswa aktif universitas","unrelated invented stuff"))
        self.assertTrue(acceptable("Pendaftaran wajib mahasiswa aktif universitas","Pendaftaran wajib mahasiswa aktif universitas"))
        self.assertTrue(acceptable("[tidak terbaca]","KKN Krida Kranggan"))
