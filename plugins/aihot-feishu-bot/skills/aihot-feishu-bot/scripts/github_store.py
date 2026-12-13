"""Private GitHub Actions only. No PAT, public callback, web server or database service."""
import base64
import json
import os
import re
import urllib.request

from brief import Failure, encode
from ledger import Local, validate
from network import CLIENT, open_json

BRANCH = "brief-state"
STATE_PATH = "contents/.morning/ledger.json"


class GitHub(Local):
    """Update just the sanitized receipt file, using GitHub's blob SHA as a precondition."""

    def __init__(self, initialize=False):
        env = os.environ
        repo = env.get("GITHUB_REPOSITORY", "")
        token = env.get("GITHUB_TOKEN", "")
        if (env.get("GITHUB_ACTIONS") != "true" or not token
                or env.get("GITHUB_EVENT_NAME") not in ("schedule", "workflow_dispatch")
                or not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+", repo)
                or env.get("GITHUB_API_URL") != "https://api.github.com"):
            raise Failure("此模式仅供 GitHub.com 私有运行仓库的默认分支使用。", 2)
        self.base = "https://api.github.com/repos/" + repo
        self.headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2026-03-10", "User-Agent": CLIENT}
        meta = self.request("")
        if (meta.get("private") is not True or meta.get("default_branch") in (None, "", BRANCH)
                or env.get("GITHUB_REF") != "refs/heads/" + meta["default_branch"]):
            raise Failure("要求独立私有仓库及默认分支，已停止。", 2)
        if initialize:
            sha = env.get("GITHUB_SHA", "")
            if env["GITHUB_EVENT_NAME"] != "workflow_dispatch" or not re.fullmatch(r"[0-9a-f]{40}", sha):
                raise Failure("初始化必须手动触发。", 2)
            # Creation only. Never reset an existing ledger or fall back to an empty one.
            self.request("/git/refs", "POST", {"ref": "refs/heads/" + BRANCH, "sha": sha})
        doc = self.request("/" + STATE_PATH + "?ref=" + BRANCH)
        try:
            self.sha = check_sha(doc["sha"])
            if doc["type"] != "file" or doc["encoding"] != "base64":
                raise ValueError
            raw = base64.b64decode("".join(doc["content"].split()), validate=True)
            self.data = validate(json.loads(raw))
        except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
            raise Failure("远端回执损坏，禁止发送。", 4) from None

    def request(self, path, method="GET", body=None):
        headers = self.headers.copy()
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            req = urllib.request.Request(self.base + path, headers=headers, method=method,
                                         data=encode(body) if body is not None else None)
            data, _ = open_json(req)
            if not isinstance(data, dict):
                raise ValueError
            return data
        except Exception:
            raise Failure("GitHub 状态读写失败。检查 init、写权限、分支保护和并发情况，切勿重置回执。", 4) from None

    def save(self):
        raw = encode(validate(self.data))
        result = self.request("/" + STATE_PATH, "PUT", {
            "branch": BRANCH, "sha": self.sha, "message": "Update morning delivery status",
            "content": base64.b64encode(raw).decode("ascii"),
        })
        try:
            self.sha = check_sha(result["content"]["sha"])
        except (KeyError, TypeError, ValueError):
            raise Failure("未能确认远端回执写入，已停止。", 4) from None


def check_sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError
    return value
