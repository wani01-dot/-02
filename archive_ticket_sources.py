"""Discover past events from public ticket listings without updating live data."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta
from urllib.parse import urlencode, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

import collect_archive as archive
import ticketdive_scraper as ticketdive
from media_catalog import ACTS, PublicSource, START, same_origin, today, write_catalog
from performer_matching import OFFICIAL_PROFILES, cast_matches
from scraper import get_tiget_title, tiget_detail_fields


def tiget_record(url, soup, before):
    fields = tiget_detail_fields(soup)
    if not fields or not fields.get("cast") or not fields.get("会場"):
        return []
    reported = re.fullmatch(r"\s*(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日(?:\s*[（(][^)）]+[）)])?\s*",
                            fields.get("開催日", ""))
    starts = re.findall(r"開演\s*[:：]?\s*(\d{1,2}:\d{2})", fields["times"])
    if not reported or len(set(starts)) != 1:
        return []
    try:
        day = date(*map(int, reported.groups()))
        start = time.fromisoformat(starts[0].zfill(5)).isoformat(timespec="minutes")
    except ValueError:
        return []
    if not START <= day < before:
        return []
    title = get_tiget_title(soup, "")
    if not title:
        return []
    return [dict(date=day.isoformat(), startTime=start, title=title, venue=fields["会場"],
                 performersText=fields["cast"], sourceUrl=url)]


def candidates(public, roots, listed, next_pages):
    found = set()
    for root in roots:
        queue = [root]
        seen = set()
        while queue and len(seen) < 3:
            url = queue.pop(0)
            seen.add(url)
            try:
                soup = BeautifulSoup(public.get(url), "html.parser")
            except (ValueError, UnicodeError, requests.RequestException) as exc:
                print(f"{url}: {type(exc).__name__}", flush=True)
                break
            found.update(listed(soup))
            queue.extend(sorted(next_pages(soup, url) - seen - set(queue)))
    return found


def tiget_links(soup):
    root = "https://tiget.net"
    return {urljoin(root, node["href"]) for node in soup.select("a[href]")
            if re.fullmatch(r"/events/\d+", node["href"])}


def tiget_next(soup, url):
    return {target for node in soup.select('a[rel~="next"][href]')
            if same_origin(url, target := urljoin(url, node["href"]))
            and urlsplit(target).path == "/events"}


def collect(name, roots, listed, next_pages, parse):
    rows = []
    try:
        public = PublicSource(roots[0])
        with public.session:
            links = candidates(public, roots, listed, next_pages)
            print(f"{name}: {len(links)} public event links", flush=True)
            before = today()
            for url in sorted(links)[:100]:
                try:
                    for event in parse(url, BeautifulSoup(public.get(url), "html.parser"), before):
                        ids = [pid for pid, label in ACTS.items()
                               if cast_matches(event["performersText"], {"id": pid, "name": label})]
                        if ids:
                            rows.append({**event, "source": name, "trackedPerformers": ids,
                                         "performerId": ids[0], "newUntil": ""})
                except (ValueError, UnicodeError, requests.RequestException) as exc:
                    print(f"{url}: {type(exc).__name__}", flush=True)
    except (ValueError, UnicodeError, requests.RequestException) as exc:
        print(f"{name}: {exc}", flush=True)
    print(f"{name}: {len(rows)} verified past entries", flush=True)
    return rows


def main():
    names = dict.fromkeys([*ACTS.values(), *(alias for _, values in OFFICIAL_PROFILES.values()
                                          for alias in values if " " not in alias)])
    roots = ["https://tiget.net/events?" + urlencode({"q[words]": name}) for name in names]
    with ThreadPoolExecutor(max_workers=2) as pool:
        tiget = pool.submit(collect, "tiget", roots, tiget_links, tiget_next, tiget_record)
        dive = pool.submit(collect, "ticketdive-official", ticketdive.SOURCES,
                           ticketdive.event_links, ticketdive.pagination_links,
                           lambda url, soup, before: ticketdive.parse_event(
                               url, soup, min_date=START, max_date=before - timedelta(days=1)))
        incoming = tiget.result() + dive.result()
    # Keep this command separate from the regular scrapers and their state.
    old = json.loads(archive.PATH.read_text(encoding="utf-8"))
    records = {archive.identity(row): row for row in old}
    for row in incoming:
        archive.add_confirmed_record(records, row)
    write_catalog(archive.PATH, sorted(records.values(),
                                       key=lambda row: (row["date"], row["startTime"], row["title"])))
    print(f"Archive: {len(records)} performances")


if __name__ == "__main__":
    main()
