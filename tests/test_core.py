from datetime import timedelta
import json
import os
from unittest.mock import patch

from support import SafeCase, STAMP, FAKE, ranking
import brief
import feishu
import morning
import private_store
import report


class Core(SafeCase):
    def test_signature_vector_and_message(self):
        items = brief.top_three(ranking())
        self.assertEqual([x["rank"] for x in items], [1, 2, 3])
        post = brief.rich_post(items, STAMP, "晨报")
        body = feishu.signed_body(post, FAKE["secret"], 1700000000)
        data = json.loads(body)
        self.assertEqual(data["sign"], "Gs3YRutIJpVN2FvEXKXHU6bEj2pVdSriQ0niig9EbUk=")
        self.assertEqual(data["timestamp"], "1700000000")
        self.assertEqual(data["msg_type"], "post")
        rich = data["content"]["post"]["zh_cn"]
        self.assertEqual(len(rich["content"]), 7)
        self.assertIn("晨报", rich["title"])
        self.assertEqual([r[1]["text"] for r in rich["content"][:-1:2]], ["热点 1", "热点 2", "热点 3"])
        self.assertEqual(rich["content"][1][1]["href"], "https://aihot.news/story/1")
        self.assertIn("04-07 07:37", rich["content"][1][0]["text"])
        self.assertNotIn(FAKE["secret"].encode(), body)
        self.assertLess(len(body), 20000)
        with self.assertRaises(brief.Failure):
            feishu.signed_body({"x": "超" * 10000}, FAKE["secret"], STAMP.timestamp())

    def test_malformed_ranking(self):
        for bad in (None, {}, {"items": []}, {"items": ranking()["items"][:-1]},
                    {"items": ranking()["items"] * 2}, {"items": [None]}):
            with self.subTest(bad=bad), self.assertRaises(brief.Failure):
                brief.top_three(bad)
        for key, value in (("rank", True), ("rank", "1"), ("title", " \t"), ("title", None),
                           ("latestAt", "2026-04-07"), ("latestAt", 0), ("sourceCount", False),
                           ("sourceCount", -1), ("links", {"aihot": "https://aihot.news.fake.test/items/x"}),
                           ("links", {"aihot": "https://aihot.news/items/x?query=bad"})):
            data = ranking()
            data["items"][1][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(brief.Failure):
                brief.top_three(data)

    def test_optional_story_and_duplicates(self):
        data = ranking()
        data["items"][2]["links"]["story"] = "javascript:alert(1)"
        data["items"][3]["title"] = "热点 1"
        items = brief.top_three(data)
        self.assertIsNone(items[0]["story"])
        self.assertEqual(items[0]["title"], items[1]["title"])

    def test_unsafe_input_stays_text(self):
        data = ranking()
        data["items"][2]["title"] = '<script>alert(1)</script>\n新标题\x1b\u202e'
        items = brief.top_three(data)
        html = report.render(items, [], STAMP)
        self.assertNotIn("<script>", html)
        self.assertNotIn("\x1b", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("default-src 'none'", html)
        self.assertIn("https://aihot.news/items/1", html)

    def test_restricted_hook_and_keyword(self):
        for hook in (FAKE["hook"].replace("https:", "http:"), FAKE["hook"] + "?a", FAKE["hook"] + "\n",
                     FAKE["hook"].replace(".cn/", ".cn.attacker.test/"), "https://localhost/hook", None):
            with self.assertRaises(brief.Failure):
                feishu.normalize_config(dict(FAKE, hook=hook))
        for key in (FAKE["hook"], FAKE["secret"], "prefix " + FAKE["secret"], "z"*32, "word\n", "a"*41):
            with self.assertRaises(brief.Failure):
                feishu.normalize_config(dict(FAKE, keyword=key))
        for secret in ("short", "with spaces", None, FAKE["hook"]):
            with self.assertRaises(brief.Failure):
                feishu.normalize_config(dict(FAKE, secret=secret))

    def test_sources_and_conflicts(self):
        self.assertEqual(morning.run(["check"]), 2)
        self.inject()
        self.assertEqual(morning.run(["check"]), 0)
        os.environ["FEISHU_WEBHOOK"] = FAKE["hook"]
        self.assertEqual(morning.run(["check"]), 2)
        del os.environ["FEISHU_CONFIG"]
        self.assertEqual(morning.run(["check"]), 2)
        os.environ["FEISHU_SECRET"] = FAKE["secret"]
        self.assertEqual(morning.run(["check"]), 0)
        self.assertEqual(morning.run(["configure"]), 2)
        self.op.assert_not_called()
        self.safe_output()

    def test_external_file(self):
        path = self.area / "input.json"
        path.write_bytes(brief.encode(FAKE))
        path.chmod(0o600)
        os.environ["FEISHU_CONFIG_FILE"] = str(path)
        self.assertEqual(morning.run(["check"]), 0)
        if os.name == "posix":
            path.chmod(0o644)
            self.assertEqual(morning.run(["check"]), 2)
        self.safe_output()

    def test_relative_file_cannot_override_by_working_directory(self):
        os.environ["FEISHU_CONFIG_FILE"] = "credentials.json"
        self.assertEqual(morning.run(["check"]), 2)
        self.assertIn("绝对路径", self.err.getvalue())
        self.op.assert_not_called()

    def test_private_storage_round_trip(self):
        args = ["configure"] if os.name == "nt" else ["configure", "--private-file"]
        with patch("private_store.prompt", return_value=FAKE):
            self.assertEqual(morning.run(args), 0)
            self.assertEqual(morning.run(args), 2)
            self.assertEqual(morning.run([*args, "--replace"]), 0)
        self.assertEqual(private_store.load_config(self.home)[0], FAKE)
        if os.name == "nt":
            self.safe_output()
            vault = self.home / "credentials.dpapi"
            raw = vault.read_bytes()
            vault.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            self.assertEqual(morning.run(["check"]), 2)
        else:
            self.assertEqual((self.home / "credentials.json").stat().st_mode & 0o777, 0o600)

    def test_no_permissive_fallback(self):
        with patch("getpass.getpass", side_effect=EOFError()):
            self.assertEqual(morning.run(["send", "--prompt", "--confirm-send"]), 2)
        self.op.assert_not_called()

    def test_confirm_required(self):
        self.inject()
        for args in (["send"], ["send", "--confirm"], ["daily", "--confirm-send"], ["watch"],
                     ["send", "--hook", FAKE["hook"]], ["retry-rejected"],
                     ["daily", "--start", "2025-02-31", "--confirm-send"]):
            with self.subTest(args=args), self.assertRaises(SystemExit) as ctx:
                morning.main(args)
            self.assertEqual(ctx.exception.code, 2)
        self.op.assert_not_called()
        self.safe_output()

    def test_demo_and_offline_report_do_not_load_secrets(self):
        with patch("morning.load_config") as mock_config:
            self.assertEqual(morning.run(["demo", "--at", "07:50", "--html"]), 0)
            self.assertEqual(morning.run(["report"]), 0)
            self.assertEqual(morning.run(["status"]), 0)
            mock_config.assert_not_called()
        self.op.assert_not_called()
        demo = (self.home / "demo.html").read_text(encoding="utf-8")
        self.assertIn("07:50", demo)
        self.assertIn("示例", demo)
        self.assertNotIn("/items/demo-", demo)
        self.assertNotIn("08:07", demo)
        self.assertIn("暂无", (self.home / "report.html").read_text(encoding="utf-8"))
        self.assertFalse((self.home / "delivery.json").exists())

    def test_lock(self):
        with private_store.exclusive(self.home):
            self.assertEqual(morning.run(["preview"]), 6)
        self.op.assert_not_called()
        self.assertEqual(morning.run(["status"]), 0)
