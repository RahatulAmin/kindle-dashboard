"""Outbound Meta Muse relay poller. Uses only Python's standard library."""

import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import time as local_time
import fcntl
from http.client import HTTPException
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import signal
import sqlite3
from threading import Event
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

LOG = logging.getLogger("muse-poller")
INTERVAL = 30
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
WORKERS_HOST = re.compile(r"[a-z0-9][a-z0-9-]*\.[a-z0-9][a-z0-9-]*\.workers\.dev")
PRIVATE_NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")))
READS = {"list_tasks", "list_deadlines", "read_briefing"}
TASK_FIELDS = {
    "title", "description", "priority", "kindle_visible", "due_date", "position",
    "source", "external_ref", "expected_updated_at",
}
DEADLINE_FIELDS = (TASK_FIELDS - {"position"}) | {"due_time", "archived", "completed"}
FILTERS = {"completed", "due_from", "due_to", "source", "external_ref", "updated_since"}
OPERATIONS = {
    "list_tasks": ("tasks", "GET", FILTERS | {"limit", "offset"}),
    "create_task": ("tasks", "POST", TASK_FIELDS | {"completed"}),
    "update_task": ("tasks", "PUT", TASK_FIELDS | {"id"}),
    "complete_task": ("tasks", "PUT", {"id", "expected_updated_at"}),
    "reopen_task": ("tasks", "PUT", {"id", "expected_updated_at"}),
    "list_deadlines": ("deadlines", "GET", FILTERS | {"limit", "offset"}),
    "create_deadline": ("deadlines", "POST", DEADLINE_FIELDS),
    "update_deadline": ("deadlines", "PUT", DEADLINE_FIELDS | {"id"}),
    "read_briefing": ("briefing", "GET", set()),
    "publish_briefing": ("briefing", "POST", {"title", "lines"}),
}
ENTRY_OUTPUT = {
    "id", "title", "description", "priority", "kindle_visible", "completed", "due_date",
    "due_time", "position", "archived", "days_until", "source", "external_ref", "created_at", "updated_at",
}
BRIEFING_OUTPUT = {"title", "lines", "updated_at"}


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def url_base(value, *, relay, local_test=False):
    if not isinstance(value, str):
        raise ValueError("URL must be text")
    url = urlsplit(value)
    if (not url.hostname or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment
            or not value.isascii() or any(character.isspace() for character in value)):
        raise ValueError("Use an origin URL without a path, query, or credentials")
    if relay and url.scheme == "https" and url.port in (443, None) and WORKERS_HOST.fullmatch(url.hostname):
        return value.rstrip("/")
    if relay and not local_test:
        raise ValueError("Relay must be a workers.dev HTTPS origin")
    address = ipaddress.IPv4Address(url.hostname)
    if relay:
        if not address.is_loopback or url.scheme != "http":
            raise ValueError("Local-test relay must be loopback HTTP")
    elif not any(address in network for network in PRIVATE_NETWORKS) or url.scheme not in ("http", "https"):
        raise ValueError("Dashboard must be a private IPv4 or loopback origin")
    if url.port is not None and not 1 <= url.port <= 65535:
        raise ValueError("Invalid origin port")
    return value.rstrip("/")


@dataclass(frozen=True)
class Config:
    relay_url: str
    dashboard_url: str
    poller_token: str
    dashboard_token: str
    state_dir: Path

    @classmethod
    def load(cls, path: Path, *, local_test=False):
        if not path.is_file() or path.stat().st_mode & 0o077:
            raise ValueError("Use a private mode-600 configuration file")
        value = json.loads(path.read_text())
        if not isinstance(value, dict) or set(value) != set(cls.__dataclass_fields__):
            raise ValueError("Incorrect configuration keys")
        tokens = value["poller_token"], value["dashboard_token"]
        if (not all(isinstance(token, str) and re.fullmatch(r"[A-Za-z0-9_-]{43,128}", token) for token in tokens)
                or tokens[0] == tokens[1]):
            raise ValueError("Use separate relay and dashboard tokens")
        directory = Path(value["state_dir"])
        if not directory.is_absolute():
            raise ValueError("state_dir must be absolute")
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not directory.is_dir() or directory.stat().st_mode & 0o077:
            raise ValueError("Use a private mode-700 state directory")
        return cls(url_base(value["relay_url"], relay=True, local_test=local_test),
                   url_base(value["dashboard_url"], relay=False), *tokens, directory)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Unavailable(Exception):
    def __init__(self, *, not_sent=False):
        self.not_sent = not_sent


