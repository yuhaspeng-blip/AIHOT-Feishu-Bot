#!/usr/bin/env python3
"""Build all channels from explicit allowlists. Standard library only."""
import argparse
import ast
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = "plugins/aihot-feishu-bot/"
SKILL = "skills/aihot-feishu-bot/"
sys.path.insert(0, str(ROOT / PLUGIN / SKILL / "scripts"))

from brief import BEIJING, demo_items
from exporter import RUNTIME, export_files
from report import demo_rows, render

REFERENCES = ("local.md", "github.md", "docker.md", "operations.md")
TEMPLATES = ("compose.yml", "delivery.yml", "Dockerfile", "docker.ignore", "runtime.ignore")
SKILL_FILES = (
    "SKILL.md", "agents/openai.yaml",
    *("scripts/" + name for name in (*RUNTIME, "exporter.py", "github_store.py")),
    *("references/" + name for name in REFERENCES),
    *("templates/" + name for name in TEMPLATES),
)
PLUGIN_FILES = (".codex-plugin/plugin.json", "assets/icon.png", "assets/icon.svg",
                *(SKILL + path for path in SKILL_FILES))
SOURCE_FILES = (
    ".gitignore", ".gitattributes", ".agents/plugins/marketplace.json", ".github/workflows/verify.yml",
    "README.md", "docs/PUBLISH.md", "docs/PRIVACY.md", "docs/REVIEW.md", "docs/RELEASE.md",
    "docs/preview.png", "docs/start.html",
    "packaging/workbuddy.json",
    "packaging/directory/plugin.json", "packaging/directory/SKILL.md", "packaging/directory/morning.py",
    "tools/build.py", "tools/verify.py", "tests/support.py", "tests/test_core.py", "tests/test_delivery.py",
    "tests/test_cloud.py", "tests/test_distribution.py",
    *(PLUGIN + path for path in PLUGIN_FILES),
)


def source_files():
    files = {}
    for relative in SOURCE_FILES:
        path = ROOT / relative
        if not path.is_file() or path.resolve() != path:
            raise ValueError("Missing or redirected release input: " + relative)
        files[relative] = path.read_bytes()
    return files


def text_files_safe(files):
    forbidden = (
        r"https://open\.feishu\.cn/open-apis/bot/v2/hook/[a-zA-Z0-9_-]{16,}",
        r"(?i)(?:gh[pousr]_[a-zA-Z0-9]{25,}|github_pat_[a-zA-Z0-9_]{30,})",
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
        r"(?i)https://[\w.-]+\.chatgpt\.site", r"(?i)[a-z]:[\\/]users[\\/]",
        r"(?im)^\s*(?:FEISHU_WEBHOOK|FEISHU_SECRET|FEISHU_CONFIG)\s*=\s*[A-Za-z0-9]{8,}",
    )
    for name, raw in files.items():
        if name.endswith(".png"):
            continue
        content = raw.decode("utf-8")
        if "\0" in content or any(re.search(rule, content) for rule in forbidden):
            raise ValueError("Refusing possible private data or binary content in " + name)
        if name.endswith(".py"):
            ast.parse(content, filename=name)
        if name.endswith(".json"):
            json.loads(content)


def header(md):
    first, meta, body = md.decode("utf-8").replace("\r\n", "\n").split("---\n", 2)
    if first or not body.strip():
        raise ValueError("Invalid SKILL.md")
    fields = dict(line.split(": ", 1) for line in meta.strip().splitlines())
    return fields["name"], json.loads(fields["description"]), body


def workbuddy_skill(files, plugin):
    skill = {n: v for n, v in files.items() if not n.startswith("agents/")}
    name, description, body = header(skill["SKILL.md"])
    meta = {"name": name, "description": description,
            **json.loads((ROOT / "packaging/workbuddy.json").read_bytes()),
            "version": plugin["version"], "author": plugin["author"]["name"]}
    lines = ["---"]
    for key, value in meta.items():
        if isinstance(value, list):
            lines.append(key + ":")
            lines.extend("  - " + json.dumps(item, ensure_ascii=False) for item in value)
        else:
            lines.append(key + ": " + json.dumps(value, ensure_ascii=False))
    skill["SKILL.md"] = ("\n".join(lines) + "\n---\n" + body).encode("utf-8")
    return skill


