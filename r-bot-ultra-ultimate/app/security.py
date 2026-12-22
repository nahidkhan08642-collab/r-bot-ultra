import hashlib
import hmac
import time
from collections import defaultdict
from fastapi import HTTPException, Request
from app.config import settings

_LOGIN_ATTEMPTS: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(client_ip: str, max_attempts: int = 8, window_sec: int = 300) -> None:
    now = time.time()
    _LOGIN_ATTEMPTS[client_ip] = [t for t in _LOGIN_ATTEMPTS[client_ip] if now - t < window_sec]
    if len(_LOGIN_ATTEMPTS[client_ip]) >= max_attempts:
        raise HTTPException(status_code=429, detail="অনেকবার ভুল চেষ্টা করা হয়েছে। ৫ মিনিট পর আবার চেষ্টা করুন।")
    _LOGIN_ATTEMPTS[client_ip].append(now)


def verify_password(plain_password: str) -> bool:
    return hmac.compare_digest(plain_password.encode("utf-8"), settings.app_password.encode("utf-8"))


def create_session_token() -> str:
    ts = str(int(time.time()))
    sig = hmac.new(settings.app_secret.encode("utf-8"), ts.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{ts}.{sig}"


def verify_session_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    ts, sig = token.split(".", 1)
    expected = hmac.new(settings.app_secret.encode("utf-8"), ts.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def require_auth(request: Request) -> None:
    token = request.headers.get("X-Auth-Token") or request.cookies.get("rbot_token")
    if not verify_session_token(token):
        raise HTTPException(status_code=401, detail="অনুমোদন প্রয়োজন (Login required)")
