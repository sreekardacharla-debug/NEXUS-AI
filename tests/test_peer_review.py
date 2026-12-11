import unittest
from unittest.mock import AsyncMock, patch

from app.main import _peer_review_agent_output


class PeerReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_selects_different_same_specialty_model_and_parses_review(self):
        candidates = [
            {"provider_id": 1, "model_id": "author", "base_url": "https://a", "api_key": "x"},
            {"provider_id": 2, "model_id": "peer", "base_url": "https://b", "api_key": "y"},
        ]
        with patch("app.main.chat_completion", new=AsyncMock(return_value='{"score": 2, "verdict": "revise", "feedback": "Missing edge cases", "disagreements": ["Retry policy"]}')) as call:
            result = await _peer_review_agent_output(
                {"title": "Implement API", "objective": "Add robust API"},
                "The deliverable", "Build a service", candidates, candidates[0])
        self.assertEqual(result["reviewer"], "peer")
        self.assertEqual(result["score"], 2)
        self.assertEqual(result["verdict"], "revise")
        self.assertIn("Retry policy", result["disagreements"])
        self.assertEqual(call.await_args.args[2], "peer")

    async def test_reports_unavailable_when_no_independent_peer(self):
        author = {"provider_id": 1, "model_id": "only", "base_url": "https://a", "api_key": "x"}
        result = await _peer_review_agent_output(
            {"title": "Task", "objective": "Objective"}, "Output", "Goal", [author], author)
        self.assertEqual(result["verdict"], "unavailable")
        self.assertIsNone(result["score"])

    async def test_peer_provider_error_is_recorded_not_raised(self):
        author = {"provider_id": 1, "model_id": "author"}
        peer = {"provider_id": 2, "model_id": "peer", "base_url": "https://b", "api_key": "y"}
        with patch("app.main.chat_completion", new=AsyncMock(side_effect=RuntimeError("temporary provider error"))):
            result = await _peer_review_agent_output(
                {"title": "Task", "objective": "Objective"}, "Output", "Goal", [author, peer], author)
        self.assertEqual(result["verdict"], "review_error")
        self.assertIn("temporary provider error", result["feedback"])


if __name__ == "__main__":
    unittest.main()
