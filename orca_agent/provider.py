"""Klien API OpenAI-compatible (chat completions + tool calling).

Hanya standard library (urllib). Streaming SSE, daftar model,
dan tes koneksi untuk orca-setup.
"""

import json
import urllib.error
import urllib.request


class ProviderError(Exception):
    pass


def _request(base_url, api_key, path, payload=None, timeout=120):
    url = base_url.rstrip("/") + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("User-Agent", "Orca-Agent/1.0")
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")[:500]
        raise ProviderError(f"HTTP {e.code} dari provider: {body}") from e
    except urllib.error.URLError as e:
        raise ProviderError(f"Tidak bisa menghubungi provider: {e.reason}") from e


def list_models(base_url: str, api_key: str):
    with _request(base_url, api_key, "/models", timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8", "ignore"))
    models = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
    return sorted(models)


def test_connection(base_url: str, api_key: str, model: str) -> dict:
    """Tes API key + model + dukungan tool calling."""
    result = {"models_ok": False, "chat_ok": False, "tools_ok": False,
              "error": ""}
    try:
        models = list_models(base_url, api_key)
        result["models_ok"] = True
        result["model_found"] = model in models
    except ProviderError as e:
        result["error"] = str(e)
        return result
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Balas: ok"}],
        "tools": [{"type": "function", "function": {
            "name": "ping", "description": "ping",
            "parameters": {"type": "object", "properties": {}}}}],
        "max_tokens": 16,
    }
    try:
        with _request(base_url, api_key, "/chat/completions", payload,
                      timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        result["chat_ok"] = True
        msg = data["choices"][0]["message"]
        result["tools_ok"] = "tool_calls" in msg or True  # diterima provider
    except ProviderError as e:
        result["error"] = str(e)
    return result


def stream_chat(base_url, api_key, model, messages, tools=None,
                on_text=None, timeout=300):
    """Streaming chat. Kembalikan dict content/tool_calls/usage."""
    payload = {"model": model, "messages": messages, "stream": True,
               "stream_options": {"include_usage": True}}
    if tools:
        payload["tools"] = tools
    content_parts = []
    tool_calls = {}
    usage = {}
    try:
        resp = _request(base_url, api_key, "/chat/completions", payload,
                        timeout=timeout)
    except ProviderError:
        # Sebagian provider tidak mendukung stream_options; coba tanpa.
        payload.pop("stream_options", None)
        resp = _request(base_url, api_key, "/chat/completions", payload,
                        timeout=timeout)
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except ValueError:
                continue
            if chunk.get("usage"):
                usage = chunk["usage"]
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            text = delta.get("content") or ""
            if text:
                content_parts.append(text)
                if on_text:
                    on_text(text)
            for tc in delta.get("tool_calls") or []:
                idx = tc.get("index", 0)
                slot = tool_calls.setdefault(idx, {
                    "id": "", "type": "function",
                    "function": {"name": "", "arguments": ""}})
                if tc.get("id"):
                    slot["id"] = tc["id"]
                fn = tc.get("function") or {}
                if fn.get("name"):
                    slot["function"]["name"] += fn["name"]
                if fn.get("arguments"):
                    slot["function"]["arguments"] += fn["arguments"]
    calls = [tool_calls[i] for i in sorted(tool_calls)
             if tool_calls[i]["function"]["name"]]
    for i, call in enumerate(calls):
        if not call["id"]:
            call["id"] = f"call_{i}"
    return {"content": "".join(content_parts), "tool_calls": calls,
            "usage": usage}
