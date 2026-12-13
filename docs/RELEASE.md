每天按 AIHOT 原榜顺序，将前三条热点合成一条飞书富文本。默认北京时间 08:07，支持改时间和首日。由 Yuhas 独立开发。

**先看效果**　下载 `demo.html` 和 `start.html`，在本地浏览器打开。前者展示模拟内容，后者帮你选择部署方式并生成配置请求。都不需要 Webhook。

| 想做什么 | 选择哪个附件 |
| --- | --- |
| 在 WorkBuddy 中导入技能 | `aihot-feishu-bot-workbuddy-1.0.0.zip` |
| 在 Codex 里安装完整插件 | 使用下面的命令，或解压 `aihot-feishu-bot-source-1.0.0.zip` 从本地安装 |
| 在其他 Agent Skills 应用中使用 | `aihot-feishu-bot-skill-1.0.0.zip` |
| 电脑关机也能推送 | 将 `aihot-feishu-bot-private-1.0.0.zip` 解压到自己的独立私有仓库，按 README 启用 |
| 维护现有插件市场 | `aihot-feishu-bot-codex-1.0.0.zip` 是完整单插件，`aihot-feishu-bot-directory-1.0.0.zip` 是仅预览、草稿和交接计划的送审版 |

```sh
codex plugin marketplace add yuhaspeng-blip/AIHOT-Feishu-Bot
codex plugin add aihot-feishu-bot@yuhas-tools
```

完整技能需要 Python 3.10+。支持在本机、私有 GitHub Actions 或自有 Docker 主机上运行。安装后默认不发送。Webhook 和签名密钥仅填在自己的机密管理器或本机输入窗口里。迁移时先核对当天群消息并暂停旧计划。

[安装说明](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot#readme) · [隐私说明](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/blob/main/docs/PRIVACY.md) · [反馈问题](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/issues) · [AIHOT 使用规则](https://aihot.news/terms)
