<p align="center"><img src="plugins/aihot-feishu-bot/assets/icon.png" width="84" alt="日出与三行晨报"></p>

# AIHOT飞书机器人

**AIHOT Feishu Bot** · [下载 v1.0.0](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/tag/v1.0.0) · [离线示例](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/demo.html) · [配置向导](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/start.html) · [问题反馈](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/issues)

**每天北京时间 08:07，把 AIHOT 热点榜的前三名合成一条飞书富文本。** 时间可改，名次按原榜保留。点标题进入详情，能看到信源数、最近进展和可用的事件脉络。

Yuhas · 1.0.0 · Python 3.10+ · 仅用标准库 · 无需模型密钥

技能负责与用户确认部署方式、目标群和首日。日常抓取、签名和投递由独立 Python 进程完成，关闭对话不会影响已部署的任务。用户自行保管 Webhook 和密钥，无需公共中转站。

![离线效果示例，标题和回执均为模拟数据](docs/preview.png)

## 先看效果

如果拿到的是发布文件，双击 `demo.html` 即可查看模拟晨报和回执，无需安装 Python。只需配置运行时间时打开 `start.html`。

**第一次用？** 下载后在本机双击 [配置向导](docs/start.html)，选择运行端、北京时间和首日。把生成的请求粘贴到装好技能的 Codex 或 WorkBuddy。向导不需要密钥，也不会自动部署。GitHub 预览 HTML 时可先下载原文件。

已安装技能时，直接说“给我看一份离线晨报，先不要发送”。也可以在源码根目录运行下面的命令。若系统命令是 `python3`，请相应替换。

```sh
python -B -X utf8 plugins/aihot-feishu-bot/skills/aihot-feishu-bot/scripts/morning.py demo --html
python -B -X utf8 plugins/aihot-feishu-bot/skills/aihot-feishu-bot/scripts/morning.py preview --html
```

