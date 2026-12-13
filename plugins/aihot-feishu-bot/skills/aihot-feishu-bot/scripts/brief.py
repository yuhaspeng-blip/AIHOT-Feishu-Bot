"""Ranking data, offline examples and unsigned rich text. No I/O."""
from datetime import datetime, timedelta, timezone
import json
import re
import unicodedata

BEIJING = timezone(timedelta(hours=8))
HOT = "https://aihot.news/hot"
API = "https://aihot.news/api/v1/hot-topics"
LABEL = {"accepted": "飞书已接受", "rejected": "飞书明确拒绝", "unknown": "回执不明", "pending": "发送待核对"}
ITEM = re.compile(r"https://aihot\.news/items/[a-zA-Z0-9_-]{1,128}")
STORY = re.compile(r"https://aihot\.news/story/[a-zA-Z0-9_-]{1,128}")


class Failure(Exception):
    """Only pass fixed, safe messages to this exception, never remote responses."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def now():
    return datetime.now(BEIJING)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def top_three(data):
    """Fail closed on incomplete, repeated or malformed top ranks. Keep rank ties in topic only."""
    try:
        items = data["items"]
        if not isinstance(items, list):
            raise ValueError
        chosen = {}
        for x in items:
            rank = x["rank"]
            if type(rank) is not int or rank <= 0:
                raise ValueError
            if rank > 3:
                continue
            links, count = x["links"], x["sourceCount"]
            if rank in chosen or type(count) is not int or not 1 <= count <= 10**9:
                raise ValueError
            href, story = links["aihot"], links.get("story")
            if not ITEM.fullmatch(href) or not isinstance(x["title"], str):
                raise ValueError
            title = " ".join(x["title"].split())
            title = "".join(c for c in title if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))[:300]
            if not title.strip():
                raise ValueError
            stamp = datetime.fromisoformat(x["latestAt"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError
            chosen[rank] = dict(rank=rank, title=title, href=href, count=count,
                                latest=stamp.astimezone(BEIJING).strftime("%m-%d %H:%M"),
                                story=story if isinstance(story, str) and STORY.fullmatch(story) else None)
        return [chosen[rank] for rank in (1, 2, 3)]
    except (KeyError, AttributeError, ValueError, TypeError, OverflowError):
        raise Failure("AIHOT 榜单缺少前三名或数据格式异常，已停止。", 3) from None


def rich_post(items, clock, keyword=""):
    rows = []
    for x in items:
        rows.append([{"tag": "text", "text": f"第 {x['rank']} 名  "},
                     {"tag": "a", "text": x["title"], "href": x["href"]}])
        line = [{"tag": "text", "text": f"{x['count']} 个信源  ·  最新进展 {x['latest']}"}]
        if x["story"]:
            line.append({"tag": "a", "text": "  事件脉络", "href": x["story"]})
        rows.append(line)
    rows.append([{"tag": "text", "text": f"北京时间 {clock:%H:%M}  ·  数据来源 "},
                 {"tag": "a", "text": "AIHOT 热点榜", "href": HOT}])
    prefix = keyword + " · " if keyword and keyword != "AIHOT" else ""
    post = {"title": f"{prefix}AIHOT 热点前三  |  {clock:%m月%d日}", "content": rows}
    return {"msg_type": "post", "content": {"post": {"zh_cn": post}}}


def demo_items(stamp):
    """Synthetic input for offline demonstrations only. Never a live fallback."""
    titles = ["开源社区发布轻量语音模型", "研究团队公布多语种评测集", "开发工具增加本地文档搜索"]
    return top_three({"items": [
        dict(rank=i, title=t, latestAt=(stamp - timedelta(minutes=15+i*7)).isoformat(),
             sourceCount=18-i*4, links=dict(aihot=f"https://aihot.news/items/demo-{i}"))
        for i, t in enumerate(titles, 1)
    ]})
