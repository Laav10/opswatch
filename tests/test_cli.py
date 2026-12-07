import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from opswatch.cli import main
from opswatch.probes import Target


class CLITests(unittest.TestCase):
    def test_report_missing_database_is_error_not_clean_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'missing.sqlite'
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(['report', '--database', str(path)]), 2)
            self.assertFalse(path.exists())

    def test_bad_configuration_fails_before_creating_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config, database = root / 'bad.json', root / 'db.sqlite'
            config.write_text(json.dumps({'targets': [{'name': 123, 'url': 'http://127.0.0.1/health'}]}))
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(['check', '--config', str(config), '--database', str(database)]), 2)
            self.assertFalse(database.exists())

    def test_rejects_invalid_url_port(self):
        for url in ['http://localhost:0/health', 'http://localhost:99999/health']:
            with self.assertRaises(ValueError):
                Target('test', url)
