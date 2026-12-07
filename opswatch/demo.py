import json
import selectors
import subprocess
import sys
from pathlib import Path

from .probes import Target, host_snapshot, probe
from .reporting import export_report
from .store import Store


class DemoService:
    def __init__(self):
        self.process = None
        self.port = 0

    def start(self, delay=0, status=200):
        if self.process is not None:
            raise RuntimeError('demo service is already running')
        self.process = subprocess.Popen(
            [sys.executable, '-m', 'opswatch.service', '--port', str(self.port), '--delay', str(delay), '--status', str(status)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(self.process.stdout, selectors.EVENT_READ)
                if not selector.select(timeout=5):
                    raise RuntimeError('demo service readiness timed out')
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError('demo service exited before readiness')
            self.port = json.loads(line)['port']
        except BaseException:
            self.stop()
            raise

    def stop(self):
        if self.process is None:
            return
        process, self.process = self.process, None
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        process.stdout.close()
        process.stderr.close()


def run_demo(directory):
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=True)
    database = output / 'opswatch.sqlite'
    if database.exists():
        raise ValueError('demo database already exists; choose a fresh output directory')
    service = DemoService()
    store = Store(database)
    phases = []
    try:
        service.start()
        target = Target('demo-service', f'http://127.0.0.1:{service.port}/health', timeout=0.8, slow_ms=150)

        def sample(name, count, expected):
            checks, events = [], []
            for _ in range(count):
                result = probe(target)
                if result.status != expected:
                    raise RuntimeError(f'{name}: expected {expected}, got {result.to_dict()}')
                events.extend(store.record(result))
                checks.append(result.to_dict())
            phases.append(dict(phase=name, checks=checks, events=events))

        sample('healthy-baseline', 2, 'UP')
        service.stop()
        sample('process-stopped', 3, 'DOWN')
        if len(store.report()['incidents']) != 1:
            raise RuntimeError('failed incident deduplication check')
        service.start()
        sample('process-restarted', 2, 'UP')
        service.stop()
        service.start(delay=0.35)
        sample('latency-injected', 2, 'DEGRADED')
        service.stop()
        service.start(status=503)
        sample('http-503-injected', 2, 'DOWN')
        service.stop()
        service.start()
        sample('final-recovery', 2, 'UP')
        report = export_report(store, output, host_snapshot(output))
        kinds = [event['kind'] for incident in report['incidents'] for event in incident['events']]
        if len(report['incidents']) != 2 or report['open_incidents'] != 0 or kinds != ['OPENED', 'RESOLVED', 'OPENED', 'ESCALATED', 'RESOLVED']:
            raise RuntimeError('unexpected incident lifecycle results')
        evidence = dict(project='OpsWatch', scope='Local process failure/recovery lab; synthetic service only.',
                        checks=report['checks'], incidents=len(report['incidents']), open_incidents=report['open_incidents'],
                        event_sequence=kinds, phases=phases)
        (output / 'demo-evidence.json').write_text(json.dumps(evidence, indent=2) + '\n')
        return evidence
    finally:
        service.stop()
        store.close()
