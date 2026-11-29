import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pages_fingerprint import fingerprint


class PagesFingerprintTest(unittest.TestCase):
    def test_timestamps_and_object_key_order_do_not_trigger_a_deploy(self):
        with TemporaryDirectory() as temp:
            path = Path(temp, "discovered_events.json")
            path.write_text('{"syncedAt":"old","events":[{"title":"公演","date":"2026-12-01"}]}')
            previous = fingerprint([path])
            path.write_text('{"events":[{"date":"2026-12-01","title":"公演"}],"syncedAt":"new"}')
            self.assertEqual(previous, fingerprint([path]))

    def test_manual_and_archive_updates_affect_the_fingerprint(self):
        with TemporaryDirectory() as temp:
            archive = Path(temp, "archive_events.json")
            manual = Path(temp, "manual_events.json")
            archive.write_text("[]")
            manual.write_text("[]")
            first = fingerprint([archive, manual])
            archive.write_text(json.dumps([{"title": "アーカイブ"}]))
            second = fingerprint([manual, archive])
            self.assertNotEqual(first, second)
            manual.write_text(json.dumps([{"title": "手動公演"}]))
            self.assertNotEqual(second, fingerprint([manual, archive]))

    def test_code_and_file_removals_affect_the_fingerprint(self):
        with TemporaryDirectory() as temp:
            js = Path(temp, "monthly-list.js")
            index = Path(temp, "index.html")
            js.write_text("first")
            index.write_text("index")
            first = fingerprint([js, index])
            self.assertNotEqual(first, fingerprint([index]))
            js.write_text("second")
            self.assertNotEqual(first, fingerprint([js, index]))
