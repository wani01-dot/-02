"""Store public media references. Do not copy article bodies or download photos."""
import argparse
import json
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from performer_matching import OFFICIAL_PROFILES, cast_matches, normalized_name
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
    def __init__(self, url, *, allow_missing_robots=False):
        p = urlsplit(url)
        self.origin = f"{p.scheme}://{p.netloc}"
        base = self.origin + "/robots.txt"
        self.session = requests.Session()
        try:
            body = self.request(base)
        except requests.HTTPError as error:
            if not (allow_missing_robots and error.response is not None and error.response.status_code == 404):
                self.session.close()
                raise
            body = ""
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
        if not same_origin(self.origin, url) or not self.robots.can_fetch(AGENT, url):
            raise ValueError("robots.txt disallows collection")
        time.sleep(self.delay)
        return self.request(url)


THEATER_PATH = re.compile(r"/20(?:2[0-9])/((?:0[1-9]|1[0-2]))/[^/]+\.html$")
CAST_TEXT = re.compile(r"(?:^|【)(?:出演者?|ゲスト|MC)(?:】|[:：])\s*(.+)", re.I)
COMEDY_CONTEXT = re.compile(r"芸人|吉本|よしもと|漫才|お笑い|公演|対談|ライブ|劇場|コント")
REFERENCE_SUFFIX = r"(?=$|[\s、。！？!?:：・／/×&＆「」『』【】（）()〈〉]|さん|くん|選手|ら|が|の|と|も|に|を|は|で|休演|出演|単独|新ネタ|ライブ|インタビュー)"


def body_actors(title, blocks, *, official=False):
    text = " ".join([title, *blocks])
    if not official and not COMEDY_CONTEXT.search(text):
        return []
    ids = set()
    for block in blocks:
        if match := CAST_TEXT.search(block):
            ids.update(pid for pid, name in ACTS.items()
                       if cast_matches(match[1], {"id": pid, "name": name}))
    for pid, name in ACTS.items():
        # A short personal stage name needs the act attached or a labelled cast field.
        aliases = [alias for alias in OFFICIAL_PROFILES[pid][1]
                   if alias not in {"つるまる", "竹内智也", "原一刻", "大川内聡"}]
        for line in [title, *blocks]:
            normalized = normalized_name(line)
            if any(normalized_name(alias) in normalized for alias in aliases):
                ids.add(pid)
            # Preserve Japanese word boundaries before normalizing width and kana.
            line = unicodedata.normalize("NFKC", line)
            line = re.sub(r"メゾン", "めぞん", line)
            if not re.search(r"(?:^|[\s、。・／/×&＆「『【（(〈：:]|新ネタ)"
                             + re.escape(name) + REFERENCE_SUFFIX, line):
                continue
            if pid != "nansui":
                ids.add(pid)
                continue
            if re.search(r"硬水|水道|飲料|ミネラル|軟水器|軟水化", line):
                continue
            if official or re.search(r"(?:コンビ|芸人)(?:の)?[「『]?軟水|[「『]軟水[」』]", line):
                ids.add(pid)
    return sorted(ids)


def theater_listing(text, page_url):
    soup = BeautifulSoup(text, "html.parser")
    rows = {}
    next_page = None
    for link in soup.select("main a[href]"):
        target = urljoin(page_url, link["href"])
        if urlsplit(target).netloc != urlsplit(page_url).netloc:
            continue
        label = " ".join(link.stripped_strings)
        if re.fullmatch(r"次の\d+件", label) and urlsplit(target).path == urlsplit(page_url).path:
            next_page = target
        elif THEATER_PATH.fullmatch(urlsplit(target).path) and NEWS_DATE.match(label):
            rows[target] = label
    return rows, next_page


def theater_detail(text, url, source, *, recent=False):
    soup = BeautifulSoup(text, "html.parser")
    detail = soup.select_one("main .sec-news-detail, main .sec-reports-detail")
    if not detail or not detail.h2:
        return None
    stamp = detail.select_one(".year")
    month = detail.select_one(".monthday")
    if not stamp or not month:
        return None
    match = re.fullmatch(r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日",
                         stamp.get_text(strip=True) + month.get_text(strip=True))
    if not match:
        return None
    title = detail.h2.get_text(" ", strip=True)
    blocks = [line for block in detail.select("p, li")
              for line in block.get_text("\n", strip=True).splitlines()]
    ids = body_actors(title, blocks, official=True)
    if not ids:
        return None
    published = date(*map(int, match.groups())).isoformat()
    category = "レポート" if "sec-reports-detail" in detail.get("class", []) else None
    return detail, article(url, title, published, source, ids, category, recent=recent)


def sitemap_links(public):
    """Use same-origin sitemaps advertised by robots, never sitemap lastmod as publication."""
    queue = public.robots.site_maps() or []
    seen = set()
    links = set()
    while queue and len(seen) < 8:
        url = queue.pop(0)
        if url in seen or not same_origin(public.origin, url):
            continue
        seen.add(url)
        xml = public.get(url)
        if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
            raise ValueError("Unexpected XML entity")
        root = ElementTree.fromstring(xml)
        if root.tag.endswith("sitemapindex"):
            queue.extend(x.text for x in root.findall("./{*}sitemap/{*}loc") if x.text)
        else:
            links.update(x.text for x in root.findall("./{*}url/{*}loc")
                         if x.text and same_origin(public.origin, x.text)
                         and THEATER_PATH.fullmatch(urlsplit(x.text).path))
    return sorted(links)


