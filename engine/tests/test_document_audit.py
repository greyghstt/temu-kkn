import unittest
from deploy.audit_documents import verify_quotes

class EvidenceTests(unittest.TestCase):
    def test_require_text_on_correct_page(self):
        text="Mahasiswa wajib mengikuti seluruh rangkaian seleksi."
        fact=dict(page=2,text=text,topic="Syarat")
        self.assertTrue(verify_quotes({"facts":[fact]},["Awal",text]))
        self.assertFalse(verify_quotes({"facts":[fact]},[text,"Akhir"]))
        self.assertFalse(verify_quotes({"facts":[fact]},["Awal",text.replace("wajib","boleh")]))
        self.assertFalse(verify_quotes({"facts":[fact]*9},["Awal",text]))
