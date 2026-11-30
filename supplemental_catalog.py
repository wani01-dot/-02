"""Validate public radio schedules, podcasts and permission-checked event flyers."""
import argparse
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from itertools import islice
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from media_catalog import ACTS, CATALOG, JST, PublicSource, article, body_actors, canonical_url, merge, same_origin, write_catalog
from performer_matching import cast_matches
import standfm_catalog

RADIO = Path("radio_events.json")
FLYERS = Path("flyer_events.json")
SOURCES = Path("supplemental_sources.json")
KINDS = {"放送", "再放送", "アーカイブ公開"}
FAILURES = (ValueError, TypeError, KeyError, requests.RequestException, ElementTree.ParseError)


def read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def https(value):
    url = canonical_url(value)
    if not url.startswith("https://"):
        raise ValueError("HTTPS URL is required")
    return url


def timestamp(value):
    """Accept explicit Japanese schedule notation, including 25:30 and 26:00."""
    if parts := re.fullmatch(r"(\d{4}-\d{2}-\d{2})[ T](\d{1,2}):(\d{2})", value or ""):
        day, hour, minute = parts.groups()
        if int(hour) >= 48 or int(minute) >= 60:
            raise ValueError("Invalid station time")
        return datetime.combine(date.fromisoformat(day), datetime.min.time(), JST) + timedelta(
            hours=int(hour), minutes=int(minute))
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None or not re.search(r"T\d{2}:\d{2}", value):
        raise ValueError("An explicit broadcast time is required")
    return stamp.astimezone(JST)


def people(cast):
    return [pid for pid, name in ACTS.items() if cast_matches(cast, {"id": pid, "name": name})]


def radio_record(row):
    cast = row["cast"]
    if not isinstance(cast, list) or not all(isinstance(value, str) for value in cast):
        raise ValueError("Explicit cast list required")
    ids = people(cast)
    if not ids or row.get("kind") not in KINDS or not row["title"].strip() or not row["station"].strip():
        raise ValueError("Confirmed title, station, tracked cast and broadcast format required")
    air = timestamp(row["airAt"])
    if air.year < 2020:
        raise ValueError("Schedule precedes catalog range")
    src = https(row["sourceUrl"])
    raw_id = row.get("episodeId")
    original_id = str(raw_id).strip() if isinstance(raw_id, (str, int)) else ""
    if not original_id:
        raise ValueError("Stable publisher episode ID required")
    publisher = urlsplit(src).hostname
    result = {"id": "|".join([publisher, original_id, row["kind"]]),
              "title": row["title"].strip(), "station": row["station"].strip(),
              "cast": cast, "performers": ids, "airAt": air.isoformat(), "kind": row["kind"],
              "sourceUrl": src}
    if row.get("appearance"):
        result["appearance"] = str(row["appearance"]).strip()
    if row.get("listenUrl"):
        result["listenUrl"] = https(row["listenUrl"])
    for key in ("endAt", "listenUntil"):
        if row.get(key):
            stamp = timestamp(row[key])
            if stamp <= air:
                raise ValueError(f"{key} must follow broadcast time")
            result[key] = stamp.isoformat()
    return result


