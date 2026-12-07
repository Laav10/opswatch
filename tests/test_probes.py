import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from opswatch.probes import Target, probe


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/slow':
                    time.sleep(0.12)
                status = 503 if self.path == '/error' else 200
                if self.path == '/redirect':
                    self.send_response(302)
                    self.send_header('Location', '/ok')
                    self.end_headers()
                    return
                data = b'not json' if self.path == '/invalid' else json.dumps({'status': 'error' if self.path == '/bad-status' else 'ok'}).encode()
                if self.path == '/large':
                    data = b'x' * 70000
                self.send_response(status)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def check(self, route, timeout=0.5, slow_ms=1000):
        return probe(Target('test', self.url + route, timeout, slow_ms))

    def test_healthy_endpoint(self):
        self.assertEqual(self.check('/ok').status, 'UP')

    def test_slow_endpoint_is_degraded(self):
        self.assertEqual(self.check('/slow', slow_ms=50).status, 'DEGRADED')

    def test_timeout_and_http_failure(self):
        self.assertEqual(self.check('/slow', timeout=0.02).status, 'DOWN')
        self.assertEqual(self.check('/error').http_status, 503)
        self.assertEqual(self.check('/error').status, 'DOWN')

    def test_bad_health_payload_and_size_limit(self):
        for route in ['/invalid', '/bad-status', '/large']:
            self.assertEqual(self.check(route).status, 'DOWN')

    def test_redirect_is_not_treated_as_healthy(self):
        self.assertEqual(self.check('/redirect').status, 'DOWN')

    def test_rejects_credentials_non_http_and_invalid_thresholds(self):
        for url in ['file:///etc/passwd', 'http://user:pass@example.com/health', 'https://example.com/health?token=secret']:
            with self.assertRaises(ValueError):
                Target('test', url)
        with self.assertRaises(ValueError):
            Target('test', self.url, timeout=float('nan'))
