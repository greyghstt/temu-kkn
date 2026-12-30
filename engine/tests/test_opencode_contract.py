"""Regression fixtures: transport failures must never become valid facts."""
import json
import unittest
from radar import opencode_bridge as bridge

class ContractTest(unittest.TestCase):
    def test_payload_order_preserves_newest_source(self):
        body={"sources":{"post:z-new":"today","post:a-old":"yesterday"}}
        self.assertEqual(list(json.loads(bridge._payload_json(body))["sources"]),["post:z-new","post:a-old"])

    def test_jsonc_preserves_comma_inside_string(self):
        self.assertEqual(json.loads(bridge._jsonc('{"x":"a,}","y":[1,],}')), {"x":"a,}","y":[1]})

    def test_fenced_or_trailing_comma_only(self):
        self.assertEqual(bridge._parse_response('Here is JSON:\n```json\n{"profiles": [],}\n```'), {"profiles":[]})
        self.assertEqual(bridge._parse_response('{"a":"x,}"}'), {"a":"x,}"})

    def test_ambiguous_or_partial_response_is_rejected(self):
        for body in ('{"a":1} {"a":2}', '{"a":1,"a":2}', '{"a":NaN}', '{"a":', '{"a":1} truncated {"b":'):
            with self.subTest(body=body), self.assertRaises((ValueError,RuntimeError)):
                bridge._parse_response(body)

    def test_error_event_after_text_is_not_success(self):
        events=[{"type":"text","part":{"text":"{\"a\":1}"}},{"type":"error","error":{"message":"429 rate limit"}}]
        with self.assertRaisesRegex(RuntimeError,"429"):
            bridge._response_events("\n".join(map(json.dumps,events)),set())
