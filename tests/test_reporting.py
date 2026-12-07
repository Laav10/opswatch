import json
import tempfile
import unittest
from pathlib import Path

from opswatch.probes import ProbeResult, host_snapshot, read_config
from opswatch.reporting import export_report
from opswatch.store import Store


class ReportingTests(unittest.TestCase):
    def test_reports_preserve_history_and_escape_html(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory) / 'db.sqlite', failures=1)
            try:
                store.record(ProbeResult('<script>alert(1)</script>', 'DOWN', 0, 503, 'HTTP 503'))
                report = export_report(store, Path(directory) / 'reports')
                saved = json.loads((Path(directory) / 'reports/report.json').read_text())
                self.assertEqual(saved, report)
                page = (Path(directory) / 'reports/report.html').read_text()
                self.assertNotIn('<script>', page)
                self.assertIn('&lt;script&gt;', page)
                self.assertIn('journalctl', (Path(directory) / 'reports/report.md').read_text())
            finally:
                store.close()

    def test_host_snapshot_has_disk_and_no_hostname_or_environment(self):
        snapshot = host_snapshot()
        self.assertGreater(snapshot['disk_total_bytes'], 0)
        self.assertEqual(set(snapshot), {'load_average', 'disk_free_bytes', 'disk_total_bytes', 'memory_available_bytes'})

    def test_config_rejects_duplicate_names_and_empty_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            target = dict(name='same', url='http://127.0.0.1:8080/health')
            for data in [{'targets': []}, {'targets': [target, target]}]:
                path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    read_config(path)
