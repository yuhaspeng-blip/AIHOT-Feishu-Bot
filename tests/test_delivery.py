from datetime import timedelta
import io
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
from urllib.error import HTTPError

from support import SafeCase, STAMP, FAKE, ranking, reply
import brief
import feishu
import ledger
import morning
import network
import private_store

SEND = ["send", "--confirm-send"]
DAILY = ["daily", "--start", "2026-04-07", "--confirm-send"]
RETRY = ["retry-rejected", "--confirm-send"]


class Delivery(SafeCase):
    def setUp(self):
        super().setUp()
        self.inject()

    def test_success_one_post_and_one_get(self):
        self.op.side_effect = [reply(ranking()), reply({"StatusCode": "0"})]
        self.assertEqual(morning.run(DAILY), 0)
        self.assertEqual(morning.run(SEND), 0)
        self.assertEqual(morning.run(RETRY), 4)
        self.assertEqual(self.op.call_count, 2)
        get, post = (c.args[0] for c in self.op.call_args_list)
        self.assertEqual(get.full_url, brief.API)
        self.assertEqual(get.get_header("Accept-encoding"), "gzip")
        self.assertEqual(get.get_header("User-agent"), network.CLIENT)
        self.assertEqual(post.full_url, FAKE["hook"])
        self.assertEqual(post.get_method(), "POST")
        self.assertNotIn(FAKE["secret"].encode(), post.data)
        self.assertEqual(ledger.Local(self.home).data["runs"][0]["status"], "accepted")
        self.safe_output()

    def test_early_start_or_time_and_custom_time(self):
        self.assertEqual(morning.run(["daily", "--start", "2026-04-08", "--confirm-send"]), 0)
        self.assertEqual(morning.run(DAILY + ["--at", "08:08"]), 0)
        self.op.assert_not_called()
        self.now.return_value = STAMP.replace(hour=7, minute=50)
        self.op.side_effect = [reply(ranking()), reply({"code": 0})]
        self.assertEqual(morning.run(DAILY + ["--at", "07:50"]), 0)
        self.assertEqual(self.op.call_count, 2)

    def test_rejected_needs_intentional_retry(self):
        self.op.side_effect = [reply(ranking()), reply({"code": 19021, "msg": FAKE["secret"]}), reply({"code": 0})]
        self.assertEqual(morning.run(SEND), 5)
        self.assertIn("19021", self.out.getvalue())
        self.assertEqual(morning.run(DAILY), 5)
        self.assertEqual(morning.run(SEND), 5)
        self.assertEqual(self.op.call_count, 2)
        self.assertEqual(morning.run(RETRY), 0)
        self.assertEqual(morning.run(RETRY), 4)
        self.assertEqual(self.op.call_count, 3)
        self.safe_output()

    def test_crash_after_claim(self):
        self.op.side_effect = [reply(ranking())]
        with patch("ledger.send_once", side_effect=KeyboardInterrupt):
            self.assertEqual(morning.run(SEND), 130)
        self.assertEqual(morning.run(DAILY), 4)
        self.assertIn("pending", (self.home / "delivery.json").read_text("utf-8"))
        self.assertEqual(self.op.call_count, 1)
        self.safe_output()

    def test_unclear_response_never_retry(self):
        self.op.side_effect = [reply(ranking()), TimeoutError(FAKE["hook"])]
        self.assertEqual(morning.run(SEND), 4)
        for args in (SEND, DAILY, RETRY):
            self.assertEqual(morning.run(args), 4)
        self.assertEqual(self.op.call_count, 2)
        self.assertEqual(ledger.Local(self.home).data["runs"][0]["status"], "unknown")
        self.safe_output()

    def test_unknown_codes(self):
        for response in ({"code": False}, {}, [], {"code": None}, {"code": "0 ", "StatusCode": 0},
                         {"code": 0, "StatusCode": 3}, {"StatusCode": 0.0}, {"code": "no"}):
            self.op.side_effect = [reply(response)]
            self.assertEqual(feishu.send_once(FAKE["hook"], b"{}"), ("unknown", None))

    def test_disk_failure_stops_attempt(self):
        self.op.side_effect = [reply(ranking())]
        with patch.object(ledger.Local, "save", side_effect=OSError(FAKE["hook"])):
            self.assertEqual(morning.run(SEND), 1)
        self.assertEqual(self.op.call_count, 1)
        self.safe_output()

    def test_failure_after_send_stays_pending(self):
        self.op.side_effect = [reply(ranking()), reply({"code": 0})]
        calls = 0

        def write(path, contents):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("disk full")
            private_store.atomic(path, contents)

        with patch("ledger.atomic", side_effect=write):
            self.assertEqual(morning.run(SEND), 4)
        self.assertEqual(morning.run(SEND), 4)
        self.assertEqual(self.op.call_count, 2)

    def test_midnight_boundary(self):
        self.op.side_effect = [reply(ranking())]
        self.now.side_effect = [STAMP, STAMP + timedelta(days=1)]
        self.assertEqual(morning.run(SEND), 3)
        self.assertFalse((self.home / "delivery.json").exists())
        self.assertEqual(self.op.call_count, 1)

    def test_corrupt_state_stops_before_network(self):
        for data in (b'{', b'null', b'{}', b'{"schema":1,"retry_at":0,"runs":[{}]}'):
            (self.home / "delivery.json").write_bytes(data)
            self.assertEqual(morning.run(SEND), 4)
        self.op.assert_not_called()

    def test_keep_seven_days(self):
        for n in range(10):
            self.now.return_value = STAMP + timedelta(days=n)
            self.tick.return_value = self.now.return_value.timestamp()
            self.op.side_effect = [reply(ranking()), reply({"code": 0})]
            self.assertEqual(morning.run(SEND), 0)
        rows = ledger.Local(self.home).data["runs"]
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[-1]["day"], "2026-04-10")
        self.now.return_value = STAMP
        self.assertEqual(morning.run(SEND), 4)
        self.safe_output()

    def test_watch_exits_on_interrupt(self):
        self.op.side_effect = [reply(ranking()), reply({"code": 0})]
        with patch("morning.time.sleep", side_effect=[None, None, KeyboardInterrupt]):
            self.assertEqual(morning.run(["watch", *DAILY[1:]]), 130)
        self.assertEqual(self.op.call_count, 2)

    def test_six_simultaneous_processes(self):
        cmd = [sys.executable, "-B", "-X", "utf8", "-c",
               "from support import simulate_contender; simulate_contender()"]
        children = []
        try:
            for _ in range(6):
                children.append(subprocess.Popen(cmd, cwd=Path(__file__).parent,
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE))
            deadline = time.monotonic() + 20
            while len(list(self.home.glob("ready-*"))) < len(children):
                if time.monotonic() > deadline or any(p.poll() is not None for p in children):
                    self.fail("Failed to start all six test processes")
                time.sleep(0.02)
            (self.home / "go").touch()
            for process in children:
                _, stderr = process.communicate(timeout=20)
                self.assertIn(process.returncode, (0, 6), stderr.decode(errors="replace"))
        finally:
            for process in children:
                if process.poll() is None:
                    process.kill()
                process.communicate()
        self.assertEqual((self.home / "attempts").read_bytes(), b"x")
        self.assertEqual(ledger.Local(self.home).data["runs"][0]["status"], "accepted")
        self.assertEqual(morning.run(SEND), 0)
        self.op.assert_not_called()
        self.safe_output()


