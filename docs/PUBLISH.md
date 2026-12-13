# 发布清单 · AIHOT飞书机器人 1.0.0

**AIHOT Feishu Bot** 由 **Yuhas** 维护。对外分发程序和模拟演示，用户自己持有凭据和运行环境。本仓库暂未提供开源许可证，也不包含数据源的商业授权。若用于商业交付或公开数据服务，请先阅读 [AIHOT 公开使用规则](https://aihot.news/terms)。

## 从干净源码生成

在仓库根目录使用 Python 3.10+。构建、验证和测试仅使用标准库。

```sh
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 tools/build.py
python -B -X utf8 tools/verify.py
```

工具只从 `tools/build.py` 中列出的文件生成包。验证会逐项比对归档内容、摘要与可见入口，并在临时目录中离线试跑。`dist` 不入库。不要直接压缩工作区、缓存、旧站点目录或生产目录。

| dist 文件 | 用途与入口 |
| --- | --- |
| `aihot-feishu-bot-source-1.0.0.zip` | GitHub 项目源码，根目录含 README、`.agents` 和测试及发布工作流。 |
| `aihot-feishu-bot-codex-1.0.0.zip` | **完整本地插件**，含飞书投递程序。适合已有市场的维护者解压至 `plugins/aihot-feishu-bot` 并注册。首次用 CLI 试装请选含市场清单的 `source` 包。 |
| `aihot-feishu-bot-directory-1.0.0.zip` | **OpenAI 公开目录 Skills only 送审包**，含 `.codex-plugin/plugin.json`、`skills` 和图标。预览、草稿、交接计划，独立于签名与投递。 |
| `aihot-feishu-bot-workbuddy-1.0.0.zip` | WorkBuddy 技能市场上传和本地导入，根层 `SKILL.md` 带中英文资料、版本与作者。 |
| `aihot-feishu-bot-skill-1.0.0.zip` | 通用 Agent Skills 包，根层 `SKILL.md`。手动安装时解压到 `aihot-feishu-bot` 文件夹。 |
| `aihot-feishu-bot-private-1.0.0.zip` | 用户的独立运行仓库。初始回执为空，定时投递默认关闭。无需部署公共后台。 |
| `start.html` | 独立离线向导，发给新用户选择运行方式与首日。无需服务器，不收集飞书凭据。 |
| `demo.html` | 双击查看模拟晨报与回执，无需安装 Python，不含实际榜单或群信息。 |
| `icon.png`、`SHA256SUMS.txt` | 512 × 512 独立图标及文件完整性摘要。 |

## GitHub

1. 从 `source` 包解压到独立目录，保留点开头的目录。先核对上面的三条命令。`git status` 与 `git diff --cached --stat` 中不得出现个人文件或密钥。已有本地 Git 仓库时沿用现有仓库。新仓库可用 `git init -b main`。
2. 检查希望公开的作者身份、邮箱、许可、可见性及仓库名称。发布前确认目标账户和远端。示例命令会向外部发布，只有确认后才执行。使用自己的真实 GitHub 仓库地址。
3. 公开项目只放源码和测试、发布工作流。GitHub Release 附加上表中的分发文件和摘要。仓库名称与作者展示名可以不同。

```sh
git add .agents .github .gitattributes .gitignore README.md docs packaging plugins tests tools
git diff --cached --stat
git commit -m "Release AIHOT Feishu Bot 1.0.0"
git remote add origin https://github.com/OWNER/REPO.git
git push -u origin main
```

若已经建立初始提交或关联了远端，跳过对应步骤。不要推送 `brief-state`、生产回执或用户机密。本仓库不包含实际推送计划，用户从 `private` 包或 `export github` 创建另一个私有仓库。

在已发布仓库的 Actions 中手动触发 **Verify packages**，Linux 作业通过后可下载 `aihot-feishu-bot-packages`，保留 7 天。手动测试只生成临时附件。

**发布正式版本**。在 [项目仓库](https://github.com/yuhaspeng-blip/AIHOT-Feishu-Bot) 的 `main` 验证通过后，核对插件版本、[本版说明](RELEASE.md)、下载链接和隐私说明。确认要公开分发时，为已测试的提交创建匹配版本的标签并单独推送，例如 `git tag -a v1.0.0 -m "AIHOT Feishu Bot v1.0.0"` 和 `git push origin refs/tags/v1.0.0`。使用新版本号，不移动已有标签。

只有本公开仓库推送版本标签且 Issues 可用时，跨平台测试及 Docker 检查通过后才会执行写入 Release 的作业。它核对版本、为送审包填入真实网址、重新构建并校验摘要，再用 [GitHub CLI](https://cli.github.com/manual/gh_release_create) 上传十个文件。普通推送和拉取请求仅需读取权限。任何方式都不会提交商城或向飞书投递。

普通本地构建默认不为送审版填写公开网址。准备正式送审时，先核对主页、隐私页和 Issues 在退出登录时也能打开。手动构建时选择 `main` 分支并勾选 `public_links`，工作流会用当前 GitHub 仓库名称为送审包补齐链接，再校验并打包。此选项只适用于已启用 Issues 的公开仓库。也可按下方命令在本机构建。

## Codex 与 ChatGPT 桌面端

- **试装**。在源码根目录执行 `codex plugin marketplace add .`、`codex plugin add aihot-feishu-bot@yuhas-tools` 和 `codex plugin list -m yuhas-tools --json`。使用自己发布的 GitHub 地址时，可改用 `codex plugin marketplace add OWNER/REPO`。在新对话按 [审核演示](REVIEW.md) 验证。详见 [插件打包与本地市场](https://developers.openai.com/plugins/build/plugins)。
- **公开目录版本**。按 [插件准则](https://developers.openai.com/plugins/plugin-guidelines) 核对第三方集成、访问凭据、公开隐私政策和客服渠道。选择 `directory` ZIP。该包只访问公开榜单，支持编辑前准备、生成未签名飞书富文本和本机交接计划。它不读取密钥，不连接飞书，不写入远端。不要把完整本地版描述为公开目录版的功能。
- **补充发布资料**。在真实公开 GitHub 仓库启用 Issues 或另行提供可达的支持渠道。核对 `main` 分支上的 [隐私说明](PRIVACY.md) 已公开可访问且符合实际。将下方 OWNER/REPO 换为本人的公开仓库名，重建送审包并验证。它只在本地填入主页、隐私和支持链接，不会上线。未传该参数的包不会虚构网址，适合本地试装和上传草稿。

```sh
python -B tools/build.py --github-repo OWNER/REPO
python -B tools/verify.py --github-repo OWNER/REPO
```

- **上传**。进入 [OpenAI Plugins](https://platform.openai.com/plugins)，选择具有提交权限的组织与已验证的开发者身份。选择只包含技能的路径并上传 `directory` ZIP。使用本地执行器标识 `requires_local_executor`。包内没有 MCP、应用引用或生命周期钩子。公开的开发者署名由平台验证身份决定。若本地执行器字段被拒绝，按 [桌面插件指引](https://developers.openai.com/plugins/deploy/desktop-only) 核实组织权限。
- **提交**。检查元数据与技能扫描结果，修复后重传，完成声明并提交审核。通过后再选择发布。具体以 [提交指南](https://developers.openai.com/plugins/deploy/submission) 和 [错误清单](https://developers.openai.com/plugins/deploy/submission-errors) 为准。成功生成 ZIP 或本地安装都不等于公开上架。

## WorkBuddy

1. 本机试装时，在 [技能页面](https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market) 按“添加技能 → 上传技能”选择 `workbuddy` ZIP。
2. 公开上架时登录 [WorkBuddy 开放平台](https://open.workbuddy.cn/)，按 [入驻指引](https://open.workbuddy.cn/docs) 完成个人或企业身份认证。选择“技能”类型，在对应入口上传 `workbuddy` ZIP，按平台提示单独上传 `icon.png`。不要把插件清单 ZIP 交给技能入口。
3. 检查 `aihot-feishu-bot` 标识、署名 Yuhas、中英文展示名与三组示例，确认计费设置、支持渠道和网络权限说明，再提交审核。详见 [技能结构要求](https://open.workbuddy.cn/docs/skill)。如标识冲突，先核实归属，统一更新技能目录、清单与测试，再重新构建。

## 升级与必要资料

- 插件版本和作者来自 `plugins/aihot-feishu-bot/.codex-plugin/plugin.json`。WorkBuddy 文案来自 `packaging/workbuddy.json`，技能正文和运行时代码共用同一来源。发新版时同步更新展示文档、运行时客户端版本及审核记录。
- [隐私说明](PRIVACY.md) 可用作仓库隐私页面。若平台要求联络人或公开网址，请使用发布者实际维护的渠道，勿填入用户的私有运行站点。
- 升级运行端先停旧任务，保留回执及原始首日。不要把示例空回执覆盖到生产分支。更换技能包不会自动替换用户已经导出的独立程序。
