#!/usr/bin/env python3
"""Local composition and handoff only. No delivery clients or credential stores."""
import argparse
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import re
import sys

from brief import BEIJING, Failure, demo_items, encode, now, rich_post
from files import atomic, exclusive
from network import fetch
from report import demo_rows, print_preview, save_report


def clock_value(value):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError
    return value


def plan(mode, at, start, stamp):
    first = start or (stamp.date() + timedelta(days=1))
    if first < stamp.date():
        raise Failure("首日已过，请确认新的日期。", 2)
    when = datetime.fromisoformat(f"{first.isoformat()}T{at}").replace(tzinfo=BEIJING)
    utc = when - timedelta(hours=8)
    if mode == "github":
        title = "GitHub 私有仓库"
        trigger = f"首次对应 UTC {utc:%Y-%m-%d %H:%M}，每日 UTC cron 为 `{utc.minute} {utc.hour} * * *`。调度可能延迟。"
        operations = "只在专用私有仓库运行。在 Actions 查看任务与回执，停用工作流可暂停后续触发。"
    elif mode == "docker":
        title = "常开 Linux 主机"
        trigger = "以北京时间执行每日任务。检查主机时钟、持久化状态目录、出口网络和进程重启设置。"
        operations = "在主机查看运行日志和状态目录中的回执，停止对应 Compose 服务可暂停。"
    else:
        title = "本机运行"
        trigger = "保持设备在线并确认系统时区。按北京时间设置本机定时器，设备关机期间不会执行。"
        operations = "使用本机程序的回执查询功能。暂停系统任务或关闭前台常驻程序可停止后续触发。"
    note = "今天的时刻已经到达，请先核实当日群消息，必要时推迟首日。" if when <= stamp else "先确认旧任务的最后一次投递。"
    return f"""# AIHOT飞书机器人 · 晨报交接清单

**{title}** · 首日 {first.isoformat()} · 每天北京时间 {at}

{trigger}

- [ ] {note}
- [ ] 由运行端管理员确认目标群，检查网络和独立回执存储。
- [ ] 核对预览中的前三名、详情链接、信源数及进展时间。
- [ ] 停旧任务，确认授权后只启用一个发送端。当天只投递一次。
- [ ] {operations}
- [ ] 遇到超时先查群。当日结果不明确时不自动重发。

此文件只记录计划。没有执行部署、启动计划或发送消息。
"""


def main():
    p = argparse.ArgumentParser(allow_abbrev=False)
    sub = p.add_subparsers(dest="mode", required=True)
    demo = sub.add_parser("demo")
    demo.add_argument("--html", action="store_true")
    demo.add_argument("--at", type=clock_value, default="08:07")
    preview = sub.add_parser("preview")
    preview.add_argument("--html", action="store_true")
    preview.add_argument("--draft", action="store_true")
    handoff = sub.add_parser("plan")
    handoff.add_argument("target", choices=("github", "docker", "local"))
    handoff.add_argument("--at", type=clock_value, default="08:07")
    handoff.add_argument("--start", type=date.fromisoformat)
    args = p.parse_args()
    home = Path(os.getenv("AIHOT_PREVIEW_HOME") or Path.home() / ".morning-preview-v1").expanduser().resolve()
    with exclusive(home):
        if args.mode == "plan":
            note = plan(args.target, args.at, args.start, now())
            dest = home / "handoff.md"
            atomic(dest, note.encode("utf-8"))
            print(note)
            print(dest)
            return
        synthetic = args.mode == "demo"
        if synthetic:
            stamp = datetime.fromisoformat("2025-01-01T" + args.at).replace(tzinfo=BEIJING)
            items = demo_items(stamp)
        else:
            items = fetch(home)
            stamp = now()
        print_preview(items, stamp, synthetic)
        if args.html:
            save_report(home, items, demo_rows(stamp) if synthetic else [], stamp, demo=synthetic)
        if not synthetic and args.draft:
            dest = home / "post.json"
            atomic(dest, encode(rich_post(items, stamp)))
            print(f"已保存未签名草稿 {dest}，未发送。")


if __name__ == "__main__":
    try:
        main()
    except Failure as error:
        print(str(error), file=sys.stderr)
        sys.exit(error.code)
    except Exception:
        print("无法完成处理，请检查本地写入权限及网络。", file=sys.stderr)
        sys.exit(1)
