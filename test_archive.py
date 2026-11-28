import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import collect_archive as archive


class ArchiveCollectorTest(unittest.TestCase):
    def test_public_parser_keeps_only_explicit_past_cast(self):
        html = """<p>2025年10月3日（金）21:00</p><h2>合同ライブ</h2>
        <p>出演者：軟水／メゾン／ﾋﾟｭｰﾄ</p>
        <p>2025年10月4日（土）21:00</p><h2>ピュートの名前入りタイトル</h2>
        <p>出演者：別の出演者</p>
        <p>2028年10月4日（土）21:00</p><h2>未来の公演</h2><p>出演者：軟水</p>"""
        rows = archive.parse(html, "https://hashigo-live.com/example", "2026-11-29")
        self.assertEqual([row["title"] for row in rows], ["合同ライブ"])
        self.assertCountEqual(rows[0]["trackedPerformers"], ["nansui", "maison", "pyuto"])
        self.assertEqual(rows[0]["sourceUrl"], "https://hashigo-live.com/example")

    def test_unreachable_robots_fails_before_requesting_listings(self):
        with patch.object(archive, "fetch", side_effect=OSError("blocked")) as fetch:
            with self.assertRaisesRegex(OSError, "blocked"):
                archive.collect_hashigo({}, "2026-11-29")
        fetch.assert_called_once_with(archive.BASE + "/robots.txt")

    def test_history_recovers_removed_record_without_reusing_unconfirmed_cast(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            def git(*args, **kwargs):
                return subprocess.run(["git", *args], cwd=path, check=True,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
            git("init")
            git("config", "user.name", "Archive Test")
            git("config", "user.email", "test@example.invalid")
            verified = {"title": "過去公演", "date": "2025-10-03", "startTime": "9:00", "venue": "会場",
                        "source": "tiget", "performersText": ["ピュート"], "sourceUrl": "https://tiget.net/events/12"}
            unverified = {**verified, "title": "名前だけのピュート", "performersText": []}
            (path / "events.json").write_text(json.dumps({"events": [verified, unverified]}, ensure_ascii=False))
            git("add", "events.json")
            git("commit", "-m", "first")
            (path / "events.json").write_text('{"events":[]}')
            git("commit", "-am", "second")
            original_check = subprocess.check_output
            original_open = subprocess.Popen
            with (patch.object(archive.subprocess, "check_output",
                               side_effect=lambda *a, **kw: original_check(*a, cwd=path, **kw)),
                  patch.object(archive.subprocess, "Popen",
                               side_effect=lambda *a, **kw: original_open(*a, **({"cwd": path} | kw)))):
                records = {}
                archive.collect_history(records, "2026-11-29", "HEAD")
            row, = records.values()
            self.assertEqual((row["title"], row["startTime"], row["trackedPerformers"]), ("過去公演", "09:00", ["pyuto"]))
