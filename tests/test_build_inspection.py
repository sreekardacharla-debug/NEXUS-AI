import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.main import inspect_workspace_project


class BuildInspectionTests(unittest.TestCase):
    def test_reports_python_and_json_syntax_without_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'bad.py').write_text('def broken(:\n    pass\n', encoding='utf-8')
            (root / 'bad.json').write_text('{oops}', encoding='utf-8')
            (root / 'README.md').write_text('# Demo', encoding='utf-8')
            (root / 'requirements.txt').write_text('', encoding='utf-8')
            with patch('app.main.safe_workspace_path', return_value=root):
                result = inspect_workspace_project('.')
            self.assertEqual(result['status'], 'issues_found')
            self.assertEqual(result['errors'], 2)
            self.assertFalse(result['execution_performed'])
            self.assertEqual({x['check'] for x in result['findings'] if x['severity'] == 'error'},
                             {'python_syntax', 'json_syntax'})

    def test_valid_project_passes_static_syntax_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'ok.py').write_text('value = 42\n', encoding='utf-8')
            (root / 'config.json').write_text('{"ok": true}', encoding='utf-8')
            with patch('app.main.safe_workspace_path', return_value=root):
                result = inspect_workspace_project('.')
            self.assertEqual(result['status'], 'static_checks_passed')
            self.assertEqual(result['errors'], 0)
            self.assertFalse(result['execution_performed'])


if __name__ == '__main__':
    unittest.main()
