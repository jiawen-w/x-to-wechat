# X-to-WeChat

一套面向 AI Agent 与内容创作者的开源半自动流水线：从 **X (Twitter)、微博、YouTube 及权威新闻源**自动搜集热点素材、渲染无截断长博文与中英双语高清卡片、下载视频并自动压制符合微信限制（≤ 9.5MB）的高清 GIF，按去 AI 味、零列表、图文互补规范成稿，最后通过微信公众号官方 API 一键推送并**支持原地覆盖更新草稿箱**。

内置标准 Agent Skill（`SKILL.md`），可直接接入 Antigravity、Claude Code、Cursor 等支持 Agent Skills 的工具。

## 核心特性

- **多源 4 路结构化找料**：
  - **X (Twitter)**：基于开源 [`twitter-cli`](https://github.com/jackwener/twitter-cli) 自动复用本机浏览器登录态，支持 `--has videos`、`--min-likes` 精准筛爆款，并支持 `api.fxtwitter.com` 兜底。
  - **微博（Weibo MCP）**：支持接入开源 [`mcp-server-weibo`](https://github.com/qinyuanpei/mcp-server-weibo) / `weibo-cli`，免登录走访客接口抓取微博热搜、热门讨论帖与真实评论区。
  - **权威新闻截图**：配合 Playwright 截取主流媒体报道与官方通报网页，补齐新闻现场感。
- **长博文全展开 + 海外中英双语高清卡片（`render_tweet_card.py`）**：彻底解决官方嵌入卡片折叠长博文（“显示更多”）和纯英文推文阅读门槛高的问题，以 2x Retina 清晰度完整渲染全文、中文译文区块与真实互动数据。
- **视频下载 + 微信高清 GIF 自动降档（`download_media.py`）**：优先使用 `yt-dlp` 下载最高清 MP4，通过 `ffmpeg` 两遍调色板压制高清 GIF；超 9.5MB 自动阶梯降档，同时保留编号原视频备用。
- **杂志特稿排版 + 原地覆盖草稿箱（`wechat_draft.py`）**：
  - 3px 靛蓝左竖线无序号小标题、8px 圆角配图 + 自动生成 12px 居中浅灰图注、关键数字靛蓝高亮、淡蓝灰引文框；
  - 自动剥离 Markdown 顶部 YAML frontmatter；
  - **默认原地覆盖原草稿**：首次推送后自动在文章同目录生成 `.wechat_draft.json` 记录 `media_id`，后续改稿重推自动调用微信 `draft/update` 原地更新，不堆叠重复草稿（需要另存新草稿时加 `--new`）。
- **内置去 AI 味写作红线**：配套 `SKILL.md` 固化了「严禁正文复述截图内容」「零列表」「小标题不带序号」「每段 ≤ 4 行」「零破折号滥用与套话收尾」等实测有效的编辑规则。

## 目录结构

```text
x-to-wechat/
├── SKILL.md                  # AI Agent Skill 规范文件
├── pyproject.toml            # Python 依赖声明
├── .env.example              # 微信公众号 API 凭据模板
├── scripts/
│   ├── fetch_tweet.py        # 搜推文、拉首页/书签、解析单条 X 链接
│   ├── capture_tweet.py      # Playwright 2x 嵌入卡片 / 网页截图
│   ├── render_tweet_card.py  # 长博文全展开 + 海外中英双语高清卡片渲染
│   ├── download_media.py     # yt-dlp 下载视频 + ffmpeg 微信高清 GIF 压制
│   └── wechat_draft.py       # 杂志特稿排版 + 推送/原地覆盖公众号草稿箱
└── output/                   # 每次运行的本地产出目录（已被 .gitignore 忽略）
```

## 快速开始

### 1. 环境准备

确保本机已安装 Python 3.12+、[`uv`](https://docs.astral.sh/uv/)、`yt-dlp`、`ffmpeg` 与 Google Chrome。

```bash
# 1. 安装开源 X CLI 与微博 MCP/CLI
uv tool install --python 3.12 twitter-cli
uv tool install --python 3.12 mcp-server-weibo

# 检查 X 登录态（自动读取本机浏览器 Cookie）
twitter status

# 2. 克隆仓库并安装依赖
git clone https://github.com/jiawen-w/x-to-wechat.git
cd x-to-wechat
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .
```

如需在 Antigravity / Claude Desktop / Cursor 中接入微博 MCP，在 `mcp_config.json` 中加入：

```json
{
  "mcpServers": {
    "weibo": {
      "command": "mcp-server-weibo",
      "args": []
    }
  }
}
```

### 2. 配置微信公众号 API 凭据

```bash
cp .env.example .env
```

在 `.env` 中填入微信公众平台后台（设置与开发 → 基本配置）获取的 `WECHAT_APP_ID` 和 `WECHAT_APP_SECRET`，并将你的公网出口 IP 加入公众号后台的 **IP 白名单**。

### 3. 常用命令

```bash
# 搜 X 高赞视频推文
.venv/bin/python scripts/fetch_tweet.py \
  --search "OpenAI" --has videos --min-likes 200 --max 15 \
  --out output/demo/materials.json

# 搜微博热议与评论
weibo-cli search "关键词" --limit 10
weibo-cli comments <FEED_ID>

# 渲染长博文全展开 / 中英双语高清卡片
.venv/bin/python scripts/render_tweet_card.py output/demo/render_specs.json

# 下载高清视频并生成 <= 9.0MB 微信高清 GIF
.venv/bin/python scripts/download_media.py "<tweet_or_youtube_url>" \
  --videos-dir output/demo/videos --gifs-dir output/demo/gifs \
  --prefix 01_ --start 1 --duration 7 --max-mb 9.0

# 本地预览特稿排版（不调用微信 API）
.venv/bin/python scripts/wechat_draft.py output/demo/article.md --dry-run

# 推送到公众号草稿箱（重推自动原地覆盖原草稿；加 --new 强制新建）
.venv/bin/python scripts/wechat_draft.py output/demo/article.md --cover output/demo/images/cover.png
```

## 致谢

- [`jackwener/twitter-cli`](https://github.com/jackwener/twitter-cli)
- [`qinyuanpei/mcp-server-weibo`](https://github.com/qinyuanpei/mcp-server-weibo)
- [`yt-dlp/yt-dlp`](https://github.com/yt-dlp/yt-dlp)
- [`FixTweet/FxTwitter`](https://github.com/FixTweet/FxTwitter)
- [`Playwright`](https://playwright.dev/)

## License

MIT
