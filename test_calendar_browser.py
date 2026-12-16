"""Run the mobile calendar and image export checks using the local Chromium binary."""
import shutil
import unittest
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None

CHROMIUM = shutil.which("chromium")
ROOT = Path(__file__).resolve().parent
DAY = "2026-11-30"
EVENT = {"date": DAY, "title": "画像テスト公演", "venue": "劇場", "startTime": "18:00",
         "source": "theater", "sourceUrl": "https://example.jp/show", "performerId": "pyuto",
         "trackedPerformers": ["pyuto", "nansui"], "performersText": ["ピュート", "軟水"]}
RADIO = {"id": "station|episode|放送", "title": "深夜ラジオ特番", "station": "試験局", "kind": "放送",
         "airAt": DAY + "T02:10:00+09:00", "performers": ["pyuto"], "cast": ["ピュート"],
         "sourceUrl": "https://example.jp/station", "listenUrl": "https://example.jp/listen"}
FLYER = {"eventUrl": EVENT["sourceUrl"], "sourceUrl": "https://example.jp/press", "publisher": "試験劇場",
         "imageUrl": "https://example.jp/flyer.png", "permission": "許可済み",
         "title": EVENT["title"], "date": DAY, "venue": EVENT["venue"],
         "startTime": EVENT["startTime"], "performers": ["pyuto"]}


class QuietServer(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=ROOT)

    def log_message(self, *_):
        pass


