import time
import httpx
from app.config import settings


def get_provider_chain() -> list[dict]:
    chain = [
        {
            "id": "local-ollama",
            "name": f"Ollama Local ({settings.ollama_model})",
            "base_url": settings.ollama_base_url.rstrip("/"),
            "model": settings.ollama_model,
            "api_key": "ollama",
            "requires_key": False,
        }
    ]
    for idx, item in enumerate(settings.get_custom_providers()):
        chain.append({
            "id": item.get("id", f"custom-{idx+1}"),
            "name": item.get("name", f"Custom Provider {idx+1}"),
            "base_url": item.get("base_url", "").rstrip("/"),
            "model": item.get("model", "gpt-4o-mini"),
            "api_key": item.get("api_key", "no-key"),
            "requires_key": bool(item.get("api_key")),
        })
    return chain


async def test_all_providers() -> list[dict]:
    results = []
    async with httpx.AsyncClient(timeout=4.0) as client:
        for p in get_provider_chain():
            start = time.perf_counter()
            if not p["base_url"]:
                results.append({"id": p["id"], "name": p["name"], "status": "OFFLINE", "latency_ms": 0, "detail": "No URL configured"})
                continue
            try:
                resp = await client.get(
                    f"{p['base_url']}/models",
                    headers={"Authorization": f"Bearer {p['api_key']}"},
                )
                ms = round((time.perf_counter() - start) * 1000)
                if resp.status_code < 400:
                    results.append({"id": p["id"], "name": p["name"], "status": "ONLINE", "latency_ms": ms, "detail": f"HTTP {resp.status_code}"})
                else:
                    results.append({"id": p["id"], "name": p["name"], "status": "ERROR", "latency_ms": ms, "detail": f"HTTP {resp.status_code}"})
            except Exception as exc:
                ms = round((time.perf_counter() - start) * 1000)
                results.append({"id": p["id"], "name": p["name"], "status": "UNREACHABLE", "latency_ms": ms, "detail": type(exc).__name__})
    return results


async def generate_completion(messages: list[dict], agent_name: str, skill_name: str = "") -> tuple[str, str]:
    async with httpx.AsyncClient(timeout=30.0) as client:
        for p in get_provider_chain():
            if not p["base_url"]:
                continue
            try:
                resp = await client.post(
                    f"{p['base_url']}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {p['api_key']}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": p["model"],
                        "messages": messages,
                        "temperature": 0.6,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["choices"][0]["message"]["content"].strip()
                    if text:
                        return text, p["name"]
            except Exception:
                continue

    user_last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    skill_note = f" | সক্রিয় স্কিল: `{skill_name}`" if skill_name else ""
    snippet = user_last[:160]
    fallback_reply = (
        f"[{agent_name} — Zero-Key Offline Mode]{skill_note}\n"
        f"বার্তা: '{snippet}'\n\n"
        f"বর্তমানে লোকাল Ollama ({settings.ollama_base_url}) বা কোনো CUSTOM_PROVIDERS সার্ভার চালু নেই, তাই বিল্ট-ইন অফলাইন মোড সক্রিয় আছে। "
        f"পিসিতে `ollama run {settings.ollama_model}` চালু করলে বা CUSTOM_PROVIDERS দিলে সরাসরি AI মডেল থেকে উত্তর আসবে।"
    )
    return fallback_reply, "Zero-Key Offline Fallback"
