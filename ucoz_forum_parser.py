#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Парсер раздела форума uCoz (например, https://astrovedic.ucoz.ru/forum/95).

Собирает:
  * список тем-статей (заголовок, ссылка, автор, дата, ответы, просмотры);
  * при наличии --with-content — текст сообщений каждой темы и ссылки внутри них;
  * все найденные ссылки (внешние ссылки uCoz вида /go?http://... раскрываются).

Результат сохраняется в JSON (UTF-8, без escape'ов кириллицы).

Примеры:
  # только список тем и ссылки на страницах раздела (быстро)
  python ucoz_forum_parser.py -u https://astrovedic.ucoz.ru/forum/95 -o forum95.json

  # список тем + полный текст всех статей (медленно, ~1200 тем)
  python ucoz_forum_parser.py -u https://astrovedic.ucoz.ru/forum/95 \
      -o forum95_full.json --with-content --delay 0.5

  # первые 20 тем с текстом
  python ucoz_forum_parser.py -u https://astrovedic.ucoz.ru/forum/95 \
      -o forum95_20.json --with-content --limit 20

Зависимости: requests, beautifulsoup4 (установить: pip install requests beautifulsoup4).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def make_session(retries: int, timeout: int, proxy: str | None = None) -> requests.Session:
    session = requests.Session()
    if proxy:
        session.proxies.update({"http": proxy, "https": proxy})
        print(f"Используется прокси: {proxy}", file=sys.stderr)
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ru,en;q=0.8",
        }
    )
    retry = Retry(
        total=retries,
        connect=retries,
        read=retries,
        backoff_factor=0.8,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.request_timeout = timeout  # type: ignore[attr-defined]
    return session


def fetch(session: requests.Session, url: str, verbose: bool = True) -> str | None:
    """Возвращает HTML страницы или None при ошибке."""
    try:
        resp = session.get(url, timeout=session.request_timeout)  # type: ignore[attr-defined]
        resp.raise_for_status()
        if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text
    except Exception as exc:  # requests.exceptions.* и таймауты
        if verbose:
            print(f"  ! Ошибка загрузки {url}: {exc}", file=sys.stderr)
        return None


def clean_text(node) -> str:
    if node is None:
        return ""
    text = node.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def absolute_url(href: str, base: str) -> str:
    """Приводит ссылку uCoz к абсолютному виду."""
    if not href:
        return ""
    href = href.strip()
    if href.startswith("javascript:") or href.startswith("#"):
        return ""
    # Внешние ссылки uCoz: /go?http://example.com/... или /go?url=...
    if href.startswith("/go?") or "/go?" in href:
        tail = href.split("/go?", 1)[1]
        parsed = parse_qs(tail)
        target = parsed.get("url", [tail])[0]
        target = unquote(target)
        if target.startswith(("http://", "https://", "//")):
            return urljoin(base, target)
    return urljoin(base, href)


def topic_id_from_href(href: str, section_id: str) -> int | None:
    """Из /forum/95-1159-1 возвращает 1159; /forum/95-0-2 — None."""
    m = re.match(rf"^/forum/{re.escape(section_id)}-(\d+)(?:-\d+)*/?$", href)
    if not m:
        return None
    topic_id = int(m.group(1))
    return topic_id if topic_id > 0 else None


def parse_section(html: str, base_url: str, section_id: str):
    """Разбирает страницу раздела: темы, пагинацию, ссылки."""
    soup = BeautifulSoup(html, "html.parser")
    title_node = soup.select_one("span.forum-title")
    section_title = clean_text(title_node) if title_node else ""

    topics, links = [], []

    for row in soup.select("tr[id^=tt]"):
        title_link = row.select_one("a.threadLink, a.threadPinnedLink")
        if title_link is None:
            # запасной вариант: первая ссылка на тему в строке
            for cand in row.select("a[href]"):
                if topic_id_from_href(cand.get("href", ""), section_id):
                    title_link = cand
                    break
        if title_link is None:
            continue

        href = title_link.get("href", "")
        topic_id = topic_id_from_href(href, section_id)
        if topic_id is None:
            continue

        def text_of(selector: str) -> str:
            return clean_text(row.select_one(selector))

        replies = text_of("td.threadPostTd")
        views = text_of("td.threadViewTd")
        pinned = bool(row.select_one("a.threadPinnedLink, img[src*=pinned]"))
        url = urljoin(base_url, href)
        # канонический адрес theme: /forum/<section>-<id>-1
        canonical = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}/forum/{section_id}-{topic_id}-1"

        topics.append(
            {
                "id": topic_id,
                "title": clean_text(title_link),
                "url": canonical,
                "description": text_of("div.threadDescr"),
                "pinned": pinned,
                "replies": int(replies) if replies.isdigit() else replies,
                "views": int(views) if views.isdigit() else views,
                "author": text_of("a.threadAuthorLink"),
                "last_post_date": text_of("a.forumLastPostLink"),
                "last_post_author": text_of("a.lastPostUserLink"),
            }
        )
        links.append({"url": canonical, "text": clean_text(title_link), "source": "topic", "topic_id": topic_id})

    # ссылки на страницах раздела (навигация, RSS, сайт и т.д.)
    for a in soup.select("a[href]"):
        href = a.get("href", "")
        if href.startswith("javascript:") or href.startswith("#"):
            continue
        url = absolute_url(href, base_url)
        if url:
            text = clean_text(a) or a.get("title", "")
            links.append({"url": url, "text": text, "source": "section"})

    # номера страниц раздела: /forum/95-0-2, /forum/95-0-3 ...
    pages = set()
    for a in soup.select("a.switchDigit, a.switchNext, a.switchPrev"):
        m = re.match(rf"^/forum/{re.escape(section_id)}-0-(\d+)", a.get("href", ""))
        if m:
            pages.add(int(m.group(1)))

    return section_title, topics, links, pages


