#!/usr/bin/env python3
"""
Clean high-DPI screenshot tool for X/Twitter tweets and web pages using Playwright.
Uses Twitter's official embed renderer (`platform.twitter.com/embed/Tweet.html`) by default
for crisp, sidebar-free, login-free tweet cards at 2x Retina scale.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

TWEET_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com)/([^/]+)/status/(\d+)"
)


def extract_tweet_id(ref: str) -> str | None:
    m = TWEET_URL_RE.search(ref.strip())
    if m:
        return m.group(2)
    if ref.strip().isdigit():
        return ref.strip()
    return None


def capture_one(page, target: str, out_path: Path, theme: str = "light", mode: str = "auto") -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tweet_id = extract_tweet_id(target)

    if tweet_id and mode != "page":
        embed_url = (
            f"https://platform.twitter.com/embed/Tweet.html"
            f"?id={tweet_id}&theme={theme}&dnt=true&widgetsVersion=2615f7e52b7e0%3A1702314776716"
        )
        page.set_viewport_size({"width": 640, "height": 1400})
        page.goto(embed_url, wait_until="networkidle", timeout=30000)
        page.wait_for_selector("article", timeout=20000)
        # Wait briefly for images & fonts to settle
        page.wait_for_timeout(1200)
        # Hide bottom "Read more on X" CTA if present for cleaner card
        page.add_style_tag(
            content="""
            body { margin: 0 !important; padding: 16px !important; background: %s !important; }
            """ % ("#000000" if theme == "dark" else "#ffffff")
        )
        article = page.locator("article").first
        article.screenshot(path=str(out_path))
        return out_path

    # Generic web page capture
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(target, wait_until="networkidle", timeout=30000)
    page.wait_for_timeout(1500)
    page.screenshot(path=str(out_path), full_page=False)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="使用 Playwright 对 X 推文或网页进行高清截图")
    parser.add_argument("targets", nargs="+", help="推文链接/ID 或普通网页 URL")
    parser.add_argument("--out-dir", default="images", help="批量输出目录（默认 images）")
    parser.add_argument("--out", help="单张输出文件路径（仅当只传 1 个 target 时生效）")
    parser.add_argument("--theme", choices=["light", "dark"], default="light", help="推文卡片主题")
    parser.add_argument("--mode", choices=["auto", "page"], default="auto", help="auto=推文走官方嵌入卡片，page=整页截屏")
    args = parser.parse_args()

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, channel="chrome")
        except Exception:
            browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            device_scale_factor=2,
            viewport={"width": 640, "height": 1400},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()

        for idx, target in enumerate(args.targets, start=1):
            tid = extract_tweet_id(target)
            if args.out and len(args.targets) == 1:
                out_path = Path(args.out)
            else:
                name = f"tweet_{tid}.png" if tid else f"page_{idx:02d}.png"
                out_path = Path(args.out_dir) / name
            try:
                saved = capture_one(page, target, out_path, theme=args.theme, mode=args.mode)
                print(f"[OK] {target} -> {saved}")
            except Exception as e:
                print(f"[ERR] 截图失败 {target}: {e}", file=sys.stderr)

        browser.close()


if __name__ == "__main__":
    main()
