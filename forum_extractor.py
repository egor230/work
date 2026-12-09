#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Полный экстрактор статей и ссылок раздела форума uCoz.

Живой режим (по умолчанию):
    python forum_extractor.py -u https://astrovedic.ucoz.ru/forum/95 -o forum95.json

Режим архива (если сайт недоступен — Wayback Machine):
    python forum_extractor.py --mode archive -o forum95.json

Что делает:
  * обходит ВСЕ страницы раздела и собирает все темы-статии (заголовок + ссылка);
  * с --with-content additionally выгружает текст сообщений и ссылки внутри статей;
  * в архивном режиме берёт полный перечень ссылок из sitemap-forum.xml
    (у раздела «Статьи Финогеева» их 1129), а заголовки — из архивных
    страниц раздела/тем и закреплённого вопроса со списком статей;
  * результатом является JSON со списком статей и отдельным списком ссылок.

Зависимости: pip install requests beautifulsoup4
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
WAYBACK = "https://web.archive.org"


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def norm_text(s: str) -> str:
    s = (s or "").lower().replace("ё", "е")
    return re.sub(r"[^a-zа-я0-9]+", "", s)


def clean(node) -> str:
    if node is None:
        return ""
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def absolute_url(href: str, base: str) -> str:
    if not href or href.startswith(("javascript:", "#")):
        return ""
    if "/go?" in href:
        tail = href.split("/go?", 1)[1]
        target = unquote(tail.split("&")[0].removeprefix("url="))
        if target.startswith(("http://", "https://", "//")):
            return urljoin(base, target)
    return urljoin(base, href)


def topic_id(href: str, section_id: str) -> int | None:
    m = re.match(rf"^/forum/{re.escape(section_id)}-(\d+)(?:-\d+)*/?$", href)
    if not m:
        return None
    tid = int(m.group(1))
    return tid if tid > 0 else None


def session_for(args) -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "ru,en;q=0.8"})
    if args.proxy:
        s.proxies.update({"http": args.proxy, "https": args.proxy})
    return s


def get(session: requests.Session, url: str, args, **kwargs) -> str | None:
    """GET с повторами и экспоненциальной задержкой (в т.ч. при HTTP 429)."""
    kwargs.setdefault("timeout", args.timeout)
    for attempt in range(args.retries + 1):
        try:
            r = session.get(url, **kwargs)
            if r.status_code == 429 or r.status_code >= 500:
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            if not r.encoding or r.encoding.lower() == "iso-8859-1":
                r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception as exc:
            if attempt == args.retries:
                log(f"  ! {url}: {exc}")
                return None
            time.sleep(min(20, args.delay + 2 ** attempt))
    return None


# ---------------------------------------------------------------- разбор HTML

def parse_section(html: str, base: str, section_id: str):
    soup = BeautifulSoup(html, "html.parser")
    title_node = soup.select_one("span.forum-title")
    section_title = clean(title_node)
    topics, links = [], []

    for row in soup.select("tr[id^=tt]"):
        a = row.select_one("a.threadLink, a.threadPinnedLink")
        if a is None:
            a = next((x for x in row.select("a[href]") if topic_id(x.get("href", ""), section_id)), None)
        if a is None:
            continue
        tid = topic_id(a.get("href", ""), section_id)
        if tid is None:
            continue

        def txt(sel):
            return clean(row.select_one(sel))

        url = f"{urlparse(base).scheme}://{urlparse(base).netloc}/forum/{section_id}-{tid}-1"
        topics.append(
            {
                "id": tid,
                "title": clean(a),
                "url": url,
                "description": txt("div.threadDescr"),
                "pinned": bool(row.select_one("a.threadPinnedLink, img[src*=pinned]")),
                "replies": txt("td.threadPostTd"),
                "views": txt("td.threadViewTd"),
                "author": txt("a.threadAuthorLink"),
                "last_post_date": txt("a.forumLastPostLink"),
                "last_post_author": txt("a.lastPostUserLink"),
            }
        )
        links.append({"title": clean(a), "url": url})

    for a in soup.select("a[href]"):
        u = absolute_url(a.get("href", ""), base)
        if u:
            links.append({"title": clean(a) or a.get("title", ""), "url": u})

    pages = set()
    for a in soup.select("a.switchDigit, a.switchNext, a.switchPrev"):
        m = re.match(rf"^/forum/{re.escape(section_id)}-0-(\d+)", a.get("href", ""))
        if m:
            pages.add(int(m.group(1)))
    return section_title, topics, links, pages