def same_origin(base, url):
    left, right = urlsplit(base), urlsplit(url)
    return (left.scheme, left.netloc) == (right.scheme, right.netloc)


def parse_feed(text, source, *, recent=False, public=None):
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Unexpected XML entity")
    root = ElementTree.fromstring(text)
    rows = []
    detail_budget = 12
    for node in root.findall(".//item") + root.findall(".//{*}entry"):
        title = BeautifulSoup(node.findtext("{*}title") or "", "html.parser").get_text(" ", strip=True)
        link = node.find("{*}link")
        raw_date = node.findtext("{*}pubDate") or node.findtext("{*}published") or node.findtext("{*}date")
        summaries = [node.findtext("{*}" + field) or ""
                     for field in ("description", "summary", "encoded", "content")]
        blocks = [line for fragment in summaries
                  for line in BeautifulSoup(fragment, "html.parser").get_text("\n", strip=True).splitlines()]
        comedy_publisher = source in {"お笑いナタリー", "FANY Magazine"}
        ids = body_actors(title, blocks, official=comedy_publisher)
        if link is None or not raw_date:
            continue
        target = link.get("href") or link.text or ""
        if (not ids and public and detail_budget and same_origin(public.origin, target)
                and (comedy_publisher or COMEDY_CONTEXT.search(" ".join([title, *blocks])))):
            detail_budget -= 1
            try:
                page = BeautifulSoup(public.get(target), "html.parser")
                body = page.select_one("article [itemprop=articleBody], article .entry-content, main article")
                if body:
                    for irrelevant in body.select("nav, aside, footer, header, script, style"):
                        irrelevant.decompose()
                    blocks = [p.get_text(" ", strip=True) for p in body.select("p")]
                    ids = body_actors(title, blocks, official=False)
            except (requests.RequestException, ValueError, UnicodeError) as error:
                print(f"{source}: linked article validation: {type(error).__name__}", flush=True)
        if not ids:
            continue
        try:
            try:
                stamp = parsedate_to_datetime(raw_date)
            except ValueError:
                stamp = datetime.fromisoformat(raw_date)
            if stamp.tzinfo:
                stamp = stamp.astimezone(JST)
            rows.append(article(target, title, stamp.date().isoformat(),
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
                return parse_feed(public.get(url), source, recent=recent, public=public)
            if kind == "discover":
                page = BeautifulSoup(public.get(url), "html.parser")
                for tag in page.select('link[rel="alternate"][href][type]'):
                    if tag["type"] not in {"application/rss+xml", "application/atom+xml"}:
                        continue
                    feed_url = urljoin(url, tag["href"])
                    if urlsplit(feed_url).netloc == urlsplit(url).netloc:
                        rows.extend(parse_feed(public.get(feed_url), source, recent=recent, public=public))
                        break
                if not rows:
                    print(f"{source}: 対象記事を確認できませんでした", flush=True)
                return rows
            seen = set()
            for _ in range(pages):
                if not url or url in seen:
                    break
                seen.add(url)
                page_rows, url = theater_listing(public.get(url), url)
                for target in page_rows:
                    try:
                        verified = theater_detail(public.get(target), target, source, recent=recent)
                        if verified:
                            rows.append(verified[1])
                    except (requests.RequestException, ValueError, UnicodeError) as error:
                        print(f"{source}: article validation: {type(error).__name__}", flush=True)
            print(f"{source}: {len(seen)} pages, {len(rows)} articles", flush=True)
    except (requests.RequestException, ValueError, ElementTree.ParseError, UnicodeError) as error:
        print(f"{source}: {type(error).__name__}: {str(error)[:180]}", flush=True)
    return rows


def theater_story(row):
    if row["source"].endswith("・劇場公式") and urlsplit(row["url"]).hostname.endswith(".yoshimoto.co.jp"):
        return row["date"], normalized_name(row["title"]), row["category"]
    return None


def merge(existing, incoming):
    records = {canonical_url(row["url"]): row for row in existing}
    mirrors = {story: key for key, row in records.items() if (story := theater_story(row))}
    for row in incoming:
        url = canonical_url(row["url"])
        story = theater_story(row)
        key = url if url in records else mirrors.get(story, url)
        if key in records:
            prior = records[key]
            updated = {**prior, "performers": sorted(set(prior["performers"] + row["performers"]))}
            if url != key:
                updated["additionalSourceUrls"] = list(dict.fromkeys(
                    [*prior.get("additionalSourceUrls", []), url]))
            records[key] = updated
        else:
            records[key] = row
            if story:
                mirrors[story] = key
    return sorted(records.values(), key=lambda row: (row["date"], row["url"]), reverse=True)


def write_catalog(path, rows):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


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
    write_catalog(CATALOG, result)
    print(f"Media catalog: {len(result)} articles (+{len(result) - len(existing)})")


if __name__ == "__main__":
    main()
