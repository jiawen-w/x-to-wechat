---
name: x-to-wechat
description: 从 X (Twitter)、微博、小红书、YouTube 及权威新闻源自动搜集热点素材、渲染无截断长博文与中英双语高清卡片、提取视频转微信高清 GIF、去 AI 味写稿，并一键推送/原地覆盖微信公众号草稿箱的半自动流水线。当用户说「帮我从推特找素材写公众号」「用 x-to-wechat 写一篇 XX」「抓这些 X 链接写成公众号推草稿箱」时触发。
---

# X-to-WeChat 公众号爆款生产流水线

本技能驱动 `x-to-wechat` 本地工具链，完成「多源 4 路搜素材 → 人工勾选 → 高清卡片/新闻截图/视频转 GIF → 去 AI 味零列表写稿 → 特稿排版并原地覆盖公众号草稿箱」的半自动闭环。

## 工具链说明

假设 `x-to-wechat` 仓库位于 `<repo>`（请根据当前工作区路径定位）：

- Python 虚拟环境：`<repo>/.venv/bin/python`
- X 浏览 CLI：`twitter`（`jackwener/twitter-cli`，自动复用本地浏览器 Cookie）
- 微博 MCP / CLI：`mcp-server-weibo` / `weibo-cli`（`qinyuanpei/mcp-server-weibo`，走访客接口免登录查热搜、搜微博、抓评论）
- 核心脚本：
  - `scripts/fetch_tweet.py` — 通过 `twitter-cli` 搜索/刷流/拉书签，或解析单条 X 推文元数据与媒体直链（含 `api.fxtwitter.com` 兜底）
  - `scripts/capture_tweet.py` — Playwright 2x Retina 推文嵌入卡片 / 权威新闻网页截图
  - `scripts/render_tweet_card.py` — Playwright 2x Retina 高清 X 卡片渲染器：**长博文 100% 全文展开无截断**，**海外英文推文自动内嵌中文译文（中英对照）**
  - `scripts/download_media.py` — `yt-dlp` 下载高清 MP4，并用 `ffmpeg` 两遍调色板压制 ≤ 9.5MB 微信高清 GIF
  - `scripts/wechat_draft.py` — Markdown 转杂志特稿风内联 HTML（自动剥离 YAML frontmatter、自动生成居中浅灰图注、靛蓝数字高亮与引文框），上传封面与正文图/GIF，**默认通过 `draft/update` 原地覆盖已有草稿**（通过同目录 `.wechat_draft.json` 追踪 `media_id`，传 `--new` 可新建）

## 标准 4 步工作流（含 1 次人工确认）

每次任务先在 `<repo>/output/<日期_主题slug>/` 创建独立工作目录，包含 `images/`、`gifs/`、`videos/`。

### Step 1：多源 4 路结构化搜集素材与提案（自动执行，结束后暂停等用户勾选）

根据题材灵活组合 **X (`fetch_tweet.py`) + 微博 (`weibo-cli` / 微博 MCP) + 权威新闻检索**：
1. **第 1 路 · 官方与权威信源**：官方公告、主流媒体调查报道（保留可截屏的权威新闻网页与官方通报截图）、核心负责人原话。
2. **第 2 路 · 跨领域多维度案例**：强制拆成至少 2～3 个不同维度，同一类案例不超过 3 个。
3. **第 3 路 · 量化跑分 / 成本 / 对比数据**：搜 `benchmark`、`eval`、`vs`、`cost` 或权威报告数据。
4. **第 4 路 · 真实用户反馈与行业视角**：兼顾 X、微博评论区（`weibo-cli comments <feed_id>`）与一线从业者声音，过滤谩骂与未经核实传言。

整理出 **5～10 个备选素材清单** 与初步大纲，**在此暂停**，等待用户勾选确认。

### Step 2：批量生成高清卡片、新闻截图与微信高清 GIF（用户确认后自动执行）