def parse_topic(html: str, topic: dict, base: str, section_id: str):
    soup = BeautifulSoup(html, "html.parser")
    title_node = soup.select_one("span.forum-title")
    if title_node and clean(title_node):
        topic["title"] = clean(title_node)
    posts, links = [], []

    for row in soup.select("tr[id^=post]"):
        body = row.select_one("span.ucoz-forum-post, td.posttdMessage")
        if body is None:
            continue
        text = clean(body)
        if not text:
            continue
        post_links = []
        for a in body.select("a[href]"):
            u = absolute_url(a.get("href", ""), base)
            if u:
                item = {"title": clean(a) or a.get("title", ""), "url": u}
                post_links.append(item)
                links.append(item)
        images = [absolute_url(i.get("src", ""), base) for i in body.select("img[src]")]
        images = [i for i in images if i]

        header = next((clean(h) for h in row.select("td.postTdTop") if "Дата:" in h.get_text()), "")
        m = re.search(r"Дата:\s*(.*?)\s*\|\s*Сообщение", header)
        posts.append(
            {
                "post_id": row.get("id", "").replace("post", ""),
                "author": clean(row.select_one("a.postUser")),
                "date": m.group(1).strip() if m else header,
                "text": text,
                "links": post_links,
                "images": images,
            }
        )
    return posts, links


def parse_pinned_names(html: str) -> list[str]:
    """Закреплённый вопрос со списком названий: названия разделены <br>."""
    soup = BeautifulSoup(html, "html.parser")
    names = []
    for post in soup.select("tr[id^=post]")[:2]:
        body = post.select_one("span.ucoz-forum-post")
        if body is None:
            continue
        for chunk in str(body).split("<br"):
            name = clean(BeautifulSoup(chunk, "html.parser"))
            name = re.sub(r"^/>\s*", "", name)
            name = re.sub(r"\s*\.\s*$", "", name).strip()
            if name and not name.startswith("Итого:"):
                names.append(name)
    return names


# ---------------------------------------------------------------- живой режим

def live_scrape(session, args, section_id: str, base: str) -> dict:
    origin = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
    topics, links, seen, visited = [], [], set(), set()
    page, section_title = 1, ""
    while True:
        url = base if page == 1 else f"{origin}/forum/{section_id}-0-{page}"
        if url in visited:
            break
        visited.add(url)
        log(f"[live] страница {page}")
        html = get(session, url, args)
        if html is None:
            break
        title, rows, page_links, pages = parse_section(html, url, section_id)
        section_title = section_title or title
        links.extend(page_links)
        new = 0
        for t in rows:
            if t["id"] not in seen:
                seen.add(t["id"])
                topics.append(t)
                new += 1
        if args.max_pages and page >= args.max_pages:
            break
        nxt = sorted(p for p in pages if p > page and f"{origin}/forum/{section_id}-0-{p}" not in visited)
        if not nxt or (new == 0 and page > 1):
            break
        page = nxt[0]
        if args.delay:
            time.sleep(args.delay)

    selected = topics[: args.limit] if args.with_content and args.limit else (topics if args.with_content else [])
    for i, t in enumerate(selected, 1):
        log(f"[live] тема {i}/{len(selected)}: {t['id']}")
        html = get(session, t["url"], args)
        if html is None:
            continue
        posts, post_links = parse_topic(html, t, t["url"], section_id)
        t["posts"] = posts
        t["text_chars"] = sum(len(p["text"]) for p in posts)
        links.extend(post_links)
        if args.delay:
            time.sleep(args.delay)

    return finish(topics, links, section_title, base, "live")


# ------------------------------------------------------------- архивный режим

def wb_raw(session, original: str, args) -> str | None:
    """Находит последний сниппет Wayback для URL и возвращает 'raw' ссылку."""
    cdx = get(
        session,
        f"{WAYBACK}/cdx/search/cdx",
        args,
        params={
            "url": original.replace("https://", "").replace("http://", ""),
            "output": "json",
            "fl": "timestamp,original",
            "filter": "statuscode:200",
            "limit": "1",
        },
    )
    if not cdx:
        return None
    try:
        rows = json.loads(cdx)
        if len(rows) < 2:
            return None
        ts, orig = rows[1][0], rows[1][1]
        return f"{WAYBACK}/web/{ts}id_/{orig}"
    except Exception:
        return None


