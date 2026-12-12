---
name: x-to-wechat
description: 从 Twitter/X、YouTube 及外网自动搜集热点素材、截取高清推文卡片、提取视频并转为微信高清 GIF、去 AI 味写稿，并一键推送到微信公众号草稿箱的半自动流水线。当用户说「帮我从推特找素材写公众号」「用 x-to-wechat 写一篇 XX」「抓这些 X 链接写成公众号推草稿箱」时触发。
---

# X-to-WeChat 公众号爆款生产流水线

本技能驱动 `x-to-wechat` 本地工具链，完成「4 路搜素材 → 人工勾选 → 截图/下视频转 GIF → 去 AI 味写稿 → 推公众号草稿箱」的半自动闭环。

## 工具链说明

假设 `x-to-wechat` 仓库位于 `<repo>`（请根据当前工作区路径定位）：

- Python 虚拟环境：`<repo>/.venv/bin/python`
- X 浏览 CLI：`twitter`（`jackwener/twitter-cli`，自动复用本地浏览器 Cookie）
- 核心脚本：
  - `scripts/fetch_tweet.py` — 通过 `twitter-cli` 搜索/刷流/拉书签，或解析单条推文元数据与媒体直链（含 `api.fxtwitter.com` 兜底）
  - `scripts/capture_tweet.py` — Playwright 2x Retina 无侧边栏推文卡片 / 网页高清截图
  - `scripts/download_media.py` — `yt-dlp` 下载高清 MP4，并用 `ffmpeg` 调色板两遍压制 ≤ 9.5MB 微信高清 GIF
  - `scripts/wechat_draft.py` — Markdown 转微信内联样式 HTML、上传封面与正文图片/GIF、一键写入微信草稿箱（支持 `--dry-run` 本地预览）

## 标准 4 步工作流（含 1 次人工确认）

每次任务先在 `<repo>/output/<日期_主题slug>/` 创建独立工作目录，包含 `images/`、`gifs/`、`videos/`。

### Step 1：4 路结构化搜集素材与提案（自动执行，结束后暂停等用户勾选）

根据用户输入模式二选一或结合：
1. **关键词 / 热点模式（必须执行 4 路搜集，避免案例同质化）**：
   - **第 1 路 · 官方与圈内关键人物反应**：搜官方发布、研发负责人/设计主管曝料、行业大 V 鲜活原话与内部花絮。
   - **第 2 路 · 跨领域多维度 Demo**：强制拆成至少 2～3 个不同维度（例如「3D/游戏/影视」「音频/音乐/多模态理解」「工程/商业落地」），同一类案例不超过 3 个。
   - **第 3 路 · 量化跑分 / 成本 / 前后代对比**：专门搜索 `benchmark`、`eval`、`vs`、`comparison`、`cost`、`price` 等关键词，拿到硬数据与对比素材。
   - **第 4 路 · 真实差评与翻车吐槽**：专门搜索 `expensive`、`downside`、`quota`、`limit`、`slow` 等真实付费用户的吐槽，用于文末反转板块。
   - 若用户要求从自己的首页或书签找选题，辅以 `--feed` 或 `--bookmarks`。
2. **链接 / 参考文章模式**：
   - 将用户提供的 X/Twitter 链接批量传给 `fetch_tweet.py <url1> <url2> ... --out <workdir>/materials.json`，并按需补齐上述 4 路中缺失的维度。

整理出 **8～10 个覆盖 4 路维度的备选案例清单**（列出所属维度、作者、互动量、核心看点、是否含视频）以及**初步文章大纲**，**在此暂停**，让用户勾选保留哪些案例、哪些视频转 GIF、哪 1～2 个必须保留完整原视频。

### Step 2：批量截图、下视频与转 GIF（用户确认后自动执行）

1. **推文高清截图**：
   ```bash
   .venv/bin/python scripts/capture_tweet.py <url1> <url2> ... --out-dir <workdir>/images
   ```
2. **视频下载与转微信高清 GIF（≤ 9.0MB）**：
   ```bash
   .venv/bin/python scripts/download_media.py <url> \
     --videos-dir <workdir>/videos \
     --gifs-dir <workdir>/gifs \
     --prefix 01_ --start 1 --duration 7 --max-mb 9.0
   ```
   - 默认策略：**高清 GIF 为主**（自动嵌进正文），极少数必须带声音的完整原视频保留在 `<workdir>/videos/`，并在 Markdown 正文对应位置写入单独一行：`[视频占位: 01_xxx.mp4]`。

### Step 3：写稿、去 AI 味（零列表）与排版（自动执行）

1. **文章结构（4 路闭环）**：
   - 开篇直入核心事实与硬核对比数据，不做空洞铺垫。
   - 多维度实测递进展开，交替呈现动图、卡片与数据。
   - 专门开一小节写缺点、成本与真实用户吐槽，建立公信力。
   - 自然收尾，停在最后一个具体事实或克制判断上，不喊口号、不写“欢迎在评论区聊聊”类套话。
2. **去 AI 味与零列表硬规则**：
   - **禁止使用任何列表**：严禁出现无序列表（`- ` / `* `）、有序列表（`1. ` / `2. `）以及加粗编号标签（如 `**1. xxx**`、`**槽点一：**`）。所有信息与对比必须用自然段落讲出来。
   - 禁止「不是 X 而是 Y / 不止是 X 更是 Y」空洞对仗。
   - 禁止滥用破折号 `——`，改用逗号、句号、冒号或括号。
   - 禁止铺垫式过渡句（如“先别急着…”“光看…不够直观”“看到这里…”）。
   - 禁止章节间滥用 `---` 分割线和装饰性加粗。
3. **保存为** `<workdir>/article.md`，所有图片/GIF 使用相对路径（如 `![](images/tweet_xxx.png)`、`![](gifs/01_tweet_xxx.gif)`）。

### Step 4：生成预览并推送微信公众号草稿箱（自动执行）

1. 若 `<repo>/.env` 尚未配置 `WECHAT_APP_ID` / `WECHAT_APP_SECRET`，先运行 `--dry-run` 生成 `<workdir>/preview.html` 并提示用户填写 `.env` 和配置公众号 IP 白名单：
   ```bash
   .venv/bin/python scripts/wechat_draft.py <workdir>/article.md --dry-run
   ```
2. 凭据就绪后直接推送到草稿箱：
   ```bash
   .venv/bin/python scripts/wechat_draft.py <workdir>/article.md
   ```
3. 推送成功后，向用户报告 `media_id`、本地预览路径，以及（如有）需要在草稿箱手动拖入的 `videos/` 原视频文件名清单。
