# OpsWatch Local Incident Runbook

## 1. Confirm scope and freshness

Record the target, last check time, result, response latency and incident ID.
Confirm the watcher is still running. An old UP observation is not current
evidence that a service is healthy. P1/P2 labels in this lab are local conventions.

## 2. Confirm the configured health endpoint

```bash
curl --max-time 2 --include http://127.0.0.1:8080/health
ss -ltnp
```

Distinguish a connection failure from an HTTP error, invalid JSON or slow
response. In this lab, valid 2xx JSON containing `status: ok` is the contract.
Do not turn off TLS verification to make a remote check pass.

## 3. Gather system and application evidence

For your actual systemd service, substitute its real unit name:

```bash
systemctl status SERVICE_UNIT --no-pager
journalctl -u SERVICE_UNIT --since '10 minutes ago' --no-pager
top
df -h
free -m
```

The included demo service is a plain child process, not a systemd unit; the first
two commands apply only after you create or use a real unit. Review application
logs and dependency health. For remote services, investigate DNS, routing and
TLS separately. Ping or traceroute alone cannot establish application health.

## 4. Recover under the service's operating procedure

In the automated demo, recovery restarts only the process spawned by the demo.
For an external service, investigate and obtain the required service-owner
authorization before changing configuration or restarting anything. Preserve
evidence and record the actual action taken. The monitor itself never executes
restart commands.

## 5. Verify and hand over

Require the configured number of consecutive healthy checks before resolving
the incident. Confirm whether user-facing behaviour is restored as well as the
health endpoint. Export the report and note symptoms, evidence, actions, recovery
checks, unresolved questions and the owner of the next step. Avoid claiming a
root cause that the available evidence does not establish.
