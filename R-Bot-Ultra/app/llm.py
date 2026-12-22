"""Model router: tries providers in priority order with automatic fallback."""
import json
import time

from .providers import canon


class LLMError(RuntimeError):
    pass


class ProviderError(Exception):
    def __init__(self, status, detail, retry_after=None):
        super().__init__(f"HTTP {status}: {detail}")
        self.status = status
        self.retry_after = retry_after


class Router:
    def __init__(self, providers, timeout=60.0):
        self.providers = providers
        self.timeout = timeout
        self._cool = {}
        self._now = time.time

    # --- candidate selection -------------------------------------------
    def candidates(self, requested="auto"):
        out = []
        enabled = sorted((p for p in self.providers.values() if p.enabled()),
                         key=lambda p: p.priority)
        if requested and requested != "auto":
            pname, _, model_id = requested.partition(":")
            p = self.providers.get({"hf": "huggingface"}.get(pname, pname))
            if p and model_id:  # explicit "provider:model" (hf: = Hugging Face router)
                if p.enabled():
                    out.append((p, model_id))
            else:  # plain model name: every provider that serves the same model is a route
                key = canon(requested)
                out += [(q, m) for q in enabled for m in q.all_models() if canon(m) == key]
        for p in enabled:
            for m in p.active_models():
                if (p, m) not in out:
                    out.append((p, m))
        return out

    def _cooling(self, provider, model):
        now = self._now()
        return (self._cool.get(f"{provider}:*", 0) > now
                or self._cool.get(f"{provider}:{model}", 0) > now)

    def _penalize(self, provider, model, err):
        now = self._now()
        s = err.status
        if s in (401, 403):
            self._cool[f"{provider}:*"] = now + 600
        elif s == 429:
            wait = min(max(err.retry_after or 60, 5), 900)
            self._cool[f"{provider}:{model}"] = now + wait
        elif s in (400, 404, 422):
            self._cool[f"{provider}:{model}"] = now + 300
        else:
            self._cool[f"{provider}:{model}"] = now + 30

    # --- network -------------------------------------------------------
    def _post(self, url, headers, payload):
        """Return (status, body, retry_after). Overridden in tests."""
        import httpx
        try:
            r = httpx.post(url, headers=headers, json=payload, timeout=self.timeout)
        except httpx.HTTPError as e:
            return 0, f"network error: {type(e).__name__}", None
        retry_after = None
        raw = r.headers.get("retry-after")
        if raw:
            try:
                retry_after = float(raw)
            except ValueError:
                retry_after = None
        try:
            body = r.json()
        except ValueError:
            body = r.text[:200]
        return r.status_code, body, retry_after

    @staticmethod
    def _request(p, model, messages, temperature, max_tokens, stream=False):
        headers = {"Content-Type": "application/json"}
        key = p.api_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        payload = {"model": model, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        if stream:
            payload["stream"] = True
        return p.base_url + "/chat/completions", headers, payload

    def _complete(self, p, model, messages, temperature, max_tokens):
        url, headers, payload = self._request(p, model, messages, temperature, max_tokens)
        status, body, retry_after = self._post(url, headers, payload)
        if status != 200:
            detail = body if isinstance(body, str) else json.dumps(body)
            raise ProviderError(status, detail[:200], retry_after)
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError(502, "unexpected response shape")
        if isinstance(content, list):
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        return content or ""

    def _open_stream(self, url, headers, payload):
        """Generator: first (status, retry_after); then body lines (200) or one error text. Overridden in tests."""
        import httpx
        try:
            with httpx.stream("POST", url, headers=headers, json=payload, timeout=self.timeout) as r:
                ra = r.headers.get("retry-after")
                try:
                    ra = float(ra) if ra else None
                except ValueError:
                    ra = None
                if r.status_code != 200:
                    yield r.status_code, ra
                    yield r.read().decode("utf-8", "replace")[:200]
                    return
                yield 200, None
                yield from r.iter_lines()
        except httpx.HTTPError as e:
            yield 0, None
            yield f"network error: {type(e).__name__}"

    @staticmethod
    def _delta(line):
        line = line.strip()
        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
            return ""
        try:
            return json.loads(line[5:])["choices"][0]["delta"].get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return ""

    # --- public --------------------------------------------------------
    def chat(self, messages, model="auto", temperature=0.4, max_tokens=1024):
        cands = self.candidates(model)
        if not cands:
            raise LLMError(
                "No provider is enabled. Set at least one free API key "
                "(see .env.example), e.g. GROQ_API_KEY or GEMINI_API_KEY."
            )
        errors = []
        for p, m in cands:
            if self._cooling(p.name, m):
                errors.append(f"{p.name}:{m} cooling down")
                continue
            try:
                text = self._complete(p, m, messages, temperature, max_tokens)
            except ProviderError as e:
                self._penalize(p.name, m, e)
                errors.append(f"{p.name}:{m} -> {e}")
                continue
            if text.strip():
                return {"text": text, "provider": p.name, "model": m}
            errors.append(f"{p.name}:{m} -> empty reply")
        raise LLMError("All providers failed: " + "; ".join(errors[-6:]))

    def chat_stream(self, messages, model="auto", temperature=0.4, max_tokens=1024):
        """Yield {"delta": text} pieces, then {"done": True, provider, model}. Falls back to the next
        provider only before the first token; a stream that breaks midway raises LLMError."""
        cands = self.candidates(model)
        if not cands:
            raise LLMError("No provider is enabled. Set at least one free API key (see .env.example).")
        errors = []
        for p, m in cands:
            if self._cooling(p.name, m):
                errors.append(f"{p.name}:{m} cooling down")
                continue
            gen = self._open_stream(*self._request(p, m, messages, temperature, max_tokens, stream=True))
            status, retry_after = next(gen)
            if status != 200:
                err = ProviderError(status, next(gen, ""), retry_after)
                self._penalize(p.name, m, err)
                errors.append(f"{p.name}:{m} -> {err}")
                continue
            emitted = False
            try:
                for line in gen:
                    d = self._delta(line)
                    if d:
                        emitted = True
                        yield {"delta": d}
            except Exception:
                if emitted:
                    raise LLMError(f"stream from {p.name} broke midway")
                self._penalize(p.name, m, ProviderError(502, "stream failed"))
                errors.append(f"{p.name}:{m} -> stream failed")
                continue
            if emitted:
                yield {"done": True, "provider": p.name, "model": m}
                return
            errors.append(f"{p.name}:{m} -> empty reply")
        raise LLMError("All providers failed: " + "; ".join(errors[-6:]))

    def check(self):
        """Send one tiny request to every enabled provider and report which really work (run after deploy)."""
        from concurrent.futures import ThreadPoolExecutor

        def one(p):
            models = p.active_models()
            if not models:
                return {"provider": p.name, "ok": False, "error": "no model configured"}
            start = time.time()
            try:
                self._complete(p, models[0], [{"role": "user", "content": "Say OK"}], 0, 8)
            except ProviderError as e:
                return {"provider": p.name, "model": models[0], "ok": False, "error": str(e)[:160]}
            return {"provider": p.name, "model": models[0], "ok": True, "ms": int((time.time() - start) * 1000)}
        enabled = sorted((p for p in self.providers.values() if p.enabled()), key=lambda p: p.priority)
        with ThreadPoolExecutor(max_workers=8) as pool:
            return list(pool.map(one, enabled))

