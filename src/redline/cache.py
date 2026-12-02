from __future__ import annotations

import hashlib
import json
import time

TTL_SECONDS = 24 * 3600


def cache_key(text: str, strictness: str, playbook_digest: str, provider: str) -> str:
    raw = "|".join([hashlib.sha256(text.encode()).hexdigest(), strictness, playbook_digest, provider])
    return hashlib.sha256(raw.encode()).hexdigest()


class MemoryCache:
    def __init__(self):
        self.d: dict[str, tuple[float, str]] = {}

    def get(self, key: str):
        hit = self.d.get(key)
        if hit and hit[0] > time.time():
            return json.loads(hit[1])
        return None

    def put(self, key: str, value: dict):
        self.d[key] = (time.time() + TTL_SECONDS, json.dumps(value))


class DynamoCache:
    """Table: partition key `pk` (S), TTL attribute `expires_at` (N, epoch seconds)."""

    def __init__(self, table_name: str, client=None):
        import boto3
        self.table = (client or boto3.resource("dynamodb")).Table(table_name)

    def get(self, key: str):
        item = self.table.get_item(Key={"pk": key}).get("Item")
        # DynamoDB TTL deletion can lag by hours, so check expiry ourselves.
        if item and int(item["expires_at"]) > time.time():
            return json.loads(item["result"])
        return None

    def put(self, key: str, value: dict):
        self.table.put_item(Item={"pk": key, "result": json.dumps(value), "expires_at": int(time.time()) + TTL_SECONDS})
