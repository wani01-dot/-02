import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from archive_ticket_sources import tiget_record
from collect_archive import add_confirmed_record, identity
from media_catalog import body_actors, sitemap_links, theater_detail
from theater_archive import report_event


class ArchiveEvidenceTest(unittest.TestCase):
    def test_body_confirmed_guest_and_report_dates_are_distinct(self):
        url = "https://example.org/2023/03/report.html"
        html = """<main><section class="sec-reports-detail">
        <span class="year">2023年</span><span class="monthday">3月5日</span>
        <h2>当日レポート『3/4(土)19:00「合同ライブ」』</h2>
        <p>【出演者】ﾋﾟｭｰﾄ／吉野おいなり君／軟水</p></section>
        <footer>別記事 関係なし</footer></main>"""
        detail, media = theater_detail(html, url, "劇場公式")
        self.assertEqual(media["date"], "2023-03-05")
        self.assertEqual(media["category"], "レポート")
        self.assertNotIn("firstSeenAt", media)
        event = report_event(detail, date(2023, 3, 5), url, {"venue": "劇場"})
        self.assertEqual((event["date"], event["startTime"], event["title"]),
                         ("2023-03-04", "19:00", "合同ライブ"))
        self.assertCountEqual(event["trackedPerformers"], ["maison", "nansui", "pyuto"])
        self.assertEqual(event["venue"], "")
        self.assertIsNone(report_event(detail, date(2024, 3, 5), url, {"venue": "劇場"}))

    def test_ambiguous_name_and_multiple_session_report_are_excluded(self):
        self.assertEqual(body_actors("飲料の比較", ["硬水、軟水の比較", "つるまる商店"]), [])
        html = """<section><h2>『3/4(土)19:00／21:00「合同ライブ」』</h2>
        <p>【出演者】ピュート</p></section>"""
        self.assertIsNone(report_event(BeautifulSoup(html, "html.parser").section,
                                       date(2023, 3, 5), "https://example.org/a", {"venue": "劇場"}))

    def test_sitemaps_only_follow_advertised_same_origin_links(self):
        robots = RobotFileParser()
        robots.parse(["Sitemap: https://example.org/index.xml"])
        public = SimpleNamespace(robots=robots, origin="https://example.org", get=Mock(side_effect=[
            """<sitemapindex><sitemap><loc>https://elsewhere.test/a.xml</loc></sitemap>
            <sitemap><loc>https://example.org/articles.xml</loc></sitemap></sitemapindex>""",
            """<urlset><url><loc>https://example.org/2022/02/article.html</loc>
            <lastmod>2026-10-10</lastmod></url>
            <url><loc>https://elsewhere.test/2022/02/article.html</loc></url></urlset>""",
        ]))
        self.assertEqual(sitemap_links(public), ["https://example.org/2022/02/article.html"])
        self.assertEqual(public.get.call_count, 2)

    def test_scoped_tiget_page_can_recover_past_performance(self):
        page = BeautifulSoup("""<h1 class="pg-event__header__title">合同ライブ</h1>
        <dl class="pg-event__detail__section"><dt>開催日</dt><dd>2022年4月11日(月)</dd></dl>
        <dl class="pg-event__detail__section"><dt>開演 19:00</dt></dl>
        <dl class="pg-event__detail__section"><dt>出演</dt><dd>めぞん</dd></dl>
        <dl class="pg-event__detail__section"><dt>会場</dt><dd>劇場</dd></dl>""", "html.parser")
        row, = tiget_record("https://tiget.net/events/1", page, date(2026, 11, 30))
        self.assertEqual(row["date"], "2022-04-11")
        self.assertEqual(row["performersText"], ["めぞん"])

    def test_matching_report_adds_evidence_without_collapsing_a_second_session(self):
        old = {"date": "2024-01-01", "startTime": "18:00", "title": "合同ライブ", "venue": "劇場（東京都）",
               "sourceUrl": "https://example.org/listing", "performerId": "maison"}
        records = {identity(old): old}
        report = {**old, "venue": "", "sourceUrl": "https://example.org/report", "source": "theater_report"}
        add_confirmed_record(records, report)
        add_confirmed_record(records, {**report, "startTime": "20:00"})
        self.assertEqual(len(records), 2)
        self.assertEqual(records[identity(old)]["sourceUrl"], old["sourceUrl"])
        self.assertEqual(records[identity(old)]["additionalSourceUrls"], [report["sourceUrl"]])

    def test_theater_mirrors_keep_existing_link_and_union_of_cast(self):
        from media_catalog import merge

        old = dict(url="https://one.yoshimoto.co.jp/2024/01/post.html",
                   title="合同ライブ開催決定", date="2024-01-22", category="ニュース",
                   source="一・劇場公式", performers=["maison"])
        duplicate = {**old, "url": "https://two.yoshimoto.co.jp/2024/01/post.html",
                     "source": "二・劇場公式", "performers": ["nansui"]}
        merged, = merge([old], [duplicate])
        self.assertEqual(merged["url"], old["url"])
        self.assertEqual(merged["additionalSourceUrls"], [duplicate["url"]])
        self.assertEqual(merged["performers"], ["maison", "nansui"])

    def test_nested_quotes_preserve_full_official_event_title(self):
        from theater_archive import quoted_title

        self.assertEqual(quoted_title("エルフ主催「Gal drop」』後記」"), "エルフ主催「Gal drop」』後記")
        self.assertEqual(quoted_title("内側に「閉じていない」"), "")
