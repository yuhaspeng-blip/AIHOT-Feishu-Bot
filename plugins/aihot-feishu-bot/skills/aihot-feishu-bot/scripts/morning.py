#!/usr/bin/env python3
"""Three ranked stories in one Feishu post. Python standard library only."""
import argparse
from datetime import date, datetime
import os
from pathlib import Path
import re
import sys
import time

from brief import BEIJING, Failure, demo_items, now, top_three
from ledger import Local, deliver, status
from network import fetch, load_cache
from private_store import configure, exclusive, home_dir, load_config
from report import demo_rows, print_preview, save_report


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse would otherwise echo e.g. a webhook accidentally pasted as an argument.
        self.exit(2, "参数错误。请查看 --help，凭据不能通过命令行传递。发送必须明确加 --confirm-send。\n")


def day_value(text):
    if date.fromisoformat(text).isoformat() != text:
        raise ValueError
    return text


def time_value(text):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", text):
        raise ValueError
    return text


def parser():
    p = Parser(description="AIHOT飞书机器人 · 按北京时间运行。默认不会发送消息。", allow_abbrev=False)
    sub = p.add_subparsers(dest="action", required=True)
    def command(name, help_text):
        return sub.add_parser(name, help=help_text, allow_abbrev=False)
    for name, caption in (("demo", "离线示例"), ("preview", "仅读取 AIHOT 榜单")):
        c = command(name, caption)
        c.add_argument("--html", action="store_true", help="同时生成本地 HTML 快照")
        if name == "demo":
            c.add_argument("--at", type=time_value, default="08:07", help="演示的北京时间 HH:MM")
    command("status", "离线查看最近 7 个投递日的回执")
    command("report", "从回执和有效缓存生成本地 HTML，不联网")
    command("check", "只检查本机凭据格式，不联网")
    c = command("configure", "在交互终端录入凭据，不发送")
    c.add_argument("--window", action="store_true", help="Windows 本机隐藏输入窗口，需 Tk")
    c.add_argument("--replace", action="store_true", help="确认轮换本机凭据")
    c.add_argument("--private-file", action="store_true", help="仅 macOS/Linux，明确同意 0600 明文文件")
    for name, caption in (("send", "手动投递当天晨报"), ("retry-rejected", "仅重试今天明确被拒的投递"),
                          ("daily", "到点后执行一次，供系统定时器调用"), ("watch", "前台常驻，按日执行")):
        c = command(name, caption)
        c.add_argument("--confirm-send", action="store_true", required=True, help="明确授权真实投递")
        if name in ("send", "retry-rejected"):
            c.add_argument("--prompt", action="store_true", help="在本人终端隐藏输入，仅本次使用")
        else:
            c.add_argument("--at", type=time_value, default="08:07", help="北京时间 HH:MM")
            c.add_argument("--start", type=day_value, required=True, help="首个投递日 YYYY-MM-DD")
    if Path(__file__).with_name("exporter.py").is_file():
        c = command("export", "导出可独立运行的干净目录，不复制任何凭据或回执")
        c.add_argument("target", choices=("github", "docker", "local"))
        c.add_argument("directory", type=Path)
        c.add_argument("--at", type=time_value, default="08:07", help="北京时间 HH:MM")
        c.add_argument("--start", type=day_value, help="将确认的首日写入交接说明，不启用计划")
    if Path(__file__).with_name("github_store.py").is_file():
        c = command("github", "仅限导出的 GitHub Actions 工作流")
        c.add_argument("mode", choices=("init", "status", "probe", "check", "daily", "send", "retry-rejected"))
        c.add_argument("--at", type=time_value, default="08:07")
        c.add_argument("--confirm-send", action="store_true")
    return p


def show_check(home):
    _, source = load_config(home)
    print(f"凭据格式通过（{source}）。未联系飞书，无法据此确认签名或群设置。")


