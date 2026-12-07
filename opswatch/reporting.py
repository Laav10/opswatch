import html
import json
from pathlib import Path


def export_report(store, directory, host=None):
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=True)
    report = store.report()
    report['host_snapshot'] = host
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    lines = ['# OpsWatch Incident Report', '', f"Checks recorded: {report['checks']}",
             f"Open incidents: {report['open_incidents']}", '',
             'Local demo evidence only; priority labels are configurable lab conventions.', '']
    for item in report['incidents']:
        lines += [f"## Incident {item['id']}: {item['target']} ({item['severity']})", '',
                  f"Opened: {item['opened_at']}", f"Resolved: {item['resolved_at'] or 'OPEN'}", '', item['reason'], '']
        lines += [f"- {event['occurred_at']} {event['kind']}: {event['details']}" for event in item['events']]
        lines += ['', 'Investigation checklist:', ''] + [f'- {step}' for step in item['runbook']] + ['']
    markdown = '\n'.join(lines) + '\n'
    (output / 'report.md').write_text(markdown)
    rows = ''.join('<tr>' + ''.join(f'<td>{html.escape(str(row[key]))}</td>' for key in ('target', 'status', 'latency_ms', 'http_status', 'reason')) + '</tr>' for row in report['latest'])
    page = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>OpsWatch report</title>
<style>body{font:16px system-ui;max-width:1000px;margin:40px auto;padding:0 20px;color:#17212d}table{border-collapse:collapse;width:100%}td,th{padding:12px;border-bottom:1px solid #ddd;text-align:left}pre{white-space:pre-wrap;background:#f3f5f7;padding:20px;border-radius:8px}h1{color:#174b66}</style>
<h1>OpsWatch</h1><p>Static snapshot of local service checks and incident recovery.</p><table><thead><tr><th>Service</th><th>Status</th><th>Latency ms</th><th>HTTP</th><th>Evidence</th></tr></thead><tbody>''' + rows + '</tbody></table><pre>' + html.escape(markdown) + '</pre></html>'
    (output / 'report.html').write_text(page)
    return report
