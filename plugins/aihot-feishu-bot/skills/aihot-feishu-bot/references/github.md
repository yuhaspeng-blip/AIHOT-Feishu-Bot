## 电脑关机也能推送

使用自己的 GitHub.com **独立私有仓库**，一仓一群。无需购买服务器、域名或开放公网接口，运行时也不需要模型。必须允许 GitHub Actions、内置令牌写入本仓库的回执分支，且执行器能访问 AIHOT 和飞书。如组织要求固定出口 IP，请改用自己的常开主机。私有仓库可能计入 Actions 用量。

### 配置流程

1. 在飞书目标群添加自定义机器人并开启签名校验。由群管理员保管 Webhook 和签名密钥。若启用了关键词，挑一个适合放在消息标题的词。
2. 将导出的目录内容推到新建的私有仓库默认分支。保留隐藏目录 `.github` 与 `.morning`。在仓库根目录应能直接看到 `scripts`。禁止把机密文件加入仓库。仅向可信维护者授予写权限，他们能改工作流。不要把这套工作流放进公共项目或原有业务仓库。
3. 打开 **Actions → AIHOT Feishu Bot → Run workflow**，选默认分支，手动运行一次 `init`。它创建 `brief-state` 分支，后续只更新该分支的 `.morning/ledger.json`。初始化不会读取飞书机密或投递。已有分支时，用 `status`，切勿删除、重建、合并或强推该分支。
4. 手动运行 `probe`。它用实际运行器读取一次公开榜单、校验前三名，并在回执分支写入下次允许访问的时间。此步骤不读取飞书凭据、不发布标题、不占用投递名额。成功后至少间隔 60 秒再试发。若运行器无法访问榜单，请检查网络与限流，或选用连通性正常的自有主机。
5. 到 **Settings → Secrets and variables → Actions → Secrets**，由本人分别填写 `FEISHU_WEBHOOK`、`FEISHU_SECRET`，按需添加 `FEISHU_KEYWORD`。本工作流只用这三项，不需要个人 GitHub 令牌。运行 `check`，检查格式与回执读取权限，不会向群发送测试消息。
6. 只在需要立刻真实投递且已核对目标群时，手动选择 `send`。它会占用今天的投递名额，即使定时开关关闭也会投递。`retry-rejected` 只用于修复后手动重试当天明确被拒绝的消息。手动选项不受首日和定时开关约束。
7. 确认旧任务已停用后，到 **Variables** 设置 `AIHOT_START` 为首个投递日（北京时间 `YYYY-MM-DD`），再将 `AIHOT_ENABLED` 设为小写 `true`。日程仅从默认分支运行。更改时间用技能重新导出并仅更新 `.github/workflows/delivery.yml`，不要重置 `brief-state`。

如果用 GitHub CLI，新建私有仓库可在确认账户和仓库名后，从导出目录执行以下命令。若目录已在 Git 仓库内，先移到独立位置。命令中的仓库名可换成用户指定的名字。不要复制旧仓库的 .git。

```sh
git init -b main
git add .github .morning .gitignore README.md scripts
git diff --cached --stat
git commit -m "Set up private morning delivery"
gh repo create my-aihot-feishu-bot --private --source=. --remote=origin --push
```

### 查看与暂停

每次运行在 **Actions → AIHOT Feishu Bot → Summary** 提供最近 7 个投递日的回执。`status` 仅查记录，不读取飞书机密。回执含北京时间、状态和错误码，Git 历史会保留旧版回执，未保存标题、凭据、签名或响应原文。配置检查通过不证明飞书接受了签名。

时刻由生成的 UTC cron 决定。默认北京时间 08:07，对应 UTC 00:07。若当天时间允许，20 分钟后还有一次检查，已接受、明确拒绝和结果不明时都不会再发。GitHub 调度有可能[排队、延迟甚至丢弃](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows)，严格准点场景请选择自己的常开主机。默认两次都错过时不补发过期日报。

将 `AIHOT_ENABLED` 设为 `false` 停止后续定时投递。检查运行中的任务是否结束，必要时在 Actions 禁用工作流，同时撤销飞书机器人或删除机密。不要在发送途中反复取消和重跑。更换运行端时两边不共享回执，建议新端次日再启用。
