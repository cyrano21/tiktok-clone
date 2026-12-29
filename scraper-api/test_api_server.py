import io
import json
import unittest
from unittest.mock import patch

import api_server


CATALOG = [
    {"id": "lampe-sunset-projection", "title": "Lampe Sunset Projection LED", "images": [], "price": 12.99, "currency": "EUR", "category": "Lighting", "description": "Lampe LED projection sunset"},
    {"id": "casque-audio-bluetooth", "title": "Casque Audio Bluetooth Sans Fil", "images": [], "price": 19.99, "currency": "EUR", "category": "Audio", "description": "Casque sans fil bluetooth"},
    {"id": "tapis-de-bain", "title": "Tapis de bain antidérapant", "images": [], "price": 8.5, "currency": "EUR", "category": "Bathroom", "description": "Tapis antidérapant"},
]


def make_handler(video_id="7200000000000000001"):
    handler = object.__new__(api_server.ScraperAPI)
    handler.path = f"/api/videos/{video_id}/product-matches"
    handler.client_address = ("127.0.0.1", 12345)
    handler.headers = {"Content-Length": "0"}
    handler.rfile = io.BytesIO(b"")
    handler.responses = []
    handler._json = lambda data, status=200: handler.responses.append((data, status))
    return handler


class ScraperVideoSourceTests(unittest.TestCase):
    def test_video_without_exported_url_uses_id_based_tiktok_source(self):
        comments = [{
            "video_id": "7670293981833612574",
            "video_title": "A real scraped video",
            "video_views": 100,
            "video_likes": 10,
            "video_duration": 12,
            "url": None,
            "video_url": None,
        }]

        with patch.object(api_server, "_load_comments", return_value=comments):
            api_server.ScraperAPI.reload()

        self.assertEqual(
            api_server.ScraperAPI.videos[0]["url"],
            "https://www.tiktok.com/@tiktok/video/7670293981833612574",
        )
        self.assertEqual(
            api_server.ScraperAPI._url_index["7670293981833612574"],
            "https://www.tiktok.com/@tiktok/video/7670293981833612574",
        )

    def test_video_carries_provider_shares_saves_and_sound(self):
        comments = [{
            "video_id": "7200000000000000001",
            "video_title": "Sunset lamp unboxing",
            "video_views": 1200000,
            "video_likes": 85000,
            "video_shares": 676100,
            "video_saves": 476500,
            "video_duration": 12,
            "video_music_id": "music-1",
            "video_music_title": "Sunset",
            "video_music_artist": "fang",
            "video_music_cover": "https://cdn.example.test/cover.jpg",
        }]

        with patch.object(api_server, "_load_comments", return_value=comments):
            api_server.ScraperAPI.reload()

        video = api_server.ScraperAPI.videos[0]
        self.assertEqual(video["shares"], 676100)
        self.assertEqual(video["saves"], 476500)
        self.assertEqual(video["sound"], {
            "id": "music-1",
            "title": "Sunset",
            "artist": "fang",
            "coverUrl": "https://cdn.example.test/cover.jpg",
        })

    def test_video_without_provider_metrics_omits_them(self):
        comments = [{
            "video_id": "7200000000000000002",
            "video_title": "No extra metrics",
            "video_views": 100,
            "video_likes": 10,
            "video_duration": 5,
        }]

        with patch.object(api_server, "_load_comments", return_value=comments):
            api_server.ScraperAPI.reload()

        video = api_server.ScraperAPI.videos[0]
        self.assertNotIn("shares", video)
        self.assertNotIn("saves", video)
        self.assertIsNone(video.get("sound"))

    def test_lexical_score_ranks_relevant_products(self):
        query = "Lampe sunset projection"
        scores = {product["id"]: api_server._lexical_score(query, product) for product in CATALOG}
        self.assertGreater(scores["lampe-sunset-projection"], scores["casque-audio-bluetooth"])
        self.assertGreater(scores["lampe-sunset-projection"], 0.45)
        self.assertEqual(scores["tapis-de-bain"], 0.0)

    def test_category_bonus_boosts_score(self):
        product_with_cat = {"id": "x", "title": "Lampe", "images": [], "price": 0, "currency": "EUR", "category": "Lighting", "description": ""}
        product_no_cat = {"id": "y", "title": "Lampe", "images": [], "price": 0, "currency": "EUR", "category": "Kitchen", "description": ""}
        self.assertGreater(
            api_server._lexical_score("lampe retro lighting", product_with_cat),
            api_server._lexical_score("lampe retro lighting", product_no_cat),
        )

    def test_description_boost_increases_score(self):
        product_rich = {"id": "z", "title": "Enceinte", "images": [], "price": 0, "currency": "EUR", "category": "", "description": "JBL bluetooth speakers haute qualite"}
        product_poor = {"id": "w", "title": "Enceinte", "images": [], "price": 0, "currency": "EUR", "category": "", "description": "Petit appareil cuisine"}
        self.assertGreater(
            api_server._lexical_score("enceinte jbl bluetooth", product_rich),
            api_server._lexical_score("enceinte jbl bluetooth", product_poor),
        )

    def test_engagement_multiplier_boosts_engaging_videos(self):
        engaging = {"views": 10000, "likes": 1500, "duration": 30}
        flat = {"views": 10000, "likes": 50, "duration": 5}
        self.assertGreater(
            api_server._engagement_multiplier(engaging),
            api_server._engagement_multiplier(flat),
        )
        self.assertLessEqual(api_server._engagement_multiplier(engaging), 1.08)
        self.assertGreaterEqual(api_server._engagement_multiplier(flat), 0.9)

    def test_auto_match_applies_engagement_to_confidence(self):
        comments = [{
            "video_id": "7200000000000000011",
            "video_title": "Testez la lampe sunset projection aujourd'hui",
            "video_views": 20000,
            "video_likes": 4000,
            "video_duration": 20,
        }]
        with patch.object(api_server, "AUTO_MATCH_ENABLED", True), \
                patch.object(api_server, "_load_orchidy_catalog", return_value=CATALOG):
            with patch.object(api_server, "_load_comments", return_value=comments):
                api_server.ScraperAPI.reload()

        video = api_server.ScraperAPI.videos[0]
        matches = video["productMatches"]
        self.assertTrue(matches)
        self.assertGreater(matches[0]["confidence"], 0.45)

    def test_auto_match_emits_suggested_product_matches(self):
        comments = [{
            "video_id": "7200000000000000004",
            "video_title": "Découvrez la lampe sunset projection !",
            "video_views": 5000,
            "video_likes": 400,
            "video_duration": 10,
        }]
        with patch.object(api_server, "AUTO_MATCH_ENABLED", True), \
                patch.object(api_server, "_load_orchidy_catalog", return_value=CATALOG):
            with patch.object(api_server, "_load_comments", return_value=comments):
                api_server.ScraperAPI.reload()

        video = api_server.ScraperAPI.videos[0]
        matches = video["productMatches"]
        self.assertTrue(matches)
        self.assertEqual(matches[0]["orchidyCatalogItemId"], "lampe-sunset-projection")
        self.assertEqual(matches[0]["status"], "suggested")
        self.assertEqual(matches[0]["source"], "catalog_lexical_match")

    def test_auto_match_disabled_by_default(self):
        comments = [{
            "video_id": "7200000000000000005",
            "video_title": "Une vidéo quelconque",
            "video_views": 100,
            "video_likes": 10,
            "video_duration": 5,
        }]
        with patch.object(api_server, "AUTO_MATCH_ENABLED", False):
            with patch.object(api_server, "_load_comments", return_value=comments):
                api_server.ScraperAPI.reload()
        self.assertNotIn("productMatches", api_server.ScraperAPI.videos[0])

    def test_approved_matches_win_over_suggestions(self):
        comments = [{
            "video_id": "7200000000000000006",
            "video_title": "Lampe sunset projection test",
            "video_views": 100,
            "video_likes": 10,
            "video_duration": 5,
        }]
        approved = {
            "7200000000000000006": [{
                "orchidyCatalogItemId": "casque-audio-bluetooth",
                "variantKey": "",
                "confidence": 1.0,
                "source": "manual",
                "status": "approved",
            }]
        }
        with patch.object(api_server, "AUTO_MATCH_ENABLED", True), \
                patch.object(api_server, "_load_orchidy_catalog", return_value=CATALOG), \
                patch.object(api_server, "_load_approved_matches", return_value=approved):
            with patch.object(api_server, "_load_comments", return_value=comments):
                api_server.ScraperAPI.reload()

        video = api_server.ScraperAPI.videos[0]
        matches = video["productMatches"]
        # L'approbation prime ; la suggestion auto ne duplique jamais un produit
        # déjà approuvé, mais peut proposer un AUTRE produit.
        self.assertEqual(matches[0]["status"], "approved")
        self.assertEqual(matches[0]["orchidyCatalogItemId"], "casque-audio-bluetooth")
        self.assertEqual(
            [m["orchidyCatalogItemId"] for m in matches].count("casque-audio-bluetooth"),
            1,
        )
        self.assertIn("suggested", [m["status"] for m in matches])

    def test_post_approves_and_persists_match(self):
        comments = [{
            "video_id": "7200000000000000007",
            "video_title": "Casque audio bluetooth unboxing",
            "video_views": 100,
            "video_likes": 10,
            "video_duration": 5,
        }]
        with patch.object(api_server, "AUTO_MATCH_ENABLED", True), \
                patch.object(api_server, "_load_orchidy_catalog", return_value=CATALOG), \
                patch.object(api_server, "_load_approved_matches", return_value={}), \
                patch.object(api_server, "_save_approved_matches") as save_mock:
            with patch.object(api_server, "_load_comments", return_value=comments):
                api_server.ScraperAPI.reload()

            handler = make_handler("7200000000000000007")
            body = json.dumps({"orchidyCatalogItemId": "casque-audio-bluetooth", "confidence": 0.9}).encode()
            handler.headers = {"Content-Length": str(len(body))}
            handler.rfile = io.BytesIO(body)
            handler._handle_product_matches_write("7200000000000000007", len(body))

            data, status = handler.responses[0]
            self.assertEqual(status, 200)
            self.assertTrue(data["ok"])
            save_mock.assert_called_once()
            video = api_server.ScraperAPI.videos[0]
            self.assertEqual(video["productMatches"][0]["status"], "approved")
            self.assertEqual(video["productMatches"][0]["orchidyCatalogItemId"], "casque-audio-bluetooth")

    def test_delete_removes_approved_match(self):
        comments = [{
            "video_id": "7200000000000000008",
            "video_title": "Casque audio bluetooth unboxing",
            "video_views": 100,
            "video_likes": 10,
            "video_duration": 5,
        }]
        approved = {
            "7200000000000000008": [{
                "orchidyCatalogItemId": "casque-audio-bluetooth",
                "variantKey": "",
                "confidence": 1.0,
                "source": "manual",
                "status": "approved",
            }]
        }
        with patch.object(api_server, "AUTO_MATCH_ENABLED", True), \
                patch.object(api_server, "_load_orchidy_catalog", return_value=CATALOG), \
                patch.object(api_server, "_load_approved_matches", return_value=approved), \
                patch.object(api_server, "_save_approved_matches") as save_mock:
            with patch.object(api_server, "_load_comments", return_value=comments):
                api_server.ScraperAPI.reload()

            handler = make_handler("7200000000000000008")
            handler.path += "?item=casque-audio-bluetooth"
            handler._handle_product_matches_delete("7200000000000000008", 0)

            data, status = handler.responses[0]
            self.assertEqual(status, 200)
            self.assertTrue(data["removed"])
            save_mock.assert_called_once()
            video = api_server.ScraperAPI.videos[0]
            # L'approbation est retirée ; l'auto-match peut re-suggérer le produit.
            self.assertNotIn(
                "casque-audio-bluetooth",
                [m["orchidyCatalogItemId"] for m in video["productMatches"] if m["status"] == "approved"],
            )

    def test_optional_metrics_merged_from_later_comment_rows(self):
        comments = [
            {
                "video_id": "7200000000000000003",
                "video_title": "Merged metrics",
                "video_views": 100,
                "video_likes": 10,
                "video_duration": 5,
                "cid": "feed-3",
                "text": "post",
            },
            {
                "video_id": "7200000000000000003",
                "video_title": "Merged metrics",
                "video_shares": 42,
                "video_music_title": "Late row sound",
                "cid": "c-3-1",
                "text": "comment",
            },
        ]

        with patch.object(api_server, "_load_comments", return_value=comments):
            api_server.ScraperAPI.reload()

        video = api_server.ScraperAPI.videos[0]
        self.assertEqual(video["shares"], 42)
        self.assertEqual(video["sound"]["title"], "Late row sound")
        self.assertEqual(video["commentCount"], 1)  # the feed row is not a real comment
        self.assertFalse(video["metricAvailability"]["comments"])


