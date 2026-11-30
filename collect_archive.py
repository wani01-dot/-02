import argparse
from theater_cast_review import apply_reviewed_casts
import subprocess
import urllib.error
import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path
from html.parser import HTMLParser

from notification_dedup import normalized_title, performer_ids
from performer_matching import cast_matches, normalized_name

BASE = "https://hashigo-live.com"
TARGETS = {"軟水": "nansui", "めぞん": "maison", "ピュート": "pyuto"}
MIN_DATE = "2020-01-01"
AGENT = "WaraiArchive"
PATH = Path(__file__).with_name("archive_events.json")

class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"): self.skip += 1
        if tag in ("h2", "h3", "p", "div", "article", "br"): self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag in ("script", "style"): self.skip = max(0, self.skip-1)
        if tag in ("h2", "h3", "p", "div", "article"): self.parts.append("\n")
    def handle_data(self, data):
        if not self.skip: self.parts.append(data)

def parse(html, url, today):
    parser = Text()
    parser.feed(html)
    lines = [s.strip() for s in "".join(parser.parts).splitlines() if s.strip()]
    rows = []
    for i, line in enumerate(lines):
        m = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*[（(][^）)]*[）)]\s*(\d{1,2}:\d{2})\s*[～〜]?", line)
        if not m: continue
        try:
            date = dt.date(*map(int, m.groups()[:3])).isoformat()
        except ValueError:
            continue
        if not MIN_DATE <= date < today: continue
        if i+2 >= len(lines): continue
        title = lines[i+1]
        cast = re.match(r"出演者\s*[:：]\s*(.*)", lines[i+2])
        if not cast: continue
        names = cast.group(1)
        if not names and i+3 < len(lines): names = lines[i+3]
        ids = [pid for name, pid in TARGETS.items() if cast_matches(names, {"name": name, "id": pid})]
        if not ids: continue
        rows.append(dict(date=date, startTime=m[4].zfill(5), title=title, performersText=names, trackedPerformers=ids, performerId=ids[0], source="hashigo", sourceUrl=url, newUntil=""))
    return rows

def identity(row):
    return (row["date"], row.get("startTime", ""), normalized_name(row["title"]),
            normalized_name(row.get("venue") or ""))


def add_record(records, row):
    key = identity(row)
    previous = records.get(key, {})
    ids = sorted({*previous.get("trackedPerformers", []), *row.get("trackedPerformers", [])})
    combined = {**row, **previous, "trackedPerformers": ids}
    if not combined.get("sourceUrl"):
        combined["sourceUrl"] = row.get("sourceUrl") or combined.get("url") or ""
    records[key] = combined


def merge_title(value):
    value = re.sub(r"^\s*\d{1,2}:\d{2}\s*開演\s*", "", value)
    return normalized_title(re.sub(r"※[^※]*料金.*$", "", value))


def merge_venue(row):
    venue = re.sub(r"[（(][^()（）]+[都道府県][）)]$", "", row.get("venue") or "")
    return normalized_name(venue)


def add_confirmed_record(records, row):
    """Keep separate sessions and venues while retaining corroborating source URLs."""
    if not row.get("startTime"):
        add_record(records, row)
        return
    matches = []
    for key, prior in records.items():
        if (prior["date"] != row["date"] or prior.get("startTime") != row["startTime"]
                or merge_title(prior["title"]) != merge_title(row["title"])
                or not performer_ids(prior) & performer_ids(row)):
            continue
        venues = {merge_venue(prior), merge_venue(row)} - {""}
        sources = {prior.get("source"), row.get("source")}
        same_fany = sources <= {"fany", "FANYオンラインチケット"}
        report = "theater_report" in sources
        if len(venues) <= 1 and (all(merge_venue(item) for item in (prior, row))
                                  or same_fany or report):
            matches.append(key)
    if len(matches) == 1:
        prior = records[matches[0]]
        url = row.get("sourceUrl")
        if url and url not in {prior.get("url"), prior.get("sourceUrl")}:
            refs = list(dict.fromkeys([*prior.get("additionalSourceUrls", []), url]))
            records[matches[0]] = {**prior, "additionalSourceUrls": refs,
                                   "trackedPerformers": sorted(performer_ids(prior) | performer_ids(row))}
    elif not matches:
        add_record(records, row)


