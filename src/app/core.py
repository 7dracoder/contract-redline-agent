"""Transport-independent request handling shared by Lambda and the local server."""
from __future__ import annotations

import base64
import hmac
import io
import json
import os
from functools import lru_cache
from pathlib import Path

from redline.cache import DynamoCache, MemoryCache
from redline.guard import BedrockGuardrailMasker, LocalMasker
from redline.pipeline import analyze_contract
from redline.providers import get_provider

INDEX = Path(__file__).with_name("index.html")
MAX_BODY = 5_000_000


@lru_cache(maxsize=1)
def _deps():
    provider = get_provider()
    gid = os.environ.get("GUARDRAIL_ID")
    masker = BedrockGuardrailMasker(gid, os.environ.get("GUARDRAIL_VERSION", "DRAFT")) if gid else LocalMasker()
    table = os.environ.get("CACHE_TABLE")
    return provider, masker, DynamoCache(table) if table else MemoryCache()


def pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader

    return "\n\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)


def _resp(status: int, body, ctype="application/json"):
    payload = body if isinstance(body, str) else json.dumps(body)
    return {
        "statusCode": status,
        "headers": {"content-type": ctype, "cache-control": "no-store", "x-content-type-options": "nosniff"},
        "body": payload,
    }


def handle(method: str, path: str, headers: dict, body: str, require_key: bool) -> dict:
    headers = {k.lower(): v for k, v in headers.items()}
    if method == "GET" and path == "/":
        return _resp(200, INDEX.read_text(), "text/html; charset=utf-8")
    if method == "GET" and path == "/health":
        return _resp(200, {"ok": True, "provider": os.environ.get("PROVIDER", "mock"),
                           "needs_key": bool(os.environ.get("ACCESS_KEY"))})
    if not (method == "POST" and path == "/api/analyze"):
        return _resp(404, {"error": "not found"})

    expected = os.environ.get("ACCESS_KEY", "")
    if require_key and not expected:
        return _resp(503, {"error": "server has no ACCESS_KEY configured"})  # fail closed
    if expected and not hmac.compare_digest(headers.get("x-access-key", ""), expected):
        return _resp(401, {"error": "missing or wrong access key"})
    if len(body or "") > MAX_BODY:
        return _resp(413, {"error": "request too large"})
    try:
        req = json.loads(body or "{}")
        text = req.get("text") or ""
        if req.get("pdf_b64"):
            text = pdf_to_text(base64.b64decode(req["pdf_b64"], validate=True))
        provider, masker, cache = _deps()
        return _resp(200, analyze_contract(text, provider, strictness=req.get("strictness", "standard"),
                                           masker=masker, cache=cache))
    except ValueError as e:  # bad input from the caller
        return _resp(400, {"error": str(e)})
    except Exception as e:  # model/AWS failure: do not leak internals
        print(f"analyze failed: {type(e).__name__}: {e}")
        return _resp(502, {"error": "analysis failed; see server logs"})
