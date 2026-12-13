"""Private runtime only. Configuration checks, signature and a single outbound request."""
import base64
import hmac
import re
import urllib.request

from brief import Failure, encode
from network import CLIENT, open_json

HOOK = re.compile(r"https://open\.feishu\.cn/open-apis/bot/v2/hook/([a-zA-Z0-9_-]{16,128})")


def normalize_config(config):
    if not isinstance(config, dict):
        raise Failure("凭据格式错误，请检查飞书配置。", 2)
    hook, secret, keyword = (config.get(k, "") for k in ("hook", "secret", "keyword"))
    match = isinstance(hook, str) and HOOK.fullmatch(hook)
    if not match:
        raise Failure("需要飞书自定义机器人的完整 HTTPS Webhook。", 2)
    if (not isinstance(secret, str) or not re.fullmatch(r"[!-~]{8,256}", secret)
            or "://" in secret or secret == match.group(1)):
        raise Failure("请在飞书开启签名校验，并核对签名密钥。", 2)
    if (not isinstance(keyword, str) or len(keyword) > 40 or not keyword.isprintable()
            or "://" in keyword or secret in keyword or match.group(1) in keyword
            or (len(keyword) >= 8 and (keyword in secret or keyword in match.group(1)))):
        raise Failure("群关键词会公开显示，限 40 字，不能包含凭据、链接或控制字符。", 2)
    return dict(hook=hook, secret=secret, keyword=keyword.strip())


def signed_body(post, secret, timestamp):
    ts = str(int(timestamp))
    signature = hmac.digest(f"{ts}\n{secret}".encode("utf-8"), b"", "sha256")
    raw = encode(dict(post, timestamp=ts, sign=base64.b64encode(signature).decode("ascii")))
    if len(raw) > 20000:
        raise Failure("飞书消息超过 20 KB，取消发送。", 3)
    return raw


def send_once(hook, body):
    req = urllib.request.Request(hook, data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "Accept": "application/json", "User-Agent": CLIENT})
    try:
        result, _ = open_json(req)
        codes = [result[k] for k in ("code", "StatusCode") if k in result]
        if not codes or any(type(n) not in (int, str) or not re.fullmatch(r"-?\d{1,9}", str(n))
                            for n in codes) or len({int(n) for n in codes}) != 1:
            return "unknown", None
        code = int(codes[0])
        return ("accepted" if code == 0 else "rejected"), code
    except Exception:
        # Even an HTTP error or timeout may follow a delivered message.
        return "unknown", None
