from __future__ import annotations

"""Names an item crop with a vision model (Claude API). Optional: only used when ANTHROPIC_API_KEY is set.

Only the small crop of the item is sent, never a room photo. No new dependency (urllib).
"""
import base64
import json
import urllib.request

LABELS = ["bag", "bottle", "laptop", "cup", "phone", "book", "umbrella", "jacket", "pen", "keys", "wallet", "glasses"]
MODEL = "claude-haiku-5-5"


def name_crop(jpeg: bytes, api_key: str, base_url: str = "https://api.anthropic.com", model: str = MODEL,
              timeout: float = 15.0) -> str | None:
    """One word from LABELS, or None (other, unclear, or the API failed)."""
    body = {"model": model, "max_tokens": 8, "messages": [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                     "data": base64.b64encode(jpeg).decode()}},
        {"type": "text", "text": "This is a photo of one item left behind in a room. Which is it? Answer with exactly "
                                 "one word from: " + ", ".join(LABELS) + ", other."}]}]}
    req = urllib.request.Request(base_url.rstrip("/") + "/v1/messages", json.dumps(body).encode(), {
        "x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = json.loads(r.read())["content"][0]["text"].lower()
    except Exception:
        return None
    words = [w.strip(".,!") for w in text.split()]
    return next((w for w in reversed(words) if w in LABELS), None)