class ScraperMediaProxyTests(unittest.TestCase):
    """Covers son et avatars : mêmes URLs TikTok signées que les miniatures —
    le scraper les télécharge côté serveur et les sert depuis son cache local."""

    COMMENTS = [
        {
            "video_id": "7622850963597970718",
            "video_music_id": "7123456789012345678",
            "video_music_cover": "https://p16.tiktokcdn.com/music-cover.jpg?x-expires=1",
            "creator_username": "fang.shop",
            "creator_avatar": "https://p16.tiktokcdn.com/creator.jpg?x-expires=1",
        },
        {
            "video_id": "7622850963597970719",
            "video_music_id": "7123456789012345678",
            "video_music_cover": "https://p16.tiktokcdn.com/music-cover-2.jpg?x-expires=2",
        },
        {
            "video_id": "7622850963597970720",
            "username": "fan.one",
            "avatar_url": "https://p16.tiktokcdn.com/fan.jpg?x-expires=3",
        },
    ]

    def test_sound_cover_url_takes_the_latest_row(self):
        url = api_server._sound_cover_url(self.COMMENTS, "7123456789012345678")
        self.assertEqual(url, "https://p16.tiktokcdn.com/music-cover-2.jpg?x-expires=2")

    def test_avatar_url_falls_back_to_comment_author_avatar(self):
        self.assertEqual(
            api_server._avatar_url(self.COMMENTS, "fang.shop"),
            "https://p16.tiktokcdn.com/creator.jpg?x-expires=1",
        )
        self.assertEqual(
            api_server._avatar_url(self.COMMENTS, "fan.one"),
            "https://p16.tiktokcdn.com/fan.jpg?x-expires=3",
        )
        self.assertEqual(api_server._avatar_url(self.COMMENTS, "unknown.user"), "")

    def test_sound_cover_endpoint_serves_cached_image(self):
        handler = object.__new__(api_server.ScraperAPI)
        handler.client_address = ("127.0.0.1", 12345)
        handler.comments = self.COMMENTS
        served = {}
        handler._serve_file = lambda path, content_type, cache_control=None: served.update(
            path=str(path), content_type=content_type, cache_control=cache_control
        )

        cache_file = api_server._media_path("sound", "7123456789012345678")
        with patch.object(api_server, "_get_cached_media", return_value=cache_file):
            handler._serve_media("sound", "7123456789012345678", "https://p16.tiktokcdn.com/music-cover.jpg")
        self.assertEqual(served.get("content_type"), "image/jpeg")
        self.assertEqual(served.get("cache_control"), api_server._IMAGE_CACHE_CONTROL)

    def test_sound_cover_endpoint_downloads_when_not_cached(self):
        handler = object.__new__(api_server.ScraperAPI)
        handler.client_address = ("127.0.0.1", 12345)
        handler.comments = self.COMMENTS
        served = {}
        handler._serve_file = lambda path, content_type, cache_control=None: served.update(content_type=content_type)

        cache_file = api_server._media_path("sound", "7123456789012345678")
        with patch.object(api_server, "_get_cached_media", side_effect=[None, cache_file]), \
                patch.object(api_server, "_download_media", return_value=cache_file), \
                patch.object(api_server, "_cache_lock", return_value=api_server.threading.Lock()):
            handler._serve_media("sound", "7123456789012345678", "https://p16.tiktokcdn.com/music-cover.jpg")
        self.assertEqual(served.get("content_type"), "image/jpeg")

    def test_sound_cover_endpoint_404_when_no_source_url(self):
        handler = object.__new__(api_server.ScraperAPI)
        handler.client_address = ("127.0.0.1", 12345)
        handler.comments = self.COMMENTS
        responses = []
        handler._json = lambda data, status=200: responses.append((data, status))

        with patch.object(api_server, "_get_cached_media", return_value=None):
            handler._serve_media("sound", "9999999999999999999", "")
        self.assertEqual(responses[0][1], 404)

    def test_warm_media_starts_background_warm(self):
        api_server.ScraperAPI.videos = [
            {"id": "7622850963597970718", "url": "https://www.tiktok.com/@fang.shop/video/7622850963597970718"},
        ]
        api_server.ScraperAPI.comments = self.COMMENTS
        with patch.object(api_server, "_get_cached_thumbnail", return_value=None), \
                patch.object(api_server, "_get_cached_media", return_value=None), \
                patch.object(api_server, "_page_extract", return_value={"cover": "", "playAddr": ""}), \
                patch.object(api_server, "_download_thumbnail", return_value=None), \
                patch.object(api_server, "_download_media", return_value=None):
            result = api_server._warm_media()
        self.assertTrue(result.get("started"))
        self.assertGreaterEqual(result.get("queued", 0), 1)


