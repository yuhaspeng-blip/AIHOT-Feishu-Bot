"""Day-level receipts. Persist the claim before the only network POST."""
from datetime import date, datetime
import json
import re

from brief import Failure, LABEL, encode, now, rich_post
from feishu import signed_body, send_once
from files import atomic
from network import fetch
from private_store import load_config

OUTCOME = {"accepted": 0, "rejected": 5, "unknown": 4, "pending": 4}


def empty():
    return {"schema": 1, "retry_at": 0, "runs": []}


def validate(data):
    try:
        if (set(data) != set(empty()) or type(data["schema"]) is not int or data["schema"] != 1
                or type(data["retry_at"]) is not int or data["retry_at"] < 0
                or not isinstance(data["runs"], list) or len(data["runs"]) > 7):
            raise ValueError
        previous = None
        for row in data["runs"]:
            if set(row) != {"day", "at", "status", "code"}:
                raise ValueError
            day, stamp = row["day"], row["at"]
            if date.fromisoformat(day).isoformat() != day or (previous and day >= previous):
                raise ValueError
            if not re.fullmatch(r"\d{2}:\d{2}:\d{2}", stamp):
                raise ValueError
            datetime.strptime(stamp, "%H:%M:%S")
            status, code = row["status"], row["code"]
            if status not in LABEL:
                raise ValueError
            if status in ("accepted", "rejected"):
                if type(code) is not int or abs(code) >= 10**9 or (status == "accepted") != (code == 0):
                    raise ValueError
            elif code is not None:
                raise ValueError
            previous = day
    except (TypeError, ValueError, KeyError, AttributeError):
        raise Failure("回执记录损坏，禁止自动重发，请先核对飞书和备份。", 4) from None
    return data


class Local:
    def __init__(self, home):
        self.path = home / "delivery.json"
        try:
            self.data = validate(json.loads(self.path.read_bytes()))
        except FileNotFoundError:
            self.data = empty()
        except (ValueError, RecursionError):
            raise Failure("无法解析回执，请先核对飞书和备份。", 4) from None

    def save(self):
        atomic(self.path, encode(validate(self.data)))

    def cooldown(self, until):
        self.data["retry_at"] = until
        self.save()


def describe(row):
    suffix = "" if row["code"] is None else f" · code={row['code']}"
    return f"{row['day']} {row['at']}  {LABEL[row['status']]}{suffix}"


def status(store):
    return "\n".join(map(describe, store.data["runs"])) or "暂无回执。"


def deliver(store, home, mode, at="08:07", start=None, interactive=False, clock=None):
    """Call under the local lock. A remote store additionally enforces optimistic writes."""
    clock = clock or now
    stamp = clock()
    day = stamp.date().isoformat()
    if mode not in ("send", "daily", "retry-rejected"):
        raise Failure("无效投递模式。", 2)
    if mode == "daily" and ((start and day < start) or stamp.strftime("%H:%M") < at):
        return "尚未到推送时间。", 0
    history = store.data["runs"]
    if history and history[0]["day"] > day:
        raise Failure("本机日期早于最近回执，请检查时钟。", 4)
    today = history[0] if history and history[0]["day"] == day else None
    if mode == "retry-rejected":
        if not today or today["status"] != "rejected":
            raise Failure("仅允许重试今天有明确拒绝回执的消息。", 4)
    elif today:
        return "未重复发送。 " + describe(today), OUTCOME[today["status"]]
    config, _ = load_config(home, interactive)
    items = fetch(home, store)
    stamp = clock()
    if stamp.date().isoformat() != day:
        raise Failure("已跨日，本次不发送。", 3)
    body = signed_body(rich_post(items, stamp, config["keyword"]), config["secret"], stamp.timestamp())
    row = dict(day=day, at=stamp.strftime("%H:%M:%S"), status="pending", code=None)
    store.data["runs"] = ([row] + [r for r in history if r["day"] != day])[:7]
    store.save()
    if clock().date().isoformat() != day:
        raise Failure("写入回执时跨日，已中止投递。", 4)
    result, code = send_once(config["hook"], body)
    row.update(status=result, code=code)
    try:
        store.save()
    except Exception:
        raise Failure("已尝试投递，但最终回执未能保存。请核对群消息，禁止直接重发。", 4) from None
    message = describe(row)
    if result == "unknown":
        message += "，请先核对群消息，今天不会自动补发。"
    return message, OUTCOME[result]
