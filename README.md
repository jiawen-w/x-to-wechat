# X-to-WeChat

一套面向 AI Agent 与内容创作者的开源半自动流水线：从 **X (Twitter) / YouTube** 自动搜集热点素材、截取 2x 高清推文卡片、下载视频并自动压制符合微信限制（≤ 9.5MB）的高清 GIF，结合去 AI 味写作规范成稿，最后通过微信公众号官方 API 一键推送到草稿箱。

同时内置标准 Agent Skill（`SKILL.md`），可直接接入 Antigravity、Claude Code、Cursor 等支持 Agent Skills 的工具。

## 核心特性

- **4 路结构化找料**：基于开源 [`twitter-cli`](https://github.com/jackwener/twitter-cli) 自动复用本机浏览器登录态，支持按关键词、视频筛选（`--has videos`）、最低点赞（`--min-likes`）搜索爆款，覆盖「官方/圈内人物反应」「跨领域 Demo」「跑分与成本对比」「真实差评与吐槽」四个维度，并支持 `api.fxtwitter.com` 兜底解析单条链接。
- **2x Retina 无侧边栏推文截图**：基于 Playwright 直接调用官方嵌入卡片渲染，自动去除侧边栏与无关推荐。
- **视频下载 + 微信高清 GIF 自动降档**：优先使用 `yt-dlp` 下载最高清 MP4，通过 `ffmpeg` 两遍调色板（`palettegen` / `paletteuse`）生成高清 GIF；若体积超过微信 10MB 限制，自动按分辨率与帧率阶梯降档直至 ≤ 9.5MB，同时保留编号原视频备用。
- **微信公众号官方草稿箱直推**：将 Markdown 自动转为微信内联样式 HTML，支持 `[视频占位: filename.mp4]` 橙色提示框，自动上传封面图与全部正文图片/GIF，一键写入草稿箱（支持 `--dry-run` 本地 HTML 预览）。
- **内置去 AI 味写作规范**：配套 `SKILL.md` 规定了 4 步人机协作流程（中间暂停 1 次人工勾选案例）与零列表、零破折号滥用、零套话收尾的自然段落写作规范。

## 目录结构

```text
x-to-wechat/
├── SKILL.md                  # AI Agent Skill 规范文件
├── pyproject.toml            # Python 依赖声明
├── .env.example              # 微信公众号 API 凭据模板
├── scripts/
│   ├── fetch_tweet.py        # 搜推文、拉首页/书签、解析单条 X 链接
│   ├── capture_tweet.py      # Playwright 2x 高清推文卡片/网页截图
│   ├── download_media.py     # yt-dlp 下载视频 + ffmpeg 微信高清 GIF 压制
│   └── wechat_draft.py       # Markdown 转微信排版并推送公众号草稿箱
└── output/                   # 每次运行的本地产出目录（已被 .gitignore 忽略）
```

## 快速开始

### 1. 环境准备

确保本机已安装：
- Python 3.12+ 与 [`uv`](https://docs.astral.sh/uv/)
- `yt-dlp` 与 `ffmpeg`
- Google Chrome（Playwright 默认直接复用本机 Chrome，也可运行 `playwright install chromium`）

安装 `twitter-cli` 与项目依赖：

```bash
# 1. 安装开源 X 浏览 CLI
uv tool install --python 3.12 twitter-cli

# 检查 X 登录态（会自动读取本机浏览器 Cookie）
twitter status

# 2. 克隆仓库并安装依赖
git clone https://github.com/jiawen-w/x-to-wechat.git
cd x-to-wechat
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e .
```

### 2. 配置微信公众号 API 凭据

复制 `.env.example` 为 `.env`：

```bash
cp .env.example .env
```

在 `.env` 中填入微信公众平台后台（设置与开发 → 基本配置）获取的 `WECHAT_APP_ID` 和 `WECHAT_APP_SECRET`，并将你的公网出口 IP 加入公众号后台的 **IP 白名单**。

### 3. 命令行单独调用示例

```bash
# 搜索 X 上含视频且点赞 >= 200 的热点推文
.venv/bin/python scripts/fetch_tweet.py \
  --search "OpenAI" --has videos --min-likes 200 --max 15 \
  --out output/demo/materials.json

# 截取高清推文卡片 PNG
.venv/bin/python scripts/capture_tweet.py \
  "https://x.com/OpenAI/status/2131466959531442389" \
  --out-dir output/demo/images

# 下载高清视频并生成 <= 9.0MB 微信高清 GIF
.venv/bin/python scripts/download_media.py \
  "https://x.com/OpenAI/status/2131466959531442389" \
  --videos-dir output/demo/videos \
  --gifs-dir output/demo/gifs \
  --prefix 01_ --start 1 --duration 7 --max-mb 9.0

# 本地预览排版（不调用微信 API）
.venv/bin/python scripts/wechat_draft.py output/demo/article.md --dry-run

# 一键上传全部图片/GIF 并推送到公众号草稿箱
.venv/bin/python scripts/wechat_draft.py output/demo/article.md
```

### 4. 作为 AI Agent Skill 使用

将本仓库的 `SKILL.md` 放入你的 Agent Skills 目录（例如 `.agents/skills/x-to-wechat/SKILL.md`），在对话中直接输入一个热点关键词或几条 X 链接，例如：

> 用 x-to-wechat 写一篇「GPT-6.3 Astra 实测」

Agent 会自动跑完 4 路搜集并给出备选案例清单等你勾选，确认后自动完成批量截图、视频转 GIF、去 AI 味写稿并直推你的公众号草稿箱。

## 致谢

- [`jackwener/twitter-cli`](https://github.com/jackwener/twitter-cli)
- [`yt-dlp/yt-dlp`](https://github.com/yt-dlp/yt-dlp)
- [`FixTweet/FxTwitter`](https://github.com/FixTweet/FxTwitter)
- [`Playwright`](https://playwright.dev/)

## License

MIT
