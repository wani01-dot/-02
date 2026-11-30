import json
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from media_catalog import JST
from standfm_catalog import collect_channel, channel_url, record, rss_rows
from supplemental_catalog import flyer_record, independent_flyers, merge_flyers, merge_radio
from radio_notification import notify_recent_radio

PROGRAMS = json.loads(Path("radio-programs.json").read_text())
A = "https://stand.fm/episodes/" + "a" * 24
B = "https://stand.fm/episodes/" + "b" * 24


class StandFMTest(TestCase):
    def test_registered_channel_cast_without_names_in_title_and_explicit_cast(self):
        self.assertEqual([(p["weekday"], p["time"]) for p in PROGRAMS],
                         [(1, "12:00"), (3, "23:00"), (4, "18:00"), (5, "18:00")])
        for program in PROGRAMS:
            self.assertEqual(len(program["id"]), 24)
            row = record(program, A, "第1回", "2025-01-01T18:00:00+09:00")
            self.assertEqual(row["performers"], program["performers"])
            self.assertEqual(row["channelUrl"], channel_url(program))
        row = record(PROGRAMS[0], A, "ゲスト回", "2025-01-01T18:00:00+09:00",
                     "2025-01-01T16:00:00+09:00", "<p>公開説明</p>", ["軟水つるまる"])
        self.assertEqual(row["performers"], ["nansui"])
        self.assertEqual(row["airAt"], row["publishedAt"])
        self.assertNotEqual(row["airAt"], row["scheduledAt"])
        self.assertEqual(row["description"], "公開説明")
        self.assertIsNone(record(PROGRAMS[0], A, "公開時刻不明", "2025-01-01"))

    def test_public_rss_pagination_and_episode_id_dedup(self):
        program = PROGRAMS[0]
        endpoint = channel_url(program)
        feed = "https://stand.fm/rss/test"
        next_page = feed + "?page=2"
        def rss(url, next_url=""):
            item = f'<item><title>第1回</title><link>{url}</link><pubDate>Tue, 14 Jan 2025 13:00:00 +0900</pubDate></item>'
            return f'<rss xmlns:atom="urn:atom"><channel>{item}{f"<atom:link rel=\"next\" href=\"{next_url}\"/>" if next_url else ""}</channel></rss>'
        public = Mock()
        public.get.side_effect = {endpoint: f'<link rel="alternate" type="application/rss+xml" href="{feed}"><a href="{A}">同じ回</a>',
                                  feed: rss(A, next_page), next_page: rss(B), A: "",
                                  "https://stand.fm/rss/" + program["id"]: rss(A)}.__getitem__
        rows = collect_channel(public, program, backfill=True)
        self.assertEqual({row["listenUrl"] for row in rows}, {A, B})

    def test_initial_import_silent_and_only_new_publication_with_play_link(self):
        now = datetime.now(JST)
        old = record(PROGRAMS[0], A, "既存", (now - timedelta(days=1)).isoformat())
        new = record(PROGRAMS[0], B, "新着", (now - timedelta(minutes=1)).isoformat())
        initial = merge_radio([], [old], now, backfill=False)
        self.assertNotIn("observedAt", initial[0])
        updated = merge_radio(initial, [new, old], now, backfill=False)
        self.assertEqual(len(updated), 2)
        store = SimpleNamespace(data={}, save=Mock())
        quota = Mock()
        quota.reserve.return_value = (True, None)
        performers = [{"id": pid, "notify": True} for pid in PROGRAMS[0]["performers"]]
        with TemporaryDirectory() as root, patch("notify_line.post_line") as post:
            post.return_value = SimpleNamespace(status_code=200, headers={})
            path = Path(root, "radio.json")
            path.write_text(json.dumps(initial))
            notify_recent_radio(store, performers, quota, path)
            post.assert_not_called()
            path.write_text(json.dumps(updated))
            notify_recent_radio(store, performers, quota, path)
            notify_recent_radio(store, performers, quota, path)
            post.assert_called_once()
            self.assertEqual(post.call_args.args[0]["contents"]["body"]["contents"][0]["action"]["uri"], B)

    def test_only_missing_robots_is_accepted_for_standfm(self):
        import requests
        from media_catalog import PublicSource

        for status in (403, 404, 503):
            response = requests.Response()
            response.status_code = status
            error = requests.HTTPError(response=response)
            with patch.object(PublicSource, "request", side_effect=error):
                if status == 404:
                    with PublicSource("https://stand.fm", allow_missing_robots=True).session:
                        pass
                else:
                    with self.assertRaises(requests.HTTPError):
                        PublicSource("https://stand.fm", allow_missing_robots=True)

    def test_independent_link_flyer_excludes_unrelated_picture(self):
        src = "https://example.jp/notice"
        data = {"@type": "Event", "actor": {"name": "めぞん"}, "name": "公演",
                "startDate": "2025-01-01T18:00:00+09:00",
                "image": [{"caption": "プロフィール写真", "contentUrl": "https://example.jp/profile.jpg"},
                          {"caption": "公演フライヤー", "contentUrl": "https://example.jp/flyer.jpg"}]}
        html = '<script type="application/ld+json">' + json.dumps(data) + "</script>"
        row, = independent_flyers(html, src, "公式")
        self.assertTrue(row["linkOnly"])
        self.assertNotIn("eventUrl", row)
        self.assertEqual(merge_flyers([row], [row]), [row])
        approved = flyer_record({**row, "linkOnly": False, "permission": "配信許可", "permissionUrl": src})
        merged, = merge_flyers([row], [approved])
        self.assertFalse(merged["linkOnly"])