def parse_topic(html: str, topic: dict, base_url: str):
    """Разбирает страницу темы: сообщения (статьи) и ссылки в них."""
    soup = BeautifulSoup(html, "html.parser")
    title_node = soup.select_one("span.forum-title")
    if title_node and clean_text(title_node):
        topic["title"] = clean_text(title_node)

    posts, links = [], []
    for row in soup.select("tr[id^=post]"):
        body = row.select_one("span.ucoz-forum-post, td.posttdMessage")
        if body is None:
            continue
        text = clean_text(body)
        if not text:
            continue

        post_links = []
        for a in body.select("a[href]"):
            url = absolute_url(a.get("href", ""), base_url)
            if not url:
                continue
            item = {"url": url, "text": clean_text(a) or a.get("title", ""), "source": "post"}
            post_links.append(item)
            links.append({**item, "topic_id": topic["id"]})

        images = []
        for img in body.select("img[src]"):
            src = absolute_url(img.get("src", ""), base_url)
            if src:
                images.append(src)

        header_text = next(
            (clean_text(h) for h in row.select("td.postTdTop") if "Дата:" in h.get_text()),
            "",
        )
        m_date = re.search(r"Дата:\s*(.*?)\s*\|\s*Сообщение", header_text)
        posts.append(
            {
                "post_id": row.get("id", "").replace("post", ""),
                "author": clean_text(row.select_one("a.postUser")),
                "date": m_date.group(1).strip() if m_date else header_text,
                "text": text,
                "links": post_links,
                "images": images,
            }
        )

    # ссылки на другие страницы этой темы
    extra_pages = set()
    for a in soup.select("a.postPSwithcesLink, a.switchDigit"):
        m = re.match(rf"^/forum/{re.escape(str(topic['section_id']))}-{topic['id']}-(\d+)", a.get("href", ""))
        if m:
            extra_pages.add(int(m.group(1)))

    return posts, links, extra_pages


def dedupe_links(links: list[dict]) -> list[dict]:
    seen, result = set(), []
    for link in links:
        key = link["url"]
        if key and key not in seen:
            seen.add(key)
            result.append(link)
    return result


