import base64
import hashlib
import json
import os
from urllib.error import HTTPError
from unittest.mock import patch

from support import SafeCase, STAMP, FAKE, ranking, reply
import brief
import github_store
import ledger
import morning

BASE = "https://api.github.com/repos/owner/private-brief"
STATE = BASE + "/contents/.morning/ledger.json"
TOKEN = "offline-token-only"


class FakeGitHub:
    """Emulate version conflicts, read-only repos and no state branch over HTTPS mocks."""
    def __init__(self):
        self.value = brief.encode(ledger.empty())
        self.created = True
        self.private = True
        self.calls = []
        self.posts = 0
        self.denied = False
        self.fail_final = False
        self.rate_limited = False
        self.post_code = 0

    @property
    def sha(self):
        return hashlib.sha1(b"blob " + str(len(self.value)).encode() + b"\0" + self.value).hexdigest()

    def __call__(self, req, timeout):
        url = req.full_url
        auth = req.get_header("Authorization")
        self.calls.append((req.get_method(), url, auth))
        if url == brief.API:
            if self.rate_limited:
                raise HTTPError(url, 429, "rate", {"Retry-After": "7200"}, None)
            return reply(ranking())
        if url == FAKE["hook"]:
            self.posts += 1
            if json.loads(self.value)["runs"][0]["status"] != "pending":
                raise AssertionError("POST before remote claim")
            return reply({"code": self.post_code})
        if auth != "Bearer " + TOKEN or not url.startswith(BASE):
            raise AssertionError("Unexpected GitHub access")
        if url == BASE:
            return reply({"private": self.private, "default_branch": "main"})
        if url == BASE + "/git/refs":
            payload = json.loads(req.data)
            if self.created or payload != {"ref": "refs/heads/brief-state", "sha": "a"*40}:
                raise HTTPError(url, 422, "exists", {}, None)
            self.created = True
            return reply({"ref": "refs/heads/brief-state"})
        if url == STATE + "?ref=brief-state" and self.created:
            return reply({"sha": self.sha, "type": "file", "encoding": "base64",
                          "content": base64.encodebytes(self.value).decode("ascii")})
        if url == STATE and req.get_method() == "PUT":
            data = json.loads(req.data)
            if self.denied or (self.fail_final and self.posts):
                raise HTTPError(url, 403, "blocked", {}, None)
            if data["sha"] != self.sha or data["branch"] != "brief-state":
                raise HTTPError(url, 409, "conflict", {}, None)
            self.value = base64.b64decode(data["content"])
            return reply({"content": {"sha": self.sha}})
        raise HTTPError(url, 404, "not found", {}, None)


