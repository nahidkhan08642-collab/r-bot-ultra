"""Auth helpers: signed tokens (HMAC-SHA256), credential check, login rate limit."""
import base64
import hashlib
import hmac
import json
import time
from collections import defaultdict, deque


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret, body):
    return _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())


def make_token(secret, user, ttl):
    payload = {"u": user, "exp": int(time.time() + ttl)}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_sign(secret, body)}"


def verify_token(secret, token):
    """Return the username if the token is valid and unexpired, else None."""
    try:
        body, sig = token.split(".", 1)
        if not hmac.compare_digest(sig, _sign(secret, body)):
            return None
        payload = json.loads(_unb64(body))
        if int(payload["exp"]) < time.time():
            return None
        return str(payload["u"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def check_credentials(settings, user, password):
    ok_user = hmac.compare_digest(user.encode(), settings.admin_user.encode())
    ok_pass = hmac.compare_digest(password.encode(), settings.admin_password.encode())
    return ok_user and ok_pass


class RateLimiter:
    """Allow at most `limit` attempts per `window` seconds for each key."""

    def __init__(self, limit=8, window=300):
        self.limit = limit
        self.window = window
        self._hits = defaultdict(deque)

    def allow(self, key):
        now = time.time()
        hits = self._hits[key]
        while hits and hits[0] < now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True
