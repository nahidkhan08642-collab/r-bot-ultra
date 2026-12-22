import sys
import types
import unittest
from unittest import mock

try:
    import httpx  # noqa: F401
except ImportError:  # sandbox without httpx: tiny stand-in so mock.patch("httpx.request") works
    fake = types.ModuleType("httpx")
    fake.HTTPError = type("HTTPError", (Exception,), {})
    fake.request = lambda *a, **k: None
    sys.modules["httpx"] = fake

from app.config import Settings
from app.social import Social
from app.tools import ToolError


class FakeResp:
    def __init__(self, code=200, data=None):
        self.status_code, self._d = code, data or {}

    def json(self):
        return self._d


class SocialTests(unittest.TestCase):
    def setUp(self):
        s = Settings()
        s.fb_pages = [{"name": "A", "page_id": "1", "access_token": "SECRETTOKEN"}, {"name": "B", "page_id": "2", "access_token": "T2"}]
        s.yt_api_key = "K"
        s.yt_client_id, s.yt_client_secret, s.yt_refresh_token = "i", "s", "r"
        self.soc = Social(s)

    def test_post_uses_header_token_and_right_page(self):
        with mock.patch("httpx.request", return_value=FakeResp(200, {"id": "9"})) as m:
            out = self.soc.fb_post("hello", page="B")
        args, kw = m.call_args
        self.assertIn("/2/feed", args[1])
        self.assertEqual(kw["headers"]["Authorization"], "Bearer T2")
        self.assertNotIn("access_token", str(kw.get("data")) + str(kw.get("params")))
        self.assertIn("9", out)

    def test_video_goes_to_graph_video(self):
        with mock.patch("httpx.request", return_value=FakeResp(200, {"id": "v"})) as m:
            self.soc.fb_post("cap", video_url="https://x.com/a.mp4")
        self.assertIn("graph-video", m.call_args[0][1])
        with self.assertRaises(ToolError):
            self.soc.fb_post("cap", video_url="http://x.com/a.mp4")

    def test_error_is_shown_and_token_not_leaked(self):
        with mock.patch("httpx.request", return_value=FakeResp(400, {"error": {"message": "Invalid OAuth token"}})):
            with self.assertRaises(ToolError) as c:
                self.soc.fb_post("x")
        self.assertIn("Invalid OAuth", str(c.exception))
        self.assertNotIn("SECRETTOKEN", str(c.exception))

    def test_reply_rejects_bad_id_and_empty(self):
        with self.assertRaises(ToolError):
            self.soc.fb_reply("../me", "hi")
        with self.assertRaises(ToolError):
            self.soc.fb_reply("1_2", "  ")

    def test_youtube_read_and_reply(self):
        items = {"items": [{"snippet": {"topLevelComment": {"id": "c1", "snippet": {"authorDisplayName": "Bob", "textDisplay": "nice"}}}}]}
        with mock.patch("httpx.request", return_value=FakeResp(200, items)):
            self.assertIn("c1 | Bob: nice", self.soc.yt_comments("vid1"))
        seq = [FakeResp(200, {"access_token": "AT", "expires_in": 3600}), FakeResp(200, {"id": "r1"})]
        with mock.patch("httpx.request", side_effect=seq) as m:
            self.assertIn("r1", self.soc.yt_reply("c1", "thanks"))
        self.assertEqual(m.call_args[1]["headers"]["Authorization"], "Bearer AT")

    def test_status_hides_tokens_and_unconfigured(self):
        self.assertNotIn("SECRETTOKEN", self.soc.status())
        s = Settings(); s.fb_pages = []
        with self.assertRaises(ToolError):
            Social(s).fb_post("x")

    def test_social_tools_need_approval_when_writing(self):
        from app.social import social_tools
        t = {x.name: x for x in social_tools(Settings())}
        for n in ("fb_post", "fb_reply", "yt_reply"):
            self.assertTrue(t[n].dangerous)
        for n in ("fb_posts", "fb_comments", "yt_comments", "social_status"):
            self.assertFalse(t[n].dangerous)


if __name__ == "__main__":
    unittest.main()
