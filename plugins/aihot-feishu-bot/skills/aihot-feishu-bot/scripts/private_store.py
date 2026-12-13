"""Local state isolation. No credential is written unless configure is requested."""
import getpass
import json
import os
from pathlib import Path
import stat
import warnings

from brief import Failure, encode
from feishu import normalize_config
from files import atomic, exclusive


def home_dir():
    return Path(os.getenv("AIHOT_HOME") or Path.home() / ".aihot-feishu-v1").expanduser().resolve()


def dpapi(raw, protect):
    """Windows DPAPI in the scope of the signed-in user."""
    import ctypes as c
    from ctypes import wintypes

    class Blob(c.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", c.c_void_p)]

    buf = c.create_string_buffer(raw)
    src = Blob(len(raw), c.addressof(buf))
    dst = Blob()
    lib = c.WinDLL("crypt32", use_last_error=True)
    crypt = lib.CryptProtectData if protect else lib.CryptUnprotectData
    free = c.WinDLL("kernel32").LocalFree
    free.argtypes = [c.c_void_p]
    free.restype = c.c_void_p
    try:
        if not crypt(c.byref(src), None, None, None, None, 1, c.byref(dst)):
            raise OSError("DPAPI")
        return c.string_at(dst.data, dst.size)
    finally:
        c.memset(buf, 0, len(raw))
        if dst.data:
            c.memset(dst.data, 0, dst.size)
            free(dst.data)


def prompt():
    """Refuse getpass's visible-input fallback on a non-interactive terminal."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return normalize_config({
                "hook": getpass.getpass("飞书 Webhook（隐藏输入） ").strip(),
                "secret": getpass.getpass("签名密钥（隐藏输入） ").strip(),
                "keyword": getpass.getpass("群关键词（将显示在标题中，留空按回车） ").strip(),
            })
    except (getpass.GetPassWarning, EOFError, OSError):
        raise Failure("请在自己的交互终端输入，或通过机密管理器注入。", 2) from None


def configure(home, private_file=False, replace=False, values=None):
    if private_file != (os.name == "posix"):
        raise Failure("Windows 默认使用 DPAPI。macOS/Linux 请使用机密注入，或明确选择 --private-file 保存未加密的 0600 文件。", 2)
    if any(k in os.environ for k in ENV_KEYS):
        raise Failure("已有环境配置优先于本机凭据，请先取消该注入或直接在机密管理器中更新。", 2)
    dest = home / ("credentials.json" if private_file else "credentials.dpapi")
    if dest.exists() and not replace:
        raise Failure("本机已有凭据，确认轮换后才可加 --replace。", 2)
    if private_file and home.stat().st_mode & 0o077:
        raise Failure("保存明文需要仅本人可访问的状态目录（0700）。", 2)
    raw = encode(prompt() if values is None else normalize_config(values))
    if private_file:
        print("正在保存仅当前用户可读写的明文文件，请保护磁盘及备份。")
    else:
        encrypted = dpapi(raw, True)
        if dpapi(encrypted, False) != raw:
            raise Failure("DPAPI 自检失败，未保存。", 2)
        raw = encrypted
    atomic(dest, raw)
    print("凭据已保存，未发送消息。")


ENV_KEYS = ("FEISHU_WEBHOOK", "FEISHU_SECRET", "FEISHU_KEYWORD", "FEISHU_CONFIG", "FEISHU_CONFIG_FILE")


def read_private(path):
    path = Path(path)
    if path.is_symlink():
        raise Failure("凭据文件不能为符号链接。", 2)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 8192:
        raise Failure("凭据文件格式不符。", 2)
    if os.name == "posix" and (stat.S_IMODE(info.st_mode) not in (0o400, 0o600) or info.st_uid != os.geteuid()):
        raise Failure("凭据文件需由运行用户拥有，权限仅限本人（0600 或 0400）。", 2)
    return path.read_bytes()


def load_config(home, interactive=False):
    if interactive:
        return prompt(), "本次输入"
    env = os.environ
    groups = [any(k in env for k in ENV_KEYS[:3]), "FEISHU_CONFIG" in env, "FEISHU_CONFIG_FILE" in env]
    if sum(groups) > 1:
        raise Failure("同时检测到多组凭据，请只保留一种注入方式。", 2)
    try:
        if groups[0]:
            return normalize_config(dict(hook=env.get("FEISHU_WEBHOOK"), secret=env.get("FEISHU_SECRET"),
                                         keyword=env.get("FEISHU_KEYWORD", ""))), "分项环境变量"
        if groups[1]:
            return normalize_config(json.loads(env["FEISHU_CONFIG"])), "JSON 环境变量"
        if groups[2]:
            if not Path(env["FEISHU_CONFIG_FILE"]).is_absolute():
                raise Failure("FEISHU_CONFIG_FILE 需要指向私有配置文件的绝对路径。", 2)
            raw = read_private(env["FEISHU_CONFIG_FILE"])
            source = "注入文件"
        elif os.name == "nt":
            raw = dpapi(read_private(home / "credentials.dpapi"), False)
            source = "Windows DPAPI"
        else:
            raw = read_private(home / "credentials.json")
            source = "本机私有明文文件"
        return normalize_config(json.loads(raw)), source
    except (OSError, ValueError, TypeError, RecursionError):
        raise Failure("凭据缺失、不可读或格式错误。请在自己的终端运行 configure 或使用机密注入。", 2) from None
