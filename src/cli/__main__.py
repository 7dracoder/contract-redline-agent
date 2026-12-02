"""uv run python -m cli samples/saas_vendor_risky.txt [--provider mock|bedrock] [--strictness standard]"""
import argparse
import json
import os
import sys
from pathlib import Path

from redline.guard import BedrockGuardrailMasker, LocalMasker
from redline.pipeline import analyze_contract
from redline.providers import get_provider

LABEL = {"high": "HIGH  ", "medium": "MEDIUM", "low": "low   "}


def main():
    ap = argparse.ArgumentParser(prog="cli")
    ap.add_argument("file")
    ap.add_argument("--provider", default=os.environ.get("PROVIDER", "mock"), choices=["mock", "bedrock"])
    ap.add_argument("--strictness", default="standard", choices=["lenient", "standard", "strict"])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--redline-out", help="write the redlined markdown here")
    a = ap.parse_args()
    p = Path(a.file)
    if p.suffix.lower() == ".pdf":
        from app.core import pdf_to_text

        text = pdf_to_text(p.read_bytes())
    else:
        text = p.read_text()
    gid = os.environ.get("GUARDRAIL_ID")
    masker = BedrockGuardrailMasker(gid, os.environ.get("GUARDRAIL_VERSION", "DRAFT")) if gid else LocalMasker()
    r = analyze_contract(text, get_provider(a.provider), strictness=a.strictness, masker=masker)
    if a.redline_out:
        Path(a.redline_out).write_text(r["redline_markdown"])
    if a.json:
        json.dump(r, sys.stdout, indent=2)
        return
    c = r["counts"]
    print(f"provider={r['provider']} masker={masker.name} score={r['score']}/100 confidence={r['confidence']} "
          f"high={c['high']} medium={c['medium']} low={c['low']} rewrites={r['rewrites_used']}")
    for k in r["clauses"]:
        if k["risk"] != "low":
            print(f"  [{LABEL[k['risk']]}] {k['clause_id']} {k['rule_id']}: {k['issue']}")
    for u in r["unresolved"]:
        print(f"  UNRESOLVED {u['clause_id']} {u['code']}: {u['message']}")


if __name__ == "__main__":
    main()