class Http:
    def __init__(self, origin, token):
        self.origin = origin
        self.token = token
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def call(self, method, path, body=None, *, limit=8 * 1024 * 1024):
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "User-Agent": "KindleDashboardMusePoller/1.0",
        }
        data = None if body is None else encode(body)
        if data is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.origin + path, data=data, method=method, headers=headers)
        try:
            try:
                response = self.opener.open(request, timeout=8)
            except HTTPError as error:
                response = error
            with response:
                status = response.code
                metadata = {key: response.headers.get(key) for key in ("Link", "ETag")}
                if not 200 <= status < 300 or status == 204:
                    return status, None, metadata
                content = response.read(limit + 1)
                if len(content) > limit:
                    raise Unavailable()
                return status, json.loads(content), metadata
        except URLError as error:
            raise Unavailable(not_sent=isinstance(error.reason, ConnectionRefusedError)) from None
        except (TimeoutError, OSError, HTTPException, ValueError):
            raise Unavailable() from None


@dataclass(frozen=True)
class Job:
    job_id: str
    lease: str
    lease_until: int
    operation: str
    input: dict

    @classmethod
    def parse(cls, body):
        if not isinstance(body, dict) or set(body) != set(cls.__dataclass_fields__):
            raise ValueError("Invalid relay envelope")
        job = cls(**body)
        if (not all(isinstance(value, str) and UUID.fullmatch(value) for value in (job.job_id, job.lease))
                or type(job.lease_until) is not int or not isinstance(job.operation, str)
                or job.operation not in OPERATIONS or not isinstance(job.input, dict)):
            raise ValueError("Invalid relay envelope")
        return job

    def request(self):
        resource, method, allowed = OPERATIONS[self.operation]
        values = self.input.copy()
        if values.keys() - allowed:
            raise ValueError("Unknown local request fields")
        path = "/api/v1/" + resource
        if method == "PUT":
            identifier = values.pop("id", None)
            if type(identifier) is not int or not 1 <= identifier <= 9007199254740991:
                raise ValueError("Invalid resource ID")
            path += f"/{identifier}"
            if not isinstance(values.get("expected_updated_at"), str) or not values["expected_updated_at"]:
                raise ValueError("A write version is required")
        if self.operation in ("complete_task", "reopen_task"):
            values["completed"] = self.operation == "complete_task"
        if self.operation.startswith("create_"):
            if ("source" in values) != ("external_ref" in values):
                raise ValueError("Incomplete external identity")
            if "source" not in values:
                values.update(source="muse", external_ref=f"relay:{self.job_id}")
            if not all(isinstance(values[field], str) and values[field].strip() for field in ("source", "external_ref")):
                raise ValueError("Invalid external identity")
        if method == "GET" and resource != "briefing":
            offset, limit = values.pop("offset", 0), values.pop("limit", 10)
            if type(offset) is not int or not 0 <= offset <= 10000 or type(limit) is not int or not 1 <= limit <= 25:
                raise ValueError("Invalid list pagination")
            if values:
                path += "?" + urlencode(values)
            return method, path, None, (offset, limit)
        return method, path, None if method == "GET" else values, None


def public_data(resource, data):
    if resource == "briefing" and data is None:
        return None
    if not isinstance(data, dict):
        raise Unavailable()
    fields = BRIEFING_OUTPUT if resource == "briefing" else ENTRY_OUTPUT
    return {key: value for key, value in data.items() if key in fields}


def success(job, status, data, pagination=None, *, reconciled=False):
    resource = OPERATIONS[job.operation][0]
    if pagination is None:
        projected = public_data(resource, data)
    else:
        if not isinstance(data, list):
            raise Unavailable()
        offset, limit = pagination
        items = []
        for value in data[offset:offset + limit]:
            item = public_data(resource, value)
            item.pop("description", None)
            if len(encode([*items, item])) > 24 * 1024:
                break
            items.append(item)
        next_offset = offset + len(items)
        projected = {"items": items, "next_offset": next_offset if next_offset < len(data) and next_offset <= 10000 else None}
    result = {"http_status": status, "data": projected}
    if reconciled:
        result["reconciled"] = True
    return "succeeded", result


def failure(status, code, metadata=None):
    result = {"http_status": status, "error": code}
    if metadata and status == 409:
        version = metadata.get("ETag")
        link = metadata.get("Link")
        if isinstance(version, str) and re.fullmatch(r'"[\dT:.+\-Z]{15,40}"', version):
            result["current_updated_at"] = version.strip('"')
        match = re.fullmatch(r'</api/v1/(?:tasks|deadlines)/(\d+)>; rel="latest-version"', link or "")
        if match and len(match[1]) <= 16:
            result["resource_id"] = int(match[1])
    return "failed", result


def same_requested_fields(record, intended):
    if not isinstance(record, dict):
        return False
    for key, desired in intended.items():
        if key == "expected_updated_at":
            continue
        actual = record.get(key)
        if isinstance(desired, str) and key in {"title", "source", "external_ref"}:
            desired = desired.strip()
        if key == "lines" and isinstance(desired, list) and all(isinstance(line, str) for line in desired):
            desired = [line.strip() for line in desired]
        if key == "due_time" and isinstance(desired, str) and isinstance(actual, str):
            try:
                if local_time.fromisoformat(desired) == local_time.fromisoformat(actual):
                    continue
            except ValueError:
                pass
        if actual != desired:
            return False
    return True


