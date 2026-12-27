import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import stream_scraper as scraper
from stream_deadlines import extract_stream_deadlines

URL = "https://online-ticket.yoshimoto.co.jp/products/example"
OLD_URL = "https://online-ticket.yoshimoto.co.jp/products/old"
HTML = '''<html><h1>テスト公演（12/21　21:30）</h1>
<div>◆出演者</div><div>めぞん</div><div>¥1,500(税込)</div><div>注意事項</div>
<script>PG_yts_display_BroadCastTime(1, "broadcasttime",
"2026-12-21T12:30:00Z","2026-12-21T13:30:00Z",
"2026-12-28T14:59:00Z","2026-12-28T03:00:00Z",
"primary_live_streaming","m:1","2026-12-21T15:30:00Z");</script></html>'''
EXPECTED = {"saleEndAt":"2026-12-28 12:00", "archiveEnd":"2026-12-28 23:59"}
NOW = datetime(2026,12,27,12,0,tzinfo=scraper.JST)

class StreamDeadlineTests(unittest.TestCase):
    def test_separate_fields(self):
        self.assertEqual(extract_stream_deadlines(HTML,"2026-12-21","21:30"),EXPECTED)

    def test_year_rollover(self):
        fixture=HTML.replace("2026-12-21T12:30","2026-12-29T10:15").replace("2026-12-28T14:59","2027-01-05T14:59").replace("2026-12-28T03:00","2027-01-05T03:00")
        self.assertEqual(extract_stream_deadlines(fixture,"2026-12-29","19:15"),{"saleEndAt":"2027-01-05 12:00","archiveEnd":"2027-01-05 23:59"})

    def test_empty_not_guessed(self):
        fixture=HTML.replace("2026-12-28T03:00:00Z","1970-01-01T00:00:00Z")
        self.assertEqual(extract_stream_deadlines(fixture,"2026-12-21","21:30"),{"archiveEnd":"2026-12-28 23:59"})
        self.assertIsNone(extract_stream_deadlines("※販売は12/28 12:00まで","2026-12-21","21:30"))
        self.assertIsNone(extract_stream_deadlines(HTML,"2026-12-22","21:30"))
        self.assertIsNone(extract_stream_deadlines(HTML+HTML,"2026-12-21","21:30"))

    def test_past_show_still_has_deadlines(self):
        with patch.object(scraper,"get_with_retry",return_value=SimpleNamespace(text=HTML)),patch.object(scraper,"now_jst",return_value=NOW):
            event=scraper.scrape_product(URL)
        self.assertIsNotNone(event)
        self.assertEqual({key:event[key] for key in EXPECTED}, EXPECTED)
        self.assertEqual(event["performerIds"],["maison"])

    def test_refresh_old_nonmatch_cache_and_preserve_history(self):
        with tempfile.TemporaryDirectory() as folder:
            output=Path(folder)/"stream_events.json"
            cache=Path(folder)/"stream_cache.json"
            old={"id":"prior","date":"2026-12-21","startTime":"21:30","sourceUrl":URL,"title":"テスト公演","performerIds":["maison"]}
            historical={"id":"old","date":"2026-11-01","startTime":"20:00","sourceUrl":OLD_URL,"title":"履歴"}
            output.write_text(json.dumps({"events":[old,historical]}))
            cache.write_text(json.dumps({"items":{URL:{"checkedAt":NOW.isoformat(),"matched":False,"event":None}}}))
            with patch.object(scraper,"OUTPUT_FILE",output),patch.object(scraper,"CACHE_FILE",cache),patch.object(scraper,"crawl_all_product_links",return_value=[URL]),patch.object(scraper,"get_with_retry",return_value=SimpleNamespace(text=HTML)) as http,patch.object(scraper,"now_jst",return_value=NOW),patch.object(scraper.time,"sleep"),patch.object(scraper,"confirmed_product_removed",return_value=False),redirect_stdout(StringIO()):
                scraper.main()
                self.assertEqual(http.call_count,1)
                scraper.main()
                self.assertEqual(http.call_count,1)
            data={e["sourceUrl"]:e for e in json.loads(output.read_text())["events"]}
            self.assertEqual(data[OLD_URL],historical)
            self.assertEqual({key:data[URL][key] for key in EXPECTED},EXPECTED)
            self.assertEqual(json.loads(cache.read_text())["items"][URL]["deadlineSchema"],scraper.DEADLINE_SCHEMA)

    def test_preserve_verified_dates_when_schedule_temporarily_missing(self):
        e={"sourceUrl":URL,"date":"2026-12-21","startTime":"21:30","saleEndAt":"","archiveEnd":"","deadlineSource":""}
        previous={**e,**EXPECTED,"deadlineSource":"FANY公式配信スケジュール"}
        result=scraper.retain_verified_deadlines(e,previous)
        self.assertEqual({key:result[key] for key in EXPECTED},EXPECTED)
        self.assertEqual(scraper.retain_verified_deadlines({**e,"date":"2026-12-22"},previous)["saleEndAt"],"")
        self.assertEqual(scraper.retain_verified_deadlines({**e,"deadlineSource":"FANY公式配信スケジュール"},previous)["saleEndAt"],"")

if __name__=="__main__":
    unittest.main()
