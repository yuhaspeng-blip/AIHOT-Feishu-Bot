"""Export the runtime from an installed skill, with no copying of user state."""
from datetime import datetime, timedelta
from pathlib import Path

from brief import Failure, encode
from ledger import empty

BASE = Path(__file__).resolve().parent
TEMPLATES = BASE.parent / "templates"
RUNTIME = ("morning.py", "brief.py", "feishu.py", "files.py", "ledger.py", "private_store.py", "network.py", "report.py",
           "report.html", "setup_window.py")


def cron(at):
    bj = datetime.strptime(at, "%H:%M")
    result = []
    for offset in (0, 20):
        when = bj + timedelta(minutes=offset)
        if when.date() == bj.date():
            utc = when - timedelta(hours=8)
            result.append(f'    - cron: "{utc.minute} {utc.hour} * * *"')
    return "\n".join(result)


def export_files(target, at, start=None):
    if target not in ("github", "docker", "local"):
        raise Failure("未知部署方式。", 2)
    files = {"scripts/" + n: (BASE / n).read_bytes() for n in RUNTIME}
    files[".gitignore"] = (TEMPLATES / "runtime.ignore").read_bytes()
    guide = (BASE.parent / "references" / f"{target}.md").read_text(encoding="utf-8")
    utc = (datetime.strptime(at, "%H:%M") - timedelta(hours=8)).strftime("%H:%M")
    guide = guide.replace("默认北京时间 08:07，对应 UTC 00:07", f"本包设定北京时间 {at}，对应 UTC {utc}")
    guide = guide.replace("默认 08:07", f"此包设为 {at}").replace("--at 08:07", "--at " + at)
    plan = f"每天北京时间 **{at}**"
    if start:
        plan += f"，计划首日 **{start}**"
        guide = guide.replace("YYYY-MM-DD", start)
    else:
        plan += "，首日待确认"
    handoff = (f"# AIHOT飞书机器人 · {target}\n\n{plan}。导出未启动计划。\n\n"
               "- [ ] 核对目标群、旧任务和当天已有消息。\n"
               "- [ ] 本人录入机密，检查运行环境与飞书配置。\n"
               "- [ ] 确认首日、暂停旧任务，再启用本运行端。\n"
               "- [ ] 核对首条群消息和数字回执，记录暂停方法。\n\n")
    files["README.md"] = (handoff + guide).encode()
    if target == "github":
        files["scripts/github_store.py"] = (BASE / "github_store.py").read_bytes()
        files[".morning/ledger.json"] = encode(empty()) + b"\n"
        workflow = (TEMPLATES / "delivery.yml").read_text(encoding="utf-8")
        workflow = workflow.replace("__CRON__", cron(at)).replace("__AT__", at)
        files[".github/workflows/delivery.yml"] = workflow.encode("utf-8")
    elif target == "docker":
        for source, dest in (("Dockerfile", "Dockerfile"), ("docker.ignore", ".dockerignore"),
                             ("compose.yml", "compose.yml")):
            files[dest] = (TEMPLATES / source).read_bytes().replace(b"__AT__", at.encode("ascii"))
    return files


def export(target, directory, at, start=None):
    files = export_files(target, at, start)
    directory = directory.expanduser().resolve()
    try:
        directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    except FileExistsError:
        raise Failure("目标目录已存在，请选择新的空路径。升级时保留原有状态和首日设置。", 2) from None
    for name, data in files.items():
        dest = directory / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as stream:
            stream.write(data)
    if target == "docker":
        (directory / "state").mkdir(mode=0o700)
    print(f"已导出 {target} 运行目录 {directory}（北京时间 {at}）。未配置凭据、未联网或启用计划。")