def check_identity(plugin, skill, icon):
    name, desc, _ = header(skill["SKILL.md"])
    ui = plugin["interface"]
    if (name != "aihot-feishu-bot" or plugin["name"] != "aihot-feishu-bot" or not 0 < len(desc) <= 1024
            or not re.fullmatch(r"\d+\.\d+\.\d+", plugin["version"])
            or ui["developerName"] != plugin["author"]["name"] or not ui["developerName"].strip()
            or not 0 < len(ui["displayName"]) <= 30 or not 0 < len(ui["shortDescription"]) <= 30
            or not 0 < len(ui["longDescription"]) <= 4000 or len(ui["defaultPrompt"]) > 3
            or not all(0 < len(p) <= 128 for p in ui["defaultPrompt"])):
        raise ValueError("Plugin metadata is inconsistent")
    if (not icon.startswith(b"\x89PNG\r\n\x1a\n") or struct.unpack(">II", icon[16:24]) != (512, 512)
            or len(icon) > 500000):
        raise ValueError("Expected a 512px square PNG, at most 500 KB")


def archive(files):
    text_files_safe(files)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in sorted(files.items()):
            if name.startswith("/") or ".." in name.split("/") or "\\" in name:
                raise ValueError("Invalid ZIP path: " + name)
            info = zipfile.ZipInfo(name, date_time=(2025, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return out.getvalue()


def directory_plugin(src, meta, icon, github_repo=None):
    """Separate, credential-free plugin. Only include shared public data and presentation modules."""
    listing = json.loads(src["packaging/directory/plugin.json"])
    listing.update(version=meta["version"], author=meta["author"])
    ui = listing["interface"]
    ui["developerName"] = meta["author"]["name"]
    if github_repo:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}", github_repo):
            raise ValueError("Use the public GitHub OWNER/REPO, not a URL or token")
        url = "https://github.com/" + github_repo
        listing["repository"] = url
        ui.update(websiteURL=url, supportURL=url + "/issues", privacyPolicyURL=url + "/blob/main/docs/PRIVACY.md")
    root = "skills/aihot-feishu-bot-planner/"
    files = {
        ".codex-plugin/plugin.json": json.dumps(listing, ensure_ascii=False, indent=2).encode("utf-8"),
        "assets/icon.png": icon,
        root + "SKILL.md": src["packaging/directory/SKILL.md"],
        root + "scripts/morning.py": src["packaging/directory/morning.py"],
    }
    for name in ("brief.py", "files.py", "network.py", "report.py", "report.html"):
        files[root + "scripts/" + name] = src[PLUGIN + SKILL + "scripts/" + name]
    return files


def products(github_repo=None):
    src = source_files()
    plugin = {name: src[PLUGIN + name] for name in PLUGIN_FILES}
    skill = {name: plugin[SKILL + name] for name in SKILL_FILES}
    metadata = json.loads(plugin[".codex-plugin/plugin.json"])
    version = metadata["version"]
    icon = plugin["assets/icon.png"]
    check_identity(metadata, skill, icon)
    workbuddy = workbuddy_skill(skill, metadata)
    private = export_files("github", "08:07")
    # Use the same fictional sample as the CLI. Never read a user's cached rankings.
    sample = datetime(2025, 1, 1, 8, 7, tzinfo=BEIJING)
    return {
        f"aihot-feishu-bot-codex-{version}.zip": archive(plugin),
        f"aihot-feishu-bot-directory-{version}.zip": archive(directory_plugin(src, metadata, icon, github_repo)),
        f"aihot-feishu-bot-workbuddy-{version}.zip": archive(workbuddy),
        f"aihot-feishu-bot-skill-{version}.zip": archive(skill),
        f"aihot-feishu-bot-source-{version}.zip": archive(src),
        f"aihot-feishu-bot-private-{version}.zip": archive(private),
        "icon.png": icon,
        "start.html": src["docs/start.html"],
        "demo.html": render(demo_items(sample), demo_rows(sample), sample, demo=True).encode("utf-8"),
    }


def build(dest, github_repo=None):
    bundle = products(github_repo)
    digest = "".join(f"{hashlib.sha256(raw).hexdigest()}  {name}\n" for name, raw in sorted(bundle.items()))
    bundle["SHA256SUMS.txt"] = digest.encode("ascii")
    dest.mkdir(parents=True, exist_ok=True)
    for name, raw in bundle.items():
        path = dest / name
        if path.is_symlink():
            raise ValueError("Unexpected symlink: " + name)
        path.write_bytes(raw)
        print(f"{len(raw):>7}  {name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--github-repo", help="Published public OWNER/REPO for the directory listing URLs")
    args = parser.parse_args()
    build(args.out, args.github_repo)
