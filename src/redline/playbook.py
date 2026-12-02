from __future__ import annotations

import hashlib
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).with_name("playbook.yaml")
STRICTNESS = ("lenient", "standard", "strict")


class Playbook:
    def __init__(self, data: dict):
        self.data = data
        self.rules: dict[str, dict] = {r["id"]: r for r in data["rules"]}

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Playbook":
        return cls(yaml.safe_load(Path(path or DEFAULT_PATH).read_text()))

    @property
    def digest(self) -> str:
        return hashlib.sha256(yaml.safe_dump(self.data, sort_keys=True).encode()).hexdigest()[:12]

    def to_prompt(self, strictness: str) -> str:
        lines = [f"Playbook: {self.data['name']} (strictness: {strictness})"]
        for r in self.data["rules"]:
            lines.append(f"- {r['id']} [{r['severity']}] {r['name']}: {r['guidance']} Safer text: {r['safer']}")
        lines.append(STRICTNESS_HELP[strictness])
        return "\n".join(lines)


STRICTNESS_HELP = {
    "lenient": "Strictness lenient: report only clear violations; downgrade medium rules to low.",
    "standard": "Strictness standard: use each rule's stated severity.",
    "strict": "Strictness strict: upgrade medium rules to high.",
}


def adjust_risk(severity: str, strictness: str) -> str:
    if strictness == "strict" and severity == "medium":
        return "high"
    if strictness == "lenient" and severity == "medium":
        return "low"
    return severity
