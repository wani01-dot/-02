"""Send one short digest of newly discovered media, after the live notification path."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import notify_line as line
from notification_outbox import Outbox, audit

CATALOG = Path("media_events.json")


def recent(row, now):
    try:
        observed = datetime.fromisoformat(row["firstSeenAt"])
        published = datetime.fromisoformat(row["date"]).date()
        return (timedelta(0) <= now - observed <= timedelta(days=2)
                and 0 <= (now.date() - published).days <= 1)
    except (KeyError, TypeError, ValueError):
        return False


def media_message(rows):
    return {
        "type": "flex",
        "altText": f"ワラいどっとこむ｜新着メディア {len(rows)} 件",
        "contents": {
            "type": "bubble", "size": "mega",
            "header": {"type": "box", "layout": "vertical", "backgroundColor": "#123744",
                       "contents": [line.flex_text("ワラいどっとこむ｜新着メディア", color="#FFFFFF")]},
            "body": {"type": "box", "layout": "vertical", "spacing": "sm",
                     "contents": [
                         line.flex_text(row["title"][:120], size="sm", weight="bold",
                                        action={"type": "uri", "label": "元記事を開く", "uri": row["url"]})
                         for row in rows
                     ]},
        },
    }


def notify_recent_media(store, performers, quota, path=CATALOG):
    if not path.is_file():
        return
    now = datetime.now(line.JST)
    data = store.data.get("mediaOutbox")
    catalog = json.loads(path.read_text(encoding="utf-8"))
    if data is None and not any(recent(row, now) for row in catalog):
        return
    if data is None:
        data = {"records": {}, "batches": {}}
        store.data["mediaOutbox"] = data
    view = SimpleNamespace(data=data, save=store.save)
    outbox = Outbox(view, [], performers, quota=quota)
    for key, batch in outbox.batches.items():
        if (batch["status"] in ("pending", "failed") and
                now - datetime.fromisoformat(batch["createdAt"]) <= timedelta(days=2)):
            outbox.send(key)
            return
    active = [row for row in catalog if recent(row, now) and row["url"] not in outbox.records
              and set(row["performers"]) & outbox.notify_ids and len(row["url"]) <= 1000][:5]
    if not active:
        return
    keys = [row["url"] for row in active]
    for key in keys:
        outbox.records[key] = {"status": "pending", "inDigestDetails": True}
    retry_key = outbox.stage_message(keys, media_message(active), source_label="media")
    if not outbox.send(retry_key):
        audit("media_delivery_pending", retryKey=retry_key)
