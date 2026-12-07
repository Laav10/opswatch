import tempfile
import unittest
from pathlib import Path

from opswatch.probes import ProbeResult
from opswatch.store import Store


def result(status, name='service'):
    return ProbeResult(name, status, 1.0, 200 if status == 'UP' else None, 'health check passed' if status == 'UP' else 'connection failure')


class IncidentTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'test.sqlite'
        self.store = Store(self.path)

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def test_transient_failure_does_not_open_incident(self):
        self.store.record(result('DOWN'))
        self.store.record(result('UP'))
        self.store.record(result('DOWN'))
        self.assertEqual(self.store.report()['incidents'], [])

    def test_repeated_failures_open_one_incident_and_event(self):
        events = [event for _ in range(8) for event in self.store.record(result('DOWN'))]
        self.assertEqual([event['kind'] for event in events], ['OPENED'])
        self.assertEqual(self.store.report()['open_incidents'], 1)
        self.assertEqual(self.store.report()['checks'], 8)

    def test_recovery_needs_consecutive_successes(self):
        self.store.record(result('DOWN'))
        self.store.record(result('DOWN'))
        self.store.record(result('UP'))
        self.store.record(result('DOWN'))
        self.store.record(result('UP'))
        self.assertEqual(self.store.report()['open_incidents'], 1)
        self.assertEqual(self.store.record(result('UP'))[0]['kind'], 'RESOLVED')
        self.assertEqual(self.store.report()['open_incidents'], 0)

    def test_escalates_degraded_incident_without_duplicate(self):
        self.store.record(result('DEGRADED'))
        self.store.record(result('DEGRADED'))
        self.assertEqual(self.store.record(result('DOWN'))[0]['kind'], 'ESCALATED')
        self.assertEqual(self.store.record(result('DOWN')), [])
        incidents = self.store.report()['incidents']
        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]['severity'], 'P1')

    def test_state_and_open_incident_survive_monitor_restart(self):
        self.store.record(result('DOWN'))
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.record(result('DOWN'))[0]['kind'], 'OPENED')
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.record(result('DOWN')), [])

    def test_targets_are_independent(self):
        self.store.record(result('DOWN', 'first'))
        self.store.record(result('DOWN', 'second'))
        self.store.record(result('DOWN', 'first'))
        self.assertEqual([item['target'] for item in self.store.report()['incidents']], ['first'])

    def test_new_failure_after_resolution_creates_new_incident(self):
        for state in ['DOWN', 'DOWN', 'UP', 'UP', 'DOWN', 'DOWN']:
            self.store.record(result(state))
        self.assertEqual(len(self.store.report()['incidents']), 2)
        self.assertEqual(self.store.report()['open_incidents'], 1)

    def test_invalid_threshold_or_status_is_not_accepted(self):
        with self.assertRaises(ValueError):
            Store(self.path, failures=0)
        with self.assertRaises(ValueError):
            self.store.record(result('INVALID'))
        self.assertEqual(self.store.report()['checks'], 0)