class Cloud(SafeCase):
    def setUp(self):
        super().setUp()
        self.inject()
        os.environ.update(GITHUB_ACTIONS="true", GITHUB_TOKEN=TOKEN, GITHUB_REPOSITORY="owner/private-brief",
                          GITHUB_REF="refs/heads/main", GITHUB_API_URL="https://api.github.com",
                          GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_SHA="a"*40,
                          GITHUB_STEP_SUMMARY=str(self.home / "summary.md"),
                          AIHOT_ENABLED="true", AIHOT_START="2026-04-07")
        self.api = FakeGitHub()
        self.op.side_effect = self.api

    def dispatch(self, mode):
        return morning.run(["github", mode, "--confirm-send"])

    def test_bootstrap_is_manual_and_never_resets(self):
        self.api.created = False
        self.assertEqual(self.dispatch("send"), 4)
        self.assertEqual(self.api.posts, 0)
        self.assertEqual(morning.run(["github", "init"]), 0)
        self.assertEqual(morning.run(["github", "init"]), 4)
        self.assertEqual(morning.run(["github", "status"]), 0)
        self.assertEqual(morning.run(["github", "check"]), 0)
        self.assertEqual(self.api.posts, 0)
        self.assertEqual(json.loads(self.api.value), ledger.empty())

    def test_daily_and_fallback_across_clean_runners(self):
        os.environ["GITHUB_EVENT_NAME"] = "schedule"
        self.assertEqual(self.dispatch("daily"), 0)
        self.assertEqual(self.api.posts, 1)
        self.assertEqual([m for m, url, _ in self.api.calls if url == STATE], ["PUT", "PUT"])
        os.environ["AIHOT_HOME"] = str(self.area / "runner2")
        self.assertEqual(self.dispatch("daily"), 0)
        self.assertEqual(self.api.posts, 1)
        for _, url, auth in self.api.calls:
            if url in (brief.API, FAKE["hook"]):
                self.assertIsNone(auth)
        state = json.loads(self.api.value)
        self.assertEqual(state["runs"][0]["status"], "accepted")
        self.assertEqual(set(state["runs"][0]), {"day", "status", "at", "code"})
        for v in (FAKE["hook"], FAKE["secret"], FAKE["keyword"], TOKEN, "热点 1"):
            self.assertNotIn(v, self.api.value.decode())
        self.assertNotIn(TOKEN, (self.home / "summary.md").read_text(encoding="utf-8"))
        self.safe_output()

    def test_stale_claim_cannot_send_twice(self):
        first = github_store.GitHub()
        second = github_store.GitHub()
        self.assertEqual(ledger.deliver(first, self.home, "send")[1], 0)
        with self.assertRaises(brief.Failure):
            ledger.deliver(second, self.home, "send")
        self.assertEqual(self.api.posts, 1)
        self.assertEqual(json.loads(self.api.value)["runs"][0]["status"], "accepted")

    def test_denied_write_prevents_send(self):
        self.api.denied = True
        self.assertEqual(self.dispatch("send"), 4)
        self.assertEqual(self.api.posts, 0)

    def test_cloud_probe_no_credentials_no_headlines(self):
        del os.environ["FEISHU_CONFIG"]
        self.assertEqual(morning.run(["github", "probe"]), 0)
        self.assertEqual(self.api.posts, 0)
        self.assertEqual(json.loads(self.api.value)["runs"], [])
        self.assertEqual(json.loads(self.api.value)["retry_at"], int(STAMP.timestamp()) + 60)
        self.assertNotIn("热点 1", self.out.getvalue())
        self.assertNotIn("热点 1", (self.home / "summary.md").read_text("utf-8"))
        self.assertNotIn("热点 1", self.api.value.decode())
        self.safe_output()

    def test_no_final_receipt_blocks_subsequent_send(self):
        self.api.fail_final = True
        self.assertEqual(self.dispatch("send"), 4)
        self.assertEqual(self.api.posts, 1)
        self.api.fail_final = False
        self.assertEqual(self.dispatch("send"), 4)
        self.assertEqual(self.api.posts, 1)
        self.assertEqual(json.loads(self.api.value)["runs"][0]["status"], "pending")

    def test_missing_confirmation_or_wrong_event(self):
        self.assertEqual(morning.run(["github", "send"]), 2)
        self.assertEqual(self.dispatch("daily"), 2)
        os.environ["GITHUB_EVENT_NAME"] = "schedule"
        for mode in ("init", "send", "check", "retry-rejected"):
            self.assertEqual(self.dispatch(mode), 2)
        os.environ["AIHOT_ENABLED"] = "false"
        self.assertEqual(self.dispatch("daily"), 2)
        self.assertFalse(self.api.calls)

    def test_wrong_branch_repo_or_api(self):
        for key, value in (("GITHUB_REPOSITORY", "owner/repo/.."), ("GITHUB_REF", "refs/heads/topic"),
                           ("GITHUB_ACTIONS", "false"), ("GITHUB_API_URL", "https://other.test")):
            with patch.dict(os.environ, {key: value}):
                self.assertEqual(self.dispatch("send"), 2)
        self.api.private = False
        self.assertEqual(self.dispatch("send"), 2)
        self.assertEqual(self.api.posts, 0)

    def test_remote_rate_limit_survives_new_runner(self):
        self.api.rate_limited = True
        self.assertEqual(self.dispatch("send"), 3)
        self.assertEqual(json.loads(self.api.value)["retry_at"], int(STAMP.timestamp()) + 7200)
        os.environ["AIHOT_HOME"] = str(self.area / "other")
        self.tick.return_value += 1200
        self.assertEqual(self.dispatch("send"), 3)
        self.assertEqual(sum(url == brief.API for _, url, _ in self.api.calls), 1)
        self.assertEqual(self.api.posts, 0)

    def test_malformed_data_does_not_clear_remote_cooldown(self):
        def invalid(req, timeout):
            if req.full_url == brief.API:
                return reply({"items": []}, {"Cache-Control": "s-maxage=175"})
            return self.api(req, timeout)
        self.op.side_effect = invalid
        self.assertEqual(self.dispatch("send"), 3)
        self.assertEqual(json.loads(self.api.value)["retry_at"], int(STAMP.timestamp()) + 175)
        self.assertEqual(json.loads(self.api.value)["runs"], [])
        self.assertEqual(self.api.posts, 0)

    def test_invalid_ledger_blocks_post(self):
        self.api.value = b'{"ok": 1}'
        self.assertEqual(self.dispatch("send"), 4)
        self.assertEqual(self.api.posts, 0)
