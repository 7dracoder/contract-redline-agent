"""AWS Lambda entry point for a function URL (payload format 2.0)."""
import base64

from app.core import handle


def handler(event, context):
    http = event["requestContext"]["http"]
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode()
    return handle(http["method"], event.get("rawPath", "/"), event.get("headers") or {}, body, require_key=True)
