import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
import requests
import stream_scraper as s

U = "https://online-ticket.yoshimoto.co.jp/collections/live/products/past"
C = "https://online-ticket.yoshimoto.co.jp/products/past"
NOW = datetime(2026,12,27,12,0,tzinfo=s.JST)
OLD = {"id":"old","date":"2026-12-20","startTime":"20:00","title":"過去公演","sourceUrl":U,"status":"販売状況不明"}

class HistoryTests(unittest.TestCase):
    def test_removed_both_paths(self):
        with patch.object(s.session,"get",side_effect=[SimpleNamespace(status_code=404,url=U),SimpleNamespace(status_code=410,url=C)]) as http:
            self.assertTrue(s.confirmed_product_removed(U))
            self.assertEqual([call.args[0] for call in http.call_args_list],[U,C])

    def test_collection_missing_canonical_live_not_removed(self):
        with patch.object(s.session,"get",side_effect=[SimpleNamespace(status_code=404,url=U),SimpleNamespace(status_code=200,url=C)]):
            self.assertFalse(s.confirmed_product_removed(U))

    def test_timeout_not_removed(self):
        with patch.object(s.session,"get",side_effect=requests.Timeout):
            self.assertFalse(s.confirmed_product_removed(U))

    def test_keep_removed_without_inventing_date(self):
        with patch.object(s,"now_jst",return_value=NOW),patch.object(s,"confirmed_product_removed",return_value=True):
            result=s.retain_stream_history({}, {U:OLD}, set())
        self.assertEqual(result[U]["id"],OLD["id"])
        self.assertEqual(result[U]["status"],"販売終了")
        self.assertEqual(result[U]["saleStatusReason"],"公式販売ページ掲載終了")
        self.assertNotIn("saleEndAt",result[U])
        self.assertNotIn("archiveEnd",result[U])
        self.assertEqual(OLD["status"],"販売状況不明")

    def test_unknown_or_future_not_mislabeled(self):
        with patch.object(s,"now_jst",return_value=NOW),patch.object(s,"confirmed_product_removed",return_value=False):
            self.assertEqual(s.retain_stream_history({}, {U:OLD},set())[U],OLD)
        future={**OLD,"date":"2027-01-10"}
        with patch.object(s,"now_jst",return_value=NOW),patch.object(s,"confirmed_product_removed",return_value=True) as removed:
            self.assertEqual(s.retain_stream_history({}, {U:future},set())[U],future)
            removed.assert_not_called()

    def test_at_cutoff_replay_still_kept(self):
        event={**OLD,"saleEndAt":"2026-12-27 12:00","archiveEnd":"2026-12-27 23:59"}
        with patch.object(s,"now_jst",return_value=NOW),patch.object(s,"confirmed_product_removed") as removed:
            result=s.retain_stream_history({U:event},{U:OLD},{U})[U]
            self.assertEqual(result["status"],"販売終了")
            self.assertEqual(result["archiveEnd"],event["archiveEnd"])
            self.assertEqual(result["saleEndAt"],event["saleEndAt"])
            removed.assert_not_called()

    def test_relisted_product_uses_new_status(self):
        old={**OLD,"status":"販売終了","saleStatusReason":"公式販売ページ掲載終了"}
        new={**OLD,"saleEndAt":"2026-12-28 12:00"}
        with patch.object(s,"now_jst",return_value=NOW):
            result=s.retain_stream_history({U:new},{U:old},{U})[U]
        self.assertEqual(result,new)

if __name__=="__main__": unittest.main()
