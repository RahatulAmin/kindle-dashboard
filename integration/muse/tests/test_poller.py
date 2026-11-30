import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from poller import Config, Job, Journal, Poller, Unavailable, url_base


class Connection:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = []

    def call(self, method, path, body=None):
        self.calls.append((method, path, body))
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


class PollerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.journal = Journal(self.path / "journal.sqlite3")
        self.addCleanup(self.journal.db.close)
        self.config = Config("http://127.0.0.1:8787", "http://127.0.0.1:8766",
                             token_urlsafe(32), token_urlsafe(32), self.path)
        self.poller = Poller(self.config, self.journal)

    def job(self, operation, values):
        return Job(str(uuid4()), str(uuid4()), int(time.time()) + 60, operation, values)

    def test_origin_allowlists(self):
        self.assertEqual(url_base("https://muse.house.workers.dev", relay=True), "https://muse.house.workers.dev")
        for origin in ("http://muse.house.workers.dev", "https://workers.dev", "https://muse.house.workers.dev.evil.test",
                       "https://user@muse.house.workers.dev", "https://muse.house.workers.dev/other", "http://127.0.0.1:8787"):
            with self.assertRaises(ValueError):
                url_base(origin, relay=True)
        for origin in ("http://8.8.8.8:8765", "http://172.32.0.1:8765", "http://localhost:8766"):
            with self.assertRaises(ValueError):
                url_base(origin, relay=False)
        self.assertEqual(url_base("http://127.0.0.1:8787", relay=True, local_test=True), "http://127.0.0.1:8787")

    def test_config_permissions_and_separate_tokens(self):
        config = self.path / "config.json"
        values = dict(self.config.__dict__, state_dir=str(self.path))
        config.write_text(json.dumps(values))
        config.chmod(0o644)
        with self.assertRaises(ValueError):
            Config.load(config, local_test=True)
        config.chmod(0o600)
        self.assertEqual(Config.load(config, local_test=True), self.config)
        config.write_text(json.dumps(dict(values, poller_token=values["dashboard_token"])))
        with self.assertRaises(ValueError):
            Config.load(config, local_test=True)

    def test_private_origin_and_fixed_non_delete_paths(self):
        for body in ({"id": "../1", "expected_updated_at": "x"},
                     {"id": 1, "expected_updated_at": "x", "url": "http://127.0.0.1:8765"}):
            with self.assertRaises(ValueError):
                self.job("update_task", body).request()
        self.assertEqual(self.job("list_tasks", {"source": "a&b"}).request()[1], "/api/v1/tasks?source=a%26b")

    def test_uncertain_newer_briefing_is_never_overwritten(self):
        job = self.job("publish_briefing", {"title": "Old request", "lines": []})
        self.journal.start(job.job_id)
        remote = Connection((200, {"data": {"title": "Newer briefing", "lines": []}}, {}))
        self.poller.dashboard = remote
        self.assertEqual(self.poller.execute(job), ("failed", {"http_status": 409, "error": "outcome_unknown"}))
        self.assertEqual(remote.calls, [("GET", "/api/v1/briefing", None)])

    def test_transport_error_reconciles_without_resending_write(self):
        job = self.job("publish_briefing", {"title": "Sent", "lines": ["Example"]})
        remote = Connection(Unavailable(), (200, {"data": {"title": "Sent", "lines": ["Example"]}}, {}))
        self.poller.dashboard = remote
        kind, result = self.poller.execute(job)
        self.assertEqual(kind, "succeeded")
        self.assertTrue(result["reconciled"])
        self.assertEqual([call[0] for call in remote.calls], ["POST", "GET"])

    def test_definitely_unsent_write_can_be_retried(self):
        job = self.job("create_task", {"title": "Safe retry"})
        self.poller.dashboard = Connection(Unavailable(not_sent=True))
        self.assertEqual(self.poller.execute(job), ("retry", None))
        self.assertEqual(self.journal.lookup(job.job_id), (False, None))

    def test_saved_result_survives_restart(self):
        job = self.job("read_briefing", {})
        cached = ("succeeded", {"http_status": 200, "data": None})
        self.journal.save(job.job_id, cached)
        restarted = Journal(self.path / "journal.sqlite3")
        try:
            poller = Poller(self.config, restarted)
            poller.dashboard = Connection()
            self.assertEqual(poller.execute(job), list(cached))
        finally:
            restarted.db.close()


if __name__ == "__main__":
    unittest.main()