def collect_history(records, today, ref):
    """Read each unique ticket catalog blob from the existing Git history."""
    history = subprocess.check_output(
        ["git", "log", "--first-parent", "--format=", "--raw", "--no-abbrev", ref,
         "--", "events.json", "data/events.json"], text=True,
    )
    seen = set()
    observations = set()
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as git:
        for line in history.splitlines():
            if not line.startswith(":"):
                continue
            oid = line.split()[3]
            if oid in seen or not oid.strip("0"):
                continue
            seen.add(oid)
            git.stdin.write((oid + "\n").encode())
            git.stdin.flush()
            header = git.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise ValueError(f"Missing catalog blob {oid}")
            payload = git.stdout.read(int(header[2]))
            git.stdout.read(1)
            try:
                data = json.loads(payload)
            except (ValueError, UnicodeError):
                continue
            rows = data if isinstance(data, list) else data.get("events", []) if isinstance(data, dict) else []
            for row in rows:
                if not isinstance(row, dict) or row.get("source") not in {"fany", "tiget", "eplus", "livepocket"}:
                    continue
                date, start, title = (row.get(field) or "" for field in ("date", "startTime", "title"))
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not MIN_DATE <= date < today or not title:
                    continue
                if not re.fullmatch(r"\d{1,2}:\d{2}", start):
                    continue
                cast = row.get("performersText") or []
                if isinstance(cast, str):
                    cast = [cast]
                if not isinstance(cast, list) or any(not isinstance(name, str) for name in cast):
                    continue
                observation = (date, start, title, row.get("venue"), row.get("sourceUrl"), tuple(cast))
                if observation in observations:
                    continue
                observations.add(observation)
                try:
                    dt.date.fromisoformat(date)
                except ValueError:
                    continue
                ids = [pid for name, pid in TARGETS.items()
                       if cast_matches(cast, {"name": name, "id": pid})]
                if not ids:
                    continue
                add_record(records, {
                    "date": date, "startTime": start.zfill(5), "title": title,
                    "venue": row.get("venue") or "", "source": row["source"],
                    "sourceUrl": row.get("sourceUrl") or "",
                    "performersText": row.get("performersText"),
                    "performerId": ids[0], "trackedPerformers": ids, "newUntil": "",
                })
        git.stdin.close()
        if git.wait():
            raise RuntimeError("git cat-file failed")
    print("Historical ticket catalogs:", len(seen))


def collect_saved_catalogs(records, today):
    performers = [{"name": name, "id": pid} for name, pid in TARGETS.items()]
    paths = ("theater_events", "ticketdive_events", "extra_discovery_events",
             "stream_events", "external_stream_events", "manual_events")
    for filename in paths:
        path = PATH.with_name(filename + ".json")
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data if isinstance(data, list) else data.get("events", [])
        if filename == "theater_events":
            rows = apply_reviewed_casts(rows, performers)
        for row in rows:
            day = row.get("date") or ""
            if not MIN_DATE <= day < today or not row.get("title"):
                continue
            try:
                dt.date.fromisoformat(day)
            except ValueError:
                continue
            source_url = row.get("sourceUrl") or row.get("url") or ""
            parsed = urllib.parse.urlsplit(source_url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                continue
            cast = row.get("performersText") or []
            ids = [p["id"] for p in performers if cast_matches(cast, p)]
            is_stream = filename in {"stream_events", "external_stream_events"} or row.get("category") == "stream"
            if not ids and (is_stream or filename == "manual_events"):
                # These catalogs store manually verified performer references separately from cast text.
                ids = sorted(set(row.get("performerIds") or row.get("trackedPerformers") or [])
                             & set(TARGETS.values()))
            if not ids:
                continue
            event = {
                "date": day, "title": row["title"], "startTime": row.get("startTime") or "",
                "venue": row.get("venue") or "", "sourceUrl": source_url, "newUntil": "",
                "source": row.get("source") or row.get("discoverySource") or filename,
                "performerId": ids[0], "trackedPerformers": ids, "performersText": cast,
            }
            if is_stream:
                event["category"] = "stream"
            add_record(records, event)


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=25) as response:
        if urllib.parse.urlsplit(response.geturl()).netloc != urllib.parse.urlsplit(BASE).netloc:
            raise ValueError("Unexpected archive host")
        return response.read().decode("utf-8")


def collect_hashigo(records, today):
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(fetch(BASE + "/robots.txt").splitlines())
    for name in TARGETS:
        seen = set()
        for page in range(1, 151):
            url = BASE+"/performer/"+urllib.parse.quote(name)+"/"+(f"page/{page}/" if page>1 else "")+"?live_type=past"
            if not robots.can_fetch(AGENT,url): raise RuntimeError("robots.txt disallows archive collection")
            try:
                html = fetch(url)
            except urllib.error.HTTPError as exc:
                if exc.code == 404: break
                raise
            rows = parse(html,url,today)
            signature = tuple((r["date"],r["startTime"],r["title"]) for r in rows)
            if not signature or signature in seen:
                if page == 1: raise RuntimeError("No records parsed: "+url)
                break
            seen.add(signature)
            for row in rows:
                add_record(records, row)
            time.sleep(max(2, robots.crawl_delay(AGENT) or 0))


def main():
    parser = argparse.ArgumentParser(description="Collect past events without using notification storage")
    parser.add_argument("--history-ref", default="HEAD")
    parser.add_argument("--hashigo", action="store_true", help="Fetch public listings only if robots permits it")
    args = parser.parse_args()
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    existing = json.loads(PATH.read_text(encoding="utf-8"))
    records = {identity(row): row for row in existing}
    incoming = {}
    collect_history(incoming, today, args.history_ref)
    collect_saved_catalogs(incoming, today)
    if args.hashigo:
        collect_hashigo(incoming, today)
    for row in incoming.values():
        if identity(row) in records:
            add_record(records, row)
        else:
            add_confirmed_record(records, row)
    temp = PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(sorted(records.values(),key=lambda r:(r["date"],r["startTime"],r["title"])),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(PATH)
    print("Archive records:",len(records))

if __name__ == "__main__":
    main()
