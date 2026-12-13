## 本机运行

使用受支持的 Python 3.10 或更高版本。以下命令从导出目录执行，macOS/Linux 可将 `python` 换为 `python3`。默认按北京时间运行，不依赖电脑时区。

```sh
python -B -X utf8 scripts/morning.py demo --html
python -B -X utf8 scripts/morning.py preview --html
python -B -X utf8 scripts/morning.py status
```

第一条完全离线，第二条只请求 AIHOT，第三条只查看当前状态目录。输出的 HTML 是静态快照，没有网络监听。随时可用 `report` 从有效缓存和回执重新生成。过期榜单不会冒充实时数据。

### 用户本人输入

- 只发一次且已明确要发时，在本人终端运行 `python -B -X utf8 scripts/morning.py send --prompt --confirm-send`。隐藏输入的 Webhook、签名密钥和可选群关键词仅用于本次发送。
- Windows 推荐运行 `python -B -X utf8 scripts/morning.py configure --window`，在本机窗口隐藏输入。没有 Tk 时去掉 `--window`，在本人终端录入。凭据用当前用户 DPAPI 加密。其他同账户程序仍可能读取。换机后需重新录入，旧版的加密文件不会被读取。
- macOS/Linux 优先让密钥管理器注入 `FEISHU_WEBHOOK`、`FEISHU_SECRET`、可选的 `FEISHU_KEYWORD`。也接受单一 `FEISHU_CONFIG` JSON 或 `FEISHU_CONFIG_FILE` 绝对路径，字段为 `hook`、`secret` 和可选 `keyword`。仅使用一种方式。输入文件须为当前用户拥有的普通文件，权限 0600 或 0400。
- macOS/Linux 若决定在本机落盘，可在本人终端使用 `configure --private-file`。这是权限 0600 的**未加密**文件，需要状态目录权限 0700，注意备份与磁盘安全。覆盖已有凭据需加 `--replace`。
- 凭据设置成功后，运行 `python -B -X utf8 scripts/morning.py check`。格式正确不代表飞书已经验签。不要把密钥贴进聊天、命令、环境样例、截图或仓库。

### 定时与暂停

用户授权后才能实际发到群。`send --confirm-send` 立即发送，`daily --start YYYY-MM-DD --at 08:07 --confirm-send` 供系统定时器到点调用一次。日期和时间需替换为确认值。前台持续运行示例如下。

```sh
python -B -X utf8 scripts/morning.py watch --at 08:07 --start YYYY-MM-DD --confirm-send
```

`watch` 需要进程和设备保持运行，关闭终端或按 Ctrl+C 停止，重启后需重新启动。过点启动会尝试当天补发，首日设为明天可避免今天发送。获取榜单或本地锁失败时，最多再检查两次，每次间隔 5 分钟，同时遵守更长的限流时间。已发起飞书请求后不会自动重试。

默认状态目录为 `~/.aihot-feishu-v1`，可通过 `AIHOT_HOME` 指定个人专用目录。每个群单独一个目录，命令和调度器应在同一账户、同一目录运行。不要把目录设在仓库、云同步文件夹或安装缓存中。换机先停旧任务、查回执，再迁移程序并重新录入凭据，首日建议次日。