def archive_scrape(session, args, section_id: str, base: str) -> dict:
    import concurrent.futures as cf

    origin = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
    cache_path = os.path.join(os.path.dirname(os.path.abspath(args.output)), ".forum_cache.json")
    cache = json.load(open(cache_path, encoding="utf-8")) if os.path.exists(cache_path) else {}
    topics_cache = cache.setdefault("topics", {})
    seen_ids = cache.setdefault("seen_sections", [])

    # 1) Все ссылки на статьи из архивного sitemap
    log("[archive] ищу sitemap-forum.xml")
    sitemap = wb_raw(session, f"{origin}/sitemap-forum.xml", args)
    articles = {}
    if sitemap:
        xml = get(session, sitemap, args)
        if xml:
            for url, tid in re.findall(rf"<loc>(https?://[^<]*?/forum/{section_id}-(\d+)(?:-\d+)?)</loc>", xml):
                tid = int(tid)
                if tid > 0:
                    articles[tid] = {"id": tid, "title": None, "url": f"{origin}/forum/{section_id}-{tid}-1", "title_source": None}
    log(f"[archive] ссылок из sitemap: {len(articles)}")

    # 2) Страницы раздела из архива -> заголовки и метаданные
    log("[archive] индекс страниц раздела")
    cdx_pages = get(
        session,
        f"{WAYBACK}/cdx/search/cdx",
        args,
        params={
            "url": f"{urlparse(origin).netloc}/forum/{section_id}-0-",
            "matchType": "prefix",
            "output": "text",
            "fl": "timestamp,original",
            "filter": "statuscode:200",
            "collapse": "urlkey",
            "limit": "200",
        },
    )
    section_snaps = []
    if cdx_pages:
        for line in cdx_pages.splitlines():
            p = line.split()
            if len(p) == 2:
                section_snaps.append(f"{WAYBACK}/web/{p[0]}id_/{p[1]}")
    if origin + f"/forum/{section_id}" not in seen_ids:
        # основная страница тоже может содержать темы
        main = wb_raw(session, f"{origin}/forum/{section_id}", args)
        if main:
            section_snaps.append(main)

    section_titles = {}
    for snap in section_snaps:
        html = get(session, snap, args)
        if not html:
            continue
        _, rows, _, _ = parse_section(html, origin + f"/forum/{section_id}", section_id)
        for t in rows:
            section_titles[t["id"]] = t
            if t["id"] in articles:
                articles[t["id"]].update(
                    {
                        "title": t["title"],
                        "title_source": "section_page",
                        "description": t["description"],
                        "pinned": t["pinned"],
                        "replies": t["replies"],
                        "views": t["views"],
                        "author": t["author"],
                        "last_post_date": t["last_post_date"],
                    }
                )
        if args.delay:
            time.sleep(args.delay)
    log(f"[archive] заголовков со страниц раздела: {len(section_titles)}")

    # 3) Архивные страницы тем -> заголовки (и тексты при --with-content)
    log("[archive] индекс страниц тем")
    cdx_topics = get(
        session,
        f"{WAYBACK}/cdx/search/cdx",
        args,
        params={
            "url": f"{urlparse(origin).netloc}/forum/{section_id}-",
            "matchType": "prefix",
            "output": "text",
            "fl": "timestamp,original",
            "filter": "statuscode:200",
            "collapse": "urlkey",
            "limit": "5000",
        },
    )
    todo = {}
    if cdx_topics:
        for line in cdx_topics.splitlines():
            p = line.split()
            if len(p) < 2:
                continue
            m = re.search(rf"/forum/{section_id}-(\d+)-1$", p[1])
            if m and int(m.group(1)) > 0:
                tid = int(m.group(1))
                if tid in articles and str(tid) not in topics_cache:
                    todo[tid] = f"{WAYBACK}/web/{p[0]}id_/{p[1]}"
    log(f"[archive] страниц тем для загрузки: {len(todo)} (в кэше {len(topics_cache)})")

    def load(item):
        tid, snap = item
        html = get(session, snap, args)
        if not html:
            return tid, None
        soup = BeautifulSoup(html, "html.parser")
        node = soup.select_one("span.forum-title")
        entry = {"title": clean(node) if node else None}
        if args.with_content:
            posts, links = parse_topic(html, {"id": tid}, snap, section_id)
            entry["posts"] = posts
            entry["links"] = links
        return tid, entry

    done = 0
    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(load, item) for item in todo.items()]
        for fut in cf.as_completed(futures):
            try:
                tid, entry = fut.result()
            except Exception:
                continue
            if entry:
                topics_cache[str(tid)] = entry
                done += 1
            if done % 25 == 0:
                json.dump(cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False)
                log(f"[archive] загружено {done}/{len(todo)}")
            if args.delay:
                time.sleep(args.delay)
    json.dump(cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False)

    for tid_str, entry in topics_cache.items():
        tid = int(tid_str)
        if tid not in articles:
            continue
        if entry.get("title"):
            articles[tid]["title"] = entry["title"]
            articles[tid]["title_source"] = "topic_page"
        if args.with_content and entry.get("posts") is not None:
            articles[tid]["posts"] = entry["posts"]
            articles[tid]["text_chars"] = sum(len(p["text"]) for p in entry["posts"])

    # 4) Закреплённый список названий статей
    index = {"source_url": f"{origin}/forum/{section_id}-2456-1", "declared_total": 813, "names": [], "matched": []}
    index_html = None
    for tid, t in section_titles.items():
        if "Список статей" in t["title"]:
            snap = wb_raw(session, f"{origin}/forum/{section_id}-{tid}-1", args)
            if snap:
                index_html = get(session, snap, args)
            index["source_url"] = t["url"]
            break
    if index_html is None:
        snap = wb_raw(session, index["source_url"], args)
        if snap:
            index_html = get(session, snap, args)
    if index_html:
        names = parse_pinned_names(index_html)
        index["names"] = names
        known = {}
        for tid, a in articles.items():
            if a["title"]:
                known.setdefault(norm_text(a["title"]), tid)
        for name in names:
            key = norm_text(name)
            tid = known.get(key)
            if tid is None and len(key) > 6:
                cand = difflib.get_close_matches(key, list(known), n=1, cutoff=0.93)
                if cand:
                    tid = known[cand[0]]
            if tid is not None:
                index["matched"].append({"name": name, "url": articles[tid]["url"]})
                if not articles[tid]["title"]:
                    articles[tid]["title"] = name
                    articles[tid]["title_source"] = "pinned_index"
        log(f"[archive] список статей: {len(names)} названий, сопоставлено {len(index['matched'])}")

    links = [{"title": a["title"], "url": a["url"]} for a in articles.values()]
    result = finish(
        list(articles.values()),
        links,
        "Статьи Финогеева",
        base,
        "archive (Wayback Machine)",
    )
    result["pinned_article_index"] = index
    return result


