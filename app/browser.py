"""Browser agent tools (Playwright + Chromium), optional. Enable with ALLOW_BROWSER=1 after
`pip install playwright && playwright install chromium`. Render free (512MB) is too small for
Chromium: run this on a bigger host. Reading a page needs no approval; click/type do.
One worker thread owns the browser because Playwright's sync API is bound to its thread.
Every request the page makes is checked against the same public-address rule as fetch_url."""
import os
import queue
import threading

from .tools import Tool, ToolError, check_public_url

SUMMARY_JS = """() => ({
  title: document.title, url: location.href,
  text: (document.body ? document.body.innerText : '').slice(0, 3000),
  links: [...document.querySelectorAll('a[href]')].slice(0, 15).map(a => (a.innerText || '').trim().slice(0, 50) + ' -> ' + a.href)
})"""


class Browser:
    def __init__(self, allow_private=False):
        self.allow_private = allow_private  # tests only
        self._q, self._thread, self._lock = queue.Queue(), None, threading.Lock()

    def _guard(self, route):
        try:
            check_public_url(route.request.url)
            route.continue_()
        except ToolError:
            route.abort()

    def _worker(self):
        # Startup failures must be returned to callers. Previously an import/Chromium
        # launch error killed this thread before it could signal `done`, leaving every
        # browser request blocked until its 60-second timeout.
        startup_error = None
        page = None
        manager = None
        try:
            from playwright.sync_api import sync_playwright
            manager = sync_playwright()
            pw = manager.start()
            args = ["--no-sandbox"] if hasattr(os, "geteuid") and os.geteuid() == 0 else []
            ctx = pw.chromium.launch(args=args).new_context()
            if not self.allow_private:
                ctx.route("**/*", self._guard)
            page = ctx.new_page()
        except Exception as exc:
            startup_error = exc

        while True:
            fn, box, done = self._q.get()
            try:
                if startup_error is not None:
                    raise startup_error
                box.append((True, fn(page)))
            except Exception as e:
                box.append((False, e))
            finally:
                done.set()

    def _do(self, fn):
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._worker, daemon=True)
                self._thread.start()
        box, done = [], threading.Event()
        self._q.put((fn, box, done))
        if not done.wait(60):
            raise ToolError("browser timed out")
        ok, val = box[0]
        if not ok:
            raise ToolError(f"{type(val).__name__}: {str(val)[:200]}")
        return val

    @staticmethod
    def _summary(page):
        d = page.evaluate(SUMMARY_JS)
        links = "\n".join(d["links"])
        return f"{d['title']} ({d['url']})\n{d['text']}\n\nLinks:\n{links}"

    def open(self, url):
        if not self.allow_private:
            check_public_url(url)
        return self._do(lambda p: (p.goto(url, timeout=30000, wait_until="domcontentloaded"),
                                   self._summary(p))[1])

    def click(self, target):
        def go(p):
            loc = p.locator(target[4:]) if target.startswith("css:") else p.get_by_text(target).first
            loc.click(timeout=5000)
            p.wait_for_load_state("domcontentloaded")
            return self._summary(p)
        return self._do(go)

    def type_text(self, selector, text, enter=False):
        def go(p):
            p.fill(selector, text, timeout=5000)
            if enter:
                p.press(selector, "Enter")
                p.wait_for_load_state("domcontentloaded")
            return self._summary(p)
        return self._do(go)


def build_tools(browser=None):
    b = browser or Browser()
    return {t.name: t for t in [
        Tool("browser_open", "Open a public web page in a real browser (runs JavaScript); returns text and links.",
             '{"url": str}', lambda url: b.open(str(url))),
        Tool("browser_click", "Click an element by its visible text, or 'css:<selector>'.",
             '{"target": str}', lambda target: b.click(str(target)), dangerous=True),
        Tool("browser_type", "Type text into an input (CSS selector); enter=true presses Enter.",
             '{"selector": str, "text": str, "enter": bool}',
             lambda selector, text, enter=False: b.type_text(str(selector), str(text), bool(enter)),
             dangerous=True),
    ]}
