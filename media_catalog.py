"""Store public media references. Do not copy article bodies or download photos."""
import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from performer_matching import OFFICIAL_PROFILES, normalized_name
from theater_scraper import THEATERS

CATALOG = Path("media_events.json")
START = date(2020, 1, 1)
JST = timezone(timedelta(hours=9))
ACTS = {"maison": "めぞん", "pyuto": "ピュート", "nansui": "軟水"}
CATEGORIES = ("ニュース", "インタビュー", "写真", "レポート", "コラム・連載",
              "雑誌・書籍", "テレビ・ラジオ", "特集・対談", "関連記事")
AGENT = "WaraiArchive/1.0"
FEEDS = {
    "お笑いナタリー": "https://natalie.mu/owarai/feed/news",
    "FANY Magazine": "https://magazine.fany.lol/feed/",
    "QJWeb": "https://qjweb.jp/feed/",
}
DISCOVERY_SITES = {
    "よしもと公式": "https://www.yoshimoto.co.jp/",
    "ORICON NEWS": "https://www.oricon.co.jp/",
    "WEBザテレビジョン": "https://thetv.jp/",
    "TV LIFE web": "https://www.tvlife.jp/",
    "PR TIMES": "https://prtimes.jp/",
    "note": "https://note.com/",
}
NEWS_DATE = re.compile(r"^(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日\s*(.+)")


def today():
    return datetime.now(JST).date()


def canonical_url(value):
    parts = urlsplit(str(value or "").strip())
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password:
        raise ValueError("Expected a public HTTP(S) article URL")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", urlencode(sorted(query)), ""))


def actors_in_title(title, comedy_source):
    text = normalized_name(title)
    if not comedy_source and not re.search("芸人|よしもと|漫才|お笑い|公演|対談|ライブ|劇場", title):
        return []
    return [pid for pid, name in ACTS.items()
            if any(normalized_name(alias) in text for alias in [name, *OFFICIAL_PROFILES[pid][1]])]


def category_for(title):
    rules = [
        ("テレビ・ラジオ", "テレビ|ラジオ|地上波|放送|冠番組"),
        ("雑誌・書籍", "雑誌|書籍|単行本|発売号"), ("インタビュー", "インタビュー"),
        ("特集・対談", "特集|対談"), ("レポート", "レポート|イベント報告"),
        ("コラム・連載", "コラム|連載"), ("写真", "写真|フォト"),
    ]
    return next((label for label, pattern in rules if re.search(pattern, title)), "ニュース")


def article(url, title, published, source, performers, category=None, thumbnail=None, *, recent=False):
    day = date.fromisoformat(published)
    url = canonical_url(url)
    if not START <= day <= today() or not title.strip() or not source.strip():
        raise ValueError("Article needs a verified publication date, title and source")
    ids = sorted(set(performers))
    if not ids or any(pid not in ACTS for pid in ids):
        raise ValueError("Select one or more of the three performers")
    category = category or category_for(title)
    if category not in CATEGORIES:
        raise ValueError("Unknown media category")
    row = {"url": url, "title": title.strip()[:240], "date": day.isoformat(),
           "source": source.strip()[:80], "performers": ids, "category": category}
    if recent and (today() - day).days <= 1:
        row["firstSeenAt"] = datetime.now(JST).isoformat()
    if thumbnail:
        image = canonical_url(thumbnail)
        if not image.startswith("https://"):
            raise ValueError("Use a permitted HTTPS thumbnail")
        row["thumbnail"] = image
    return row


class PublicSource:
    def __init__(self, url):
        p = urlsplit(url)
        self.origin = f"{p.scheme}://{p.netloc}"
        base = self.origin + "/robots.txt"
        self.session = requests.Session()
        try:
            body = self.request(base)
        except Exception:
            self.session.close()
            raise
        self.robots = RobotFileParser(base)
        self.robots.parse(body.splitlines())
        self.delay = max(1, self.robots.crawl_delay(AGENT) or self.robots.crawl_delay("*") or 0)

    def request(self, url):
        url = requests.utils.requote_uri(url)
        with self.session.get(url, timeout=10, headers={"User-Agent": AGENT}, allow_redirects=False,
                              stream=True) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError(f"Unapproved redirect or HTTP {response.status_code}")
            response.encoding = "utf-8"
            data = bytearray()
            for chunk in response.iter_content(64 * 1024):
                data.extend(chunk)
                if len(data) > 4_000_000:
                    raise ValueError("Public document exceeded size limit")
            return data.decode("utf-8")

    def get(self, url):
        if urlsplit(url).netloc != urlsplit(self.origin).netloc or not self.robots.can_fetch(AGENT, url):
            raise ValueError("robots.txt disallows collection")
        time.sleep(self.delay)
        return self.request(url)


def parse_theater(text, page_url, source, *, recent=False):
    soup = BeautifulSoup(text, "html.parser")
    rows = []
    next_page = None
    for link in soup.select("main a[href]"):
        target = urljoin(page_url, link["href"])
        if urlsplit(target).netloc != urlsplit(page_url).netloc:
            continue
        label = " ".join(link.stripped_strings)
        if re.fullmatch(r"次の\d+件", label) and urlsplit(target).path == "/news/":
            next_page = target
            continue
        match = NEWS_DATE.match(label)
        if not match or not re.search(r"/\d{4}/\d{2}/[^/]+\.html$", urlsplit(target).path):
            continue
        title = match[4]
        ids = actors_in_title(title, True)
        if not ids:
            continue
        try:
            published = date(*map(int, match.groups()[:3])).isoformat()
            rows.append(article(target, title, published, source, ids, recent=recent))
        except ValueError:
            continue
    return rows, next_page


