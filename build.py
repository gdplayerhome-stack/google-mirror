#!/usr/bin/env python3
"""Build a Google-indexable static summary mirror from Naver Blog RSS feeds.

Strict policy:
- Uses ONLY public RSS feed fields (never scrapes blog post HTML bodies).
- Accumulates posts in data/posts.json so items older than the 50-item RSS window stay live.
- Strips trailing 4-character internal identifier codes from display titles.
- Uses self-canonical URLs with explicit attribution and original Naver Blog links.
"""

from __future__ import annotations

import email.utils
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "posts.json"
DIST_DIR = ROOT / "dist"

SITE_URL = os.environ.get(
    "SITE_URL", "https://gdplayerhome-stack.github.io/google-mirror"
).rstrip("/")
SITE_NAME = "블로그 아카이브 · 커스티바이브 · 노머니핫이슈 · 노빠꾸테크토닉"
SITE_DESCRIPTION = (
    "커스티바이브, 노머니핫이슈, 노빠꾸테크토닉 3개 블로그의 최신 RSS 요약과 "
    "원본 글 링크를 한곳에서 모아보는 아카이브 사이트입니다."
)

KST = timezone(timedelta(hours=9))

BLOGS: list[dict[str, str]] = [
    {
        "id": "noppakuc",
        "name": "커스티바이브",
        "rss": "https://rss.blog.naver.com/noppakuc.xml",
        "home": "https://blog.naver.com/noppakuc",
        "accent": "#2563eb",
        "desc": "놓치기 아쉬운 트렌디한 정보와 일상의 유용한 가이드",
    },
    {
        "id": "newsbreaker",
        "name": "노머니핫이슈",
        "rss": "https://rss.blog.naver.com/newsbreaker.xml",
        "home": "https://blog.naver.com/newsbreaker",
        "accent": "#059669",
        "desc": "돈의 흐름과 세상의 이슈를 짚는 경제·정책 블로그",
    },
    {
        "id": "noppaku",
        "name": "노빠꾸테크토닉",
        "rss": "https://rss.blog.naver.com/noppaku.xml",
        "home": "https://blog.naver.com/noppaku",
        "accent": "#7c3aed",
        "desc": "테크·IT·AI 리뷰와 핵심 뉴스를 정리하는 채널",
    },
]
BLOG_MAP = {b["id"]: b for b in BLOGS}

IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
LOGNO_RE = re.compile(r"/(\d+)(?:[/?#]|$)")
# Trailing 4-char identifier code: "[V3N6]" or " V2C9" / " 2STD" / " 8QVW"
TRAILING_CODE_RE = re.compile(
    r"\s*(?:\[(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{4}\]|(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{4})\s*$"
)


def clean_title(title: str) -> str:
    t = re.sub(r"\s+", " ", (title or "")).strip()
    t = TRAILING_CODE_RE.sub("", t).strip()
    return t or (title or "").strip()


def clean_original_url(guid: str, link: str) -> str:
    raw = (guid or link or "").strip()
    if "?" in raw:
        raw = raw.split("?", 1)[0]
    return raw


def extract_log_no(url: str) -> str:
    m = LOGNO_RE.search(url)
    return m.group(1) if m else ""