第一条用模拟数据，不联网。第二条只请求 [AIHOT 公开榜单](https://aihot.news/hot)，不用飞书凭据。浏览器打开命令输出的 HTML 路径即可。需要自定义演示时间时可加 `--at 07:50` 到 `demo` 命令。

## 安装技能

| 入口 | 做法 |
| --- | --- |
| Codex 完整插件 | 执行下方命令从 GitHub 安装，或下载[含本地市场的源码包](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/aihot-feishu-bot-source-1.0.0.zip)。 |
| WorkBuddy | 在“技能 → 添加技能 → 上传技能”选择 [WorkBuddy 技能 ZIP](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/aihot-feishu-bot-workbuddy-1.0.0.zip)。 |
| 支持 Agent Skills 的其他应用 | 解压[通用技能 ZIP](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/aihot-feishu-bot-skill-1.0.0.zip) 到名为 `aihot-feishu-bot` 的技能目录，保持 `SKILL.md` 位于该目录根层。 |
| 只想部署 | 解压[私有运行包](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/aihot-feishu-bot-private-1.0.0.zip)，按其中的 README 配置私有运行仓库。 |
| Codex 公开目录送审包 | [预览与编排版](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/aihot-feishu-bot-directory-1.0.0.zip)可生成本机预览、未签名草稿和交接计划。实际运行由自己的独立程序负责。 |

```sh
codex plugin marketplace add yuhaspeng-blip/AIHOT-Feishu-Bot
codex plugin add aihot-feishu-bot@yuhas-tools
codex plugin list -m yuhas-tools --json
```

若使用本地源码，在含 `.agents` 的源码根目录将第一条命令改为 `codex plugin marketplace add .`。[单插件 ZIP](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot/releases/download/v1.0.0/aihot-feishu-bot-codex-1.0.0.zip) 供已有插件市场集成。若只有源码没有 ZIP，在仓库根目录运行 `python -B tools/build.py` 后查看 `dist/`。详见 [Codex 插件说明](https://developers.openai.com/plugins/build/plugins) 和 [WorkBuddy 技能说明](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)。

下文以完整技能为例。用于 OpenAI 公开送审的「AIHOT飞书机器人 · 预览与编排」仅提供 `demo`、`preview`、`plan`。可用 `preview --draft` 在本地生成未签名的 `post.json`，用 `plan github --at 08:07` 生成交接清单。此版本不包含凭据管理、群发或远端写入代码。正式推送请使用独立运行包或完整本地版。

## 选择一个运行端

| 用户的情况 | 建议方式 | 看回执的地方 |
| --- | --- | --- |
| 电脑经常关机，无服务器 | [私有 GitHub Actions](plugins/aihot-feishu-bot/skills/aihot-feishu-bot/references/github.md)，可接受排队延迟 | 私有仓库 Actions 的 Summary |
| 有常开的 Linux 主机，或群有固定出口要求 | [Docker Compose](plugins/aihot-feishu-bot/skills/aihot-feishu-bot/references/docker.md)，容器无入站端口 | `state` 下的回执或按需生成的 HTML |
| 希望本地处理或只发一次 | [本机 Python](plugins/aihot-feishu-bot/skills/aihot-feishu-bot/references/local.md)，长期定时需设备在线 | `status`、`report` 或 `preview --html` |

让技能帮忙时可直接说下面这句话。

> 请帮我把 AIHOT 晨报迁到自己的私有 GitHub 仓库，每天北京时间 08:07 推到原来的飞书群。今天已发过，明天开始。我自己在平台里填密钥，先帮我生成文件并检查配置。

也可以直接导出一份独立运行目录。把 `github` 换成 `local` 或 `docker` 可切换方案。首日明确时加 `--start YYYY-MM-DD`，具体日期会写入交接清单。未给日期时，清单会提示确认首日。

```sh
python -B -X utf8 plugins/aihot-feishu-bot/skills/aihot-feishu-bot/scripts/morning.py export github ../my-aihot --at 08:07
```

1. 在目标群创建飞书自定义机器人并开启签名校验。按导出的 README 在本人设备或平台 Secrets 填写 Webhook、签名密钥和可选关键词。不要把这些值发给模型或写进仓库。
2. 私有 GitHub 仓库可先运行 `init`、`probe` 检查网络和回执写入。`check` 仅核对飞书凭据格式。需要验证真实投递时，明确选定群并授权一次发送。启用定时前先停旧任务，确认今天是否发过。**同一群只启用一个运行端**，不同端不共享发送记录。
3. 已投递的日期会跳过。超时或结果不明时查群，不自动重发。飞书 `code=0` 表示接口接受，不能证明群成员已读。详见 [迁移与故障处理](plugins/aihot-feishu-bot/skills/aihot-feishu-bot/references/operations.md)。

## 开发与发布

```sh
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 tools/build.py
python -B -X utf8 tools/verify.py
```

提交和拉取请求触发跨平台测试与容器验证。维护者在本仓库推送匹配的版本标签时，所有验证通过后才会生成 GitHub Release。流程不会触发飞书投递。详见 [发布清单](docs/PUBLISH.md)、[审核演示](docs/REVIEW.md) 和 [隐私说明](docs/PRIVACY.md)。

## 来源与适用范围

本项目由 Yuhas 独立开发，与 AIHOT、飞书或分发平台无隶属关系。数据基于 [AIHOT JSON 规范](https://aihot.news/openapi-v1.json) 的 `GET /api/v1/hot-topics`。签名和消息格式遵循 [飞书自定义机器人指南](https://open.feishu.cn/document/client-docs/bot-v3/add-custom-bot)。

适用于个人非商业、公益非商业和组织内部使用。商业服务、收费插件、客户交付、对外提供数据或公开镜像等场景，请先按 [AIHOT 使用规则](https://aihot.news/terms) 确认并取得所需书面许可。发布包不包含实际榜单或官方品牌素材。
