"""Recover dated media and completed performances from official theater articles."""
import argparse
import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta
from urllib.parse import urljoin, urlsplit
from xml.etree.ElementTree import ParseError

import requests
from bs4 import BeautifulSoup

import collect_archive as archive
from media_catalog import (ACTS, CATALOG, PublicSource, merge, sitemap_links, theater_detail,
                           theater_listing, today, write_catalog)
from performer_matching import cast_matches
from theater_scraper import THEATERS

REPORT_EVENT = re.compile(
    r"(?P<month>\d{1,2})[/／](?P<day>\d{1,2})\s*[(（](?P<weekday>[月火水木金土日])(?:祝)?[)）]\s*"
    r"(?P<time>\d{1,2}[:：]\d{2})\s*[「｢]"
)
CAST_LABEL = re.compile(r"^\s*【(?:出演者?|ゲスト|MC)】\s*(.+)")
PARTS = re.compile(r"第[一二三123][部回]|\d{1,2}:\d{2}")


def quoted_title(text):
    depth = 1
    for index, char in enumerate(text):
        if char in "「｢":
            depth += 1
        elif char in "」｣":
            depth -= 1
            if depth == 0:
                return text[:index].strip()
    return ""


def report_event(detail, published, url, theater):
    """Require a single dated session in the heading and explicit cast scoped to it."""
    heading = detail.h2.get_text(" ", strip=True)
    match = REPORT_EVENT.search(heading)
    if not match or len(re.findall(r"\d{1,2}[:：]\d{2}", heading)) != 1:
        return None
    title = quoted_title(heading[match.end():])
    if not title:
        return None
    casts = []
    for block in detail.select("p, li"):
        for line in block.get_text("\n", strip=True).splitlines():
            cast = CAST_LABEL.match(line)
            if cast:
                casts.append(cast[1])
    if not casts or any(PARTS.search(cast) for cast in casts):
        return None
    ids = [pid for pid, name in ACTS.items() if cast_matches(casts, {"name": name, "id": pid})]
    if not ids:
        return None
    for year in (published.year, published.year - 1):
        try:
            day = date(year, int(match["month"]), int(match["day"]))
            start = time.fromisoformat(unicodedata.normalize("NFKC", match["time"]).zfill(5)).isoformat(timespec="minutes")
        except ValueError:
            continue
        if ("月火水木金土日"[day.weekday()] == match["weekday"]
                and timedelta(0) <= published - day <= timedelta(days=30) and day < today()):
            venue = theater["venue"] if theater["venue"] in heading else ""
            return dict(date=day.isoformat(), startTime=start,
                        title=title, venue=venue, source="theater_report",
                        sourceUrl=url, performerId=ids[0], trackedPerformers=ids,
                        performersText=casts, newUntil="")
    return None


def discover(theater, limit):
    media, shows = [], []
    name = theater["name"]
    try:
        public = PublicSource(theater["url"])
        with public.session:
            try:
                paths = sitemap_links(public)
            except (requests.RequestException, ValueError, UnicodeError, ParseError) as exc:
                print(f"{name}: sitemap unavailable: {exc}", flush=True)
                paths = []
            # Visit one article per month per pass, prioritizing earlier calendar years.
            items = {}
            for url in sorted(paths, key=lambda u: (urlsplit(u).path[:8], u)):
                items.setdefault(urlsplit(url).path[:8], []).append(url)
            queue = [urls[i] for i in range(max(map(len, items.values()), default=0))
                     for urls in items.values() if i < len(urls)]
            # The linked report archive provides editorially scoped titles, including old reports.
            listed = []
            for path, maximum in (("/reports/", 24), ("/news/", 8)):
                url = urljoin(public.origin, path)
                seen = set()
                for _ in range(maximum):
                    if not url or url in seen:
                        break
                    seen.add(url)
                    try:
                        rows, url = theater_listing(public.get(url), url)
                    except (requests.RequestException, ValueError, UnicodeError):
                        break
                    listed.extend(rows)
            queue = list(dict.fromkeys([*listed, *queue]))
            print(f"{name}: {len(queue)} candidates; examining up to {limit}", flush=True)
            for url in queue[:limit]:
                try:
                    record = theater_detail(public.get(url), url, name + "・劇場公式")
                    if record is None:
                        continue
                    detail, row = record
                    media.append(row)
                    if "sec-reports-detail" in detail.get("class", []):
                        show = report_event(detail, date.fromisoformat(row["date"]), url, theater)
                        if show:
                            shows.append(show)
                except (requests.RequestException, ValueError, UnicodeError) as exc:
                    print(f"{name}: {urlsplit(url).path} {type(exc).__name__}", flush=True)
    except (requests.RequestException, ValueError, UnicodeError) as exc:
        print(f"{name}: archive unavailable: {exc}", flush=True)
    print(f"{name}: {len(media)} articles / {len(shows)} performances", flush=True)
    return media, shows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit-per-theater", type=int, choices=range(1, 1501), default=100)
    parser.add_argument("--theater", choices=[theater["id"] for theater in THEATERS])
    args = parser.parse_args()
    theaters = [theater for theater in THEATERS if args.theater in (None, theater["id"])]
    with ThreadPoolExecutor(max_workers=10) as pool:
        additions = list(pool.map(lambda theater: discover(theater, args.limit_per_theater), theaters))

    existing = json.loads(archive.PATH.read_text(encoding="utf-8"))
    media = json.loads(CATALOG.read_text(encoding="utf-8"))
    records = {archive.identity(row): row for row in existing}
    for media_rows, shows in additions:
        media = merge(media, media_rows)
        for show in shows:
            archive.add_confirmed_record(records, show)
    result = sorted(records.values(), key=lambda row: (row["date"], row["startTime"], row["title"]))
    write_catalog(archive.PATH, result)
    write_catalog(CATALOG, media)
    print(f"Archive: {len(result)} performances; media: {len(media)} articles")


if __name__ == "__main__":
    main()
