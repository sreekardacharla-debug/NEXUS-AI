import json
import unittest
from app.main import _parse_resolution_payload


class ConflictResolutionTests(unittest.TestCase):
    def test_parses_and_bounds_structured_resolution(self):
        raw = json.dumps({
            "summary": "Choose the simpler design pending load tests.",
            "items": [{
                "issue": "Framework choice", "positions": ["Next.js", "Static HTML"],
                "resolution": "Use static HTML for the current scope.",
                "basis": "The requirements do not need server rendering.",
                "status": "partially_resolved", "evidence_needed": ["Expected traffic"]
            }],
            "minority_positions": ["Next.js may help future expansion."],
            "limitations": ["No performance benchmark was run."]
        })
        result = _parse_resolution_payload(raw)
        self.assertEqual(result["items"][0]["status"], "partially_resolved")
        self.assertEqual(result["items"][0]["evidence_needed"], ["Expected traffic"])
        self.assertIn("Next.js", result["minority_positions"][0])

    def test_malformed_response_is_preserved_as_manual_review(self):
        result = _parse_resolution_payload("not valid json")
        self.assertEqual(result["items"], [])
        self.assertTrue(result["limitations"])
        self.assertIn("not valid json", result["summary"])

    def test_unknown_status_downgrades_to_unresolved(self):
        result = _parse_resolution_payload(json.dumps({"items": [{"status": "approved"}]}))
        self.assertEqual(result["items"][0]["status"], "unresolved")


if __name__ == "__main__":
    unittest.main()
