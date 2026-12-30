import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from agenda import _tentative, _ics_for_event, _build_events
from profile import _due_text

class ScheduleConfidenceTest(unittest.TestCase):
    def test_unknown_registration_is_tentative(self):
        events = _build_events([{"id":"demo","title":"Contoh","status":"unknown",
            "events":[{"kind":"registration_close","date":"2027-01-02","source":"guide"}]}],lambda i:"/oprec/demo/")
        ev=next(x for x in events if x["scope"]=="team")
        self.assertTrue(_tentative(ev))
        self.assertIn("STATUS:TENTATIVE",_ics_for_event(ev,"https://example.test","20261230T000000Z"))
        self.assertFalse(_tentative(dict(ev,status="open")))
        self.assertFalse(_tentative(dict(ev,kind="interview")))
    def test_unknown_status_reason(self):
        state={"key":"unknown","deadline":None,"deadlineAt":None,"starts":None}
        self.assertIn("Jadwal belum diketahui",_due_text({},state,{}))
        self.assertIn("Tenggat pendaftaran belum pasti",_due_text({"events":[{"kind":"interview","date":"2027-01-05"}]},state,{}))
        self.assertIn("tanggal pendaftaran yang berbeda",_due_text({"events":[{"kind":"registration_close","date":"2027-01-02"},{"kind":"registration_close","date":"2027-01-03"}]},state,{}))
