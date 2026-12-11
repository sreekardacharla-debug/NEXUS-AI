import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorkspaceNavigationTests(unittest.TestCase):
    def test_command_palette_and_mobile_navigation_are_present(self):
        html = (ROOT / "app/templates/index.html").read_text()
        js = (ROOT / "app/static/app.js").read_text()
        css = (ROOT / "app/static/style.css").read_text()
        for required in ("commandPalette", "commandInput", "commandResults", "sidebarToggle", "sidebarScrim"):
            self.assertIn(required, html)
        self.assertIn("aria-modal=\"true\"", html)
        self.assertNotIn("\\'readinessPanel", html)
        self.assertIn("onclick=\"navigateTo('readinessPanel')\"", html)
        self.assertIn("function openCommandPalette()", js)
        self.assertIn("function navigateTo(target)", js)
        self.assertIn("function loadProviderUsage()", js)
        self.assertIn("function saveUsagePolicy()", js)
        self.assertIn("providerUsagePolicies", js)
        self.assertIn("daily_request_limit", js)
        self.assertIn("Maximum model-generation calls per UTC day", html)
        self.assertIn("data-target=\"usagePanel\"", html)
        self.assertIn("event.key.toLowerCase()==='k'", js)
        self.assertIn("@media(max-width:650px)", css)
        self.assertIn(".sidebar.open", css)

    def test_every_command_target_exists_in_template(self):
        html = (ROOT / "app/templates/index.html").read_text()
        js = (ROOT / "app/static/app.js").read_text()
        targets = [
            "readinessPanel", "taskPanel", "orchestratorPanel", "workflowPanel",
            "councilPanel", "researchPanel", "workspaceDashboard", "memoryPanel",
            "modelsPanel", "providersPanel", "usagePanel", "benchmarkPanel", "operationsPanel",
            "toolsPanel", "capabilityMapPanel", "routingPanel",
        ]
        for target in targets:
            self.assertIn(f'id="{target}"', html)
            self.assertIn(f"target:'{target}'", js)

    def test_footer_and_api_version_match(self):
        html = (ROOT / "app/templates/index.html").read_text()
        main = (ROOT / "app/main.py").read_text()
        self.assertIn("Project operations v6.2.0", html)
        self.assertIn('version="6.2.0"', main)


if __name__ == "__main__":
    unittest.main()