class Journal:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous = FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS executions (
            job_id TEXT PRIMARY KEY, outcome TEXT, touched INTEGER NOT NULL)""")

    def lookup(self, identifier):
        row = self.db.execute("SELECT outcome FROM executions WHERE job_id = ?", (identifier,)).fetchone()
        return (False, None) if row is None else (True, json.loads(row[0]) if row[0] is not None else None)

    def start(self, identifier):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO executions VALUES (?, NULL, ?)", (identifier, int(time.time())))

    def save(self, identifier, outcome):
        with self.db:
            self.db.execute("""INSERT INTO executions VALUES (?, ?, ?)
                ON CONFLICT (job_id) DO UPDATE SET outcome = excluded.outcome, touched = excluded.touched""",
                            (identifier, encode(outcome).decode(), int(time.time())))

    def forget(self, identifier):
        with self.db:
            self.db.execute("DELETE FROM executions WHERE job_id = ?", (identifier,))

    def prune(self):
        with self.db:
            self.db.execute("DELETE FROM executions WHERE touched < ?", (int(time.time()) - 48 * 3600,))


class Poller:
    def __init__(self, config, journal):
        self.relay = Http(config.relay_url, config.poller_token)
        self.dashboard = Http(config.dashboard_url, config.dashboard_token)
        self.journal = journal

    def reconcile(self, job, method, address, body):
        if method == "POST" and job.operation.startswith("create_"):
            address += "?" + urlencode({key: body[key] for key in ("source", "external_ref")})
        try:
            status, result, _ = self.dashboard.call("GET", address)
            if status in (408, 429) or status >= 500:
                return "retry", None
            if status == 200 and isinstance(result, dict) and "data" in result:
                record = result["data"]
                if method == "POST" and job.operation.startswith("create_"):
                    record = record[0] if isinstance(record, list) and len(record) == 1 else None
                if same_requested_fields(record, body):
                    return success(job, 200, record, reconciled=True)
        except Unavailable:
            return "retry", None
        return failure(409, "outcome_unknown")

    def execute(self, job):
        previously_started, saved = self.journal.lookup(job.job_id)
        if saved is not None:
            return saved
        try:
            method, address, body, pagination = job.request()
        except ValueError:
            return failure(422, "invalid_local_request")
        write = job.operation not in READS
        if write and previously_started:
            return self.reconcile(job, method, address, body)
        if write:
            self.journal.start(job.job_id)
        try:
            status, result, metadata = self.dashboard.call(method, address, body)
            if status in (200, 201) and isinstance(result, dict) and "data" in result:
                return success(job, status, result["data"], pagination)
            if status == 429:
                if write:
                    self.journal.forget(job.job_id)
                return "retry", None
            if 400 <= status < 500 and status != 408:
                return failure(status, "dashboard_conflict" if status == 409 else "dashboard_rejected", metadata)
            if not write:
                return "retry", None
        except Unavailable as error:
            if not write or error.not_sent:
                if write:
                    self.journal.forget(job.job_id)
                return "retry", None
        return self.reconcile(job, method, address, body)

    def tick(self):
        self.journal.prune()
        status, body, _ = self.relay.call("POST", "/internal/v1/claim", limit=32 * 1024)
        if status == 204:
            return
        if status != 200:
            LOG.warning("Relay claim rejected with status %s", status)
            return
        job = Job.parse(body)
        if job.lease_until <= int(time.time()) + 2:
            return
        kind, result = self.execute(job)
        payload = {"lease": job.lease, "kind": kind}
        if result is not None:
            self.journal.save(job.job_id, (kind, result))
            payload["result"] = result
        status, _, _ = self.relay.call("POST", f"/internal/v1/jobs/{job.job_id}/result", payload, limit=4096)
        if status not in (204, 409):
            LOG.warning("Relay result delivery returned status %s; local journal retained", status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--local-test", action="store_true", help="Permit a loopback HTTP relay for local tests")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    os.umask(0o077)
    try:
        config = Config.load(options.config, local_test=options.local_test)
    except (OSError, ValueError, TypeError):
        parser.error("Invalid or non-private poller configuration")

    stop = Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    with (config.state_dir / "poller.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("Another poller is using this state directory")
        journal = Journal(config.state_dir / "executions.sqlite3")
        with closing(journal.db):
            poller = Poller(config, journal)
            while not stop.is_set():
                started = time.monotonic()
                try:
                    poller.tick()
                except (Unavailable, ValueError):
                    LOG.warning("Relay unavailable or sent an invalid envelope; will retry")
                    if options.once:
                        raise SystemExit(1)
                if options.once:
                    return
                stop.wait(max(0, INTERVAL - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
