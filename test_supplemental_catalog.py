import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import radio_notification
from supplemental_catalog import (
    JST, broadcasts, flyer_record, licensed_flyers, merge_flyers, merge_radio,
    podcast_articles, radio_record, timestamp,
)


class SupplementalCatalogTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(JST).replace(microsecond=0)
        self.radio = {"episodeId": "official-1", "title": "番組", "station": "試験局", "cast": ["原一刻"],
                      "kind": "放送", "airAt": (self.now + timedelta(days=3)).isoformat(),
                      "sourceUrl": "https://example.jp/radio", "listenUrl": "https://example.jp/play"}

    def test_broadcast_day_rollover_and_unknown_time(self):
        record = radio_record({**self.radio, "airAt": "2023-12-31 25:30", "endAt": "2023-12-31 26:00"})
        self.assertEqual(record["airAt"], "2024-01-01T01:30:00+09:00")
        self.assertEqual(record["endAt"], "2024-01-01T02:00:00+09:00")
        with self.assertRaises(ValueError):
            timestamp("2023-12-31")
        with self.assertRaises(ValueError):
            timestamp("2023-12-31 25:90")

    def test_publication_is_media_and_structured_rebroadcast_is_schedule(self):
        rss = """<rss><channel><item><title>ピュートのラジオ</title>
        <link>https://example.jp/episode</link><pubDate>Sat, 25 Jan 2025 12:00:00 +0900</pubDate>
        </item></channel></rss>"""
        item, = podcast_articles(rss, {"publisher": "試験局", "officialComedy": True})
        self.assertEqual(item["date"], "2025-01-25")
        self.assertNotIn("airAt", item)
        self.assertNotIn("firstSeenAt", item)
        structured = {"@type": "BroadcastEvent", "name": "番組", "@id": "episode",
                      "startDate": "2025-01-25T22:30:00+09:00", "performer": {"name": "軟水"},
                      "isRepeat": True}
        html = '<script type="application/ld+json">' + json.dumps(structured) + "</script>"
        row, = broadcasts(html, {"url": self.radio["sourceUrl"], "publisher": "試験局"})
        self.assertEqual(row["kind"], "再放送")
        self.assertEqual(row["performers"], ["nansui"])

    def test_backfill_dedup_and_line_revision_with_shared_quota(self):
        r = radio_record(self.radio)
        historical = radio_record({**self.radio, "episodeId": "old", "airAt": "2025-01-01 16:00"})
        entries = merge_radio([], [historical, r], self.now, backfill=True)
        state = SimpleNamespace(data={}, save=Mock())
        people = [{"id": "maison", "notify": True}]
        quota = Mock()
        quota.reserve.return_value = (True, None)
        with TemporaryDirectory() as temp, patch("notify_line.post_line") as post:
            path = Path(temp, "radio.json")
            post.return_value = SimpleNamespace(status_code=200, headers={})
            def send(rows):
                path.write_text(json.dumps(rows), encoding="utf-8")
                radio_notification.notify_recent_radio(state, people, quota, path)
            send(entries)
            post.assert_not_called()
            change = {**r, "airAt": (self.now + timedelta(days=4)).isoformat()}
            updated = merge_radio(entries, [change], self.now, backfill=False)
            send(updated)
            send(merge_radio(updated, [change], self.now, backfill=False))
            self.assertEqual(post.call_count, 1)
            self.assertIn("日時変更", post.call_args.args[0]["contents"]["body"]["contents"][0]["text"])
            quota.reserve.assert_called_once()
            duplicate = {**change, "id": "mirror"}
            self.assertEqual(len(merge_radio(updated, [duplicate], self.now, backfill=False)), 2)

    def test_flyers_require_image_license_and_event_cast(self):
        event = {"title": "合同ライブ", "date": "2026-11-30", "startTime": "19:00", "venue": "劇場",
                 "eventUrl": "https://example.jp/e", "sourceUrl": "https://example.jp/e",
                 "performers": ["pyuto"], "publisher": "劇場公式"}
        structured = {"name": "合同ライブ", "@type": "Event", "startDate": "2026-11-30T19:00:00+09:00",
                      "performer": {"name": "ピュート"}, "location": {"name": "劇場"},
                      "image": [{"contentUrl": "https://example.jp/profile.png"},
                                {"contentUrl": "https://example.jp/flyer.png", "creditText": "試験劇場",
                                 "license": "https://creativecommons.org/licenses/by/4.0/"}]}
        html = '<script type="application/ld+json">' + json.dumps(structured) + "</script>"
        image, = licensed_flyers(html, event)
        self.assertTrue(image["imageUrl"].endswith("flyer.png"))
        self.assertEqual(merge_flyers([image], [image]), [image])
        self.assertFalse(list(licensed_flyers(html, {**event, "performers": ["nansui"]})))
        with self.assertRaises(ValueError):
            flyer_record({**image, "permission": ""})
