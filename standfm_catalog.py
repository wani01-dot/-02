"""Read publisher-linked public stand.fm metadata and keep publication separate from schedule."""
import json
import os
import re
from collections import deque
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from media_catalog import JST, PublicSource, same_origin

PROGRAMS = Path("radio-programs.json")
ROOT = "https://stand.fm"
EPISODE = re.compile(r"/episodes/([0-9a-fA-F]{24})/?$")


def channel_url(program):
    return f'{ROOT}/channels/{program["id"]}'


def episode_url(value):
    url = urlsplit(value or "")
    match = EPISODE.fullmatch(url.path)
    return f"{ROOT}/episodes/{match[1].lower()}" if match and same_origin(ROOT, value) else ""


def zoned(value):
    if not isinstance(value, str) or not value or "T" not in value and ":" not in value:
        return None
    try:
        try:
            stamp = datetime.fromisoformat(value)
        except ValueError:
            stamp = parsedate_to_datetime(value)
        return stamp.astimezone(JST) if stamp.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def record(program, url, title, published=None, scheduled=None, description="", cast=None, now=None):
    from supplemental_catalog import people

    url = episode_url(url)
    now = now or datetime.now(JST)
    if not url or not isinstance(title, str) or not title.strip():
        return None
    published, scheduled = zoned(published), zoned(scheduled)
    if published and published > now:
        published = None
    when = published or scheduled
    if not when or when.year < 2020:
        return None
    names = [name for name in (cast or []) if isinstance(name, str) and name.strip()]
    ids = people(names) if names else program["performers"]
    if not ids:
        return None
    text = BeautifulSoup(description or "", "html.parser").get_text(" ", strip=True)
    result = dict(id="standfm|" + url.rsplit("/", 1)[-1], channelId=program["id"], episodeId=url.rsplit("/", 1)[-1],
                  title=title.strip(), program=program["name"], station="stand.fm",
                  sourceUrl=url, listenUrl=url, channelUrl=channel_url(program),
                  cast=names or program["cast"], performers=ids,
                  airAt=when.isoformat(), kind="アーカイブ公開" if published else "放送",
                  description=text[:500], castConfirmed=bool(names))
    if published:
        result["publishedAt"] = published.isoformat()
    if scheduled:
        result["scheduledAt"] = scheduled.isoformat()
    if re.search(r"特別配信|臨時配信", title):
        result["special"] = True
    return result


def rss_rows(xml, program):
    if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise ValueError("Unsupported XML")
    root = ElementTree.fromstring(xml)
    rows = []
    for item in root.findall("./channel/item") + root.findall("./{*}entry"):
        urls = [(tag.get("href") or tag.text or "") for tag in item.findall("{*}link")]
        urls.append(item.findtext("{*}guid") or "")
        url = next((episode_url(u) for u in urls if episode_url(u)), "")
        guests = [tag.text for tag in item.findall("{*}performer") if tag.text]
        result = record(program, url, item.findtext("{*}title"),
                        item.findtext("{*}pubDate") or item.findtext("{*}published"),
                        description=item.findtext("{*}description") or item.findtext("{*}summary"),
                        cast=guests)
        if result:
            rows.append(result)
    return rows, [link["href"] for link in (node.attrib for node in root.findall(".//{*}link"))
                  if link.get("rel") == "next" and link.get("href")]


def public_page_records(soup, program, page):
    script = soup.select_one('script#__NEXT_DATA__[type="application/json"]')
    if not script:
        return
    try:
        root = json.loads(script.string or "")
        queue = [root["props"]["pageProps"]]
    except (ValueError, TypeError, KeyError):
        return
    while queue:
        node = queue.pop()
        if isinstance(node, list):
            queue.extend(node)
        elif isinstance(node, dict):
            queue.extend(value for value in node.values() if isinstance(value, (list, dict)))
            own = node.get("episodeId") or node.get("id") or node.get("_id")
            published = node.get("publishedAt")
            if not isinstance(own, str) or not re.fullmatch(r"[0-9a-fA-F]{24}", own):
                continue
            url = f"{ROOT}/episodes/{own}"
            if node.get("channelId") != program["id"] and episode_url(page) != url:
                continue
            row = record(program, url, node.get("title"), published, node.get("scheduledAt"),
                         node.get("description") if isinstance(node.get("description"), str) else "")
            if row:
                yield row


