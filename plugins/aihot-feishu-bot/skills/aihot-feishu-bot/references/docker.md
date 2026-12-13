## 在自己的 Linux 主机上运行

需要常开主机、Docker Engine 与 Docker Compose v2。容器只向 AIHOT 和飞书发起 HTTPS 请求，不监听端口。若飞书设置了出口 IP 白名单，请先确认主机出口符合群策略。建议按群建立独立目录，用普通账户操作。

### 由主机管理员准备

1. 将导出目录放到主机稳定路径。核对 `compose.yml` 中的北京时间，默认 08:07。`state` 必须是持久目录，属主与容器用户一致，避免使用不可靠的网络共享。若传输时空目录被省略，手动创建，权限 0700。
2. 优先让机密管理器将飞书配置注入仓库外的普通 JSON 文件。字段为 `hook`、`secret`、可选 `keyword`。文件权限 0400 或 0600，属主与容器内运行 UID 相同。也可在本人 Linux 终端运行 `AIHOT_HOME="$HOME/.morning-secrets" python3 -B -X utf8 scripts/morning.py configure --private-file` 创建 0600 **未加密**文件。请保护磁盘、快照和备份。
3. 在导出目录执行下面的命令，替换首日和路径。`FEISHU_FILE` 只填写路径。主机用户、状态目录、挂载文件的 UID 和 GID 必须匹配，使用 rootless 或用户映射时按实际调整。

```sh
export AIHOT_UID="$(id -u)" AIHOT_GID="$(id -g)"
export AIHOT_START="YYYY-MM-DD"
export FEISHU_FILE="$HOME/.morning-secrets/credentials.json"
docker compose config --quiet
docker compose build
docker compose run --rm morning check
docker compose run --rm morning preview
```

以上命令不会给群发消息。若使用 Compose 的本地 `.env` 持久保存这些变量，只保存首日、路径和 UID/GID，不保存飞书机密。`.env` 不入库。镜像中不含配置文件。

### 上线、查看与暂停

确认已授权每日投递、旧任务已停、首日正确后执行 `docker compose up -d`。若当天已经到点且首日是今天，启动后会立即尝试发送。主机休眠或停机期间无法运行。

- 用 `docker compose logs --tail 30 morning` 看进程，`docker compose exec morning python -B scripts/morning.py status` 查回执。
- 用 `docker compose exec morning python -B scripts/morning.py report` 生成 `state/report.html`，通过可信的私有文件传输查看。快照不会自动刷新。容器不会向公网发布该文件。
- `docker compose stop` 暂停。替换机密文件后用 `docker compose up -d --force-recreate` 重新挂载。迁移或重建时保留 `state` 和旧回执，避免同时运行两个实例。确认群消息后再切换。不要在发送过程中删除目录。

当主机不提供 Docker 时，可用同一目录的 `scripts/morning.py watch --at 08:07 --start YYYY-MM-DD --confirm-send`，由用户自己的进程管理器运行。此时在宿主环境设置 `AIHOT_HOME` 指向原状态目录，`FEISHU_CONFIG_FILE` 指向宿主机上的绝对路径，先停容器。
