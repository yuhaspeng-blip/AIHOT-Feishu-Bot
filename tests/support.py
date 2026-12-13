"""Test utilities. No live webhook or production configuration is used."""
import contextlib
from datetime import datetime
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "aihot-feishu-bot"
SKILL = PLUGIN / "skills" / "aihot-feishu-bot"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import brief
import private_store

STAMP = datetime(2026, 4, 7, 8, 7, tzinfo=brief.BEIJING)
FAKE = dict(hook="https://open.feishu.cn/open-apis/bot/v2/hook/" + "z" * 32,
            secret="example-secret", keyword="晨报")


def ranking():
    return {"items": [dict(rank=i, title=f"热点 {i}", latestAt="2026-04-06T23:37:00.000Z",
                           links=dict(aihot=f"https://aihot.news/items/{i}", story=f"https://aihot.news/story/{i}"),
                           sourceCount=i+2) for i in (4, 3, 1, 2)]}


def reply(data, headers=None):
    raw = brief.encode(data)
    out = io.BytesIO(gzip.compress(raw))
    out.headers = {"Content-Encoding": "gzip", "ETag": '"v1"', **(headers or {})}
    return out


def simulate_contender():
    """Synchronize independent CLI processes while replacing all network operations."""
    import morning
    home = Path(os.environ["AIHOT_HOME"])
    os.environ["FEISHU_CONFIG"] = json.dumps(FAKE)

    def fake_post(hook, body):
        with (home / "attempts").open("ab") as stream:
            stream.write(b"x")
        time.sleep(0.2)
        return "accepted", 0

    with patch("urllib.request.build_opener", side_effect=AssertionError("offline only")), \
            patch("ledger.fetch", return_value=brief.top_three(ranking())), \
            patch("ledger.now", return_value=STAMP), patch("ledger.send_once", side_effect=fake_post):
        (home / f"ready-{os.getpid()}").touch()
        deadline = time.monotonic() + 25
        while not (home / "go").exists():
            if time.monotonic() >= deadline:
                raise TimeoutError
            time.sleep(0.01)
        raise SystemExit(morning.run(["send", "--confirm-send"]))


class SafeCase(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.stack = stack
        self.area = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=Path.cwd()))).resolve()
        self.home = self.area / "测试 目录"
        self.home.mkdir(mode=0o700)
        keep = {k: v for k, v in os.environ.items()
                if k not in private_store.ENV_KEYS and not k.startswith(("GITHUB_", "AIHOT_"))}
        stack.enter_context(patch.dict(os.environ, dict(keep, AIHOT_HOME=str(self.home)), clear=True))
        self.out = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.err = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.op = stack.enter_context(patch("urllib.request.build_opener")).return_value.open
        self.op.side_effect = AssertionError("Unexpected HTTP operation")
        self.tick = stack.enter_context(patch("network.time.time", return_value=STAMP.timestamp()))
        self.now = stack.enter_context(patch("ledger.now", return_value=STAMP))
        self.app_now = stack.enter_context(patch("morning.now", return_value=STAMP))

    def inject(self):
        os.environ["FEISHU_CONFIG"] = json.dumps(FAKE)

    def safe_output(self):
        output = self.out.getvalue() + self.err.getvalue()
        for key in ("hook", "secret"):
            self.assertNotIn(FAKE[key], output)
        for file in self.home.rglob("*"):
            if file.is_file():
                for key in ("hook", "secret"):
                    self.assertNotIn(FAKE[key].encode(), file.read_bytes())
