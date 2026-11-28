import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path
from html.parser import HTMLParser

BASE = "https://hashigo-live.com"
TARGETS = {"軟水": "nansui", "めぞん": "maison", "ピュート": "pyuto"}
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
        date = dt.date(*map(int, m.groups()[:3])).isoformat()
        if date >= today: continue
        if i+2 >= len(lines): continue
        title = lines[i+1]
        cast = re.match(r"出演者\s*[:：]\s*(.*)", lines[i+2])
        if not cast: continue
        names = cast.group(1)
        if not names and i+3 < len(lines): names = lines[i+3]
        ids = [v for k,v in TARGETS.items() if re.search(r"(?:^|[、,，])\s*"+re.escape(k)+r"(?:\s|[、,，]|$)", names)]
        if not ids: continue
        rows.append(dict(date=date, startTime=m[4].zfill(5), title=title, performersText=names, trackedPerformers=ids, performerId=ids[0], source="hashigo", url=url, newUntil=""))
    return rows

def main():
    robots = urllib.robotparser.RobotFileParser(BASE+"/robots.txt")
    robots.read()
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    old = json.loads(PATH.read_text(encoding="utf-8"))
    records = {(r["date"],r["startTime"],r["title"]):r for r in old}
    for name in TARGETS:
        seen = set()
        for page in range(1, 151):
            url = BASE+"/performer/"+urllib.parse.quote(name)+"/"+(f"page/{page}/" if page>1 else "")+"?live_type=past"
            if not robots.can_fetch(AGENT,url): raise RuntimeError("robots.txt disallows archive collection")
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":AGENT}),timeout=30) as response:
                    html = response.read().decode("utf-8")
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
                key = (row["date"],row["startTime"],row["title"])
                prev = records.get(key,{})
                row["trackedPerformers"] = sorted(set(prev.get("trackedPerformers",[])+row["trackedPerformers"]))
                records[key] = {**prev, **row}
            time.sleep(max(2, robots.crawl_delay(AGENT) or 0))
    temp = PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(sorted(records.values(),key=lambda r:(r["date"],r["startTime"],r["title"])),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(PATH)
    print("Archive records:",len(records))

if __name__ == "__main__":
    main()