def watch(home, at, start):
    """Run in foreground. No hidden service installation. Three bounded pre-POST attempts."""
    show_check(home)
    print(f"北京时间 {at}，首日 {start}。结束进程即可暂停。", flush=True)
    completed = None
    attempts = 0
    last_day = None
    retry_after = 0
    while True:
        stamp = now()
        day = stamp.date().isoformat()
        if day != last_day:
            last_day, attempts, retry_after = day, 0, 0
        if (day >= start and stamp.strftime("%H:%M") >= at
                and completed != day and time.monotonic() >= retry_after):
            try:
                with exclusive(home):
                    msg, code = deliver(Local(home), home, "daily", at, start)
            except Failure as error:
                msg, code = str(error), error.code
            print(f"{stamp:%Y-%m-%d %H:%M:%S}  {msg}", flush=True)
            attempts += 1
            if code in (3, 6) and attempts < 3:
                retry_after = time.monotonic() + 300
            else:
                completed = day
        time.sleep(max(1, min(30, 60 - now().second)))


def github(args, home):
    from github_store import GitHub
    mode = args.mode
    env = os.environ
    if mode != "daily" and env.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        raise Failure("仅手动触发可进行此操作。", 2)
    if mode in ("daily", "send", "retry-rejected"):
        if not args.confirm_send:
            raise Failure("缺少投递授权。", 2)
        if mode == "daily":
            if env.get("AIHOT_ENABLED") != "true" or env.get("GITHUB_EVENT_NAME") != "schedule":
                raise Failure("定时投递未启用。", 2)
            try:
                start = day_value(env.get("AIHOT_START", ""))
            except ValueError:
                raise Failure("请设置首日 AIHOT_START（YYYY-MM-DD）。", 2) from None
        else:
            start = None
    store = GitHub(initialize=(mode == "init"))
    code = 0
    outcome = ""
    if mode == "init":
        outcome = "已创建独立回执分支 brief-state。初始化操作不会开启计划。"
    elif mode == "probe":
        # Check the actual runner's egress and write permission without accessing Feishu secrets.
        fetch(home, store)
        store.save()
        outcome = "AIHOT 前三名校验和回执分支写入通过，未连接飞书。"
    elif mode == "check":
        show_check(home)
        outcome = "飞书凭据格式通过，未发消息。"
    elif mode != "status":
        outcome, code = deliver(store, home, mode, args.at, start)
    receipt = status(store)
    if outcome:
        print(outcome)
    print(receipt)
    # No ranking titles, URLs, secrets or remote error strings enter logs or Markdown.
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fp:
            fp.write("### AIHOT飞书机器人 · 回执（北京时间）\n\n" + outcome + "\n\n```text\n" + receipt + "\n```\n")
    return code


def main(argv=None):
    args = parser().parse_args(argv)
    action = args.action
    home = home_dir()
    if action == "export":
        from exporter import export
        export(args.target, args.directory, args.at, args.start)
        return 0
    if action == "demo":
        stamp = datetime.fromisoformat("2025-01-01T" + args.at).replace(tzinfo=BEIJING)
        items = demo_items(stamp)
        print_preview(items, stamp, demo=True)
        if args.html:
            save_report(home, items, demo_rows(stamp), stamp, demo=True)
        return 0
    if action == "watch":
        return watch(home, args.at, args.start)
    if action == "configure" and args.window:
        if os.name != "nt" or args.private_file or args.replace:
            raise Failure("此窗口仅用于 Windows DPAPI，轮换已有配置须在窗口内确认。", 2)
        from setup_window import launch
        return launch(home)
    with exclusive(home):
        if action == "github":
            return github(args, home)
        if action == "configure":
            configure(home, args.private_file, args.replace)
        elif action == "check":
            show_check(home)
        elif action == "status":
            print(status(Local(home)))
        elif action == "preview":
            items = fetch(home)
            stamp = now()
            print_preview(items, stamp)
            if args.html:
                save_report(home, items, Local(home).data["runs"], stamp)
        elif action == "report":
            cache = load_cache(home / "ranking.json")
            fresh = cache and 0 <= time.time() - cache["at"] < cache["ttl"]
            items = top_three(cache["response"]) if fresh else []
            save_report(home, items, Local(home).data["runs"], now())
        else:
            message, code = deliver(Local(home), home, action, getattr(args, "at", "08:07"),
                                    getattr(args, "start", None), getattr(args, "prompt", False))
            print(message)
            return code
    return 0


def run(argv=None):
    try:
        return main(argv)
    except Failure as err:
        print(str(err), file=sys.stderr)
        return err.code
    except KeyboardInterrupt:
        print("运行已中断，请用 status 核对最后回执。", file=sys.stderr)
        return 130
    except Exception:
        print("运行失败。检查状态目录权限、存储空间和回执，核实后再操作。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(run())
