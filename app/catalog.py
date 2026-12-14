"""Model catalog.

Three different things are tracked separately:
  catalog_only - we know the model exists (metadata only)
  runnable     - a configured, enabled provider can serve it right now
Downloading weights is NOT done here. 10,000 catalog entries != 10,000 runnable models.
"""
import json
import re
import threading
import time

NON_CHAT = re.compile(r"whisper|tts|embed|guard|moderation|image|rerank|audio|transcri", re.I)

HF_API = "https://huggingface.co/api/models"
OPENROUTER_API = "https://openrouter.ai/api/v1/models"

SYNC_STATE = {"running": False, "source": "", "count": 0, "error": "", "finished": 0.0}
_SYNC_LOCK = threading.Lock()


def _http_get(url, params=None, headers=None, timeout=30.0):
    import httpx
    r = httpx.get(url, params=params, headers=headers, timeout=timeout, follow_redirects=True)
    r.raise_for_status()
    return r.json(), r.links.get("next", {}).get("url")


UPSERT = """
INSERT INTO models(model_id, provider, name, task, license, downloads, status, source, meta, updated)
VALUES(?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(model_id) DO UPDATE SET
    provider=excluded.provider, name=excluded.name, task=excluded.task,
    license=excluded.license, downloads=excluded.downloads, meta=excluded.meta,
    updated=excluded.updated,
    status=CASE WHEN models.status='runnable' THEN 'runnable' ELSE excluded.status END
"""


def upsert_models(db, rows):
    now = time.time()
    db.executemany(UPSERT, [
        (r["model_id"], r["provider"], r.get("name"), r.get("task"), r.get("license"),
         int(r.get("downloads") or 0), r.get("status", "catalog_only"), r["source"],
         json.dumps(r.get("meta") or {}), now)
        for r in rows
    ])


def _retry(fn, attempts=3, sleep=time.sleep):
    for i in range(attempts):
        try:
            return fn()
        except Exception:
            if i == attempts - 1:
                raise
            sleep(2 * (i + 1))


