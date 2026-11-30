"""Queue forward-looking radio additions and revisions via the existing LINE outbox."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import notify_line as line
from media_notification import media_message
from notification_outbox import Outbox

CATALOG = Path("radio_events.json")


def revision(row):
    if row.get("publishedAt"):
        return row["id"] + "|published"
    return "|".join((row["id"], row["airAt"], row.get("previousAirAt", "")))


def radio_message(rows):
    def label(row):
        stamp = datetime.fromisoformat(row["airAt"]).strftime("%m/%d %H:%M")
        before = row.get("previousAirAt")
        if row.get("publishedAt"):
            return f"🎙 {stamp} 配信済み {row['title']}（{row['program']}）"
        prefix = f"日時変更 {datetime.fromisoformat(before):%m/%d %H:%M} → " if before else ""
        return f"🎙 {prefix}{stamp} {row['title']}（{row['station']}）"

    message = media_message([{"title": label(row), "url": row.get("listenUrl") or row["sourceUrl"]}
                             for row in rows])
    heading = f"ワラいどっとこむ｜ラジオ {len(rows)} 件"
    message["altText"] = heading
    message["contents"]["header"]["contents"][0]["text"] = heading
    return message


def notify_recent_radio(store, performers, quota, path=CATALOG):
    if not path.is_file():
        return
    now = datetime.now(line.JST)
    active = {}
    enabled = {p["id"] for p in performers if p.get("notify") is True}
    try:
        for row in json.loads(path.read_text(encoding="utf-8")):
            if not row.get("observedAt") or row["kind"] == "アーカイブ公開" and not row.get("publishedAt"):
                continue
            observed = datetime.fromisoformat(row["observedAt"])
            air = datetime.fromisoformat(row["airAt"])
            eligible = timedelta(0) <= now - air <= timedelta(days=2) if row.get("publishedAt") else now < air
            if eligible and timedelta(0) <= now - observed <= timedelta(days=2) and enabled & set(row["performers"]):
                active[revision(row)] = row
    except (ValueError, TypeError, KeyError) as exc:
        print(f"Radio catalog unavailable: {type(exc).__name__}")
        return
    if not active:
        return
    data = store.data.setdefault("radioOutbox", {"records": {}, "batches": {}})
    outbox = Outbox(SimpleNamespace(data=data, save=store.save), [], performers, quota=quota)
    for key, batch in outbox.batches.items():
        if batch["status"] not in ("pending", "failed"):
            continue
        if all(entry in active for entry in batch["keys"]):
            outbox.send(key)
            return
        if not batch.get("firstAttemptAt"):
            batch["status"] = "superseded"
            for entry in batch["keys"]:
                outbox.records.pop(entry, None)
        else:
            # Preserve ambiguous attempts and their retry keys for audit.
            batch["status"] = "reconciliation_required"
        store.save()
    keys = [key for key in active if key not in outbox.records][:5]
    if not keys:
        return
    for key in keys:
        outbox.records[key] = {"status": "pending", "inDigestDetails": True}
    token = outbox.stage_message(keys, radio_message([active[key] for key in keys]), source_label="radio")
    outbox.send(token)
