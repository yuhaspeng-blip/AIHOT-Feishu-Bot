import io
import importlib.util
import json
import os
import re
import sys
from unittest.mock import patch
import zipfile

from support import SafeCase, FAKE, ROOT, STAMP, ranking, reply
import brief
import exporter
import morning

sys.path.insert(0, str(ROOT / "tools"))
import build

spec = importlib.util.spec_from_file_location("directory_cli", ROOT / "packaging/directory/morning.py")
directory_cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(directory_cli)


class Distribution(SafeCase):
    def test_directory_draft_only(self):
        os.environ["AIHOT_PREVIEW_HOME"] = str(self.home)
        self.inject()
        self.op.side_effect = [reply(ranking())]
        with patch.object(sys, "argv", ["morning.py", "preview", "--html", "--draft"]):
            directory_cli.main()
        self.assertEqual(self.op.call_count, 1)
        self.assertEqual(self.op.call_args.args[0].full_url, brief.API)
        draft = json.loads((self.home / "post.json").read_bytes())
        self.assertEqual(set(draft), {"msg_type", "content"})
        self.assertEqual(len(draft["content"]["post"]["zh_cn"]["content"]), 7)
        self.assertFalse((self.home / "delivery.json").exists())
        self.safe_output()

    def test_directory_planner_stays_offline(self):
        for mode in ("local", "docker", "github"):
            text = directory_cli.plan(mode, "07:50", None, STAMP)
            self.assertIn("2026-04-08", text)
            self.assertIn("07:50", text)
            if mode == "github":
                self.assertIn("UTC 2026-04-07 23:50", text)
        self.op.assert_not_called()

    def test_directory_publisher_urls_by_opt_in(self):
        src = build.source_files()
        path = ".codex-plugin/plugin.json"
        plugin = json.loads(src[build.PLUGIN + path])
        icon = src[build.PLUGIN + "assets/icon.png"]
        unlinked = build.directory_plugin(src, plugin, icon)
        self.assertNotIn("websiteURL", json.loads(unlinked[path])["interface"])
        linked = build.directory_plugin(src, plugin, icon, "test-publisher/brief")
        self.assertEqual(json.loads(linked[path])["interface"]["privacyPolicyURL"],
                         "https://github.com/test-publisher/brief/blob/main/docs/PRIVACY.md")
        for value in ["https://not-a-host.example", "test/../private", "user/repo?a=1", "x/.."]:
            with self.assertRaises(ValueError):
                build.directory_plugin(src, plugin, icon, value)

    def test_custom_time_and_rollover(self):
        self.assertEqual(exporter.cron("08:07"), '    - cron: "7 0 * * *"\n    - cron: "27 0 * * *"')
        self.assertEqual(exporter.cron("07:50"), '    - cron: "50 23 * * *"\n    - cron: "10 0 * * *"')
        self.assertEqual(exporter.cron("23:54"), '    - cron: "54 15 * * *"')
        self.assertEqual(exporter.cron("00:00"), '    - cron: "0 16 * * *"\n    - cron: "20 16 * * *"')
        for target in ("docker", "github", "local"):
            files = exporter.export_files(target, "07:50")
            guide = files["README.md"].decode()
            self.assertIn("07:50", guide)
            self.assertNotIn("08:07", guide)
        self.assertIn("UTC 23:50", exporter.export_files("github", "07:50")["README.md"].decode())

    def test_private_workflow_not_enabled_by_default(self):
        files = exporter.export_files("github", "08:07")
        self.assertEqual(json.loads(files[".morning/ledger.json"]), {"schema": 1, "retry_at": 0, "runs": []})
        workflow = files[".github/workflows/delivery.yml"].decode("utf-8")
        self.assertIn("github.event.repository.private == true", workflow)
        self.assertIn("AIHOT_ENABLED == 'true'", workflow)
        self.assertIn("AIHOT_START", workflow)
        self.assertIn("default: status", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertNotIn("pull_request", workflow)
        self.assertNotIn("__CRON__", workflow)
        self.assertNotIn("__AT__", workflow)
        self.assertNotIn("push:", workflow)

    def test_named_start_changes_handoff_not_activation(self):
        files = exporter.export_files("github", "07:50", "2026-12-14")
        guide = files["README.md"].decode()
        self.assertIn("2026-12-14", guide)
        self.assertIn("07:50", guide)
        self.assertNotIn("YYYY-MM-DD", guide)
        self.assertEqual(files[".github/workflows/delivery.yml"],
                         exporter.export_files("github", "07:50")[".github/workflows/delivery.yml"])

    def test_export_fresh_and_no_secrets(self):
        self.inject()
        for name in ("delivery.json", "ranking.json", "credentials.json", ".env"):
            (self.home / name).write_bytes(brief.encode(FAKE))
        for target in ("docker", "github", "local"):
            folder = self.area / target
            cmd = ["export", target, str(folder), "--at", "07:50"]
            self.assertEqual(morning.run(cmd), 0)
            self.assertEqual(morning.run(cmd), 2)
            self.assertTrue((folder / "scripts/morning.py").is_file())
            for path in folder.rglob("*"):
                if path.is_file():
                    raw = path.read_bytes()
                    self.assertNotIn(FAKE["secret"].encode(), raw)
                    self.assertNotIn(FAKE["hook"].encode(), raw)
        self.assertTrue((self.area / "docker/state").is_dir())
        self.assertFalse((self.area / "local/.github").exists())
        self.op.assert_not_called()

    def test_clock_not_shell_input(self):
        for at in ("7:3", "24:00", "08:07\ncommand", "07:40;test", "--help"):
            with self.subTest(at=at), self.assertRaises(SystemExit):
                morning.main(["export", "github", str(self.area / "bad"), "--at", at])
        self.assertFalse((self.area / "bad").exists())

    def test_clean_channels(self):
        bundles = build.products()
        by_channel = {channel: next(v for k, v in bundles.items() if "-" + channel + "-" in k)
                      for channel in ("codex", "directory", "skill", "workbuddy", "source", "private")}
        files = {}
        for channel, raw in by_channel.items():
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                self.assertIsNone(archive.testzip())
                names = archive.namelist()
                self.assertEqual(len(names), len(set(names)))
                self.assertFalse(any(n.startswith("/") or ".." in n.split("/") for n in names))
                files[channel] = {name: archive.read(name) for name in names}
        self.assertIn(".codex-plugin/plugin.json", files["codex"])
        self.assertIn(".agents/plugins/marketplace.json", files["source"])
        self.assertIn(".github/workflows/delivery.yml", files["private"])
        self.assertNotIn(".github/workflows/delivery.yml", files["source"])
        wb = files["workbuddy"]
        self.assertNotIn("agents/openai.yaml", wb)
        self.assertIn("agents/openai.yaml", files["skill"])
        self.assertIn("SKILL.md", wb)
        self.assertTrue(all(b"\0" not in raw for raw in wb.values()))
        wb_fields = wb["SKILL.md"].decode().split("---\n")[1]
        self.assertIn('name: "aihot-feishu-bot"', wb_fields)
        self.assertIn('display_name: "AIHOT飞书机器人"', wb_fields)
        self.assertIn('display_name_en: "AIHOT Feishu Bot"', wb_fields)
        self.assertIn('author: "Yuhas"', wb_fields)
        for channel in ("codex", "directory"):
            meta = json.loads(files[channel][".codex-plugin/plugin.json"])
            self.assertEqual(meta["interface"]["displayName"], "AIHOT飞书机器人")
            self.assertTrue(meta["description"].startswith("AIHOT Feishu Bot"))
            self.assertEqual(meta["author"]["name"], "Yuhas")
        readme = files["source"]["README.md"].decode()
        for filename in bundles:
            if filename.endswith(".zip"):
                self.assertIn("/releases/download/v1.0.0/" + filename, readme)
        self.assertIn("AIHOT飞书机器人".encode(), bundles["start.html"])
        self.assertIn("AIHOT飞书机器人".encode(), bundles["demo.html"])
        self.assertEqual(len(re.findall("^  - ", wb_fields, re.M)), 6)
        for name in exporter.RUNTIME:
            loc = "scripts/" + name
            self.assertEqual(wb[loc], files["codex"][build.SKILL + loc])
            self.assertEqual(wb[loc], files["private"][loc])
        for channel in ("codex", "workbuddy", "private", "skill"):
            self.assertTrue(all(FAKE["hook"].encode() not in raw and FAKE["secret"].encode() not in raw
                                for raw in files[channel].values()))

    def test_build_refuses_accidental_live_url(self):
        with self.assertRaises(ValueError):
            build.archive({"notes.txt": FAKE["hook"].encode()})
        with self.assertRaises(ValueError):
            build.archive({"../hidden.txt": b"x"})

    def test_build_reproducible(self):
        self.assertEqual(build.products(), build.products())

    def test_release_demo_is_offline_and_matches_cli(self):
        self.inject()
        (self.home / "ranking.json").write_bytes(brief.encode(FAKE))
        self.assertEqual(morning.run(["demo", "--html"]), 0)
        sample = build.products()["demo.html"]
        self.assertEqual(sample, (self.home / "demo.html").read_bytes())
        self.assertEqual(sample.count(b"<article>"), 3)
        self.assertIn("离线示例 · 模拟回执".encode(), sample)
        for text in (FAKE["secret"], FAKE["hook"], "<script", "/items/demo-"):
            self.assertNotIn(text.encode(), sample)
        self.op.assert_not_called()
