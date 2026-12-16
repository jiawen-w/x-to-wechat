#!/usr/bin/env python3
"""
Render 2x Retina X/Twitter cards with Playwright from structured JSON:
- Full untruncated text for long X Premium posts (no "Show more" cutoff)
- Optional clean Chinese translation block for overseas English tweets
- Authentic engagement metrics (views, retweets, likes) and timestamp
"""
from __future__ import annotations

import argparse
import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

TCO_RE = re.compile(r"\s*https://t\.co/\w+")


def fmt_num(n: int) -> str:
    if n >= 100_000_000:
        return f"{n / 100_000_000:.1f}亿"
    if n >= 10_000:
        return f"{n / 10_000:.1f}万"
    return f"{n:,}"


def fmt_date(raw: str) -> str:
    if not raw:
        return ""
    try:
        dt = datetime.strptime(raw, "%a %b %d %H:%M:%S %z %Y")
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return raw


def clean_text(text: str) -> str:
    return TCO_RE.sub("", text).strip()


def build_card_html(item: dict[str, Any]) -> str:
    name = html.escape(item.get("author_name") or item.get("author_handle") or "X User")
    handle = html.escape(item.get("author_handle") or "")
    initial = html.escape((item.get("author_name") or item.get("author_handle") or "X")[0].upper())
    text_body = html.escape(clean_text(item.get("text", "")))
    zh_trans = html.escape(item.get("zh_translation", "").strip())
    created = html.escape(fmt_date(item.get("created_at", "")))
    views = fmt_num(int(item.get("views") or 0))
    retweets = fmt_num(int(item.get("retweets") or 0))
    likes = fmt_num(int(item.get("likes") or 0))

    trans_block = ""
    if zh_trans:
        trans_block = f"""
        <div class="trans-box">
          <div class="trans-label">中文译文</div>
          <div class="trans-text">{zh_trans}</div>
        </div>
        """

    return f"""<!doctype html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #ffffff;
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    padding: 16px;
    width: 620px;
  }}
  .card {{
    background: #ffffff;
    border: 1px solid #e1e8ed;
    border-radius: 16px;
    padding: 20px 22px 16px;
    box-shadow: 0 2px 12px rgba(15, 20, 25, 0.05);
  }}
  .header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 14px;
  }}
  .author {{
    display: flex;
    align-items: center;
    gap: 12px;
  }}
  .avatar {{
    width: 44px;
    height: 44px;
    border-radius: 50%;
    background: #0f1419;
    color: #ffffff;
    font-size: 18px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .name-row {{
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 15px;
    font-weight: 700;
    color: #0f1419;
    line-height: 1.3;
  }}
  .handle {{
    font-size: 13px;
    color: #536471;
    line-height: 1.3;
  }}
  .x-logo {{
    font-size: 20px;
    font-weight: 800;
    color: #0f1419;
    line-height: 1;
  }}
  .body-text {{
    font-size: 15px;
    line-height: 1.72;
    color: #0f1419;
    white-space: pre-wrap;
    word-break: break-word;
  }}
  .body-text.has-trans {{
    font-size: 14px;
    line-height: 1.62;
    color: #3d4852;
  }}
  .trans-box {{
    margin-top: 14px;
    padding: 14px 16px;
    background: #f7f9fa;
    border-left: 3px solid #1d9bf0;
    border-radius: 0 10px 10px 0;
  }}
  .trans-label {{
    font-size: 12px;
    font-weight: 700;
    color: #1d9bf0;
    margin-bottom: 6px;
    letter-spacing: 0.5px;
  }}
  .trans-text {{
    font-size: 15px;
    line-height: 1.75;
    color: #0f1419;
    white-space: pre-wrap;
    word-break: break-word;
  }}
  .meta {{
    margin-top: 14px;
    padding-top: 12px;
    border-top: 1px solid #eff3f4;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 13px;
    color: #536471;
    font-variant-numeric: tabular-nums;
  }}
  .stats {{
    display: flex;
    gap: 16px;
  }}
  .stats strong {{
    color: #0f1419;
    font-weight: 700;
  }}
</style>
</head>
<body>
  <div class="card" id="card">
    <div class="header">
      <div class="author">
        <div class="avatar">{initial}</div>
        <div>
          <div class="name-row">{name}</div>
          <div class="handle">@{handle}</div>
        </div>
      </div>
      <div class="x-logo">𝕏</div>
    </div>
    <div class="body-text {'has-trans' if zh_trans else ''}">{text_body}</div>
    {trans_block}
    <div class="meta">
      <div class="stats">
        <span><strong>{views}</strong> 浏览</span>
        <span><strong>{retweets}</strong> 转发</span>
        <span><strong>{likes}</strong> 点赞</span>
      </div>
      <span>{created}</span>
    </div>
  </div>
</body>
</html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description="将完整推文 JSON 渲染为无截断、支持双语翻译的 2x 高清 X 卡片")
    parser.add_argument("spec_json", help="包含待渲染推文列表（含 out_path 与可选 zh_translation）的 JSON 文件")
    args = parser.parse_args()

    specs = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, channel="chrome")
        except Exception:
            browser = p.chromium.launch(headless=True)
        context = browser.new_context(device_scale_factor=2, viewport={"width": 640, "height": 1200})
        page = context.new_page()

        for item in specs:
            out_path = Path(item["out_path"])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            page.set_content(build_card_html(item), wait_until="load")
            page.wait_for_timeout(200)
            card = page.locator("#card")
            card.screenshot(path=str(out_path))
            print(f"[OK] @{item.get('author_handle')} -> {out_path}")

        browser.close()


if __name__ == "__main__":
    main()