def parse_pub_date(pub_date: str) -> datetime:
    if not pub_date:
        return datetime.now(tz=KST)
    try:
        dt = email.utils.parsedate_to_datetime(pub_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt.astimezone(KST)
    except Exception:
        return datetime.now(tz=KST)


def extract_summary_and_thumb(description: str) -> tuple[str, str]:
    raw = description or ""
    unescaped = html.unescape(raw)
    imgs = IMG_RE.findall(raw) or IMG_RE.findall(unescaped)
    thumb = imgs[0].strip() if imgs else ""
    plain = TAG_RE.sub(" ", unescaped)
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain, thumb


def fetch_rss(blog: dict[str, str]) -> list[dict[str, Any]]:
    req = urllib.request.Request(
        blog["rss"],
        headers={"User-Agent": "Mozilla/5.0 (compatible; GoogleMirrorBot/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()

    root = ET.fromstring(data)
    channel = root.find("channel")
    if channel is None:
        return []

    parsed: list[dict[str, Any]] = []
    for item in channel.findall("item"):
        guid = (item.findtext("guid") or "").strip()
        link = (item.findtext("link") or "").strip()
        original_url = clean_original_url(guid, link)
        log_no = extract_log_no(original_url)
        if not log_no:
            continue

        raw_title = (item.findtext("title") or "").strip()
        title = clean_title(raw_title)
        pub_raw = (item.findtext("pubDate") or "").strip()
        dt = parse_pub_date(pub_raw)
        desc_raw = item.findtext("description") or ""
        summary, thumb = extract_summary_and_thumb(desc_raw)
        category = (item.findtext("category") or "").strip()
        tags = [
            t.strip()
            for t in (item.findtext("tag") or "").split(",")
            if t.strip()
        ]

        parsed.append(
            {
                "key": f"{blog['id']}/{log_no}",
                "blog_id": blog["id"],
                "blog_name": blog["name"],
                "log_no": log_no,
                "title": title,
                "original_url": original_url,
                "published_at": dt.isoformat(),
                "published_date": dt.strftime("%Y-%m-%d"),
                "published_display": dt.strftime("%Y-%m-%d %H:%M KST"),
                "category": category or blog["name"],
                "tags": tags[:10],
                "summary": summary,
                "thumbnail": thumb,
            }
        )
    return parsed


def load_posts() -> dict[str, dict[str, Any]]:
    if not DATA_FILE.exists():
        return {}
    try:
        items = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if isinstance(items, list):
            return {it["key"]: it for it in items if isinstance(it, dict) and "key" in it}
    except Exception:
        pass
    return {}


def save_posts(posts_map: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(
        posts_map.values(),
        key=lambda x: x.get("published_at", ""),
        reverse=True,
    )
    DATA_FILE.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return ordered


def e(val: str) -> str:
    return html.escape(val or "", quote=True)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


CSS = """
:root {
  --bg: #f8fafc;
  --surface: #ffffff;
  --text: #0f172a;
  --muted: #475569;
  --border: #e2e8f0;
  --primary: #1d4ed8;
  --primary-hover: #1e40af;
  --radius: 14px;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: "Pretendard", -apple-system, BlinkMacSystemFont, "Segoe UI", "Malgun Gothic", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.65;
}
a { color: inherit; text-decoration: none; }
.container { max-width: 1080px; margin: 0 auto; padding: 0 20px; }
header {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  position: sticky;
  top: 0;
  z-index: 10;
}
.header-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 0;
  flex-wrap: wrap;
}
.brand {
  font-weight: 800;
  font-size: 1.08rem;
  letter-spacing: -0.02em;
}
nav { display: flex; gap: 8px; flex-wrap: wrap; }
.nav-link {
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 0.9rem;
  color: var(--muted);
  border: 1px solid transparent;
  transition: all 0.15s ease;
}
.nav-link:hover, .nav-link.active {
  background: #eff6ff;
  color: var(--primary);
  border-color: #bfdbfe;
  font-weight: 600;
}
main { padding: 32px 0 60px; }
.hero { margin-bottom: 28px; }
.hero h1 {
  margin: 0 0 8px;
  font-size: 1.75rem;
  letter-spacing: -0.02em;
}
.hero p { margin: 0; color: var(--muted); font-size: 0.98rem; }
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 20px;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}
.card:hover {
  transform: translateY(-2px);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.06);
}
.card-thumb {
  width: 100%;
  aspect-ratio: 16 / 10;
  object-fit: cover;
  background: #e2e8f0;
  display: block;
}
.card-body { padding: 16px 18px 18px; display: flex; flex-direction: column; gap: 8px; flex: 1; }
.meta-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 0.8rem; color: var(--muted); }
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  color: #fff;
  font-weight: 700;
  font-size: 0.74rem;
}
.card-title { margin: 0; font-size: 1.04rem; line-height: 1.42; font-weight: 700; }
.card-summary {
  margin: 0;
  color: var(--muted);
  font-size: 0.9rem;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.card-footer {
  margin-top: auto;
  padding-top: 8px;
  font-size: 0.84rem;
  font-weight: 600;
  color: var(--primary);
}
.article-wrap {
  max-width: 780px;
  margin: 0 auto;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 32px;
}
.breadcrumb { font-size: 0.85rem; color: var(--muted); margin-bottom: 16px; }
.breadcrumb a:hover { text-decoration: underline; }
.article-title { margin: 10px 0 14px; font-size: 1.65rem; line-height: 1.38; letter-spacing: -0.02em; }
.article-thumb {
  width: 100%;
  max-height: 460px;
  object-fit: cover;
  border-radius: 10px;
  background: #e2e8f0;
  margin: 18px 0;
  display: block;
}
.summary-box {
  background: #f8fafc;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 20px;
  font-size: 1.03rem;
  color: #1e293b;
  margin: 18px 0 22px;
}
.notice {
  font-size: 0.85rem;
  color: var(--muted);
  margin: 0 0 18px;
}
.cta-btn {
  display: inline-block;
  background: var(--primary);
  color: #fff;
  padding: 13px 22px;
  border-radius: 10px;
  font-weight: 700;
  font-size: 0.98rem;
  transition: background 0.15s ease;
}
.cta-btn:hover { background: var(--primary-hover); }
.tags { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 20px; }
.tag {
  background: #f1f5f9;
  color: #334155;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 0.8rem;
}
.related {
  max-width: 780px;
  margin: 28px auto 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 24px 28px;
}
.related h2 { margin: 0 0 14px; font-size: 1.12rem; }
.related ul { margin: 0; padding: 0; list-style: none; }
.related li { padding: 10px 0; border-top: 1px solid var(--border); display: flex; justify-content: space-between; gap: 12px; align-items: baseline; }
.related li:first-child { border-top: none; }
.related a:hover { color: var(--primary); text-decoration: underline; }
.related time { font-size: 0.8rem; color: var(--muted); white-space: nowrap; }
footer {
  border-top: 1px solid var(--border);
  padding: 24px 0 36px;
  color: var(--muted);
  font-size: 0.84rem;
  text-align: center;
}
@media (max-width: 640px) {
  .article-wrap { padding: 20px; }
  .article-title { font-size: 1.32rem; }
  .related li { flex-direction: column; gap: 2px; }
}
"""


def render_layout(
    *,
    title: str,
    description: str,
    canonical_url: str,
    body_html: str,
    active_nav: str = "all",
    og_image: str = "",
    og_type: str = "website",
    json_ld: dict[str, Any] | None = None,
) -> str:
    base_path = urllib.parse_path(SITE_URL)
    nav_items = [
        ("all", "전체 최신글", f"{base_path}/"),
        *[(b["id"], b["name"], f"{base_path}/blog/{b['id']}/") for b in BLOGS],
    ]
    nav_html = "".join(
        f'<a class="nav-link{" active" if key == active_nav else ""}" href="{e(href)}">{e(label)}</a>'
        for key, label, href in nav_items
    )
    og_img_tag = f'<meta property="og:image" content="{e(og_image)}">\n' if og_image else ""
    ld_tag = (
        f'<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>\n'
        if json_ld
        else ""
    )
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="google-site-verification" content="ByLAdRKRBMYY7cIYoTP4Ftgsgv7M4_LnzJ7OUgbTZ34">
  <title>{e(title)}</title>
  <meta name="description" content="{e(description)}">
  <link rel="canonical" href="{e(canonical_url)}">
  <meta property="og:type" content="{e(og_type)}">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(description)}">
  <meta property="og:url" content="{e(canonical_url)}">
  {og_img_tag}<link rel="stylesheet" href="{e(base_path)}/assets/style.css">
  {ld_tag}</head>
<body>
  <header>
    <div class="container header-inner">
      <a class="brand" href="{e(base_path)}/">블로그 요약 아카이브</a>
      <nav aria-label="블로그 분류">{nav_html}</nav>
    </div>
  </header>
  <main class="container">
    {body_html}
  </main>
  <footer>
    <div class="container">
      본 사이트는 네이버 블로그 RSS 공개 요약 정보와 원문 링크를 제공하는 아카이브입니다. 전체 본문과 저작권은 각 원본 블로그에 있습니다.
    </div>
  </footer>
</body>
</html>
"""


class _UrlHelper:
    @staticmethod
    def parse_path(site_url: str) -> str:
        from urllib.parse import urlparse

        p = urlparse(site_url).path.rstrip("/")
        return p


urllib.parse_path = _UrlHelper.parse_path  # type: ignore[attr-defined]


def render_card(post: dict[str, Any], base_path: str) -> str:
    blog = BLOG_MAP[post["blog_id"]]
    post_href = f"{base_path}/posts/{post['blog_id']}/{post['log_no']}/"
    thumb_html = (
        f'<img class="card-thumb" src="{e(post["thumbnail"])}" alt="{e(post["title"])}" '
        f'loading="lazy" referrerpolicy="no-referrer">'
        if post.get("thumbnail")
        else ""
    )
    excerpt = post.get("summary", "")[:140]
    if len(post.get("summary", "")) > 140:
        excerpt += "…"
    return f"""<article class="card">
  <a href="{e(post_href)}">{thumb_html}</a>
  <div class="card-body">
    <div class="meta-row">
      <span class="badge" style="background:{e(blog['accent'])}">{e(blog['name'])}</span>
      <time datetime="{e(post['published_at'])}">{e(post['published_date'])}</time>
    </div>
    <h2 class="card-title"><a href="{e(post_href)}">{e(post['title'])}</a></h2>
    <p class="card-summary">{e(excerpt)}</p>
    <div class="card-footer"><a href="{e(post_href)}">요약 및 원문 보기 →</a></div>
  </div>
</article>"""


def build_site(posts: list[dict[str, Any]]) -> None:
    base_path = _UrlHelper.parse_path(SITE_URL)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    write_text(DIST_DIR / ".nojekyll", "")
    write_text(DIST_DIR / "assets" / "style.css", CSS.strip() + "\n")
    # Preserve any Google Search Console HTML verification files placed at repo root
    for vfile in ROOT.glob("google*.html"):
        write_text(DIST_DIR / vfile.name, vfile.read_text(encoding="utf-8"))

    sitemap_entries: list[tuple[str, str]] = []
    latest_date = posts[0]["published_date"] if posts else datetime.now(tz=KST).strftime("%Y-%m-%d")

    # 1. Unified home page
    home_canonical = f"{SITE_URL}/"
    cards_html = "\n".join(render_card(p, base_path) for p in posts[:60])
    home_body = f"""<section class="hero">
  <h1>전체 블로그 최신 글 요약</h1>
  <p>{e(SITE_DESCRIPTION)} (누적 {len(posts)}건)</p>
</section>
<section class="grid">
  {cards_html}
</section>"""
    write_text(
        DIST_DIR / "index.html",
        render_layout(
            title=SITE_NAME,
            description=SITE_DESCRIPTION,
            canonical_url=home_canonical,
            body_html=home_body,
            active_nav="all",
        ),
    )
    sitemap_entries.append((home_canonical, latest_date))

    # 2. Per-blog archive pages
    by_blog: dict[str, list[dict[str, Any]]] = {b["id"]: [] for b in BLOGS}
    for p in posts:
        if p["blog_id"] in by_blog:
            by_blog[p["blog_id"]].append(p)

    for blog in BLOGS:
        bid = blog["id"]
        bposts = by_blog[bid]
        b_canonical = f"{SITE_URL}/blog/{bid}/"
        b_lastmod = bposts[0]["published_date"] if bposts else latest_date
        b_cards = "\n".join(render_card(p, base_path) for p in bposts)
        b_body = f"""<section class="hero">
  <h1>{e(blog['name'])}</h1>
  <p>{e(blog['desc'])} · 누적 {len(bposts)}건 · <a href="{e(blog['home'])}" target="_blank" rel="noopener noreferrer" style="color:var(--primary);font-weight:600;">네이버 블로그 바로가기 →</a></p>
</section>
<section class="grid">
  {b_cards}
</section>"""
        write_text(
            DIST_DIR / "blog" / bid / "index.html",
            render_layout(
                title=f"{blog['name']} 아카이브 | 블로그 요약 아카이브",
                description=f"{blog['name']} - {blog['desc']}",
                canonical_url=b_canonical,
                body_html=b_body,
                active_nav=bid,
            ),
        )
        sitemap_entries.append((b_canonical, b_lastmod))

    # 3. Individual post summary pages (self-canonical)
    for post in posts:
        bid = post["blog_id"]
        blog = BLOG_MAP[bid]
        p_canonical = f"{SITE_URL}/posts/{bid}/{post['log_no']}/"
        meta_desc = post["summary"][:155].strip() or post["title"]
        thumb_html = (
            f'<img class="article-thumb" src="{e(post["thumbnail"])}" alt="{e(post["title"])}" '
            f'referrerpolicy="no-referrer">'
            if post.get("thumbnail")
            else ""
        )
        tags_html = (
            '<div class="tags">'
            + "".join(f'<span class="tag">#{e(t)}</span>' for t in post.get("tags", []))
            + "</div>"
            if post.get("tags")
            else ""
        )
        same_blog = [x for x in by_blog[bid] if x["log_no"] != post["log_no"]][:5]
        related_html = ""
        if same_blog:
            li_html = "\n".join(
                f'<li><a href="{e(base_path)}/posts/{bid}/{e(x["log_no"])}/">{e(x["title"])}</a>'
                f'<time datetime="{e(x["published_at"])}">{e(x["published_date"])}</time></li>'
                for x in same_blog
            )
            related_html = f"""<aside class="related" aria-label="관련 글">
  <h2>{e(blog['name'])}의 다른 최신 글</h2>
  <ul>{li_html}</ul>
</aside>"""

        json_ld = {
            "@context": "https://schema.org",
            "@type": "BlogPosting",
            "headline": post["title"],
            "description": meta_desc,
            "datePublished": post["published_at"],
            "mainEntityOfPage": p_canonical,
            "isBasedOn": post["original_url"],
            "author": {"@type": "Organization", "name": blog["name"], "url": blog["home"]},
            "publisher": {"@type": "Organization", "name": blog["name"]},
        }
        if post.get("thumbnail"):
            json_ld["image"] = post["thumbnail"]

        article_body = f"""<article class="article-wrap">
  <div class="breadcrumb">
    <a href="{e(base_path)}/">홈</a> &rsaquo;
    <a href="{e(base_path)}/blog/{bid}/">{e(blog['name'])}</a> &rsaquo;
    <span>{e(post['category'])}</span>
  </div>
  <div class="meta-row">
    <span class="badge" style="background:{e(blog['accent'])}">{e(blog['name'])}</span>
    <span>{e(post['category'])}</span>
    <time datetime="{e(post['published_at'])}">{e(post['published_display'])}</time>
  </div>
  <h1 class="article-title">{e(post['title'])}</h1>
  {thumb_html}
  <div class="summary-box">{e(post['summary'])}</div>
  <p class="notice">※ 위 내용은 네이버 블로그 RSS에 공개된 요약본입니다. 상세 내용과 이미지·표는 아래 원본 글에서 확인해 주세요.</p>
  <a class="cta-btn" href="{e(post['original_url'])}" target="_blank" rel="noopener noreferrer">네이버 블로그에서 원문 보기 →</a>
  {tags_html}
</article>
{related_html}"""

        write_text(
            DIST_DIR / "posts" / bid / post["log_no"] / "index.html",
            render_layout(
                title=f"{post['title']} | {blog['name']}",
                description=meta_desc,
                canonical_url=p_canonical,
                body_html=article_body,
                active_nav=bid,
                og_image=post.get("thumbnail", ""),
                og_type="article",
                json_ld=json_ld,
            ),
        )
        sitemap_entries.append((p_canonical, post["published_date"]))

    # 4. sitemap.xml
    url_tags = "\n".join(
        f"  <url>\n    <loc>{e(loc)}</loc>\n    <lastmod>{e(lastmod)}</lastmod>\n  </url>"
        for loc, lastmod in sitemap_entries
    )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{url_tags}\n"
        "</urlset>\n"
    )
    write_text(DIST_DIR / "sitemap.xml", sitemap)

    # 5. robots.txt
    robots = f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n"
    write_text(DIST_DIR / "robots.txt", robots)


def main() -> int:
    posts_map = load_posts()
    before_count = len(posts_map)
    added = 0
    updated = 0
    errors = 0

    for blog in BLOGS:
        try:
            items = fetch_rss(blog)
            print(f"[RSS OK] {blog['name']} ({blog['id']}): {len(items)} items")
            for item in items:
                k = item["key"]
                if k not in posts_map:
                    posts_map[k] = item
                    added += 1
                elif posts_map[k] != item:
                    posts_map[k] = item
                    updated += 1
        except Exception as exc:
            errors += 1
            print(f"[RSS WARN] {blog['name']} ({blog['id']}): {type(exc).__name__}: {exc}", file=sys.stderr)

    posts = save_posts(posts_map)
    build_site(posts)
    print(
        f"[BUILD OK] total={len(posts)} (before={before_count}, added={added}, updated={updated}, rss_errors={errors})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
