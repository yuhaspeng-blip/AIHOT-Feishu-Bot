"""Bounded HTTPS requests. Only the public ranking response is cached."""
from datetime import timezone
from email.utils import parsedate_to_datetime
import gzip
import io
import json
import re
import time
import urllib.error
import urllib.request

from brief import API, Failure, encode, top_three
from files import atomic

LIMIT = 512 * 1024
CLIENT = "aihot-feishu-bot/1.0.0"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def open_json(req):
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as res:
        raw = res.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError
        if res.headers.get("Content-Encoding", "").lower() == "gzip":
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError
        return json.loads(raw), res.headers


def retry_time(headers, timestamp):
    delay = headers.get("Retry-After", "").strip()
    try:
        if delay.isdecimal():
            until = timestamp + int(delay)
        else:
            until = parsedate_to_datetime(delay).astimezone(timezone.utc).timestamp()
        return int(max(timestamp + 60, until))
    except (TypeError, ValueError, OverflowError, OSError):
        return timestamp + 60


def min_interval(header):
    match = re.search(r"\bs-maxage\s*=\s*\"?(\d{1,9})", header, re.I)
    if not match:
        match = re.search(r"\bmax-age\s*=\s*\"?(\d{1,9})", header, re.I)
    return max(60, int(match.group(1))) if match else 60


def valid_etag(value):
    return isinstance(value, str) and re.fullmatch(r'(?:W/)?"[!#-~]{1,250}"', value)


def load_cache(path):
    try:
        cached = json.loads(path.read_bytes())
        top_three(cached["response"])
        if type(cached["at"]) is int and type(cached["ttl"]) is int and cached["ttl"] >= 60:
            return cached
    except (OSError, ValueError, KeyError, TypeError, Failure, RecursionError):
        pass
    return None


def fetch(home, ledger=None):
    """Call under exclusive(). The remote ledger carries cooldowns across ephemeral runners."""
    cache = home / "ranking.json"
    pause = home / "retry_at"
    stamp = int(time.time())
    until = max(ledger.data["retry_at"] if ledger else 0,
                int(pause.read_text("ascii")) if pause.exists() else 0)
    old = load_cache(cache)
    headers = {"Accept": "application/json", "Accept-Encoding": "gzip", "User-Agent": CLIENT}
    if old and 0 <= stamp - old["at"] < old["ttl"]:
        return top_three(old["response"])
    if stamp < until:
        raise Failure(f"AIHOT 正在冷却，至少 {until - stamp} 秒后再试。", 3)
    if old and valid_etag(old.get("etag")):
        headers["If-None-Match"] = old["etag"]
    # A broken response must not lead to a tight retry loop.
    atomic(pause, str(stamp + 60).encode("ascii"))
    try:
        response, reply = open_json(urllib.request.Request(API, headers=headers))
    except urllib.error.HTTPError as err:
        if err.code == 304 and old and "If-None-Match" in headers:
            response, reply = old["response"], err.headers
        else:
            delay = retry_time(err.headers or {}, stamp)
            atomic(pause, str(delay).encode("ascii"))
            if ledger:
                ledger.cooldown(delay)
            raise Failure(f"AIHOT HTTP {err.code}，本次未发送。", 3) from None
    except Exception:
        if ledger:
            ledger.cooldown(stamp + 60)
        raise Failure("无法读取 AIHOT 榜单，请检查网络、证书和接口可用性。", 3) from None
    control = reply.get("Cache-Control", "")
    ttl = min_interval(control)
    try:
        items = top_three(response)
    except Failure:
        atomic(pause, str(stamp + ttl).encode("ascii"))
        if ledger:
            ledger.cooldown(stamp + ttl)
        raise
    etag = reply.get("ETag")
    if old and response is old["response"]:
        etag = etag or old.get("etag")
        if not control:
            ttl = old["ttl"]
    if "no-store" in control.lower() or "no-cache" in control.lower():
        cache.unlink(missing_ok=True)
        atomic(pause, str(stamp + ttl).encode("ascii"))
    else:
        atomic(cache, encode(dict(at=stamp, ttl=ttl, etag=etag if valid_etag(etag) else None,
                                  response=response)))
    if ledger:
        ledger.data["retry_at"] = stamp + ttl
    return items
