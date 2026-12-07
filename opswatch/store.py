import sqlite3
from datetime import datetime, timezone

from .probes import ProbeResult


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class Store:
    def __init__(self, path, failures=2, recoveries=2):
        if type(failures) is not int or type(recoveries) is not int or min(failures, recoveries) < 1:
            raise ValueError('failure and recovery thresholds must be positive integers')
        self.failures, self.recoveries = failures, recoveries
        self.db = sqlite3.connect(path, isolation_level=None, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS targets (
            name TEXT PRIMARY KEY, bad INTEGER NOT NULL DEFAULT 0,
            good INTEGER NOT NULL DEFAULT 0, worst TEXT
        );
        CREATE TABLE IF NOT EXISTS checks (
            id INTEGER PRIMARY KEY, target TEXT NOT NULL, observed_at TEXT NOT NULL,
            status TEXT NOT NULL, latency_ms REAL NOT NULL,
            http_status INTEGER, reason TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY, target TEXT NOT NULL, opened_at TEXT NOT NULL,
            resolved_at TEXT, severity TEXT NOT NULL, reason TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_open_incident
            ON incidents(target) WHERE resolved_at IS NULL;
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY, incident_id INTEGER NOT NULL REFERENCES incidents(id),
            occurred_at TEXT NOT NULL, kind TEXT NOT NULL, details TEXT NOT NULL
        );
        ''')

    def close(self):
        self.db.close()

    def record(self, result: ProbeResult, observed_at=None):
        if result.status not in ('UP', 'DOWN', 'DEGRADED'):
            raise ValueError('unsupported probe status')
        now = observed_at or utc_now()
        events = []
        self.db.execute('BEGIN IMMEDIATE')
        try:
            self.db.execute('INSERT OR IGNORE INTO targets(name) VALUES (?)', (result.target,))
            self.db.execute('INSERT INTO checks(target,observed_at,status,latency_ms,http_status,reason) VALUES (?,?,?,?,?,?)',
                            (result.target, now, result.status, result.latency_ms, result.http_status, result.reason))
            state = self.db.execute('SELECT * FROM targets WHERE name=?', (result.target,)).fetchone()
            incident = self.db.execute('SELECT * FROM incidents WHERE target=? AND resolved_at IS NULL', (result.target,)).fetchone()
            bad, good, worst = state['bad'], state['good'], state['worst']
            if result.status == 'UP':
                bad, good, worst = 0, good + 1, None
                if incident is not None and good >= self.recoveries:
                    self.db.execute('UPDATE incidents SET resolved_at=? WHERE id=?', (now, incident['id']))
                    events.append(self._event(incident['id'], now, 'RESOLVED', 'Consecutive healthy checks reached recovery threshold.'))
            else:
                bad, good = bad + 1, 0
                worst = 'DOWN' if 'DOWN' in (worst, result.status) else 'DEGRADED'
                if incident is None and bad >= self.failures:
                    severity = 'P1' if worst == 'DOWN' else 'P2'
                    cursor = self.db.execute('INSERT INTO incidents(target,opened_at,severity,reason) VALUES (?,?,?,?)',
                                             (result.target, now, severity, result.reason))
                    events.append(self._event(cursor.lastrowid, now, 'OPENED', f'{severity}: {result.reason}'))
                elif incident is not None and result.status == 'DOWN' and incident['severity'] == 'P2':
                    self.db.execute('UPDATE incidents SET severity=?,reason=? WHERE id=?', ('P1', result.reason, incident['id']))
                    events.append(self._event(incident['id'], now, 'ESCALATED', f'P2 to P1: {result.reason}'))
            self.db.execute('UPDATE targets SET bad=?,good=?,worst=? WHERE name=?', (bad, good, worst, result.target))
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise
        return events

    def _event(self, incident_id, occurred_at, kind, details):
        self.db.execute('INSERT INTO events(incident_id,occurred_at,kind,details) VALUES (?,?,?,?)',
                        (incident_id, occurred_at, kind, details))
        return dict(incident_id=incident_id, occurred_at=occurred_at, kind=kind, details=details)

    def report(self):
        incidents = [dict(row) for row in self.db.execute('SELECT * FROM incidents ORDER BY id')]
        for item in incidents:
            item['events'] = [dict(row) for row in self.db.execute('SELECT * FROM events WHERE incident_id=? ORDER BY id', (item['id'],))]
            item['runbook'] = runbook(item['reason'])
        latest = [dict(row) for row in self.db.execute('''
            SELECT c.* FROM checks c JOIN
            (SELECT target,MAX(id) id FROM checks GROUP BY target) x ON c.id=x.id
            ORDER BY c.target
        ''')]
        return dict(generated_at=utc_now(), checks=self.db.execute('SELECT COUNT(*) FROM checks').fetchone()[0],
                    open_incidents=sum(item['resolved_at'] is None for item in incidents),
                    latest=latest, incidents=incidents)


def runbook(reason):
    common = ['Confirm the configured health endpoint with curl and compare the incident timeline.',
              'Inspect service status with systemctl and recent service logs with journalctl.',
              'Check listening ports with ss and inspect host load, memory and disk usage.',
              'Record evidence, escalate to the service owner when needed, and verify recovery before closing.']
    if reason.startswith('HTTP'):
        return ['Review application and upstream dependency logs for the reported HTTP status.'] + common
    if 'latency' in reason:
        return ['Compare request latency with host load and application/dependency timing.'] + common
    return ['Separate process/listener failure from DNS, routing and TLS problems; use ping/traceroute only as supporting evidence.'] + common
