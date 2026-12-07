import json
import math
import os
import shutil
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, HTTPRedirectHandler, Request, build_opener


@dataclass(frozen=True)
class Target:
    name: str
    url: str
    timeout: float = 1.0
    slow_ms: float = 250.0

    def __post_init__(self):
        if not isinstance(self.url, str):
            raise ValueError('target URL must be a string')
        parts = urlsplit(self.url)
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 100:
            raise ValueError('target name must contain 1-100 characters')
        if parts.scheme not in ('http', 'https') or not parts.hostname:
            raise ValueError('target URL must be HTTP or HTTPS with a host')
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError('target URLs must not contain credentials, query parameters or fragments')
        if parts.port is not None and not 1 <= parts.port <= 65535:
            raise ValueError('target port must be between 1 and 65535')
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError('timeout must be positive and finite')
        if not math.isfinite(self.slow_ms) or self.slow_ms <= 0:
            raise ValueError('slow_ms must be positive and finite')


@dataclass(frozen=True)
class ProbeResult:
    target: str
    status: str
    latency_ms: float
    http_status: int | None
    reason: str

    def to_dict(self):
        return asdict(self)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def probe(target: Target) -> ProbeResult:
    started = time.monotonic()
    latency = lambda: round((time.monotonic() - started) * 1000, 3)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        request = Request(target.url, headers={'User-Agent': 'OpsWatch/0.1', 'Accept': 'application/json'})
        with opener.open(request, timeout=target.timeout) as response:
            code = response.status
            data = response.read(65537)
            if len(data) > 65536:
                return ProbeResult(target.name, 'DOWN', latency(), code, 'health response exceeds 64 KiB')
            try:
                document = json.loads(data)
            except (ValueError, UnicodeError):
                return ProbeResult(target.name, 'DOWN', latency(), code, 'invalid health JSON')
            if not isinstance(document, dict) or document.get('status') != 'ok':
                return ProbeResult(target.name, 'DOWN', latency(), code, 'health status is not ok')
            elapsed = latency()
            if not 200 <= code < 300:
                return ProbeResult(target.name, 'DOWN', elapsed, code, f'HTTP {code}')
            state = 'DEGRADED' if elapsed >= target.slow_ms else 'UP'
            reason = 'response exceeded latency threshold' if state == 'DEGRADED' else 'health check passed'
            return ProbeResult(target.name, state, elapsed, code, reason)
    except HTTPError as exc:
        code = exc.code
        exc.close()
        return ProbeResult(target.name, 'DOWN', latency(), code, f'HTTP {code}')
    except (URLError, OSError, ValueError):
        # Do not persist arbitrary exception strings that may include sensitive context.
        return ProbeResult(target.name, 'DOWN', latency(), None, 'connection, timeout or TLS failure')


def host_snapshot(path='.'):
    disk = shutil.disk_usage(path)
    memory = None
    try:
        values = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
        memory = int(values['MemAvailable'].split()[0]) * 1024
    except (OSError, KeyError, ValueError):
        pass
    return dict(load_average=list(os.getloadavg()) if hasattr(os, 'getloadavg') else None,
                disk_free_bytes=disk.free, disk_total_bytes=disk.total, memory_available_bytes=memory)


def read_config(path):
    data = json.loads(Path(path).read_text())
    if not isinstance(data, dict) or not isinstance(data.get('targets'), list) or not data['targets']:
        raise ValueError('config requires a nonempty targets array')
    targets = [Target(**entry) for entry in data['targets']]
    if len({target.name for target in targets}) != len(targets):
        raise ValueError('target names must be unique')
    return targets
