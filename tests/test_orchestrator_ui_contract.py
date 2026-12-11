from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OrchestratorUiContractTests(unittest.TestCase):
    def test_all_terminal_states_stop_polling(self):
        source = (ROOT / 'app' / 'static' / 'app.js').read_text()
        self.assertIn("['completed','partial','needs_review','failed','cancelled'].includes(r.status)", source)

    def test_planner_acceptance_criteria_are_rendered(self):
        source = (ROOT / 'app' / 'static' / 'app.js').read_text()
        self.assertIn("d.acceptance_criteria||[]", source)
        self.assertIn("<b>Acceptance criteria</b>", source)

    def test_orchestrator_ui_version_is_current(self):
        html = (ROOT / 'app' / 'templates' / 'index.html').read_text()
        self.assertIn('NEXUS ORCHESTRATOR · v5.3', html)

    def test_user_feedback_is_exposed_for_completed_agent_tasks(self):
        source = (ROOT / 'app' / 'static' / 'app.js').read_text()
        backend = (ROOT / 'app' / 'main.py').read_text()
        self.assertIn('submitAgentFeedback', source)
        self.assertIn('/feedback', backend)
        self.assertIn('AgentTaskFeedbackCreate', backend)

    def test_readiness_panel_is_wired_to_configuration_preflight(self):
        html = (ROOT / 'app' / 'templates' / 'index.html').read_text()
        source = (ROOT / 'app' / 'static' / 'app.js').read_text()
        backend = (ROOT / 'app' / 'main.py').read_text()
        self.assertIn('id="readinessPanel"', html)
        self.assertIn("api('/api/system/readiness')", source)
        self.assertIn('@app.get("/api/system/readiness")', backend)


if __name__ == '__main__':
    unittest.main()
