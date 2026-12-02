"""PII masking before any agent sees the contract."""
from __future__ import annotations

import re

import boto3

_PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+?\d{1,2}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{4}\b")),
    ("NAME", re.compile(r"\b(?:Mr|Ms|Mrs|Dr)\.\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?|(?<=By: )[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+|(?<=Name: )[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+")),
]


class LocalMasker:
    """Offline regex masker. shortcut: catches emails, phones, SSNs and titled/signature names only; use Bedrock Guardrails for real name detection."""

    name = "local-regex"

    def mask(self, text: str) -> tuple[str, dict]:
        counts: dict[str, int] = {}
        for label, rx in _PATTERNS:
            text, n = rx.subn(f"{{{label}}}", text)
            if n:
                counts[label] = n
        return text, counts


class BedrockGuardrailMasker:
    """Calls bedrock-runtime ApplyGuardrail (ANONYMIZE for NAME/EMAIL/PHONE) in <=20k char chunks."""

    name = "bedrock-guardrail"

    def __init__(self, guardrail_id: str, version: str = "DRAFT", region: str | None = None, client=None):
        self.gid, self.version = guardrail_id, version
        self.client = client or boto3.client("bedrock-runtime", region_name=region)

    def mask(self, text: str) -> tuple[str, dict]:
        out, counts = [], {"chunks": 0}
        for chunk in _chunks(text):
            r = self.client.apply_guardrail(
                guardrailIdentifier=self.gid, guardrailVersion=self.version, source="INPUT",
                content=[{"text": {"text": chunk}}],
            )
            outs = r.get("outputs") or []
            out.append(outs[0]["text"] if outs else chunk)
            counts["chunks"] += 1
        return "".join(out), counts


def _chunks(text: str, size: int = 20000):
    i = 0
    while i < len(text):
        j = min(len(text), i + size)
        if j < len(text):
            k = text.rfind("\n", i, j)
            j = k + 1 if k > i else j
        yield text[i:j]
        i = j
