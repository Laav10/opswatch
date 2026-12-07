import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def main():
    parser = argparse.ArgumentParser(description='Loopback-only demo service; not a trading application.')
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--delay', type=float, default=0)
    parser.add_argument('--status', type=int, default=200)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535 or args.delay < 0 or not 100 <= args.status <= 599:
        parser.error('invalid demo service options')

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != '/health':
                self.send_error(404)
                return
            time.sleep(args.delay)
            payload = json.dumps({'status': 'ok' if args.status == 200 else 'error', 'service': 'demo-service'}).encode()
            self.send_response(args.status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(json.dumps({'port': server.server_port}), flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
