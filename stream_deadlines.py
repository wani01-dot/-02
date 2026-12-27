"""Extract only dates that FANY's official page passes to its schedule renderer."""
from datetime import datetime, timezone, timedelta
import re

JST = timezone(timedelta(hours=9))
CALL = re.compile(
    r'PG_yts_display_BroadCastTime\s*\(\s*1\s*,\s*"broadcasttime"\s*,'
    r'\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,'
    r'\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"'
)

def extract_stream_deadlines(source_html, event_date, start_time):
    matches = CALL.findall(source_html)
    if len(matches) != 1:
        return None
    start, end, archive, sale, kind, tags = matches[0]
    if "fbv:yes" in tags or kind not in ("primary_live_streaming", "primary_streaming"):
        return None

    def stamp(raw):
        if not raw or raw.startswith("1970-01-01"):
            return ""
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                return ""
            return parsed.astimezone(JST).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            return ""

    actual = stamp(start)
    expected = f"{event_date} {start_time}"
    if (kind == "primary_live_streaming" and not actual) or (actual and actual != expected):
        return None
    return {
        name: value for name, value in {
            "saleEndAt": stamp(sale), "archiveEnd": stamp(archive)
        }.items()
        if value and value >= expected
    }
