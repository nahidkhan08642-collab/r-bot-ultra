"""Facebook Pages + YouTube tools. Tokens come only from env and are never returned to the model."""
import re
import time

from .tools import Tool, ToolError

_ID = re.compile(r"^[\w.\-]{1,120}$")
_GRAPH = "https://graph.facebook.com"
_GRAPH_VIDEO = "https://graph-video.facebook.com"


def _id(value, what):
    if not _ID.match(str(value)):
        raise ToolError(f"bad {what}")
    return str(value)


def _http(method, url, **kw):
    import httpx
    try:
        r = httpx.request(method, url, timeout=30.0, **kw)
    except httpx.HTTPError as e:  # str(e) may contain the URL, so report the type only
        raise ToolError(f"network error: {type(e).__name__}")
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        err = data.get("error", {}) if isinstance(data, dict) else {}
        msg = err.get("message") if isinstance(err, dict) else None
        raise ToolError(f"HTTP {r.status_code}: {msg or str(err)[:200] or 'request failed'}")
    return data


class Social:
    def __init__(self, settings):
        self.s = settings
        self._yt_token = ("", 0.0)

    # ---- Facebook ----
    def _page(self, page):
        pages = [p for p in self.s.fb_pages if isinstance(p, dict) and p.get("page_id") and p.get("access_token")]
        if not pages:
            raise ToolError("no Facebook page configured (set FB_PAGES)")
        if page in ("", None):
            return pages[0]
        for i, p in enumerate(pages):
            if str(page) in (str(p.get("name")), str(i)):
                return p
        raise ToolError("unknown page; use social_status to see page names")

    def _fb(self, method, host, path, page, **kw):
        ver = f"/{self.s.fb_graph_version}" if self.s.fb_graph_version else ""
        return _http(method, f"{host}{ver}/{path}", headers={"Authorization": "Bearer " + page["access_token"]}, **kw)

    def status(self):
        yt_read = bool(self.s.yt_api_key)
        yt_write = bool(self.s.yt_client_id and self.s.yt_client_secret and self.s.yt_refresh_token)
        names = [str(p.get("name", i)) for i, p in enumerate(self.s.fb_pages) if isinstance(p, dict)]
        return (f"facebook pages: {', '.join(names) or 'none'}\n"
                f"youtube read comments: {'yes' if yt_read else 'no (set YT_API_KEY)'}\n"
                f"youtube reply: {'yes' if yt_write else 'no (set YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN)'}")

    def fb_post(self, text, page="", link="", image_url="", video_url=""):
        p = self._page(page)
        text = str(text).strip()
        if not text and not video_url and not image_url:
            raise ToolError("empty post")
        if video_url:
            self._need_https(video_url)
            d = self._fb("POST", _GRAPH_VIDEO, f"{p['page_id']}/videos", p,
                         data={"file_url": video_url, "description": text, "published": "true"})
        elif image_url:
            self._need_https(image_url)
            d = self._fb("POST", _GRAPH, f"{p['page_id']}/photos", p, data={"url": image_url, "caption": text})
        else:
            data = {"message": text}
            if link:
                self._need_https(link)
                data["link"] = link
            d = self._fb("POST", _GRAPH, f"{p['page_id']}/feed", p, data=data)
        return "posted, id=" + str(d.get("post_id") or d.get("id"))

    @staticmethod
    def _need_https(url):
        if not str(url).startswith("https://"):
            raise ToolError("url must start with https://")

    def fb_posts(self, page="", limit=5):
        p = self._page(page)
        d = self._fb("GET", _GRAPH, f"{p['page_id']}/posts", p,
                     params={"fields": "id,message,created_time", "limit": min(int(limit), 20)})
        return "\n".join(f"{x['id']} | {x.get('created_time','')} | {(x.get('message') or '')[:100]}" for x in d.get("data", [])) or "no posts"

    def fb_comments(self, post_id, page="", limit=10):
        p = self._page(page)
        d = self._fb("GET", _GRAPH, f"{_id(post_id, 'post_id')}/comments", p,
                     params={"fields": "id,message,from{name},created_time", "limit": min(int(limit), 50), "order": "reverse_chronological"})
        return "\n".join(f"{x['id']} | {(x.get('from') or {}).get('name','?')}: {(x.get('message') or '')[:300]}" for x in d.get("data", [])) or "no comments"

    def fb_reply(self, comment_id, text, page=""):
        p = self._page(page)
        text = str(text).strip()
        if not text:
            raise ToolError("empty reply")
        d = self._fb("POST", _GRAPH, f"{_id(comment_id, 'comment_id')}/comments", p, data={"message": text})
        return "replied, id=" + str(d.get("id"))

    # ---- YouTube ----
    def yt_comments(self, video_id, limit=10):
        if not self.s.yt_api_key:
            raise ToolError("YT_API_KEY is not set")
        d = _http("GET", "https://www.googleapis.com/youtube/v3/commentThreads",
                  params={"part": "snippet", "videoId": _id(video_id, "video_id"), "order": "time",
                          "maxResults": min(int(limit), 50), "key": self.s.yt_api_key})
        out = []
        for it in d.get("items", []):
            sn = it["snippet"]["topLevelComment"]["snippet"]
            out.append(f"{it['snippet']['topLevelComment']['id']} | {sn.get('authorDisplayName','?')}: {sn.get('textDisplay','')[:300]}")
        return "\n".join(out) or "no comments"

    def _yt_access(self):
        tok, exp = self._yt_token
        if tok and exp > time.time() + 60:
            return tok
        if not (self.s.yt_client_id and self.s.yt_client_secret and self.s.yt_refresh_token):
            raise ToolError("YouTube reply needs YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN")
        d = _http("POST", "https://oauth2.googleapis.com/token",
                  data={"client_id": self.s.yt_client_id, "client_secret": self.s.yt_client_secret,
                        "refresh_token": self.s.yt_refresh_token, "grant_type": "refresh_token"})
        self._yt_token = (d["access_token"], time.time() + int(d.get("expires_in", 3000)))
        return self._yt_token[0]

    def yt_reply(self, comment_id, text):
        text = str(text).strip()
        if not text:
            raise ToolError("empty reply")
        d = _http("POST", "https://www.googleapis.com/youtube/v3/comments", params={"part": "snippet"},
                  headers={"Authorization": "Bearer " + self._yt_access()},
                  json={"snippet": {"parentId": _id(comment_id, "comment_id"), "textOriginal": text}})
        return "replied, id=" + str(d.get("id"))


def social_tools(settings):
    s = Social(settings)
    return [
        Tool("social_status", "Show which Facebook pages / YouTube features are configured.", "{}", s.status),
        Tool("fb_posts", "List recent posts of a Facebook page (page name optional).",
             '{"page": str, "limit": int}', s.fb_posts),
        Tool("fb_comments", "List recent comments on a Facebook post id.",
             '{"post_id": str, "page": str, "limit": int}', s.fb_comments),
        Tool("fb_post", "Publish on a Facebook page. text; optional link, image_url or video_url (public https).",
             '{"text": str, "page": str, "link": str, "image_url": str, "video_url": str}', s.fb_post, dangerous=True),
        Tool("fb_reply", "Reply to a Facebook comment id.", '{"comment_id": str, "text": str, "page": str}',
             s.fb_reply, dangerous=True),
        Tool("yt_comments", "List recent comments on a YouTube video id.", '{"video_id": str, "limit": int}', s.yt_comments),
        Tool("yt_reply", "Reply to a YouTube comment id.", '{"comment_id": str, "text": str}', s.yt_reply, dangerous=True),
    ]
