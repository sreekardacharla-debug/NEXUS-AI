import unittest
from unittest.mock import patch, MagicMock
from app.main import _settle_orchestrator_cancel


class OrchestratorCancellationTests(unittest.TestCase):
    def test_cancel_is_persisted_at_boundary_and_completed_checkpoints_are_counted(self):
        connection = MagicMock()
        manager = MagicMock()
        manager.__enter__.return_value = connection
        manager.__exit__.return_value = False
        with patch('app.main._job_is_cancelled', return_value=True), \
             patch('app.main.db', return_value=manager), \
             patch('app.main._job_event') as event:
            result = _settle_orchestrator_cancel('run-1', 'job-1', {'a': {'status': 'completed'}}, 3)
        self.assertTrue(result)
        args = connection.execute.call_args[0]
        self.assertIn("status='cancelled'", args[0])
        self.assertIn('1 of 3 tasks settled', args[1][0])
        event.assert_called_once()

    def test_no_job_or_no_cancel_does_not_change_run(self):
        with patch('app.main._job_is_cancelled', return_value=False), \
             patch('app.main.db') as db:
            self.assertFalse(_settle_orchestrator_cancel('run-1', None, {}, 2))
            self.assertFalse(_settle_orchestrator_cancel('run-1', 'job-1', {}, 2))
        db.assert_not_called()


if __name__ == '__main__':
    unittest.main()