# ------------------------------------------------------------------

def finish(topics: list, links: list, section_title: str, base: str, mode: str) -> dict:
    seen, uniq_links = set(), []
    for l in links:
        if l.get("url") and l["url"] not in seen:
            seen.add(l["url"])
            uniq_links.append(l)
    for t in topics:
        t.setdefault("posts", [])
        t.setdefault("text_chars", 0)
    return {
        "source": {
            "section_url": base,
            "section_title": section_title,
            "mode": mode,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "stats": {
            "articles_total": len(topics),
            "articles_with_title": sum(1 for t in topics if t["title"]),
            "articles_with_text": sum(1 for t in topics if t["posts"]),
            "unique_links": len(uniq_links),
        },
        "articles": topics,
        "links": uniq_links,
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Экстрактор статей и ссылок раздела форума uCoz -> JSON")
    p.add_argument("-u", "--section-url", default="https://astrovedic.ucoz.ru/forum/95")
    p.add_argument("-o", "--output", default="forum95_articles.json")
    p.add_argument("--mode", choices=("live", "archive", "auto"), default="auto")
    p.add_argument("--with-content", action="store_true", help="загружать текст сообщений статей")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--max-pages", type=int, default=0)
    p.add_argument("--workers", type=int, default=3, help="параллельные запросы в архивном режиме")
    p.add_argument("--delay", type=float, default=0.2)
    p.add_argument("--timeout", type=int, default=45)
    p.add_argument("--retries", type=int, default=3)
    p.add_argument("--proxy", default=None)
    args = p.parse_args()

    base = args.section_url.rstrip("/")
    m = re.search(r"/forum/(\d+)", urlparse(base).path)
    if not m:
        log("Ошибка: в URL нет номера раздела (/forum/95)")
        return 1
    section_id = m.group(1)
    session = session_for(args)

    mode = args.mode
    if mode == "auto":
        probe = get(session, base, args, timeout=min(args.timeout, 12), retries=0)
        mode = "live" if probe else "archive"
        log(f"Выбран режим: {mode}")

    try:
        result = live_scrape(session, args, section_id, base) if mode == "live" else archive_scrape(session, args, section_id, base)
    except Exception as exc:
        log(f"Ошибка: {exc}")
        return 1

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    log(f"Готово: {args.output} — {json.dumps(result['stats'], ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