class ScraperPageExtractionTests(unittest.TestCase):
    """Les URLs TikTok signées expirent (~2 jours) et sont validées par IP : le
    scraper relit la page vidéo pour obtenir des URLs fraîches côté serveur."""

    PAGE_HTML = (
        '<html><head><script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">'
        '{"__DEFAULT_SCOPE__":{"webapp.video-detail":{"itemInfo":{"itemStruct":'
        '{"id":"7622850963597970718","video":{"cover":"https://p16.tiktokcdn.com/cover.jpg?x-expires=1787277600&x-signature=abc",'
        '"playAddr":"https://v16-webapp-prime.tiktok.com/video/tos/maliva/test.mp4?x-expires=1787277600&x-signature=def"}}}}}}'
        '</script></head></html>'
    )

    class _FakeResponse:
        def __init__(self, body: bytes):
            self.body = body

        def read(self, *args, **kwargs):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def test_page_extract_parses_fresh_cover_and_playaddr(self):
        with patch.object(
            api_server.urllib.request, "urlopen", return_value=self._FakeResponse(self.PAGE_HTML.encode())
        ):
            result = api_server._page_extract("https://www.tiktok.com/@tiktok/video/7622850963597970718")
        self.assertIsNotNone(result)
        self.assertTrue(result["cover"].startswith("https://p16.tiktokcdn.com/cover.jpg"))
        self.assertTrue(result["playAddr"].startswith("https://v16-webapp-prime.tiktok.com/"))

    def test_page_extract_rejects_non_tiktok_sources(self):
        self.assertIsNone(api_server._page_extract("https://example.com/video/123"))

    def test_page_extract_returns_none_when_page_unreachable(self):
        with patch.object(api_server.urllib.request, "urlopen", side_effect=OSError("timeout")):
            result = api_server._page_extract("https://www.tiktok.com/@tiktok/video/1234567890123456789")
        self.assertIsNone(result)

    def test_thumbnail_endpoint_serves_freshly_downloaded_cover(self):
        handler = object.__new__(api_server.ScraperAPI)
        handler.client_address = ("127.0.0.1", 12345)
        handler._url_index = {
            "7622850963597970718": "https://www.tiktok.com/@tiktok/video/7622850963597970718",
        }
        served = {}
        handler._serve_file = lambda path, content_type, cache_control=None: served.update(path=str(path), content_type=content_type, cache_control=cache_control)

        cache_file = api_server._thumbnail_path("7622850963597970718")
        with patch.object(api_server, "_get_cached_thumbnail", side_effect=[None, cache_file]), \
                patch.object(api_server, "_page_extract", return_value={"cover": "https://p16.tiktokcdn.com/cover.jpg", "playAddr": ""}), \
                patch.object(api_server, "_download_thumbnail", return_value=cache_file), \
                patch.object(api_server, "_cache_lock", return_value=api_server.threading.Lock()):
            handler._thumbnail("7622850963597970718")
        self.assertEqual(served.get("content_type"), "image/jpeg")

    def test_thumbnail_endpoint_sets_public_immutable_cache_control(self):
        handler = object.__new__(api_server.ScraperAPI)
        handler.client_address = ("127.0.0.1", 12345)
        handler._url_index = {
            "7622850963597970718": "https://www.tiktok.com/@tiktok/video/7622850963597970718",
        }
        served = {}
        handler._serve_file = lambda path, content_type, cache_control=None: served.update(cache_control=cache_control)

        with patch.object(api_server, "_get_cached_thumbnail", return_value=api_server._thumbnail_path("7622850963597970718")):
            handler._thumbnail("7622850963597970718")
        self.assertEqual(served.get("cache_control"), api_server._IMAGE_CACHE_CONTROL)
        self.assertIn("public", api_server._IMAGE_CACHE_CONTROL)
        self.assertIn("immutable", api_server._IMAGE_CACHE_CONTROL)

    def test_thumbnail_endpoint_returns_error_when_page_has_no_cover(self):
        handler = object.__new__(api_server.ScraperAPI)
        handler.client_address = ("127.0.0.1", 12345)
        handler._url_index = {
            "7622850963597970718": "https://www.tiktok.com/@tiktok/video/7622850963597970718",
        }
        responses = []
        handler._json = lambda data, status=200: responses.append((data, status))

        with patch.object(api_server, "_get_cached_thumbnail", return_value=None), \
                patch.object(api_server, "_page_extract", return_value=None), \
                patch.object(api_server, "_cache_lock", return_value=api_server.threading.Lock()):
            handler._thumbnail("7622850963597970718")
        self.assertEqual(responses[0][1], 502)


if __name__ == "__main__":
    unittest.main()
