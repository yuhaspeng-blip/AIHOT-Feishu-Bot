#!/usr/bin/env python3
"""Verify built artifacts, then run each extracted skill without secrets or a network."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

import build


def check(value, message):
    if not value:
        raise ValueError(message)


def verify(target, github_repo=None):
    wanted = build.products(github_repo)
    manifest = (target / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    sums = {row.split("  ")[1]: row.split("  ")[0] for row in manifest}
    check(set(sums) == set(wanted) and len(sums) == len(manifest), "Checksum inventory mismatch")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("PYTHON", "GITHUB_", "FEISHU_", "AIHOT_"))}
    env["PYTHONNOUSERSITE"] = "1"
    for name, canonical in wanted.items():
        data = (target / name).read_bytes()
        check(hashlib.sha256(data).hexdigest() == sums[name], "Bad checksum: " + name)
        if not name.endswith(".zip"):
            check(data == canonical, "Unexpected release asset: " + name)
            continue
        with zipfile.ZipFile(io.BytesIO(data)) as z, zipfile.ZipFile(io.BytesIO(canonical)) as expected:
            check(z.namelist() == expected.namelist() and not z.testzip(), "Wrong archive inventory: " + name)
            files = {path: z.read(path) for path in z.namelist()}
            check(all(expected.read(n) == raw for n, raw in files.items()), "Stale file: " + name)
            if "-workbuddy-" in name:
                check(len(files) <= 300 and len(data) <= 10_000_000, "Skill exceeds size limits")
                meta = files["SKILL.md"].decode().split("---\n", 2)[1]
                for field in ("name", "display_name", "display_name_en", "description", "description_zh",
                              "description_en", "author", "version"):
                    check(re.search("^" + field + r': ".+"$', meta, re.M), "Missing WorkBuddy field " + field)
                check(all(b"\0" not in raw for raw in files.values()), "Unexpected binary")
            if "-codex-" in name or "-directory-" in name:
                meta = json.loads(files[".codex-plugin/plugin.json"])
                for field in ("composerIcon", "logo"):
                    check(meta["interface"][field].removeprefix("./") in files, "Missing " + field)
            if "-directory-" in name:
                scripts = {Path(n).name for n in files if n.endswith(".py")}
                check(scripts == {"morning.py", "brief.py", "network.py", "files.py", "report.py"},
                      "Unexpected module in directory edition")
                code = b"\n".join(v for k, v in files.items() if k.endswith(".py"))
                for marker in (b"FEISHU_", b"open.feishu.cn", b"GITHUB_TOKEN", b"import hmac", b"getpass",
                               b"send_once", b"private_store", b"CryptProtectData", b"subprocess"):
                    check(marker not in code, "Unexpected integration in directory edition")
            if "-private-" in name:
                check(".github/workflows/delivery.yml" in files, "Missing private workflow")
                check(json.loads(files[".morning/ledger.json"])["runs"] == [], "Nonempty ledger")
            if "-source-" in name:
                check(".github/workflows/delivery.yml" not in files, "Delivery workflow in public project")
            # Inventory and bytes are checked before extraction, including hidden files.
            with tempfile.TemporaryDirectory(prefix=".verify-", dir=target.resolve()) as tmp:
                directory = Path(tmp).resolve()
                z.extractall(directory)
                entry, = directory.rglob("scripts/morning.py")
                profile = directory / "profile"
                env["AIHOT_HOME"] = str(profile)
                env["AIHOT_PREVIEW_HOME"] = str(profile)
                cmd = [sys.executable, "-B", "-X", "utf8", str(entry)]
                subprocess.run(cmd + ["demo", "--html", "--at", "07:50"], check=True, timeout=25,
                               env=env, cwd=directory, stdout=subprocess.PIPE)
                snapshot = (profile / "demo.html").read_text(encoding="utf-8")
                check("07:50" in snapshot and snapshot.count("<article>") == 3, "Bad demo")
                if "-directory-" in name:
                    subprocess.run(cmd + ["plan", "github", "--at", "07:50", "--start", "2099-01-01"],
                                   check=True, timeout=25,
                                   env=env, cwd=directory, stdout=subprocess.PIPE)
                    note = (profile / "handoff.md").read_text(encoding="utf-8")
                    check("UTC 2098-12-31 23:50" in note and "50 23 * * *" in note, "Bad plan")
                elif "-private-" not in name:
                    subprocess.run(cmd + ["export", "github", str(directory / "instance")], check=True,
                                   timeout=25, env=env, cwd=directory, stdout=subprocess.PIPE)
                    check((directory / "instance" / ".github/workflows/delivery.yml").is_file(),
                          "Export failed")
        print("OK", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=build.ROOT / "dist")
    parser.add_argument("--github-repo")
    args = parser.parse_args()
    verify(args.out, args.github_repo)
