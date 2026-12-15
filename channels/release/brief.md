# 发版推广 · 找素材与写稿

这个频道不做视频。每一期是一个开源项目的一次发版：写一篇长文（技术博客、掘金、CSDN、博客园这类平台用），同时配一组图文卡片（小红书用）和一段短文案（微博、即刻用），放在同一个内容包里，由 PostDeck 按平台各取所需。出稿用 `tools/make_post.py`，不用 `make.py`。

## 做哪个项目的哪一版

- 有生产单（`autoreel.order/1`）就照单做：`input.repo` 是仓库（`owner/name`），`input.tag` 是版本号，`note` 是额外要求。
- 没有生产单时，看 `inputs/release/项目.md` 里列的仓库，挑最近 7 天内发了新版、且发布记录（`python3 tools/history.py check <仓库名> <版本>`）里没做过的一个。都没有新版就不做，不算失败。

## 找素材（只读，不改任何仓库）

1. 这一版的 Release 说明：`gh api repos/<owner>/<repo>/releases/tags/<tag>`（没有 Release 就看 `CHANGELOG.md` 里这一版的段落）。
2. 和上一版之间合并的 PR：`gh api "repos/<owner>/<repo>/compare/<上一版>...<tag>"`，挑出用户能感知的改动；纯重构、依赖升级、CI 改动一笔带过或不写。
3. README：项目一句话介绍、安装命令、最小示例。
4. 有破坏性改动（breaking change）的，必须写清楚怎么迁移。

**只写仓库里查得到的事实**：功能、数字、命令都要能在 Release、PR 或 README 里找到出处，写进 `sources`（比如「zhinjs/zhin v1.2.0 Release」「PR #123」）。没有出处的性能数字、用户数、「最快」「第一」一律不写。

## 写稿（post-src.json）

- `title`：项目名 + 版本 + 这一版最重要的一点，30 字内。例：「zhin 1.2 发布：插件可以一键从市场安装了」
- `shortTitle`：20 字内，给小红书。
- `summary`：80–150 字，说清这一版给谁解决了什么问题。
- `body`（Markdown，1200–6000 字），结构：
  1. 开头一段：这一版最值得说的 1–2 个变化，和读者有什么关系。
  2. `## 新功能`：每个功能一个 `###`，讲清用途，给最小可运行的代码或命令。
  3. `## 改进与修复`：列表，一行一条。
  4. `## 升级`：升级命令；有破坏性改动时写迁移步骤。
  5. `## 接下来`：只写 Release 或 issue 里明确写了的计划，没有就不写这一节。
  6. 结尾：仓库地址、文档地址。
- `cards`：4–6 张。第 1 张「这一版一句话」，中间每张一个亮点（标题 + 两三句话，不放代码），最后一张「怎么升级 / 去哪看」。
- `shortBody`：给图文笔记和短文案共用，150–300 字，口语化，结尾带仓库名（不放链接，平台会限流）。
- `tags`：项目名、语言或领域（如「TypeScript」「机器人框架」）；`topics`：平台话题，如「开源项目」「程序员」。

## 出稿

```bash
python3 tools/make_post.py release $W/post-src.json --date <发布日> --work $W [--order-file $W/order.json]
```

返回 2 就按提示改稿再跑。通过后逐张看 `$W/内容包/` 里的封面和卡片（字有没有溢出、有没有错字），没问题再 `--push-only --notify`。
