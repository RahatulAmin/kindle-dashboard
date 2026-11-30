"""Exercise workerd/D1 and the real dashboard API against a read-only staging snapshot."""

import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx2

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "integration/muse")]

from app.api_tokens import create_token
from app.db.database import Database
from poller import Config, Job, Journal, OPERATIONS, Poller


def expect(response, status):
    assert response.status_code == status, (response.request.method, response.request.url.path, response.status_code)
    return response.json() if status != 204 else None


@contextmanager
def process(command, *, env, logfile, pipes=False):
    with logfile.open("w+") as log:
        p = subprocess.Popen(command, cwd=ROOT, env=env, text=True, stderr=log,
                             stdin=subprocess.PIPE if pipes else None, stdout=subprocess.PIPE if pipes else log)
        try:
            yield p
        finally:
            if p.stdin:
                p.stdin.close()
            if p.poll() is None:
                try:
                    p.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    p.terminate()
                    p.wait(timeout=10)
            if p.stdout:
                p.stdout.close()


def wait_health(client):
    end = monotonic() + 20
    while monotonic() < end:
        try:
            if client.get("/api/v1/health").status_code == 200:
                return
        except httpx2.TransportError:
            pass
        sleep(.15)
    raise AssertionError("Isolated dashboard did not start")


def reserve_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_flow(relay, dashboard, poller, journal, control, muse, poll):
    def submit(op, value=None, key=None, status=202):
        return expect(relay.post("/v1/jobs", headers={**muse, "Idempotency-Key": key or token_urlsafe(16)},
                                 json={"operation": op, "input": value if value is not None else {}}), status)

    def get(identifier, status=200):
        return expect(relay.get(f"/v1/jobs/{identifier}", headers=muse), status)

    def run(op, value=None, success=True):
        identifier = submit(op, value)["job_id"]
        poller.tick()
        job = get(identifier)
        assert job["status"] == ("succeeded" if success else "failed"), job["status"]
        return job["result"]

    contract = expect(relay.get("/openapi.json"), 200)
    assert set(contract["components"]["schemas"]) - {"Job", "Result", "Error"} == set(OPERATIONS)
    expect(relay.post("/v1/jobs", json={}), 401)
    expect(relay.post("/v1/jobs", headers=poll, json={}), 401)
    expect(relay.post("/internal/v1/claim", headers=muse), 401)
    expect(relay.post("/internal/v1/claim"), 401)
    expect(relay.delete("/v1/jobs", headers=muse), 404)
    submit("delete_task", {"id": 1}, status=422)
    submit("list_tasks", {"url": "http://127.0.0.1:8765"}, status=422)
    submit("update_task", {"id": "1/../../settings", "title": "Invalid"}, status=422)
    submit("create_deadline", {"title": "Invalid", "due_date": "2030-02-31"}, status=422)
    submit("create_task", {"title": "Incomplete pair", "source": "test"}, status=422)
    submit("publish_briefing", {"title": "Too large", "lines": ["x"] * 7}, status=422)
    expect(relay.post("/v1/jobs", headers={**muse, "Idempotency-Key": token_urlsafe(16)},
                      json={"operation": "create_task", "input": {"description": "x" * 17000}}), 413)

    key = token_urlsafe(16)
    pair = {"source": "relay-staging-test", "external_ref": token_urlsafe(16)}
    title = {"title": "Staging relay task", **pair}
    waiting = submit("create_task", title, key)
    identifier = waiting["job_id"]
    assert get(identifier)["status"] == "queued"  # NAS has not polled yet.
    assert submit("create_task", dict(reversed(list(title.items()))), key, status=200)["job_id"] == identifier
    submit("create_task", {**title, "title": "Conflicting intent"}, key, status=409)
    poller.tick()
    created = get(identifier)["result"]["data"]
    assert created["kindle_visible"] is False
    assert control("inspect", identifier) == {"state": "succeeded", "payload_cleared": 1, "result_cleared": 0}
    expect(relay.get(f"/v1/jobs/{identifier}", headers=poll), 401)
    updated = run("create_task", {**pair, "title": "Staging task upserted"})["data"]
    assert updated["id"] == created["id"] and updated["created_at"] == created["created_at"]
    stale = run("complete_task", {"id": created["id"], "expected_updated_at": created["updated_at"]}, False)
    assert stale["http_status"] == 409 and stale["error"] == "dashboard_conflict"
    assert stale["current_updated_at"] == updated["updated_at"] and stale["resource_id"] == updated["id"]
    complete = run("complete_task", {"id": updated["id"], "expected_updated_at": updated["updated_at"]})["data"]
    assert complete["completed"] is True
    reopen = run("reopen_task", {"id": complete["id"], "expected_updated_at": complete["updated_at"]})["data"]
    assert reopen["completed"] is False
    task = run("update_task", {"id": reopen["id"], "expected_updated_at": reopen["updated_at"],
                               "description": "Preserved in the dashboard"})["data"]
    listed = run("list_tasks", {**pair, "completed": False})["data"]
    assert listed["items"][0]["id"] == task["id"] and "description" not in listed["items"][0]
    assert listed["next_offset"] is None

    control("reset-rate", "")  # Rehearsal jobs run rapidly instead of at the 30-second cadence.

    # A refused connection cannot have sent the write. It remains retryable.
    deadline_job = submit("create_deadline", {"title": "Offline recovery", "due_date": "2030-04-04"})["job_id"]
    original_dashboard = poller.dashboard
    poller.dashboard = type(original_dashboard)(f"http://127.0.0.1:{reserve_port()}", original_dashboard.token)
    poller.tick()
    poller.dashboard = original_dashboard
    assert get(deadline_job)["status"] == "queued"
    assert journal.lookup(deadline_job) == (False, None)
    control("release", deadline_job)
    poller.tick()
    deadline = get(deadline_job)["result"]["data"]
    assert deadline["external_ref"] == f"relay:{deadline_job}"
    deadline = run("update_deadline", {"id": deadline["id"], "expected_updated_at": deadline["updated_at"],
                                       "archived": True})["data"]
    assert deadline["archived"] is True
    assert run("list_deadlines", {"external_ref": deadline["external_ref"]})["data"]["items"][0]["id"] == deadline["id"]

    # Simulate a crash after writing the briefing but before saving the result.
    briefing = {"title": "Bridge verification", "lines": ["Staging only"]}
    briefing_job = submit("publish_briefing", briefing)["job_id"]
    leased = Job.parse(expect(relay.post("/internal/v1/claim", headers=poll), 200))
    assert leased.job_id == briefing_job
    journal.start(briefing_job)
    written = expect(dashboard.post("/api/v1/briefing", json=briefing), 200)["data"]
    control("release", briefing_job)
    poller.tick()
    reconciled = get(briefing_job)["result"]
    assert reconciled["reconciled"] and reconciled["data"] == written
    assert run("read_briefing")["data"] == written
    assert run("publish_briefing", {"title": "Bridge verified", "lines": []})["data"]["title"] == "Bridge verified"

    control("reset-rate", "")

    # A saved result is delivered again without a second write if acknowledgement was lost.
    uncertain = submit("create_task", {"title": "Lost acknowledgement"})["job_id"]
    lease = Job.parse(expect(relay.post("/internal/v1/claim", headers=poll), 200))
    assert lease.job_id == uncertain
    saved = poller.execute(lease)
    journal.save(uncertain, saved)
    control("release", uncertain)
    poller.tick()
    assert get(uncertain)["result"] == saved[1]
    expect(relay.post(f"/internal/v1/jobs/{uncertain}/result", headers=poll,
                      json={"lease": lease.lease, "kind": "succeeded", "result": saved[1]}), 409)
    expect(dashboard.delete(f"/api/v1/tasks/{created['id']}"), 403)
    expect(dashboard.get("/api/v1/settings"), 401)

    control("expire-result", identifier)
    get(identifier, 410)
    assert submit("create_task", title, key, status=410)["job_id"] == identifier
    expired = submit("list_tasks")["job_id"]
    control("expire-queued", expired)
    get(expired, 410)
    expect(relay.post("/internal/v1/claim", headers=poll), 204)
    control("cleanup", "")
    for item in (identifier, expired):
        assert control("inspect", item) == {"state": "expired", "payload_cleared": 1, "result_cleared": 1}
    control("reset-rate", "")
    for _ in range(20):
        expect(relay.post("/internal/v1/claim", headers=poll), 204)
    response = relay.post("/internal/v1/claim", headers=poll)
    assert expect(response, 429)["error"] == "rate_limited" and 1 <= int(response.headers["Retry-After"]) <= 60
    get(uncertain)  # Muse and poller quotas are independent.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging-db", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    args.work_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.umask(0o077)
    with TemporaryDirectory(prefix="muse-e2e-", dir=args.work_dir) as tmp:
        root = Path(tmp)
        release = root / "staging.sqlite3"
        with closing(sqlite3.connect(args.staging_db.resolve().as_uri() + "?mode=ro", uri=True)) as source, closing(
            sqlite3.connect(release)
        ) as copy:
            source.backup(copy)
            assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        database = Database(release)
        database.migrate()
        with database.sessions() as db:
            _, dashboard_key = create_token(db, "isolated bridge staging test",
                ["tasks:read", "tasks:write", "deadlines:read", "deadlines:write", "briefing:read", "briefing:write"])
        database.close()

        muse_key, poller_key = token_urlsafe(32), token_urlsafe(32)
        port = reserve_port()
        app_url = f"http://127.0.0.1:{port}"
        env = {**os.environ, "TMPDIR": str(root), "WRANGLER_SEND_METRICS": "false",
               "TEST_MUSE_HASH": sha256(muse_key.encode()).hexdigest(),
               "TEST_POLLER_HASH": sha256(poller_key.encode()).hexdigest()}
        app_env = {**env, "PYTHONPATH": str(ROOT / "backend"), "APP_HOST": "127.0.0.1", "APP_PORT": str(port),
                   "DATABASE_PATH": str(release), "PERSISTENT_DATA_DIR": str(root), "LOG_DESTINATION": "stdout"}
        worker = ROOT / "integration/muse/worker/staging_runtime.mjs"
        with process([sys.executable, "-m", "app"], env=app_env, logfile=root / "app.log"), process(
            ["node", str(worker)], env=env, logfile=root / "worker.log", pipes=True,
        ) as runtime:
            line = runtime.stdout.readline()
            if not line:
                raise AssertionError("Local Worker failed to start: " + (root / "worker.log").read_text()[-2000:])
            relay_url = json.loads(line)["url"]
            def control(action, identifier):
                runtime.stdin.write(json.dumps({"action": action, "id": identifier}) + "\n")
                runtime.stdin.flush()
                return json.loads(runtime.stdout.readline())

            journal = Journal(root / "journal.sqlite3")
            configuration = Config(relay_url, app_url, poller_key, dashboard_key, root)
            with closing(journal.db), httpx2.Client(base_url=relay_url, timeout=10, trust_env=False) as relay, httpx2.Client(
                base_url=app_url, timeout=10, trust_env=False, headers={"Authorization": f"Bearer {dashboard_key}"},
            ) as dashboard:
                wait_health(dashboard)
                test_flow(relay, dashboard, Poller(configuration, journal), journal, control,
                          {"Authorization": f"Bearer {muse_key}"}, {"Authorization": f"Bearer {poller_key}"})
        print("workerd/D1 and isolated staging dashboard passed unauthorized access, idempotency, offline recovery,")
        print("stale versions, task/deadline sync, briefing, crash reconciliation, lost acknowledgements and expiry.")


if __name__ == "__main__":
    main()
