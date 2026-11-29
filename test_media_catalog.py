import json
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import media_catalog as catalog
import media_notification
import notify_line


class MediaTest(unittest.TestCase):
    def test_rss_titles_links_and_dedup_without_redistributing_content(self):
        feed = """<rss><channel><item><title>軟水インタビュー</title>
        <link>https://example.com/a?utm_source=rss</link><description>本文</description>
        <pubDate>Sat, 28 Nov 2026 03:00:00 GMT</pubDate></item>
        <item><title>関係のない記事</title><link>https://example.com/b</link>
        <pubDate>Sat, 28 Nov 2026 03:00:00 GMT</pubDate></item></channel></rss>"""
        with patch.object(catalog, "today", return_value=datetime(2026, 11, 29).date()):
            rows = catalog.parse_feed(feed, "お笑いナタリー", recent=False)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], "https://example.com/a")
        self.assertEqual(rows[0]["category"], "インタビュー")
        self.assertNotIn("firstSeenAt", rows[0])
        self.assertNotIn("description", rows[0])
        self.assertEqual(catalog.merge(rows, rows), rows)

    def test_bad_or_disallowed_origin_is_never_requested(self):
        source = SimpleNamespace(origin="https://example.com", robots=Mock())
        source.robots.can_fetch.return_value = False
        with self.assertRaisesRegex(ValueError, "robots"):
            catalog.PublicSource.get(source, "https://example.com/restricted")
        self.assertRaises(ValueError, catalog.canonical_url, "javascript:alert(1)")

    def test_backfill_cannot_notify_and_recent_article_is_sent_once(self):
        now = datetime.now(notify_line.JST)
        row = {"title": "ピュートの記事", "date": now.date().isoformat(),
               "url": "https://example.com/article", "performers": ["pyuto"]}
        store = SimpleNamespace(data={}, save=Mock())
        performers = [{"id": "pyuto", "notify": True}]
        quota = Mock()
        quota.reserve.return_value = (True, None)
        with TemporaryDirectory() as temp, patch.object(notify_line, "post_line") as post:
            path = Path(temp, "media_events.json")
            path.write_text(json.dumps([row]))
            media_notification.notify_recent_media(store, performers, quota, path)
            post.assert_not_called()

            row["firstSeenAt"] = now.isoformat()
            path.write_text(json.dumps([row]))
            post.return_value = Mock(status_code=200, headers={})
            media_notification.notify_recent_media(store, performers, quota, path)
            media_notification.notify_recent_media(store, performers, quota, path)
            post.assert_called_once()
            quota.reserve.assert_called_once()
            self.assertEqual(post.call_args.args[0]["type"], "flex")
            self.assertEqual(store.data["mediaOutbox"]["records"][row["url"]]["status"], "accepted")