def flyer_record(row):
    ids = row.get("performers", [])
    permission = row.get("permission", "").strip()
    link_only = row.get("linkOnly") is True
    start = row.get("startTime", "").strip()
    if (not isinstance(ids, list) or not ids or set(ids) - ACTS.keys()
            or not row["title"].strip() or not row["publisher"].strip()
            or not (link_only or permission and row.get("imageUrl") and row.get("permissionUrl"))
            or start and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", start)):
        raise ValueError("Confirmed flyer details or embedding permission required")
    day = date.fromisoformat(row["date"])
    if day.year < 2020:
        raise ValueError("Event precedes catalog range")
    result = {"title": row["title"].strip(), "venue": row.get("venue", "").strip(), "publisher": row["publisher"].strip(),
              "startTime": start, "date": day.isoformat(), "performers": sorted(set(ids)),
              "sourceUrl": https(row["sourceUrl"]), "linkOnly": link_only,
              "acquiredAt": row.get("acquiredAt") or datetime.now(JST).date().isoformat()}
    if row.get("dateEnd"):
        end = date.fromisoformat(row["dateEnd"])
        if end < day:
            raise ValueError("Event end precedes start")
        result["dateEnd"] = end.isoformat()
    for field in ("eventUrl", "imageUrl"):
        if row.get(field):
            result[field] = https(row[field])
    if not link_only:
        result.update(permission=permission, permissionUrl=https(row["permissionUrl"]))
        if row.get("credit"):
            result["credit"] = row["credit"].strip()
    return result


def merge_radio(existing, incoming, now, *, backfill):
    rows = {row["id"]: row for row in existing}
    known_channels = {row.get("channelId") for row in existing if row.get("publishedAt")}
    for row in incoming:
        if row.get("channelId"):
            prior = rows.get(row["id"], {})
            if prior.get("castConfirmed") and not row.get("castConfirmed"):
                row = {**row, "performers": prior["performers"], "cast": prior["cast"], "castConfirmed": True}
            if prior.get("publishedAt") and not row.get("publishedAt"):
                continue
            fresh = row.get("publishedAt") and timedelta(0) <= now - timestamp(row["publishedAt"]) <= timedelta(days=2)
            if not backfill and fresh and not prior.get("publishedAt") and row["channelId"] in known_channels:
                row = {**row, "observedAt": now.isoformat()}
            rows[row["id"]] = {**prior, **row}
            continue
        key = row["id"]
        stamp = timestamp(row["airAt"])
        old = rows.get(key)
        cross_reference = next((item for item in rows.values()
                                if item["id"] != key and all(item[k] == row[k] for k in
                                    ("station", "airAt", "kind", "title"))
                                and set(item["performers"]) & set(row["performers"])), None)
        if cross_reference:
            continue
        changed = old is not None and old["airAt"] != row["airAt"]
        if old and not changed:
            rows[key] = {**old, **row}
            continue
        if not backfill and stamp > now and row["kind"] != "アーカイブ公開":
            row = {**row, "observedAt": now.isoformat(),
                   **({"previousAirAt": old["airAt"]} if changed else {})}
        rows[key] = row
    return sorted(rows.values(), key=lambda row: (row["airAt"], row["id"]))


def merge_flyers(existing, incoming):
    def key(row):
        return (row["date"], row["startTime"], name_key(row["title"]),
                name_key(row.get("venue", "")), row.get("imageUrl") or row["sourceUrl"])

    rows = {key(row): row for row in existing}
    for row in incoming:
        identity = key(row)
        previous = rows.get(identity)
        if previous is None or previous.get("linkOnly") and not row.get("linkOnly"):
            rows[identity] = {**(previous or {}), **row}
    return sorted(rows.values(), key=lambda row: (row["date"], row["sourceUrl"], row.get("imageUrl", "")))


def structured(page):
    soup = BeautifulSoup(page, "html.parser")
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            value = json.loads(tag.string or "")
        except ValueError:
            continue
        nodes = value if isinstance(value, list) else value.get("@graph", [value]) if isinstance(value, dict) else []
        for node in nodes:
            if isinstance(node, dict):
                yield node


def list_value(value):
    return value if isinstance(value, list) else [value] if value else []


def schema_cast(node):
    return [entry.get("name", "") if isinstance(entry, dict) else entry
            for field in ("performer", "actor", "contributor")
            for entry in list_value(node.get(field)) if isinstance(entry, (str, dict))]


def station_name(node, source):
    for entry in list_value(node.get("publishedOn") or node.get("broadcastService")):
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            return entry["name"]
    return "" if source.get("kind") == "radio_news" else source["publisher"]


def broadcasts(page, source):
    for node in structured(page):
        if "BroadcastEvent" not in list_value(node.get("@type")):
            continue
        try:
            yield radio_record({
                "episodeId": node.get("@id") or node.get("identifier"), "title": node["name"],
                "cast": schema_cast(node), "station": station_name(node, source),
                "kind": "再放送" if node.get("isRepeat") is True else "放送",
                "appearance": node.get("eventAttendanceMode"),
                "airAt": node["startDate"], "endAt": node.get("endDate"),
                "listenUrl": node.get("url"), "sourceUrl": source["url"],
            })
        except FAILURES:
            continue


def podcast_articles(xml, source, *, recent=False):
    from email.utils import parsedate_to_datetime

    if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise ValueError("Unsupported XML")
    root = ElementTree.fromstring(xml)
    for node in root.findall("./channel/item") + root.findall("./{*}entry"):
        title = node.findtext("{*}title") or ""
        link = node.find("{*}link")
        published = node.findtext("{*}pubDate") or node.findtext("{*}published")
        if link is None or not published:
            continue
        url = link.get("href") or link.text
        summary = node.findtext("{*}description") or node.findtext("{*}summary") or ""
        ids = sorted(set(body_actors(title, [BeautifulSoup(summary, "html.parser").get_text(" ")],
                                     official=source.get("officialComedy", False))) |
                     set(people(source.get("regularCast", []))))
        if not ids:
            continue
        try:
            try:
                stamp = parsedate_to_datetime(published)
            except ValueError:
                stamp = datetime.fromisoformat(published)
            if stamp.tzinfo is None:
                continue
            yield article(https(url), title, stamp.astimezone(JST).date().isoformat(), source["publisher"],
                          ids, "テレビ・ラジオ", recent=recent)
        except FAILURES:
            continue


def name_key(value):
    return "".join(unicodedata.normalize("NFKC", value).split()).casefold()


def permitted_license(url):
    parsed = urlsplit(url or "")
    return parsed.scheme == "https" and parsed.netloc == "creativecommons.org" and bool(
        re.fullmatch(r"/(?:licenses/(?:by|by-sa)/4\.0|publicdomain/(?:zero|mark)/1\.0)/?", parsed.path))


def licensed_flyers(page, event):
    for node in structured(page):
        if not any(kind == "Event" or kind.endswith("Event") for kind in list_value(node.get("@type"))
                   if isinstance(kind, str)):
            continue
        try:
            day = timestamp(node["startDate"])
            location = node["location"]["name"]
            ids = people(schema_cast(node))
            if (day.date().isoformat() != event["date"] or day.strftime("%H:%M") != event["startTime"]
                    or name_key(node["name"]) != name_key(event["title"])
                    or name_key(location) != name_key(event["venue"])
                    or not set(ids) & set(event["performers"])):
                continue
            for image in list_value(node.get("image")):
                if not isinstance(image, dict) or not permitted_license(image.get("license")):
                    continue
                creator = image.get("creator")
                credit = image.get("creditText") or (creator.get("name") if isinstance(creator, dict) else creator)
                if not isinstance(credit, str) or not credit.strip():
                    continue
                yield flyer_record({**event, "performers": ids, "imageUrl": image["contentUrl"],
                                    "credit": credit, "permission": "公式掲載の画像ライセンス",
                                    "permissionUrl": image["license"]})
        except FAILURES:
            continue


def news_broadcasts(xml, source, public):
    if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
        raise ValueError("Unsupported XML")
    root = ElementTree.fromstring(xml)
    remaining = 4
    for node in root.findall("./channel/item") + root.findall("./{*}entry"):
        title = node.findtext("{*}title") or ""
        summary = node.findtext("{*}description") or node.findtext("{*}summary") or ""
        summary = BeautifulSoup(summary, "html.parser").get_text(" ", strip=True)
        if not re.search(r"ラジオ|ポッドキャスト|podcast", title + summary, re.I):
            continue
        if not body_actors(title, [summary], official=True):
            continue
        link = node.find("{*}link")
        url = (link.get("href") or link.text or "") if link is not None else ""
        if not same_origin(public.origin, url):
            continue
        try:
            yield from broadcasts(public.get(url), {**source, "url": url})
        except FAILURES as error:
            print(f'{source["publisher"]}: radio article {type(error).__name__}')
        remaining -= 1
        if not remaining:
            break


def collect_radio(sources, *, recent=False):
    radio, media = [], []
    for source in sources:
        try:
            public = PublicSource(source["url"])
            with public.session:
                body = public.get(source["url"])
                if source["kind"] == "radio_news":
                    radio.extend(news_broadcasts(body, source, public))
                    continue
                if source["kind"] == "broadcast":
                    radio.extend(broadcasts(body, source))
                    continue
                if source["kind"] == "podcast_home":
                    soup = BeautifulSoup(body, "html.parser")
                    feeds = (urljoin(source["url"], tag["href"]) for tag in soup.select(
                        'link[rel="alternate"][type="application/rss+xml"][href]'))
                    feed = next((url for url in feeds if same_origin(public.origin, url)), "")
                    if not feed:
                        print(f'{source["publisher"]}: no advertised same-origin RSS')
                        continue
                    body = public.get(feed)
                media.extend(podcast_articles(body, source, recent=recent))
        except FAILURES as error:
            print(f'{source["publisher"]}: {type(error).__name__}')
    return radio, media


def flyer_sources(backfill):
    now = datetime.now(JST).date().isoformat()
    files = (("archive_events.json",) if backfill else
             ("theater_events.json", "discovered_events.json", "events.json", "ticketdive_events.json"))
    candidates = {}
    for name in files:
        data = read(Path(name))
        rows = data if isinstance(data, list) else data.get("events", [])
        for row in rows:
            url = row.get("sourceUrl")
            ids = row.get("trackedPerformers") or [row.get("performerId")]
            if not url or not url.startswith("https://") or not row.get("venue") or not row.get("startTime"):
                continue
            if not backfill and row["date"] < now:
                continue
            identity = (url, row["date"], row["startTime"], row["title"], row["venue"])
            candidates.setdefault(identity, set()).update(set(ids) & ACTS.keys())
    limit = 18 if backfill else 9
    # Rotate a bounded set to revisit announcements without hammering publishers.
    by_host = {}
    for key, ids in candidates.items():
        if ids:
            by_host.setdefault(urlsplit(key[0]).hostname, []).append((key, ids))
    rotation = int(datetime.now(JST).timestamp()) // 10800
    items = []
    for values in by_host.values():
        offset = (rotation * 2) % len(values)
        items.append(values[offset:] + values[:offset])
    offset = rotation % len(items) if items else 0
    items = items[offset:] + items[:offset]
    queue = (entries[i] for i in range(max(map(len, items), default=0))
             for entries in items if i < len(entries))
    for (url, day, start, title, venue), ids in islice(queue, limit):
        if not ids:
            continue
        publisher = urlsplit(url).hostname
        yield {"eventUrl": url, "sourceUrl": url, "date": day, "startTime": start, "title": title,
               "venue": venue, "performers": sorted(ids), "publisher": publisher}


def independent_flyers(page, source, publisher):
    for node in structured(page):
        if not any(kind == "Event" or kind.endswith("Event") for kind in list_value(node.get("@type"))
                   if isinstance(kind, str)):
            continue
        for image in list_value(node.get("image")):
            if not isinstance(image, dict) or not re.search(
                    r"告知画像|フライヤー|ポスター|flyer|poster",
                    str(image.get("caption") or image.get("name") or ""), re.I):
                continue
            try:
                start = timestamp(node["startDate"])
                location = node.get("location") or {}
                ids = people(schema_cast(node))
                licensed = permitted_license(image.get("license")) and bool(image.get("creditText"))
                yield flyer_record({"title": node["name"], "date": start.date().isoformat(),
                    "startTime": start.strftime("%H:%M"), "venue": location.get("name") or "",
                    "performers": ids, "publisher": publisher, "sourceUrl": source,
                    "imageUrl": image["contentUrl"], "linkOnly": not licensed,
                    "permission": "公式掲載の画像ライセンス" if licensed else "",
                    "permissionUrl": image.get("license"), "credit": image.get("creditText")})
            except FAILURES:
                continue


def collect_flyers(explicit, backfill):
    rows = []
    sessions = {}
    try:
        articles = [dict(sourceUrl=row["url"], publisher=row["source"]) for row in read(CATALOG)
                    if row["source"].endswith("・劇場公式") and re.search(r"開催|公演|チケット", row["title"])]
        offset = int(datetime.now(JST).timestamp()) // 10800 % max(len(articles), 1)
        editorial = (articles[offset:] + articles[:offset])[:12 if backfill else 3]
        for event in [*explicit, *flyer_sources(backfill), *editorial]:
            url = event["sourceUrl"]
            origin = urlsplit(url).netloc
            try:
                if origin not in sessions:
                    sessions[origin] = None
                    sessions[origin] = PublicSource(url)
                public = sessions[origin]
                if public:
                    page = public.get(url)
                    if "eventUrl" in event:
                        rows.extend(licensed_flyers(page, event))
                    rows.extend(independent_flyers(page, url, event["publisher"]))
            except FAILURES as error:
                print(f"{origin}: flyer {type(error).__name__}")
    finally:
        for public in sessions.values():
            if public:
                public.session.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("collect", "backfill", "standfm", "radio", "flyer"))
    parser.add_argument("--input", type=Path, help="Reviewed JSON object for a manual addition")
    args = parser.parse_args()
    media, radio, flyers = [], [], []
    if args.mode in {"radio", "flyer"}:
        if args.input is None:
            parser.error("--input is required for manual additions")
        row = read(args.input)
        if args.mode == "radio":
            radio = [radio_record(row)]
        else:
            flyers = [flyer_record(row)]
    elif args.mode == "standfm":
        radio = standfm_catalog.collect()
    else:
        config = read(SOURCES)
        radio, media = collect_radio(config["radio"], recent=args.mode == "collect")
        flyers = collect_flyers(config["flyers"], args.mode == "backfill")
        radio.extend(standfm_catalog.collect(backfill=args.mode == "backfill"))
    for path, rows in (
        (RADIO, merge_radio(read(RADIO), radio, datetime.now(JST), backfill=args.mode in {"backfill", "flyer"})),
        (FLYERS, merge_flyers(read(FLYERS), flyers)),
        (CATALOG, merge(read(CATALOG), media)),
    ):
        if rows != read(path):
            write_catalog(path, rows)
        print(f"{path}: {len(rows)}")


if __name__ == "__main__":
    main()
