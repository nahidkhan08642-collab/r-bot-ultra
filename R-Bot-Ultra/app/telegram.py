"""Telegram bot (long polling, httpx). Only chat IDs in TELEGRAM_ALLOWED_IDS get answers (see bridge.py)."""
import threading
import time

from .bridge import Bridge

API = "https://api.telegram.org/bot{token}/{method}"


class TelegramBot:
    def __init__(self, agent, db, token, allowed_ids, call=None):
        self.token = token
        self.bridge = Bridge(agent, db, allowed_ids, "telegram")
        self.chats = self.bridge.chats
        self.call = call or self._http_call

    def _http_call(self, method, payload):
        import httpx
        return httpx.post(API.format(token=self.token, method=method), json=payload, timeout=40.0).json()

    def handle_update(self, update):
        """Return (chat_id, reply) or None when the update is not for us."""
        msg = update.get("message") or {}
        chat = str((msg.get("chat") or {}).get("id", ""))
        text = self.bridge.reply(chat, msg.get("text"))
        return (chat, text) if text else None

    def run_forever(self):
        offset = 0
        while True:
            try:
                data = self.call("getUpdates", {"offset": offset, "timeout": 30})
                for u in data.get("result", []):
                    offset = u["update_id"] + 1
                    res = self.handle_update(u)
                    if res:
                        self.call("sendMessage", {"chat_id": res[0], "text": res[1]})
            except Exception:  # network blips must not kill the bot
                time.sleep(5)


def start(agent, db, settings):
    if not (settings.telegram_token and settings.telegram_allowed):
        return None
    bot = TelegramBot(agent, db, settings.telegram_token, settings.telegram_allowed)
    threading.Thread(target=bot.run_forever, daemon=True).start()
    return bot
