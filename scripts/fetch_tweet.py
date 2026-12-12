#!/usr/bin/env python3
"""
Fetch tweet metadata/media via FxTwitter public API (no login required)
or search/discover viral tweets via `twitter-cli`.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import requests

TWEET_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com)/([^/]+)/status/(\d+)"
)


def parse_tweet_ref(ref: str) -> tuple[str, str]:
    m = TWEET_URL_RE.search(ref.strip())
    if m:
        return m.group(1), m.group(2)
    if ref.strip().isdigit():
        return "i", ref.strip()
    raise ValueError(f"无法识别的推文链接或 ID: {ref}")


def fetch_fxtwitter(ref: str, timeout: int = 20) -> dict[str, Any]:
    user, tweet_id = parse_tweet_ref(ref)
    api_url = f"https://api.fxtwitter.com/{user}/status/{tweet_id}"
    headers = {"User-Agent": "x-to-wechat/1.0 (+https://github.com)"}
    resp = requests.get(api_url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    tweet = data.get("tweet")
    if not tweet:
        raise RuntimeError(f"FxTwitter 未返回推文数据: {data}")

    media = tweet.get("media") or {}
    photos = [p.get("url") for p in (media.get("photos") or []) if p.get("url")]
    videos = []
    for v in media.get("videos") or []:
        videos.append(
            {
                "url": v.get("url"),
                "thumbnail": v.get("thumbnail_url"),
                "duration": v.get("duration"),
                "width": v.get("width"),
                "height": v.get("height"),
            }
        )

    author = tweet.get("author") or {}
    likes = tweet.get("likes") or 0
    retweets = tweet.get("retweets") or 0
    replies = tweet.get("replies") or 0
    views = tweet.get("views") or 0

    return {
        "id": str(tweet.get("id") or tweet_id),
        "url": tweet.get("url") or f"https://x.com/{author.get('screen_name', user)}/status/{tweet_id}",
        "author_name": author.get("name", ""),
        "author_handle": author.get("screen_name", user),
        "created_at": tweet.get("created_at", ""),
        "text": tweet.get("text", ""),
        "likes": likes,
        "retweets": retweets,
        "replies": replies,
        "views": views,
        "score": likes + retweets * 2,
        "photos": photos,
        "videos": videos,
        "has_video": len(videos) > 0,
        "quote": (
            {
                "id": str(tweet["quote"].get("id", "")),
                "author_handle": (tweet["quote"].get("author") or {}).get("screen_name", ""),
                "text": tweet["quote"].get("text", ""),
                "url": tweet["quote"].get("url", ""),
            }
            if tweet.get("quote")
            else None
        ),
    }


def run_twitter_cli(args: list[str]) -> Any:
    twitter_bin = shutil.which("twitter") or str(Path.home() / ".local/bin/twitter")
    if not Path(twitter_bin).exists() and not shutil.which(twitter_bin):
        raise RuntimeError("未找到 `twitter` CLI，请先运行 `uv tool install twitter-cli`。")
    cmd = [twitter_bin, *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"twitter-cli 执行失败 (code={proc.returncode}):\n{proc.stderr.strip() or proc.stdout.strip()}"
        )
    raw = proc.stdout.strip()
    return json.loads(raw)


def normalize_cli_items(raw: Any) -> list[dict[str, Any]]:
    items = raw if isinstance(raw, list) else raw.get("tweets") or raw.get("data") or raw.get("items") or []
    normalized = []
    for item in items:
        if not isinstance(item, dict):
            continue
        metrics = item.get("metrics") or {}
        likes = item.get("likes", metrics.get("likes", item.get("favorite_count", 0))) or 0
        retweets = item.get("retweets", metrics.get("retweets", item.get("retweet_count", 0))) or 0
        views = item.get("views", metrics.get("views", 0)) or 0
        author = item.get("author") or {}
        handle = (
            author.get("screenName")
            or author.get("screen_name")
            or author.get("username")
            or item.get("author_handle")
            or ""
        )
        tid = str(item.get("id") or "")
        url = item.get("url") or (f"https://x.com/{handle or 'i'}/status/{tid}" if tid else "")
        media = item.get("media") or []
        has_video = any(
            (m.get("type") in ("video", "animated_gif"))
            for m in (media if isinstance(media, list) else [])
            if isinstance(m, dict)
        )
        normalized.append(
            {
                "id": tid,
                "url": url,
                "author_name": author.get("name", ""),
                "author_handle": handle,
                "created_at": item.get("createdAt") or item.get("created_at") or "",
                "text": item.get("text") or item.get("full_text") or "",
                "likes": int(likes),
                "retweets": int(retweets),
                "views": int(views),
                "score": int(likes) + int(retweets) * 2,
                "has_video": has_video,
                "raw_media": media,
            }
        )
    normalized.sort(key=lambda x: x["score"], reverse=True)
    return normalized


def main() -> None:
    parser = argparse.ArgumentParser(description="抓取 X/Twitter 推文素材与搜索爆款话题")
    parser.add_argument("urls", nargs="*", help="一条或多条 X/Twitter 推文链接或 ID")
    parser.add_argument("--search", help="使用 twitter-cli 按关键词搜索推文")
    parser.add_argument("--search-type", choices=["top", "latest", "photos", "videos"], default="top", help="搜索标签页")
    parser.add_argument("--has", choices=["links", "images", "videos", "media"], help="限定包含的媒体类型")
    parser.add_argument("--min-likes", type=int, help="最低点赞数筛选")
    parser.add_argument("--feed", action="store_true", help="使用 twitter-cli 读取首页推荐流")
    parser.add_argument("--bookmarks", action="store_true", help="使用 twitter-cli 读取书签")
    parser.add_argument("--max", type=int, default=20, help="搜索/拉流最大条数（默认 20）")
    parser.add_argument("--out", help="输出 JSON 文件路径（省略则打印到 stdout）")
    args = parser.parse_args()

    results: list[dict[str, Any]] = []

    if args.search:
        cli_args = ["search", args.search, "-t", args.search_type, "--max", str(args.max), "--json"]
        if args.has:
            cli_args.extend(["--has", args.has])
        if args.min_likes is not None:
            cli_args.extend(["--min-likes", str(args.min_likes)])
        raw = run_twitter_cli(cli_args)
        results.extend(normalize_cli_items(raw))
    elif args.feed:
        raw = run_twitter_cli(["feed", "--max", str(args.max), "--json"])
        results.extend(normalize_cli_items(raw))
    elif args.bookmarks:
        raw = run_twitter_cli(["bookmarks", "--max", str(args.max), "--json"])
        results.extend(normalize_cli_items(raw))

    for u in args.urls:
        fetched = False
        # 1. Prefer authenticated twitter-cli (fast, works in local network)
        try:
            _, tid = parse_tweet_ref(u)
            raw = run_twitter_cli(["tweet", tid, "--max", "1", "--json"])
            items = normalize_cli_items(raw)
            if items:
                results.append(items[0])
                fetched = True
        except Exception as e:
            print(f"[INFO] twitter-cli 单条读取未命中，尝试 FxTwitter ({u}): {e}", file=sys.stderr)

        # 2. Fallback to FxTwitter public API
        if not fetched:
            try:
                results.append(fetch_fxtwitter(u, timeout=8))
            except Exception as e:
                print(f"[WARN] 抓取失败 {u}: {e}", file=sys.stderr)

    if not results:
        print("未获取到任何推文数据。", file=sys.stderr)
        sys.exit(1)

    output_str = json.dumps(results, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_str, encoding="utf-8")
        print(f"已写入 {len(results)} 条素材 -> {out_path}")
    else:
        print(output_str)


if __name__ == "__main__":
    main()
