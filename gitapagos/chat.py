"""Opt-in chat completions for the named-skill and verifier adapters."""

import json
import os
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


def settings():
    model = os.getenv("GITAPAGOS_MODEL", "")
    url = os.getenv("GITAPAGOS_BASE_URL", "").rstrip("/")
    if not model or not url:
        raise ValueError(
            "Set GITAPAGOS_MODEL and GITAPAGOS_BASE_URL first. See docs/skills.md."
        )
    address = urlsplit(url)
    if address.scheme != "https" and not (
        address.scheme == "http"
        and address.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        raise ValueError("Use HTTPS or a local loopback endpoint.")
    return model, url


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def chat(messages, model):
    payload = json.dumps({"model": model, "messages": messages}).encode()
    headers = {"Content-Type": "application/json"}
    if key := os.getenv("GITAPAGOS_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    req = Request(settings()[1] + "/chat/completions", payload, headers)
    with build_opener(NoRedirect()).open(req, timeout=90) as response:
        result = json.load(response)
    try:
        return result["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, AttributeError, TypeError) as exc:
        raise ValueError(
            "Expected a chat completions response with text content."
        ) from exc
