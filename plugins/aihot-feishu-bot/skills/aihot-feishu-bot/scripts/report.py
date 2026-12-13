"""A private static snapshot. No HTTP listener, JavaScript, tracking or credentials."""
from datetime import timedelta
from html import escape
from pathlib import Path
from string import Template

from brief import HOT, LABEL, Failure, rich_post
from files import atomic


def print_preview(items, stamp, demo=False):
    zh = rich_post(items, stamp)["content"]["post"]["zh_cn"]
    print("【离线虚构示例，未发送】" if demo else "【公开榜单预览，未发送。标题为外部数据】")
    print(zh["title"])
    for row in zh["content"]:
        print("".join(node["text"] + (f" ({node['href']})" if "href" in node and not demo else "")
                      for node in row))


def demo_rows(stamp):
    return [dict(day=(stamp.date() - timedelta(days=n)).isoformat(), at=stamp.strftime("%H:%M:%S"),
                 status="accepted" if n != 2 else "unknown", code=0 if n != 2 else None)
            for n in range(4)]


def render(items, rows, stamp, demo=False):
    cards = []
    for x in items:
        headline = escape(x["title"])
        story = ""
        if not demo:
            headline = f'<a href="{escape(x["href"])}" rel="noreferrer">{headline}</a>'
            if x["story"]:
                story = f'<a class="story" href="{escape(x["story"])}" rel="noreferrer">事件脉络 ↗</a>'
        cards.append(f"""<article>
          <span class="num">0{x['rank']}</span><div><h3>{headline}</h3>
          <div class="details">{x['count']} 个信源 <span>·</span> 最新进展 {escape(x['latest'])} {story}</div></div>
        </article>""")
    records = []
    for r in rows:
        code = "—" if r["code"] is None else f"code={r['code']}"
        records.append(f"""<li><time>{escape(r['day'])} <span>{escape(r['at'][:5])}</span></time>
            <b class="{r['status']}">{LABEL[r['status']]}</b><small>{code}</small></li>""")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    return Template(template).substitute(
        date=stamp.strftime("%Y.%m.%d"), hour=stamp.strftime("%H:%M"),
        weekday="星期" + "一二三四五六日"[stamp.weekday()],
        mode="离线示例 · 模拟回执" if demo else "本机快照 · 仅供本人查看",
        headline="热点前三" if items else "暂无新鲜榜单",
        items="".join(cards) or '<p class="empty">运行 preview --html 获取当前榜单，已有回执不受影响。</p>',
        records="".join(records) or '<p class="empty">暂无推送记录。预览不会发到群里。</p>',
        hot=HOT,
    )


def save_report(home, items, rows, stamp, demo=False):
    dest = home / ("demo.html" if demo else "report.html")
    if dest.resolve() == Path(__file__).resolve().with_name("report.html"):
        raise Failure("请为本机快照指定独立的状态目录。", 2)
    atomic(dest, render(items, rows, stamp, demo).encode("utf-8"))
    print(f"已生成本机只读快照 {dest}")