class Fetch(SafeCase):
    def test_gzip_etag_ttl_and_cache(self):
        self.op.side_effect = [reply(ranking(), {"Cache-Control": "public, max-age=0, s-maxage=120"}),
                               HTTPError(brief.API, 304, "same", {}, None)]
        with patch("private_store.dpapi") as decrypt:
            self.assertEqual(morning.run(["preview", "--html"]), 0)
            self.tick.return_value += 115
            self.assertEqual(morning.run(["preview"]), 0)
            self.assertEqual(self.op.call_count, 1)
            self.tick.return_value += 10
            self.assertEqual(morning.run(["preview"]), 0)
            self.assertEqual(self.op.call_args.args[0].get_header("If-none-match"), '"v1"')
            self.assertEqual(self.op.call_count, 2)
            decrypt.assert_not_called()
        self.assertIn("热点 1", (self.home / "report.html").read_text("utf-8"))

    def test_cache_expires_without_fallback(self):
        self.op.side_effect = [reply(ranking()), OSError("offline")]
        self.assertEqual(morning.run(["preview"]), 0)
        self.tick.return_value += 61
        self.assertEqual(morning.run(["preview"]), 3)
        self.assertEqual(morning.run(["report"]), 0)
        self.assertNotIn("热点 1", (self.home / "report.html").read_text("utf-8"))

    def test_missing_ranks_do_not_poison_cache(self):
        self.op.side_effect = [reply({"items": []})]
        self.assertEqual(morning.run(["preview"]), 3)
        self.assertFalse((self.home / "ranking.json").exists())

    def test_rate_limit(self):
        self.op.side_effect = HTTPError(brief.API, 429, "limited", {"Retry-After": "3600"}, None)
        self.assertEqual(morning.run(["preview"]), 3)
        self.tick.return_value += 1800
        self.assertEqual(morning.run(["preview"]), 3)
        self.assertEqual(self.op.call_count, 1)
        now = int(STAMP.timestamp())
        self.assertEqual(network.retry_time({"Retry-After": "Tue, 07 Apr 2026 01:07:00 GMT"}, now), now + 3600)
        self.assertEqual(network.retry_time({"Retry-After": "bad"}, now), now + 60)

    def test_no_store(self):
        self.op.side_effect = [reply(ranking(), {"Cache-Control": "no-store"})]
        self.assertEqual(morning.run(["preview"]), 0)
        self.assertEqual(morning.run(["preview"]), 3)
        self.assertFalse((self.home / "ranking.json").exists())
        self.assertEqual(self.op.call_count, 1)

    def test_oversized_responses_and_redirects(self):
        large = io.BytesIO(b"a" * (network.LIMIT + 1))
        large.headers = {}
        self.op.side_effect = [large, reply({"text": "a" * (network.LIMIT + 1)})]
        for _ in range(2):
            with self.assertRaises(ValueError):
                network.open_json(None)
        self.assertIsNone(network.NoRedirect().redirect_request(None, None, 307, "", {}, "https://example.org"))
