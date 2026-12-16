#!/usr/bin/env python3
"""
Convert a Markdown article (with local PNG/JPG/GIF images and optional
`[视频占位: filename.mp4]` markers) into WeChat-compatible inline-styled HTML,
upload all media via WeChat Official API, and push directly to the Draft Box.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from pathlib import Path

import markdown
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VIDEO_PLACEHOLDER_RE = re.compile(r"\[视频占位[:：]\s*([^\]]+)\]")


def get_access_token(app_id: str, app_secret: str) -> str:
    url = "https://api.weixin.qq.com/cgi-bin/stable_token"
    payload = {
        "grant_type": "client_credential",
        "appid": app_id,
        "secret": app_secret,
    }
    resp = requests.post(url, json=payload, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if "access_token" not in data:
        raise RuntimeError(f"获取 access_token 失败: {data}")
    return data["access_token"]


def prepare_cover_bytes(img_path: Path) -> tuple[str, bytes, str]:
    """Ensure cover image is JPEG/PNG and <= 1.8 MB (WeChat thumb limit)."""
    with Image.open(img_path) as im:
        im = im.convert("RGB")
        # Resize if huge
        if im.width > 1200:
            ratio = 1200 / im.width
            im = im.resize((1200, int(im.height * ratio)), Image.LANCZOS)
        buf = io.BytesIO()
        quality = 88
        while quality >= 40:
            buf.seek(0)
            buf.truncate()
            im.save(buf, format="JPEG", quality=quality, optimize=True)
            if buf.tell() <= 1_800_000:
                break
            quality -= 10
        return (img_path.stem + ".jpg", buf.getvalue(), "image/jpeg")


def upload_cover_material(access_token: str, cover_path: Path) -> str:
    url = f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={access_token}&type=image"
    fname, content, mime = prepare_cover_bytes(cover_path)
    resp = requests.post(url, files={"media": (fname, content, mime)}, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    if "media_id" not in data:
        raise RuntimeError(f"上传封面图失败: {data}")
    return data["media_id"]


def upload_inline_image(access_token: str, img_path: Path, retries: int = 3) -> str:
    """Upload PNG/JPG/GIF for article body via media/uploadimg with retry."""
    import time

    url = f"https://api.weixin.qq.com/cgi-bin/media/uploadimg?access_token={access_token}"
    ext = img_path.suffix.lower()
    mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
    }.get(ext, "application/octet-stream")

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with open(img_path, "rb") as f:
                resp = requests.post(url, files={"media": (img_path.name, f, mime)}, timeout=90)
            resp.raise_for_status()
            data = resp.json()
            if "url" not in data:
                raise RuntimeError(f"上传正文图片失败 ({img_path.name}): {data}")
            return data["url"]
        except Exception as e:
            last_err = e
            if attempt < retries:
                print(f"[WARN] 上传 {img_path.name} 第 {attempt} 次失败 ({e})，2秒后重试...")
                time.sleep(2)
    raise RuntimeError(f"上传正文图片连续失败 ({img_path.name}): {last_err}")


ACCENT = "#4b55c4"
ACCENT_BG = "#f6f7fb"
CHAPTER_PREFIX_RE = re.compile(r"^([一二三四五六七八九十]+、|第[一二三四五六七八九十0-9]+章[:：]?\s*)(.+)$")
NUMERIC_STRONG_RE = re.compile(r"^[\d.,\-~～至到约近超破仅达]+[亿万千百%倍天小时分秒美元元个站名岁℃人\s]*$")


def style_wechat_html(raw_html: str) -> str:
    """Apply clean editorial inline CSS compatible with WeChat MP editor."""
    soup = BeautifulSoup(raw_html, "html.parser")

    for h1 in soup.find_all("h1"):
        h1.decompose()  # Title is passed separately to draft/add

    for heading in soup.find_all(["h2", "h3"]):
        raw_text = heading.get_text(strip=True)
        heading["style"] = (
            f"margin: 36px 0 18px; padding-left: 11px; border-left: 3px solid {ACCENT}; "
            "font-size: 17px; font-weight: 700; color: #1a1a1a; line-height: 1.4; "
            "letter-spacing: 0.3px;"
        )
        m = CHAPTER_PREFIX_RE.match(raw_text)
        if m:
            heading.clear()
            prefix_span = soup.new_tag("span")
            prefix_span["style"] = f"color: {ACCENT}; font-weight: 700;"
            prefix_span.string = m.group(1)
            heading.append(prefix_span)
            heading.append(m.group(2))

    for p in list(soup.find_all("p")):
        text = p.get_text(strip=True)
        m = VIDEO_PLACEHOLDER_RE.fullmatch(text)
        if m:
            video_name = m.group(1).strip()
            p["style"] = (
                "margin: 20px 0; padding: 14px 16px; background: #fff7e6; "
                "border: 1.5px dashed #fa8c16; border-radius: 8px; "
                "font-size: 14px; color: #ad4e00; text-align: center; font-weight: 600;"
            )
            p.string = f"[待手动插入本地视频] 请在此处拖入：{video_name}"
            continue

        img_tag = p.find("img")
        if img_tag and not text:
            p["style"] = "margin: 22px 0 8px; text-align: center;"
            alt_text = (img_tag.get("alt") or "").strip()
            if alt_text and len(alt_text) >= 2 and not alt_text.lower().startswith(("http", "image", "tweet_")):
                cap = soup.new_tag("p")
                cap["style"] = (
                    "margin: 6px 0 22px; text-align: center; font-size: 12px; "
                    "color: #8c8c8c; line-height: 1.5; letter-spacing: 0.2px;"
                )
                cap.string = alt_text
                p.insert_after(cap)
            else:
                p["style"] = "margin: 22px 0; text-align: center;"
        else:
            p["style"] = (
                "margin: 0 0 18px; font-size: 15px; line-height: 1.88; "
                "color: #333333; letter-spacing: 0.45px; text-align: justify;"
            )

    for bq in soup.find_all("blockquote"):
        bq["style"] = (
            f"margin: 22px 0; padding: 14px 18px; background: {ACCENT_BG}; "
            f"border-left: 3px solid {ACCENT}; color: #444444; font-size: 14px; "
            "line-height: 1.8; border-radius: 0 6px 6px 0;"
        )
        for bp in bq.find_all("p"):
            bp["style"] = "margin: 0; font-size: 14px; line-height: 1.8; color: #444444;"

    for ul in soup.find_all(["ul", "ol"]):
        ul["style"] = "margin: 0 0 18px; padding-left: 22px; font-size: 15px; line-height: 1.85; color: #333333;"

    for li in soup.find_all("li"):
        li["style"] = "margin-bottom: 6px;"

    for strong in soup.find_all("strong"):
        st = strong.get_text(strip=True)
        # Highlight pure/dominant key metrics in accent color; keep prose emphasis dark charcoal
        if NUMERIC_STRONG_RE.match(st) or (re.search(r"\d", st) and len(st) <= 12):
            strong["style"] = f"color: {ACCENT}; font-weight: 700;"
        else:
            strong["style"] = "color: #111111; font-weight: 700;"

    for img in soup.find_all("img"):
        img["style"] = (
            "max-width: 100%; height: auto; display: block; margin: 0 auto; "
            "border-radius: 8px;"
        )

    wrapper = (
        '<section style="font-family: -apple-system, BlinkMacSystemFont, \'PingFang SC\', '
        '\'Hiragino Sans GB\', \'Microsoft YaHei\', sans-serif; padding: 8px 6px; '
        'background: #ffffff;">'
        f"{str(soup)}"
        "</section>"
    )
    return wrapper


def extract_title_and_digest(md_text: str) -> tuple[str, str]:
    title = "未命名草稿"
    digest = ""
    for line in md_text.splitlines():
        s = line.strip()
        if s.startswith("# ") and title == "未命名草稿":
            title = s[2:].strip()
        elif s and not s.startswith("#") and not s.startswith("!") and not s.startswith(">") and not digest:
            clean = re.sub(r"[*_`\[\]]", "", s)
            digest = clean[:110]
    return title, digest


def push_draft(
    access_token: str,
    title: str,
    author: str,
    digest: str,
    content_html: str,
    thumb_media_id: str,
) -> str:
    url = f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={access_token}"
    article = {
        "title": title[:64],
        "author": author[:8] if author else "",
        "digest": digest[:120],
        "content": content_html,
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 1,
        "only_fans_can_comment": 0,
    }
    payload = {"articles": [article]}
    # IMPORTANT: send raw UTF-8 JSON so Chinese characters are not escaped as \uXXXX
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    resp = requests.post(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if "media_id" not in data:
        raise RuntimeError(f"写入草稿箱失败: {data}")
    return data["media_id"]


def update_draft(
    access_token: str,
    media_id: str,
    title: str,
    author: str,
    digest: str,
    content_html: str,
    thumb_media_id: str,
) -> bool:
    """Overwrite an existing WeChat draft in-place via draft/update."""
    url = f"https://api.weixin.qq.com/cgi-bin/draft/update?access_token={access_token}"
    article = {
        "title": title[:64],
        "author": author[:8] if author else "",
        "digest": digest[:120],
        "content": content_html,
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 1,
        "only_fans_can_comment": 0,
    }
    payload = {
        "media_id": media_id,
        "index": 0,
        "articles": article,
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    resp = requests.post(
        url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("errcode", 0) == 0:
        return True
    print(f"[WARN] 覆盖原草稿失败 (media_id={media_id}): {data}，将改为新建草稿...", file=sys.stderr)
    return False


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")

    parser = argparse.ArgumentParser(description="将 Markdown 图文排版并推送到微信公众号草稿箱")
    parser.add_argument("markdown_file", help="Markdown 文章路径")
    parser.add_argument("--title", help="覆盖文章标题（默认取 Markdown 一级标题）")
    parser.add_argument("--author", default=os.getenv("WECHAT_AUTHOR", ""), help="作者署名")
    parser.add_argument("--digest", help="文章摘要（默认取首段）")
    parser.add_argument("--cover", help="封面图路径（默认取文内第一张图片）")
    parser.add_argument("--preview-out", help="本地预览 HTML 保存路径")
    parser.add_argument("--media-id", help="指定要覆盖的已有草稿 media_id（默认自动读取同目录 .wechat_draft.json）")
    parser.add_argument("--new", action="store_true", help="强制新建草稿，不覆盖原草稿")
    parser.add_argument("--dry-run", action="store_true", help="仅生成本地预览 HTML，不调用微信 API")
    args = parser.parse_args()

    md_path = Path(args.markdown_file).resolve()
    base_dir = md_path.parent
    md_text = md_path.read_text(encoding="utf-8")
    # Strip optional YAML frontmatter so metadata does not leak into WeChat article body
    md_text = re.sub(r"\A---\s*\n.*?\n---\s*\n", "", md_text, flags=re.S)

    auto_title, auto_digest = extract_title_and_digest(md_text)
    title = args.title or auto_title
    digest = args.digest or auto_digest

    raw_html = markdown.markdown(md_text, extensions=["extra", "sane_lists"])
    styled_html = style_wechat_html(raw_html)

    soup = BeautifulSoup(styled_html, "html.parser")
    local_images: list[tuple[any, Path]] = []
    for img in soup.find_all("img"):
        src = img.get("src", "").strip()
        if not src or src.startswith(("http://", "https://", "data:")):
            continue
        p = Path(src)
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        if not p.exists():
            raise FileNotFoundError(f"正文引用的本地图片不存在: {p}")
        local_images.append((img, p))

    # Save local preview HTML
    preview_path = Path(args.preview_out) if args.preview_out else (base_dir / "preview.html")
    preview_doc = (
        f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        f"<title>{title}</title></head><body style='max-width:677px;margin:24px auto;padding:0 16px;'>"
        f"<h1 style='font-size:22px;line-height:1.4;'>{title}</h1>"
        f"{str(soup)}</body></html>"
    )
    preview_path.write_text(preview_doc, encoding="utf-8")
    print(f"[OK] 本地预览已生成 -> {preview_path}")

    if args.dry_run:
        print(f"[DRY-RUN] 检测到 {len(local_images)} 张本地图片/GIF，未调用微信 API。")
        return

    app_id = os.getenv("WECHAT_APP_ID", "").strip()
    app_secret = os.getenv("WECHAT_APP_SECRET", "").strip()
    if not app_id or not app_secret:
        raise RuntimeError(
            f"缺少 WECHAT_APP_ID 或 WECHAT_APP_SECRET，请在 {PROJECT_ROOT / '.env'} 中配置后重试。"
        )

    cover_path = Path(args.cover).resolve() if args.cover else None
    if not cover_path:
        for _, p in local_images:
            if p.suffix.lower() in (".png", ".jpg", ".jpeg"):
                cover_path = p
                break
        if not cover_path and local_images:
            cover_path = local_images[0][1]
    if not cover_path or not cover_path.exists():
        raise RuntimeError("请通过 --cover 指定一张封面图，或在正文中至少包含一张本地图片。")

    print("[INFO] 正在获取微信 access_token...")
    token = get_access_token(app_id, app_secret)

    print(f"[INFO] 正在上传封面图: {cover_path.name}")
    thumb_media_id = upload_cover_material(token, cover_path)

    uploaded_cache: dict[Path, str] = {}
    for img_tag, img_path in local_images:
        if img_path not in uploaded_cache:
            print(f"[INFO] 正在上传正文素材: {img_path.name}")
            uploaded_cache[img_path] = upload_inline_image(token, img_path)
        img_tag["src"] = uploaded_cache[img_path]

    final_html = str(soup)
    state_file = md_path.with_suffix(".wechat_draft.json")
    existing_media_id = args.media_id
    if not existing_media_id and not args.new and state_file.exists():
        try:
            existing_media_id = json.loads(state_file.read_text(encoding="utf-8")).get("media_id")
        except Exception:
            existing_media_id = None

    draft_media_id = None
    if existing_media_id and not args.new:
        print(f"[INFO] 正在覆盖原公众号草稿 (media_id={existing_media_id}): 《{title}》")
        if update_draft(token, existing_media_id, title, args.author, digest, final_html, thumb_media_id):
            draft_media_id = existing_media_id
            print(f"[SUCCESS] 已原地覆盖原草稿！media_id = {draft_media_id}")

    if not draft_media_id:
        print(f"[INFO] 正在写入新公众号草稿: 《{title}》")
        draft_media_id = push_draft(token, title, args.author, digest, final_html, thumb_media_id)
        print(f"[SUCCESS] 已成功新建公众号草稿！media_id = {draft_media_id}")

    state_file.write_text(
        json.dumps({"media_id": draft_media_id, "title": title}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("请前往 https://mp.weixin.qq.com -> 草稿箱 检查排版并扫码发布。")


if __name__ == "__main__":
    main()
