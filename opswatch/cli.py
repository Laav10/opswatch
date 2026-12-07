import argparse
import json
import math
import sqlite3
import sys
import time
from pathlib import Path

from .demo import run_demo
from .probes import host_snapshot, probe, read_config
from .reporting import export_report
from .store import Store


def main(argv=None):
    parser = argparse.ArgumentParser(description='OpsWatch service-monitoring and incident-response lab')
    sub = parser.add_subparsers(dest='command', required=True)
    demo = sub.add_parser('demo', help='Run a real loopback process failure/recovery demonstration')
    demo.add_argument('--output', default='demo-out')
    check = sub.add_parser('check', help='Probe configured endpoints once and persist incident state')
    watch = sub.add_parser('watch', help='Probe configured endpoints for a bounded number of iterations')
    for command in (check, watch):
        command.add_argument('--config', required=True)
        command.add_argument('--database', default='opswatch.sqlite')
        command.add_argument('--failures', type=int, default=2)
        command.add_argument('--recoveries', type=int, default=2)
    watch.add_argument('--interval', type=float, default=5)
    watch.add_argument('--iterations', type=int, default=12)
    report = sub.add_parser('report', help='Export a static JSON/Markdown/HTML incident report')
    report.add_argument('--database', default='opswatch.sqlite')
    report.add_argument('--output', default='reports')
    args = parser.parse_args(argv)
    store = None
    try:
        if args.command == 'demo':
            evidence = run_demo(args.output)
            print(json.dumps({key: evidence[key] for key in ('checks', 'incidents', 'open_incidents', 'event_sequence')}, indent=2))
            return 0
        if args.command == 'report':
            if not Path(args.database).is_file():
                raise ValueError('report database does not exist')
            store = Store(args.database)
            document = export_report(store, args.output, host_snapshot())
            print(json.dumps({'checks': document['checks'], 'open_incidents': document['open_incidents']}))
            return 0
        targets = read_config(args.config)
        if args.command == 'watch' and (args.iterations < 1 or not math.isfinite(args.interval) or args.interval < 0):
            raise ValueError('iterations must be positive and interval must be nonnegative and finite')
        store = Store(args.database, args.failures, args.recoveries)
        for iteration in range(args.iterations if args.command == 'watch' else 1):
            for target in targets:
                result = probe(target)
                events = store.record(result)
                print(json.dumps({'probe': result.to_dict(), 'events': events}), flush=True)
            if args.command == 'watch' and iteration + 1 < args.iterations:
                time.sleep(args.interval)
        return 1 if store.report()['open_incidents'] else 0
    except (OSError, ValueError, TypeError, RuntimeError, sqlite3.Error) as exc:
        print(f'OpsWatch error: {exc}', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    finally:
        if store is not None:
            store.close()


if __name__ == '__main__':
    sys.exit(main())