def sync_huggingface(db, limit=10000, task="text-generation", token="",
                     get=_http_get, sleep=time.sleep, progress=None):
    """Collect model metadata from the Hugging Face Hub, most downloaded first."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = HF_API
    params = {"pipeline_tag": task, "sort": "downloads", "direction": "-1", "limit": "100"}
    total = 0
    while url and total < limit:
        data, next_url = _retry(lambda: get(url, params, headers), sleep=sleep)
        rows = []
        for item in data:
            mid = item.get("id") or item.get("modelId")
            if not mid or item.get("private"):
                continue
            tags = item.get("tags") or []
            lic = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), None)
            langs = [t for t in tags if 2 <= len(t) <= 3 and t.isalpha() and t.islower()]
            rows.append({
                "model_id": f"hf:{mid}", "provider": "huggingface-hub", "name": mid,
                "task": item.get("pipeline_tag") or task, "license": lic,
                "downloads": item.get("downloads"), "status": "catalog_only", "source": "huggingface",
                "meta": {"likes": item.get("likes"), "library": item.get("library_name"),
                         "languages": langs[:10]},
            })
        rows = rows[: max(0, limit - total)]
        upsert_models(db, rows)
        total += len(rows)
        if progress:
            progress(total)
        url, params = next_url, None
        if url:
            sleep(0.2)
    return total


def sync_openrouter(db, provider_enabled, get=_http_get, progress=None):
    """List OpenRouter models. Only free ones on an enabled provider count as runnable."""
    data, _ = _retry(lambda: get(OPENROUTER_API, None, {}))
    rows = []
    for m in data.get("data", []):
        mid = m.get("id")
        if not mid:
            continue
        pricing = m.get("pricing") or {}
        try:
            free = mid.endswith(":free") or (float(pricing.get("prompt", 1)) == 0
                                             and float(pricing.get("completion", 1)) == 0)
        except (TypeError, ValueError):
            free = mid.endswith(":free")
        rows.append({
            "model_id": f"openrouter:{mid}", "provider": "openrouter", "name": m.get("name") or mid,
            "task": "text-generation", "license": None, "downloads": 0,
            "status": "runnable" if (provider_enabled and free) else "catalog_only",
            "source": "openrouter", "meta": {"context": m.get("context_length"), "free": free},
        })
    upsert_models(db, rows)
    if progress:
        progress(len(rows))
    return len(rows)


def refresh_provider(db, provider, get=_http_get, progress=None):
    """Ask an enabled provider which models it serves; mark them runnable."""
    if not provider.enabled():
        return 0
    headers = {"Authorization": f"Bearer {provider.api_key()}"} if provider.api_key() else {}
    data, _ = _retry(lambda: get(provider.base_url + "/models", None, headers))
    items = data.get("data", []) if isinstance(data, dict) else data
    rows = []
    for m in items:
        mid = (m.get("id") if isinstance(m, dict) else str(m)) or ""
        mid = mid.removeprefix("models/")
        if mid:
            free = _is_free(m) if isinstance(m, dict) else True
            rows.append({"model_id": f"{provider.name}:{mid}", "provider": provider.name,
                         "name": mid, "task": "text-generation",
                         "status": "runnable" if free else "catalog_only",
                         "source": provider.name, "meta": {}})
    upsert_models(db, rows)
    if progress:
        progress(len(rows))
    return len(rows)


def _is_free(m):
    """Providers that publish prices (OpenRouter): only zero-priced models count as free."""
    pricing = m.get("pricing")
    if not isinstance(pricing, dict):
        return True
    try:
        return float(pricing.get("prompt", 0)) == 0 and float(pricing.get("completion", 0)) == 0
    except (TypeError, ValueError):
        return False


def apply_discovered(db, providers, per_provider=6):
    """Let `auto` routing use models that providers actually reported as available.
    Defaults stay first; discovered chat models are appended (capped per provider)."""
    for p in providers.values():
        prefix = p.name + ":"
        rows = db.query("SELECT model_id FROM models WHERE provider=? AND status='runnable' "
                        "ORDER BY model_id", (p.name,))
        found = [r["model_id"][len(prefix):] for r in rows if r["model_id"].startswith(prefix)]
        found = [m for m in found if not NON_CHAT.search(m)]
        p.discovered = found  # used when a model is requested by name
        p.models = list(dict.fromkeys(p.models + found[:per_provider]))  # used by `auto`


def search(db, q="", task="", status="", provider="", limit=50, offset=0):
    where, params = [], []
    if q:
        where.append("(name LIKE ? OR model_id LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    if task:
        where.append("task=?")
        params.append(task)
    if status:
        where.append("status=?")
        params.append(status)
    if provider:
        where.append("provider=?")
        params.append(provider)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    limit = max(1, min(int(limit), 200))
    rows = db.query(
        f"SELECT model_id, provider, name, task, license, downloads, status, source, meta "
        f"FROM models {clause} "
        f"ORDER BY (status='runnable') DESC, downloads DESC, model_id LIMIT ? OFFSET ?",
        params + [limit, max(0, int(offset))])
    for r in rows:
        try:
            r["meta"] = json.loads(r["meta"] or "{}")
        except json.JSONDecodeError:
            r["meta"] = {}
    return rows


def stats(db):
    return {
        "total": db.one("SELECT COUNT(*) AS n FROM models")["n"],
        "by_status": {r["status"]: r["n"] for r in
                      db.query("SELECT status, COUNT(*) AS n FROM models GROUP BY status")},
        "by_source": {r["source"]: r["n"] for r in
                      db.query("SELECT source, COUNT(*) AS n FROM models GROUP BY source")},
    }


def start_sync(db, settings, providers, source, limit=10000, task="text-generation"):
    """Run a sync in a background thread. Returns False if one is already running."""
    with _SYNC_LOCK:
        if SYNC_STATE["running"]:
            return False
        SYNC_STATE.update(running=True, source=source, count=0, error="")

    def progress(n):
        SYNC_STATE["count"] = n

    def work():
        try:
            if source == "huggingface":
                sync_huggingface(db, limit, task, settings.hf_token, progress=progress)
            elif source == "openrouter":
                sync_openrouter(db, providers["openrouter"].enabled(), progress=progress)
            elif source == "providers":
                total = 0
                for p in providers.values():
                    try:
                        total += refresh_provider(db, p)
                    except Exception as e:  # one broken provider must not stop the rest
                        SYNC_STATE["error"] = f"{p.name}: {type(e).__name__}"
                    SYNC_STATE["count"] = total
            apply_discovered(db, providers)
            db.audit("catalog_sync", f"{source} count={SYNC_STATE['count']}")
        except Exception as e:
            SYNC_STATE["error"] = f"{type(e).__name__}: {e}"[:300]
        finally:
            SYNC_STATE["running"] = False
            SYNC_STATE["finished"] = time.time()

    threading.Thread(target=work, daemon=True).start()
    return True