@unittest.skipUnless(CHROMIUM and sync_playwright, "Local Chromium and Playwright required")
class CalendarBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietServer)
        Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True, executable_path=CHROMIUM)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def page(self, width, height):
        page = self.browser.new_page(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True)
        self.addCleanup(page.close)
        page.clock.set_fixed_time(datetime(2026, 11, 30, 4, 0, tzinfo=timezone.utc))
        heavy = [{**EVENT, "title": f"長い公演名の折り返し確認 {chr(0x3042 + i)} " + "全タイトルを省略せず掲載" * 3,
                  "startTime": f"{9+i // 4:02}:{i%4 * 15:02}", "venue": "長い会場名の表示確認"}
                 for i in range(28)]
        page.route("**/events.json*", lambda r: r.fulfill(json={"events": [EVENT, *heavy]}))
        for name in ("discovered_events", "theater_events", "manual_events", "archive_events"):
            page.route(f"**/{name}.json*", lambda r: r.fulfill(json=[]))
        page.route("**/radio_events.json", lambda r: r.fulfill(json=[RADIO]))
        page.route("**/flyer_events.json", lambda r: r.fulfill(json=[FLYER, {**FLYER,
                   "imageUrl": "https://example.jp/missing.png"}]))
        page.route("https://example.jp/flyer.png", lambda r: r.fulfill(
            content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" width="200" height="300"/>'))
        page.route("https://example.jp/missing.png", lambda r: r.fulfill(status=404))
        page.goto(f"http://127.0.0.1:{self.server.server_port}/", wait_until="networkidle")
        return page

    def test_mobile_calendar_fit_for_five_and_six_weeks(self):
        for width, height in [(320, 568), (375, 667), (390, 844), (430, 932)]:
            with self.subTest(width=width):
                page = self.page(width, height)
                expect(page.locator("#calendarGrid .day-cell")).to_have_count(42)
                self.assertLessEqual(page.locator("#calendarGrid").evaluate(
                                         "el => el.getBoundingClientRect().bottom"), height)
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width + 1)
                page.locator("#prevMonth").click()
                expect(page.locator("#calendarGrid .day-cell")).to_have_count(35)
                self.assertLessEqual(page.locator("#calendarGrid").evaluate(
                    "el => el.getBoundingClientRect().bottom"), height)
                page.get_by_role("button", name="今日", exact=True).click()
                expect(page.locator("#calendarGrid .selected")).to_have_attribute("data-date", DAY)

    def test_height_only_resize_during_scroll_never_changes_cell_height(self):
        for width, height in [(320, 568), (375, 667), (390, 844), (430, 932)]:
            with self.subTest(width=width):
                page = self.page(width, height)
                def heights():
                    return page.locator("#calendarGrid .day-cell").evaluate_all(
                        "els => els.map(el => el.getBoundingClientRect().height)")
                for cells in (42, 35):
                    expect(page.locator("#calendarGrid .day-cell")).to_have_count(cells)
                    before = heights()
                    self.assertEqual(len(set(before)), 1)
                    page.evaluate("window.scrollTo(0, 300)")
                    page.set_viewport_size({"width": width, "height": height + 95})
                    expect(page.locator("#calendarGrid .day-cell")).to_have_count(cells)
                    self.assertEqual(heights(), before)
                    page.set_viewport_size({"width": width, "height": height})
                    self.assertEqual(heights(), before)
                    page.locator("#prevMonth").click()
                before = heights()
                page.set_viewport_size({"width": 550, "height": 470})
                page.wait_for_function("document.documentElement.clientWidth === 550")
                # clientWidth updates before the asynchronous resize handler.
                page.wait_for_function("""height => document.querySelector(
                    '#calendarGrid .day-cell').getBoundingClientRect().height !== height""", arg=before[0])
                self.assertNotEqual(heights(), before)

    def test_program_forecast_and_direct_links_and_independent_flyers(self):
        page = self.page(390, 844)
        fixture = {
            "id": "standfm|aaaaaaaaaaaaaaaaaaaaaaaa", "channelId": "6360a978b4418c968d7c6600",
            "airAt": DAY + "T12:45:00+09:00", "publishedAt": DAY + "T12:45:00+09:00",
            "title": "ラジオディア提供回", "program": "ラジオディア", "station": "stand.fm",
            "performers": ["maison", "nansui", "pyuto"], "cast": ["ピュート竹内", "軟水つるまる", "めぞん吉野"],
            "kind": "アーカイブ公開", "listenUrl": "https://stand.fm/episodes/" + "a" * 24,
            "sourceUrl": "https://stand.fm/episodes/" + "a" * 24,
            "channelUrl": "https://stand.fm/channels/6360a978b4418c968d7c6600",
        }
        page.route("**/radio_events.json", lambda r: r.fulfill(json=[fixture]))
        link_only = {**FLYER, "title": "独立リンク型公演", "date": "2024-03-01",
                     "imageUrl": "https://example.jp/unlicensed.png", "linkOnly": True}
        page.route("**/flyer_events.json", lambda r: r.fulfill(json=[FLYER, link_only]))
        page.reload(wait_until="networkidle")
        page.get_by_label("カレンダーの表示対象").select_option("radio")
        lunar = page.locator("#daySection").get_by_role("button", name="ラジオディア提供回", exact=False)
        expect(lunar).to_have_count(1)
        expect(lunar).to_contain_text("配信済み")
        lunar.click()
        expect(page.locator("#sheet").get_by_role("link", name="stand.fmで聴く")).to_have_attribute("href", fixture["listenUrl"])
        expect(page.locator("#sheet").get_by_role("link", name="チャンネル全体")).to_have_attribute("href", fixture["channelUrl"])
        page.locator("#sheetClose").click()
        page.get_by_role("button", name="全期間検索").click()
        page.get_by_role("searchbox").fill("ラジオディア 提供回")
        page.get_by_role("button", name="検索", exact=True).click()
        expect(page.locator("#searchResults").get_by_role("link", name="stand.fmで聴く")).to_have_attribute("href", fixture["listenUrl"])
        page.get_by_role("button", name="メニュー").click()
        page.get_by_role("button", name="ラジオ番組一覧").click()
        expect(page.locator("#programDirectory .radio-program")).to_have_count(4)
        expect(page.locator("#programDirectory")).to_contain_text("毎週水曜日 23:00")
        page.locator("#programDirectory [data-close]").click()
        page.get_by_role("button", name="メニュー").click()
        page.get_by_role("button", name="フライヤーアーカイブ").click()
        gallery = page.locator("#flyerArchive")
        expect(gallery.get_by_role("status")).to_have_text("2件（画像 1・リンクのみ 1）")
        gallery.get_by_role("button", name="画像テスト公演のフライヤーを拡大").click()
        expect(page.locator("#flyerZoom img")).to_be_visible()
        self.assertTrue(page.locator("html").evaluate("el => el.classList.contains('warai-gallery-open')"))
        page.locator("#flyerZoom [data-close]").click()
        gallery.get_by_label("年", exact=True).select_option("2024")
        gallery.get_by_role("searchbox").fill("独立")
        expect(gallery.get_by_role("status")).to_have_text("1件（画像 0・リンクのみ 1）")
        expect(gallery.locator("img")).to_have_count(0)

    def test_radio_flyer_search_and_large_png(self):
        for width, height in [(320, 568), (375, 667), (390, 844), (430, 932)]:
            with self.subTest(width=width):
                self.check_search_and_png(self.page(width, height))

    def check_search_and_png(self, page):
        expect(page.locator('#daySection .event-row').first).to_contain_text("深夜ラジオ特番")
        page.get_by_label("カレンダーの表示対象").select_option("radio")
        page.get_by_role("button", name="深夜ラジオ特番", exact=False).click()
        expect(page.locator("#sheet")).to_contain_text("02:10")
        expect(page.get_by_role("link", name="放送・聴取ページ")).to_have_attribute("href", RADIO["listenUrl"])
        page.locator("#sheetClose").click()
        page.get_by_label("カレンダーの表示対象").select_option("live")
        expect(page.locator("#daySection")).not_to_contain_text("深夜ラジオ特番")
        page.get_by_role("button", name="全期間検索").click()
        page.locator("#filterToggle").click()
        expect(page.locator("#searchFilters")).to_be_hidden()
        page.locator("#filterToggle").click()
        expect(page.locator("#searchFilters")).to_be_visible()
        page.get_by_role("searchbox").fill("画像テスト公演")
        page.get_by_role("button", name="検索", exact=True).click()
        page.locator("#searchResults").get_by_role("button", name="画像テスト公演", exact=False).click()
        expect(page.locator("#eventFlyers a")).to_have_count(2)
        expect(page.get_by_role("button", name="フライヤーを拡大")).to_have_count(1)
        page.get_by_role("button", name="フライヤーを拡大").click()
        expect(page.locator("#flyerZoom img")).to_be_visible()
        page.locator("#flyerZoom [data-close]").click()
        page.locator("#sheetClose").click()
        page.get_by_role("searchbox").fill("ラジオ 試験局")
        page.get_by_role("button", name="検索", exact=True).click()
        expect(page.locator("#searchResults")).to_contain_text("深夜ラジオ特番")
        page.get_by_role("button", name="メニュー").click()
        page.get_by_role("button", name="今週の3組").click()
        expect(page.locator("#weeklyPreview img")).to_be_visible(timeout=10000)
        with page.expect_download() as download:
            page.get_by_role("link", name="PNG保存").click()
        expect(page.locator("#weeklyDialog .warai-toast")).to_contain_text("PNG")
        blob = Path(download.value.path()).read_bytes()
        self.assertEqual(blob[:8], b"\x89PNG\r\n\x1a\n")
        width, height = (int.from_bytes(blob[i:i+4], "big") for i in (16, 20))
        self.assertGreater(width, 1100)
        self.assertGreater(height, 2400)
        page.get_by_label("軟水", exact=True).uncheck()
        page.get_by_label("ピュート", exact=True).uncheck()
        page.get_by_role("button", name="プレビュー").click()
        expect(page.locator("#weeklyPreview img")).to_be_visible()
        expect(page.locator("#weeklyStatus")).to_contain_text("2520")
        page.locator("#weeklyDialog [data-close]").click()
        page.locator("#menuButton").click()
        page.locator("#monthlyCalendarMode").click()
        expect(page.locator("#monthlyListView")).to_contain_text("深夜ラジオ特番")

    def test_touch_navigation_and_sheet_drag(self):
        for width, height in [(320, 568), (375, 667), (390, 844), (430, 932)]:
            with self.subTest(width=width):
                page = self.page(width, height)
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                session = page.context.new_cdp_session(page)

                def touch(kind, x=0, y=0):
                    session.send("Input.dispatchTouchEvent", {
                        "type": kind,
                        "touchPoints": [] if kind == "touchEnd" else [{"x": x, "y": y}]
                    })

                def swipe(x, y, dx, dy):
                    touch("touchStart", x, y)
                    for i in range(1, 6):
                        touch("touchMove", x + dx*i/5, y + dy*i/5)
                    touch("touchEnd")

                title = page.locator("#monthTitle")
                swipe(width*.8, 270, -130, 5)
                expect(title).to_contain_text("12月")
                swipe(width*.2, 270, 130, 0)
                expect(title).to_contain_text("11月")
                for control in ["nextMonth", "nextMonth", "prevMonth", "streamCalendarMode", "normalCalendarMode"]:
                    page.locator("#" + control).tap()
                expect(title).to_contain_text("12月")
                expect(page.locator("#normalCalendarMode")).to_have_attribute("aria-current", "page")
                page.locator("#calendarToday").click()
                swipe(width*.5, 380, 5, -105)
                page.wait_for_function("scrollY > 0")
                expect(title).to_contain_text("11月")
                radio = page.get_by_role("button", name="深夜ラジオ特番", exact=False)
                radio.evaluate("el => el.scrollIntoView({block: 'center'})")
                radio.evaluate("""el => el.addEventListener('click',
                    () => window.beforeOpen = scrollY, {capture:true, once:true})""")
                radio.click()
                handle = page.locator(".sheet-handle")
                expect(handle).to_be_visible()
                page.wait_for_function("document.querySelector('#sheet').getAnimations().length === 0")
                y = handle.bounding_box()["y"] + 15
                self.assertTrue(0 < y < height - 100)
                self.assertEqual(page.evaluate("document.body.style.position"), "fixed")
                touch("touchStart", width/2, y)
                touch("touchMove", width/2, y+45)
                page.wait_for_function("document.querySelector('#sheet').style.transform.includes('translateY')")
                touch("touchMove", width/2, y+105)
                touch("touchEnd")
                expect(page.locator("#sheetOverlay")).not_to_have_class("sheet-overlay open")
                self.assertAlmostEqual(page.evaluate("scrollY"), page.evaluate("beforeOpen"), delta=1)
                self.assertEqual(errors, [])
                page.close()

    def test_reduce_motion_and_favorites(self):
        page = self.page(375, 667)
        page.emulate_media(reduced_motion="reduce")
        page.locator("#nextMonth").click()
        self.assertEqual(page.locator("#calendarGrid").evaluate("e=>e.getAnimations().length"), 0)
        page.locator("#quickSearch").click()
        page.locator("#filterToggle").click()
        expect(page.locator("#searchFilters")).to_be_hidden()
        page.locator("#filterToggle").click()
        expect(page.locator("#searchFilters")).to_be_visible()
        page.get_by_role("searchbox").fill("画像テスト公演")
        page.get_by_role("button", name="検索", exact=True).click()
        page.locator("#searchResults").get_by_role("button", name="画像テスト公演").click()
        for label in ("追加", "解除"):
            page.locator("#favoriteButton").click()
            expect(page.locator(".warai-toast")).to_contain_text(label)
        page.keyboard.press("Escape")
        expect(page.locator("#sheet")).to_be_hidden()
