# OpsWatch

**A working service-monitoring and incident-recovery lab built with Python, Bash
and SQLite.** Run it locally to watch a real demo process fail, trigger a
deduplicated incident, restart, recover, slow down and return HTTP 503.

The core runs on Python 3.11+ with no third-party Python dependencies. The Bash
demo script and process orchestration are intended for Linux/macOS. Local
verification was performed on Linux with Python 3.12. GitHub Actions is configured
for Python 3.11 and 3.12; its remote run status must be checked separately.

## Quick start

From the repository directory:

```bash
bash scripts/demo.sh
```

The script runs the tests and then starts/stops only its own loopback demo
process. It does not require root, Docker, cloud credentials or an LLM API key.
Use a fresh output directory for each run:

```bash
bash scripts/demo.sh demo-out-second-run
```

Review `demo-out/report.md`, `report.json`, `report.html` and
`demo-evidence.json`. The HTML is a static report, not a live dashboard.
The SQLite database is retained for inspection and subsequent reporting.

## What is implemented

- HTTP JSON health probes that distinguish healthy, slow/degraded and failed
  endpoints; explicit timeouts, latency thresholds and bounded response bodies.
- Consecutive-failure thresholds to avoid opening incidents on a single transient
  failure, and consecutive-success thresholds before marking recovery.
- SQLite-backed checks, incident state and lifecycle events. An open-incident
  uniqueness constraint prevents duplicate open incidents for one service.
- Escalation from a degraded incident to an unavailable-service incident without
  opening a second incident. Lab priorities are P2 for latency degradation and P1
  for failed health checks; these are not a universal incident-severity policy.
- JSON, Markdown and escaped HTML report exports, plus rule-based investigation
  checklists. No model-generated diagnosis or automatic production remediation.
- A host snapshot of load average, available memory where Linux exposes it, and
  free/total disk space. Host measurements are context, not incident triggers.
- A reproducible local process-failure demo and unit/integration tests.

## Demonstrated failure/recovery sequence

The local verification run recorded **13 probes, two incidents and zero remaining
open incidents**. It exercised actual process termination/restart, injected
latency and HTTP 503 responses. See [checked-in evidence](docs/demo-evidence.json)
and the [incident runbook](docs/incident-runbook.md).

| Phase | Observations | Expected lifecycle |
| --- | --- | --- |
| Healthy baseline | Two successful health checks | No incident |
| Process stopped | Three connection failures | One OPENED event, no duplicate |
| Process restarted | Two healthy checks | First incident RESOLVED |
| Latency injected | Two slow checks | Second incident OPENED at P2 |
| HTTP 503 injected | Two failing checks | Same incident ESCALATED to P1 |
| Final recovery | Two healthy checks | Second incident RESOLVED |

This is a synthetic local service, not a production or trading deployment. The
monitor detects symptoms; it does not infer a root cause solely from a probe.

## Monitor an endpoint yourself

Terminal one:

```bash
python3 -m opswatch.service --port 8080
```

Terminal two:

```bash
python3 -m opswatch watch --config examples/targets.json --database opswatch.sqlite --interval 2 --iterations 12
python3 -m opswatch report --database opswatch.sqlite --output reports
```

Stop the first terminal's demo process and restart it during the watch to inspect
the lifecycle. `check` runs one probe per target and persists counters, so a
single failed check will not open an incident with the default threshold of two.
Configure only endpoints you own or are authorized to monitor.

Config fields: `name`, `url`, `timeout` in seconds and `slow_ms` in milliseconds.
Target names must be unique. A successful endpoint must return 2xx JSON with
`{"status": "ok"}`. Redirects are rejected rather than followed. URLs containing
credentials, queries or fragments are rejected to discourage accidental secret
handling. HTTP remains available for local/private lab use; use HTTPS for remote
services where appropriate.

Command exit codes: `0` successful demo/export or no open incidents after checks;
`1` open incidents after checks; `2` input/runtime error; `130` interrupted run.
Output from check/watch is line-delimited JSON. Reports are exported explicitly;
they do not update continuously on disk.

## Design choices to explain in an interview

**Why count consecutive checks?** A single transient failure is weak evidence.
Thresholds trade earlier detection for reduced alert noise. Recovery thresholds
also prevent one successful response from immediately closing an incident.

**Why SQLite?** A small local deployment can retain state without an external
database. Transactions keep checks and incident updates together, and an index
enforces one open incident per target. Tests verify persistence across monitor
restarts. This is not a distributed monitoring architecture.

**Why HTTP rather than only ping?** A reachable host may still have a failing
application. The configured health endpoint supplies application-level evidence.
Network utilities remain part of investigation, not proof that the application
is healthy.

**Why not automatically restart arbitrary services?** Monitoring signals need
context. The demo can safely restart the process it owns; the general monitor
records evidence and checklists and does not execute remediation commands.

## Tests and scope

```bash
python3 -m unittest discover -s tests -v
```

Tests cover transient failures, incident deduplication, recovery hysteresis,
escalation, per-target isolation, restart persistence, HTTP failures, invalid JSON,
slow endpoints, timeouts, redirects, body limits, HTML escaping and invalid input.
The local Python 3.12 verification completed 20 tests successfully.

Limits: probes run sequentially, polling pauses while requests run, and a socket
timeout is not a hard end-to-end DNS/request deadline. There is no retention
policy, alert delivery service, authentication for a web UI, distributed locking,
Prometheus integration, container deployment, production SLO or market-data
integration. No background daemon is installed. Stopping the watcher stops data
collection, and a persisted UP state becomes stale until new checks arrive.
The report is evidence of recorded observations, not a live availability claim.

## Next development session

1. Walk through one incident in the database and explain every state transition.
2. Add configurable disk/memory warning thresholds and test their behaviour.
3. Add notification delivery with deduplication, retry limits and redaction.
4. Add Docker Compose and Prometheus/Grafana, then verify them in a Docker-capable
   environment before claiming containerized monitoring.
5. Explore optional LLM incident summaries grounded in logs and runbooks, with
   secret redaction and explicit human review. This is future work.

## References

- [Python urllib.request](https://docs.python.org/3.12/library/urllib.request.html)
- [Python SQLite](https://docs.python.org/3.12/library/sqlite3.html)
- [GitHub checkout action](https://github.com/actions/checkout)
- [GitHub setup-python action](https://github.com/actions/setup-python)