def markup_rows(html, program, page):
    from supplemental_catalog import list_value, schema_cast, structured

    soup = BeautifulSoup(html, "html.parser")
    rows = list(public_page_records(soup, program, page))
    for item in structured(html):
        if not {"PodcastEpisode", "BroadcastEvent"}.intersection(list_value(item.get("@type"))):
            continue
        announced = item.get("startDate") if "BroadcastEvent" in list_value(item.get("@type")) else None
        published = item.get("datePublished")
        row = record(program, item.get("url") or item.get("@id") or page, item.get("name"),
                     published, announced, item.get("description"), schema_cast(item))
        if row:
            rows.append(row)
    meta = lambda key: soup.select_one(f'meta[property="{key}"][content]')
    published, title, description = (meta(key) for key in ("article:published_time", "og:title", "og:description"))
    if published and title and episode_url(page) and not rows:
        row = record(program, page, title["content"], published["content"],
                     description=description["content"] if description else "")
        if row:
            rows.append(row)
    return rows, soup


def collect_channel(public, program, *, backfill):
    start = channel_url(program)
    queue = deque([(start, "html"), (f'{ROOT}/rss/{program["id"]}', "rss")])
    visited, rows, failures = set(), {}, []
    limit = 650 if backfill else 20
    while queue and len(visited) < limit:
        url, kind = queue.popleft()
        if url in visited or not same_origin(ROOT, url):
            continue
        visited.add(url)
        try:
            text = public.get(url)
            if kind == "rss":
                found, links = rss_rows(text, program)
                queue.extend((urljoin(url, link), "rss") for link in links)
            else:
                found, soup = markup_rows(text, program, url)
                if not episode_url(url):
                    for tag in soup.select('link[rel~="alternate"][type="application/rss+xml"][href], a[href]'):
                        target = urljoin(url, tag["href"])
                        if (tag.name == "link" or "rss" in tag.get_text(strip=True).lower()) and same_origin(ROOT, target):
                            if "/rss" in urlsplit(target).path or tag.name == "link":
                                queue.appendleft((target, "rss"))
                        elif episode_url(target):
                            queue.append((episode_url(target), "html"))
                    for tag in soup.select('[rel~="next"][href]'):
                        target = urljoin(url, tag["href"])
                        if urlsplit(target).path.rstrip("/") == urlsplit(start).path:
                            queue.appendleft((target, "html"))
            for row in found:
                old = rows.get(row["id"], {})
                merged = {**old, **row}
                if old.get("castConfirmed") and not row.get("castConfirmed"):
                    merged.update(cast=old["cast"], performers=old["performers"], castConfirmed=True)
                if old.get("publishedAt") and not row.get("publishedAt"):
                    merged.update(airAt=old["airAt"], kind=old["kind"])
                rows[row["id"]] = merged
        except (requests.RequestException, ValueError, TypeError, ElementTree.ParseError) as error:
            detail = f"{urlsplit(url).path}: {error}"
            failures.append(detail)
            print(f'{program["name"]} {detail}', flush=True)
    details = " / ".join(failures[:2]) if not rows else ""
    report(f'{program["name"]}: {len(rows)} episodes; {len(visited)} public pages/feeds'
           + (f"; {details}" if details else ""))
    return list(rows.values())


def report(line):
    print(line, flush=True)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        escaped = line.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print("::notice title=stand.fm::" + escaped, flush=True)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"- {line}\n")


def collect(backfill=False):
    programs = json.loads(PROGRAMS.read_text(encoding="utf-8"))
    try:
        public = PublicSource(ROOT, allow_missing_robots=True)
    except (requests.RequestException, ValueError) as error:
        for program in programs:
            report(f'{program["name"]} {channel_url(program)}: 0; robots.txt: {error}')
        return []
    with public.session:
        return [row for program in programs for row in collect_channel(public, program, backfill=backfill)]