1. **X 推文超清纯正文卡片（严禁全屏截图或裁切低分辨率糊图）**：
   - 严禁把浏览器全屏图（带左右导航栏、推荐栏与底部回复框）直接放进正文，也严禁将低分辨率全屏图裁窄导致拉大变糊。
   - **优先使用 `scripts/render_tweet_card.py`**（2x Retina / 1240px 宽矢量清晰度渲染），确保**长博文 100% 全文展开不截断**，**海外英文推文在卡片内附完整中文译文**。
2. **国内权威新闻与微博配图（热点/社会事件必配）**：
   - 必须补齐至少 1～2 张干净的**权威原报道（或转载页）/ 官方通报 / 主流媒体跟踪报道网页截图**（裁掉右侧广告、播放条与弹窗）；微博热帖与高赞评论通过 `weibo-cli` / 微博 MCP 抓取并渲染干净卡片。
3. **视频下载与转微信高清 GIF（≤ 9.0MB）**：
   ```bash
   .venv/bin/python scripts/download_media.py <url> \
     --videos-dir <workdir>/videos \
     --gifs-dir <workdir>/gifs \
     --prefix 01_ --start 1 --duration 7 --max-mb 9.0
   ```
   少数必须带声音的完整原视频保留在 `<workdir>/videos/`，正文写入单独一行 `[视频占位: 01_xxx.mp4]`。
4. **专属 16:9 纪实特稿风封面图**：
   - 避免直接拿文字截图充当公众号封面。若无现成的高清无水印横版实景图，优先根据文章核心意象调用图像生成工具（如 `image-generator`）生成一张 **16:9 克制纪实风无文字封面图**，推送时通过 `--cover` 指定。

### Step 3：写稿、去 AI 味与排版红线（自动执行）

1. **硬性格式与可读性红线**：
   - **禁止使用任何列表**：严禁出现无序列表（`- ` / `* `）、有序列表（`1. ` / `2. `）以及加粗编号标签（如 `**1. xxx**`、`**槽点一：**`），全部用自然段落叙事。
   - **小标题不带序号**：二级标题直接写内容，不加 `一、`、`01`、`第一章：` 等序号。
   - **每段 ≤ 4 行（≤ 88 字）**：自然段保持短促利落，手机滑屏易读；全文精炼控制在 3000～3500 字以内。
   - **严禁正文复述截图内容**：截图（官方通报、新闻报道、微博/X 卡片）里已经完整展示的原话、数据与细节，正文绝不重复写一遍；正文只做一句轻盈引出或补充截图之外的增量事实。
   - **写清有意义的图注**：每张图片 `![图注](...)` 写简洁准确的说明，脚本会自动渲染为 12px 居中浅灰图注。
2. **去 AI 味规范（参照 humanizer）**：
   - 禁止「不是 X 而是 Y / 不止是 X 更是 Y」空洞对仗；
   - 禁止滥用破折号 `——`；
   - 禁止铺垫式过渡句（“先别急着…”“光看…不够直观”“看到这里…”）；
   - 禁止章节间滥用 `---` 分割线、装饰性加粗和结尾“欢迎在评论区聊聊”类套话。
3. **国内热点公众号合规提醒**：
   - 涉及国内公共安全/食品安全等敏感热点时，务必以国内权威媒体与官方通报为事实基准，谨慎使用境外平台截图与未经核实的个人爆料，严禁将出货总量直接等同于“全部问题产品”以防不实投诉。

### Step 4：特稿排版预览并原地覆盖公众号草稿箱（自动执行）

1. 若 `<repo>/.env` 尚未配置 `WECHAT_APP_ID` / `WECHAT_APP_SECRET`，先运行 `--dry-run` 生成 `<workdir>/preview.html`：
   ```bash
   .venv/bin/python scripts/wechat_draft.py <workdir>/article.md --dry-run
   ```
2. 凭据就绪后直接推送（**同一篇文章重推默认自动调用 `draft/update` 原地覆盖原草稿**，通过同目录 `.wechat_draft.json` 记录 `media_id`；如需另存新草稿传 `--new`）：
   ```bash
   .venv/bin/python scripts/wechat_draft.py <workdir>/article.md --cover <workdir>/images/cover.png
   ```
