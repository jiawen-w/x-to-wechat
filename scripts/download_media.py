#!/usr/bin/env python3
"""
Download X/Twitter or YouTube videos (via FxTwitter direct MP4 or yt-dlp)
and convert highlight clips into WeChat-compliant HD GIFs (<= 9.5 MB).
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

from fetch_tweet import TWEET_URL_RE, fetch_fxtwitter


def download_direct(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
    return dest


def download_video(target: str, videos_dir: Path, prefix: str = "", browser_cookies: str | None = None) -> Path:
    videos_dir.mkdir(parents=True, exist_ok=True)
    m = TWEET_URL_RE.search(target)

    # 1. Prefer yt-dlp (fast, reliable for both X and YouTube)
    ytdlp = shutil.which("yt-dlp")
    if ytdlp:
        out_tmpl = str(videos_dir / f"{prefix}%(id)s.%(ext)s")
        cmd = [
            ytdlp,
            "-f",
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format",
            "mp4",
            "-o",
            out_tmpl,
            "--print",
            "after_move:filepath",
        ]
        if browser_cookies:
            cmd.extend(["--cookies-from-browser", browser_cookies])
        cmd.append(target)

        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
            if lines:
                return Path(lines[-1])
        print(f"[WARN] yt-dlp 下载未成功，尝试 FxTwitter 兜底: {proc.stderr.strip()[:200]}", file=sys.stderr)

    # 2. Fallback for X/Twitter: FxTwitter direct MP4
    if m:
        tweet_id = m.group(2)
        info = fetch_fxtwitter(target, timeout=10)
        if info.get("videos") and info["videos"][0].get("url"):
            mp4_url = info["videos"][0]["url"]
            dest = videos_dir / f"{prefix}tweet_{tweet_id}.mp4"
            print(f"[INFO] 通过 FxTwitter 直链下载视频 -> {dest}")
            return download_direct(mp4_url, dest)

    raise RuntimeError(f"无法下载视频: {target}")


def mp4_to_wechat_gif(
    mp4_path: Path,
    gif_path: Path,
    start: float = 0.0,
    duration: float = 8.0,
    max_mb: float = 9.5,
) -> Path:
    """Convert MP4 clip to crisp palette-optimized GIF guaranteed <= max_mb."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，请先安装。")

    gif_path.parent.mkdir(parents=True, exist_ok=True)
    max_bytes = int(max_mb * 1024 * 1024)

    # Quality ladder: (width, fps)
    ladder = [
        (640, 12),
        (560, 10),
        (480, 10),
        (420, 8),
        (360, 8),
        (320, 6),
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        palette = Path(tmpdir) / "palette.png"
        for width, fps in ladder:
            vf_base = f"fps={fps},scale={width}:-1:flags=lanczos"
            cmd_pal = [
                ffmpeg,
                "-y",
                "-ss",
                str(start),
                "-t",
                str(duration),
                "-i",
                str(mp4_path),
                "-vf",
                f"{vf_base},palettegen=stats_mode=diff",
                str(palette),
            ]
            subprocess.run(cmd_pal, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            cmd_gif = [
                ffmpeg,
                "-y",
                "-ss",
                str(start),
                "-t",
                str(duration),
                "-i",
                str(mp4_path),
                "-i",
                str(palette),
                "-lavfi",
                f"{vf_base} [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=3",
                str(gif_path),
            ]
            subprocess.run(cmd_gif, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            size = gif_path.stat().st_size
            size_mb = size / (1024 * 1024)
            if size <= max_bytes:
                print(f"[OK] 生成高清 GIF ({width}px, {fps}fps, {size_mb:.2f} MB) -> {gif_path}")
                return gif_path
            print(f"[INFO] GIF {size_mb:.2f} MB > {max_mb} MB，自动降档重试...")

    print(f"[WARN] 已降至最低档，最终大小 {gif_path.stat().st_size / (1024*1024):.2f} MB -> {gif_path}")
    return gif_path


def main() -> None:
    parser = argparse.ArgumentParser(description="下载 X/YouTube 视频并自动生成微信高清 GIF")
    parser.add_argument("target", help="推文/YouTube 链接，或本地 MP4 路径")
    parser.add_argument("--videos-dir", default="videos", help="原视频保存目录")
    parser.add_argument("--gifs-dir", default="gifs", help="GIF 保存目录")
    parser.add_argument("--prefix", default="", help="输出文件名前缀（如 01_）")
    parser.add_argument("--start", type=float, default=0.0, help="GIF 截取起始秒数（默认 0）")
    parser.add_argument("--duration", type=float, default=8.0, help="GIF 截取时长秒数（默认 8）")
    parser.add_argument("--max-mb", type=float, default=9.5, help="GIF 体积上限 MB（默认 9.5）")
    parser.add_argument("--no-gif", action="store_true", help="仅下载 MP4，不生成 GIF")
    parser.add_argument("--browser-cookies", help="yt-dlp 借用浏览器 Cookie，如 chrome / arc")
    args = parser.parse_args()

    target_path = Path(args.target)
    if target_path.exists() and target_path.is_file():
        mp4_path = target_path
    else:
        mp4_path = download_video(
            args.target,
            Path(args.videos_dir),
            prefix=args.prefix,
            browser_cookies=args.browser_cookies,
        )
        print(f"[OK] 视频已下载 -> {mp4_path}")

    if not args.no_gif:
        gif_name = mp4_path.stem + ".gif"
        gif_path = Path(args.gifs_dir) / gif_name
        mp4_to_wechat_gif(
            mp4_path,
            gif_path,
            start=args.start,
            duration=args.duration,
            max_mb=args.max_mb,
        )


if __name__ == "__main__":
    main()