def verify_theater_title(public, row, *, recent=False):
    soup = BeautifulSoup(public.get(row["url"]), "html.parser")
    heading = soup.select_one("main h2")
    title = heading.get_text(" ", strip=True) if heading else ""
    if not title:
        return None
    ids = actors_in_title(title, True)
    if not ids:
        return None
    return article(row["url"], title, row["date"], row["source"], ids, recent=recent)


def parse_feed(text, source, *, recent=False):
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Unexpected XML entity")
    root = ElementTree.fromstring(text)
    rows = []
    for node in root.findall(".//item") + root.findall(".//{*}entry"):
        title = BeautifulSoup(node.findtext("{*}title") or "", "html.parser").get_text(" ", strip=True)
        link = node.find("{*}link")
        raw_date = node.findtext("{*}pubDate") or node.findtext("{*}published") or node.findtext("{*}date")
        ids = actors_in_title(title, source in {"お笑いナタリー", "FANY Magazine"})
        if link is None or not raw_date or not ids:
            continue
        try:
            try:
                stamp = parsedate_to_datetime(raw_date)
            except ValueError:
                stamp = datetime.fromisoformat(raw_date)
            if stamp.tzinfo:
                stamp = stamp.astimezone(JST)
            rows.append(article(link.get("href") or link.text, title, stamp.date().isoformat(),
                                source, ids, recent=recent))
        except (TypeError, ValueError):
            continue
    return rows


def collect(source, url, kind, pages, recent):
    rows = []
    try:
        public = PublicSource(url)
        with public.session:
            if kind == "rss":
                return parse_feed(public.get(url), source, recent=recent)
            if kind == "discover":
                page = BeautifulSoup(public.get(url), "html.parser")
                for tag in page.select('link[rel="alternate"][href][type]'):
                    if tag["type"] not in {"application/rss+xml", "application/atom+xml"}:
                        continue
                    feed_url = urljoin(url, tag["href"])
                    if urlsplit(feed_url).netloc == urlsplit(url).netloc:
                        rows.extend(parse_feed(public.get(feed_url), source, recent=recent))
                        break
                if not rows:
                    print(f"{source}: 対象記事を確認できませんでした", flush=True)
                return rows
            seen = set()
            for _ in range(pages):
                if not url or url in seen:
                    break
                seen.add(url)
                page_rows, url = parse_theater(public.get(url), url, source, recent=recent)
                for row in page_rows:
                    try:
                        verified = verify_theater_title(public, row, recent=recent)
                        if verified:
                            rows.append(verified)
                    except (requests.RequestException, ValueError, UnicodeError) as error:
                        print(f"{source}: article validation: {type(error).__name__}", flush=True)
            print(f"{source}: {len(seen)} pages, {len(rows)} articles", flush=True)
    except (requests.RequestException, ValueError, ElementTree.ParseError, UnicodeError) as error:
        print(f"{source}: {type(error).__name__}: {str(error)[:180]}", flush=True)
    return rows


def merge(existing, incoming):
    records = {canonical_url(row["url"]): row for row in existing}
    for row in incoming:
        key = canonical_url(row["url"])
        if key in records:
            prior = records[key]
            records[key] = {**prior, "performers": sorted(set(prior["performers"] + row["performers"]))}
        else:
            records[key] = row
    return sorted(records.values(), key=lambda row: (row["date"], row["url"]), reverse=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("collect")
    ingest.add_argument("--backfill", action="store_true")
    ingest.add_argument("--pages", type=int, choices=range(1, 81), default=1)
    manual = commands.add_parser("add")
    for field in ("url", "title", "date", "source"):
        manual.add_argument("--" + field, required=True)
    manual.add_argument("--performers", nargs="+", choices=ACTS, required=True)
    manual.add_argument("--category", choices=CATEGORIES)
    manual.add_argument("--permitted-thumbnail")
    args = cli.parse_args()
    existing = json.loads(CATALOG.read_text(encoding="utf-8")) if CATALOG.exists() else []
    if args.command == "add":
        rows = [article(args.url, args.title, args.date, args.source, args.performers,
                        args.category, args.permitted_thumbnail)]
    else:
        jobs = [(name, url, "rss") for name, url in FEEDS.items()]
        jobs += [(name, url, "discover") for name, url in DISCOVERY_SITES.items()]
        jobs += [(theater["name"] + "・劇場公式",
                  urljoin(theater["url"], "/news/"), "theater") for theater in THEATERS]
        with ThreadPoolExecutor(max_workers=5) as pool:
            outputs = [pool.submit(collect, *job, args.pages, not args.backfill) for job in jobs]
            rows = [row for result in outputs for row in result.result()]
    result = merge(existing, rows)
    temp = CATALOG.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(CATALOG)
    print(f"Media catalog: {len(result)} articles (+{len(result) - len(existing)})")


if __name__ == "__main__":
    main()
