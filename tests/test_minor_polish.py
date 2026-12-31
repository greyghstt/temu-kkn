from pathlib import Path
import sys, unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from profile import _eligibility_section, _divisi_section, _berkas_section, _switch
from eligibility import enrich
from cohort import prepare
from build_site import eligibility_rows
class MinorPolish(unittest.TestCase):
    def test_scoped_eligibility_not_ranked_or_division(self):
        item={"eligibilityRules":[{"scope":"cluster","target":"Medika","rule":"preferred","order":1},{"scope":"program","target":"Gizi","rule":"preferred","order":2},{"scope":"division","target":"Sponsorship","rule":"required","order":3}]}
        html=_eligibility_section(item,{})
        self.assertIn("Program studi",html);self.assertIn("Klaster",html);self.assertIn("Gizi",html);self.assertNotIn("Prioritas",html);self.assertNotIn("Sponsorship",html)
        self.assertIn("Sponsorship",_divisi_section(item,{}))
    def test_no_false_priority(self):
        rules=enrich("Diutamakan: Gizi, Kedokteran Gigi")["eligibilityRules"]
        self.assertTrue(any(r["rule"]=="preferred" for r in rules))
        self.assertTrue(all(r.get("order") is None for r in rules))
    def test_program_mention_not_eligibility(self):
        self.assertNotIn("Prodi tertentu",str(eligibility_rows({"mentionedPrograms":["Gizi"]})))
        self.assertIn("Belum ada ketentuan",_eligibility_section({"mentionedPrograms":["Gizi"]},{}))
    def test_divisions_survive_model_academic_rules(self):
        item={"body":"Kebutuhan divisi: Sponsorship, Dokumentasi", "semanticProfile":{"eligibility":[{"scope":"program","target":"Gizi","rule":"preferred","quote":"Gizi diutamakan","ref":"post:test"}]}}
        prepare(item)
        self.assertTrue(any(r["scope"]=="division" for r in item["eligibilityRules"]))
        self.assertIn("Gizi",item["preferredPrograms"])
    def test_documents_section_without_cost_interface(self):
        for facts in ({}, {"Berkas":[{"text":"KTM"}],"Biaya":[{"text":"Rp500.000"}]}):
            html=_berkas_section(facts)
            self.assertIn("Berkas pendaftaran",html)
            self.assertNotIn("Biaya",html)
            self.assertNotIn("Rp500.000",html)
        self.assertIn("KTM",_berkas_section({"Berkas":[{"text":"KTM"}]}))
        self.assertNotIn("biaya",_switch(False).casefold())
