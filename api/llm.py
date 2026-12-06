"""Optional local open-source LLM via Ollama. Everything works without it (returns None)."""
import json
import os
import urllib.request

HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
_alive = {"checked": False, "ok": False}


def available():
    if not _alive["checked"]:
        _alive["checked"] = True
        try:
            with urllib.request.urlopen(f"{HOST}/api/tags", timeout=1.5) as r:
                names = [m["name"] for m in json.load(r).get("models", [])]
            _alive["ok"] = any(n.split(":")[0] == MODEL.split(":")[0] for n in names)
        except Exception:
            _alive["ok"] = False
    return _alive["ok"]


def generate(prompt, as_json=False, timeout=60):
    if not available():
        return None
    body = {"model": MODEL, "prompt": prompt, "stream": False, "options": {"temperature": 0.3}}
    if as_json:
        body["format"] = "json"
    try:
        req = urllib.request.Request(f"{HOST}/api/generate", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)["response"].strip()
    except Exception:
        return None


def generate_json(prompt):
    out = generate(prompt, as_json=True)
    try:
        return json.loads(out) if out else None
    except ValueError:
        return None