def scrape(args) -> dict:
    session = make_session(args.retries, args.timeout, args.proxy)
    base = args.section_url.rstrip("/")
    parsed = urlparse(base)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    m = re.search(r"/forum/(\d+)", parsed.path)
    if not m:
        raise ValueError("Не удалось определить номер раздела из URL (ожидался вид /forum/95)")
    section_id = m.group(1)

    result = {
        "source": {
            "section_url": base,
            "section_id": section_id,
            "scraped_at": datetime.now(timezone.utc).isoformat(),
        },
        "stats": {},
        "topics": [],
        "links": [],
    }

    # 1. Обход страниц раздела
    all_topics, all_links, seen_topics, visited_pages = [], [], set(), set()
    parsed_pages = 0
    page = 1
    section_title = ""
    while True:
        url = base if page == 1 else f"{origin}/forum/{section_id}-0-{page}"
        if url in visited_pages:
            break
        visited_pages.add(url)
        print(f"[раздел] страница {page}: {url}", file=sys.stderr)
        html = fetch(session, url, verbose=args.verbose)
        if html is None:
            break
        parsed_pages += 1
        title, topics, links, pages = parse_section(html, url, section_id)
        section_title = section_title or title
        all_links.extend(links)

        new_topics = 0
        for topic in topics:
            if topic["id"] in seen_topics:
                continue
            seen_topics.add(topic["id"])
            topic["section_id"] = section_id
            all_topics.append(topic)
            new_topics += 1

        if args.max_pages and page >= args.max_pages:
            break
        next_pages = sorted(p for p in pages if p > page and f"{origin}/forum/{section_id}-0-{p}" not in visited_pages)
        if not next_pages or (new_topics == 0 and page > 1):
            break
        page = next_pages[0]
        if args.delay:
            time.sleep(args.delay)

    result["source"]["section_title"] = section_title
    result["stats"]["section_pages_parsed"] = parsed_pages

    # 2. Загрузка текста тем (опционально)
    if args.with_content and args.limit:
        selected = all_topics[: args.limit]
    elif args.with_content:
        selected = all_topics
    else:
        selected = []

    for index, topic in enumerate(selected, 1):
        print(f"[тема {index}/{len(selected)}] {topic['id']}: {topic['title'][:60]}", file=sys.stderr)
        posts, links, extra_pages = [], [], set()
        topic_urls = [topic["url"]]
        if args.topic_pages:
            for p in sorted(extra for extra in extra_pages if extra > 1)[: args.topic_pages - 1]:
                topic_urls.append(f"{origin}/forum/{section_id}-{topic['id']}-{p}")

        errors = []
        for t_url in topic_urls:
            html = fetch(session, t_url, verbose=args.verbose)
            if html is None:
                errors.append(t_url)
                continue
            p, l, ep = parse_topic(html, topic, t_url)
            posts.extend(p)
            links.extend(l)
            extra_pages.update(ep)
            if args.delay:
                time.sleep(args.delay)

        topic["posts"] = posts
        topic["links"] = dedupe_links(links)
        topic["text_chars"] = sum(len(p["text"]) for p in posts)
        if errors:
            topic["errors"] = errors
        all_links.extend(links)

    # 3. Итог
    for topic in all_topics:
        if "posts" not in topic:
            topic["posts"] = []
            topic["text_chars"] = 0

    result["topics"] = all_topics
    result["links"] = dedupe_links(all_links)
    result["stats"].update(
        {
            "topics_total": len(all_topics),
            "topics_with_content": sum(1 for t in all_topics if t.get("posts")),
            "posts_total": sum(len(t.get("posts", [])) for t in all_topics),
            "unique_links": len(result["links"]),
        }
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Парсер раздела форума uCoz -> JSON")
    parser.add_argument("-u", "--section-url", default="https://astrovedic.ucoz.ru/forum/95", help="URL раздела форума")
    parser.add_argument("-o", "--output", default="forum95.json", help="путь к выходному JSON")
    parser.add_argument("--with-content", action="store_true", help="загружать текст сообщений каждой темы")
    parser.add_argument("--limit", type=int, default=0, help="максимум тем с текстом (0 = все)")
    parser.add_argument("--max-pages", type=int, default=0, help="максимум страниц раздела (0 = все)")
    parser.add_argument("--topic-pages", type=int, default=1, help="максимум страниц в одной теме")
    parser.add_argument("--delay", type=float, default=0.5, help="пауза между запросами, сек")
    parser.add_argument("--timeout", type=int, default=30, help="таймаут запроса, сек")
    parser.add_argument("--retries", type=int, default=2, help="число повторов при ошибке")
    parser.add_argument("--proxy", default=None, help="прокси, например http://user:pass@host:port")
    parser.add_argument("--quiet", action="store_true", help="не печатать ошибки загрузки")
    args = parser.parse_args()
    args.verbose = not args.quiet

    try:
        result = scrape(args)
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    stats = result["stats"]
    print(
        f"Готово: {args.output} — тем: {stats['topics_total']}, "
        f"сообщений: {stats['posts_total']}, ссылок: {stats['unique_links']}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
