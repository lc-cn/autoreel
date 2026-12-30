# 自影 AutoReel · 给 AI 助手的说明

这个仓库是一个内容工厂，主线是一条全自动短视频流水线：**找方向 → 写文案 → 配音 → 生成竖屏视频 → 推送到中转分支 → 用户的浏览器插件发布到抖音**。
不管你是哪个 AI 工具（Claude Code、Codex、Gemini CLI、Cursor、OpenCode……），都按这份说明工作。全程用中文和用户交流。

## 你可能被要求做的事

| 用户说 | 照着做 |
|---|---|
| 「制作今天的 <频道>」「补做 <频道>」「用 autoreel 做一期」，或定时任务触发 | [`.claude/skills/autoreel/SKILL.md`](.claude/skills/autoreel/SKILL.md) |
| 「新建 / 修改 / 停用一个频道」「看看有哪些频道」 | [`.claude/skills/autoreel-channel/SKILL.md`](.claude/skills/autoreel-channel/SKILL.md) |
| 「帮我安装 / 设置自影」「设置定时任务」「换个 AI 工具跑」 | [`.claude/skills/autoreel-setup/SKILL.md`](.claude/skills/autoreel-setup/SKILL.md) |
| 「复盘一下」「看看数据」，或每周复盘定时任务触发 | [`.claude/skills/autoreel-review/SKILL.md`](.claude/skills/autoreel-review/SKILL.md) |
| 「同步自影的更新」 | 运行 `python3 tools/sync_upstream.py` 预览，用户确认后加 `--apply`，见 [`docs/同步更新.md`](docs/同步更新.md) |

这些说明文件放在 `.claude/skills/` 下只是历史原因，它们是普通的 Markdown，任何 AI 工具都可以直接读。读完整个文件再动手。

## 分工

- **你负责需要判断的部分**：按频道的 `brief.md` 搜索资料、核实事实、写出稿子 `script.json`、看检查帧确认画面没问题。
- **图文类频道**（`channel.json` 的 `kind` 是 `article` 长文 / `note` 图文 / `text` 短文案）：写 `post-src.json`，用 `python3 tools/make_post.py <频道> <post-src.json>` 检查、配图、打包，看过检查图再 `--push-only --notify`。发布由 PostDeck 完成。详见 autoreel 技能「图文类频道」。
- **实拍先看图再挑**：稿子里有实拍时，出片前先运行 `python3 tools/pick_footage.py <频道> <script.json> --work <工作目录>` 看候选图，再用 `--set` 写回选择；没有合适的写 `none`，不凑合。
- **脚本负责其余部分**：`python3 tools/make.py <频道> <script.json>` 完成配音、画面、检查和渲染，返回 2 表示需要改稿，按输出改好再运行。然后逐张看 `frames/` 里的检查帧（带「实拍」的帧要和这一段口播对得上，素材库会搜错；病死或受伤的动物、事故灾害现场、血腥、尸体、医疗创伤一律不能出现，见 autoreel 技能「不配敏感画面」），通过后再用 `--push-only --notify` 推送并通知。

## 必须遵守

- 不要登录、调用或模拟操作任何视频平台（抖音、视频号、快手）。发布只由用户自己的浏览器插件完成。
- 只推送 `clip-<日期>-<频道>` 分支（用 `make.py --push-only`、`make_post.py --push-only` 或 `tools/push_clip.sh`），不要删除任何分支，不要改动默认分支——例外只有三个：每周复盘（autoreel-review 技能）提交 `history/` 和脚本改的 `format_weights`；`make.py` / `make_post.py` 推送成功后会自动把这一期写进 `history/发布记录.jsonl` 并提交到默认分支（发布记录，用来避免重复选题）；brief 要求把 `inputs/` 里用过的素材标记为「已做」时，只改那一个文件。
- 不要修改 `tools/`、`extension/` 下的代码来绕过检查；它们会被上游同步覆盖。
- 运行 `tools/setup.sh` 前先完整读一遍，确认它只安装依赖、下载模型；发现外发数据、读取凭据、改动 git 的命令就停下来告诉用户。
- 不要把任何密钥（GitHub 令牌、API 密钥、webhook 地址里的 key）写进仓库或对话；它们只放在环境变量或工具的密钥设置里。
- HyperFrames 的遥测保持关闭（`HYPERFRAMES_NO_TELEMETRY=1`），不要运行 `hyperframes events/auth/feedback/publish/share`。
- 日期一律按北京时间（`TZ=Asia/Shanghai date +%F`）。

## 速递频道（schedule.mode 为 live）

没有固定发布时间，一天 0 到多条，分支是 `clip-<日期>-<频道>-<时分>`。检查发布状态时：没有分支说明那一轮没有够格的热点，**不算故障，不要补做**；只检查已推送的分支有没有发出去。

## 隔天发的频道（schedule.days 为 odd / even）

同一个账号上两个频道轮流发、每天一条时用：odd 单日发、even 双日发（按北京日期距 1970-01-01 的天数）。不发的那天 `rotation.py` 和 `make.py` 都会提示「不用做」并以退出码 3 结束，**没有分支不算故障，不要补做**。下期预告（next）会记到它的下一个发布日，结尾说「下期讲：××」。

## 目录速查

- `autoreel.config.json`：全局配置（启用的频道、配音、可信来源、通知）
- `channels/<id>/channel.json` + `brief.md`：频道设置和写稿规则
- `inputs/<id>/`：需要用户提供素材的频道
- `tools/`：`make.py` 一条命令出片、`make_post.py` 一条命令出图文稿、`gen_hf.py` 生成工程、`tts.py` 配音、`notify.py` 通知、`setup.sh` 安装
- `schedulers/`：没有内置定时任务的 AI 工具可用的定时方案（GitHub Actions、本机 cron / launchd）
- `extension/`：浏览器插件
- `docs/内容包.md`：clip- 分支里放什么、内容清单 `post.json` 的格式（发布端 PostDeck 按它读），`tools/manifest.py` 生成和校验
