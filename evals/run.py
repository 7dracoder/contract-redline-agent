"""Deterministic evaluator. `uv run python -m evals.run [--provider mock|bedrock] [--strictness standard]`.

Scores recall (must_find rules flagged at medium/high), false positives (must_not_find rules flagged),
and structural integrity (no unresolved Skeptic issues, every flagged quote verbatim in the masked contract).
Exits non-zero on any miss, so it can gate CI.
"""
import argparse
import sys
from pathlib import Path

import yaml

from redline.checks import contains
from redline.guard import LocalMasker
from redline.pipeline import analyze_contract
from redline.providers import get_provider

ROOT = Path(__file__).resolve().parent.parent


def evaluate(provider, strictness="standard") -> dict:
    expected = yaml.safe_load((ROOT / "evals" / "expected.yaml").read_text())
    rows, ok_all = [], True
    for name, exp in expected.items():
        text = (ROOT / "samples" / name).read_text()
        r = analyze_contract(text, provider, strictness=strictness, masker=LocalMasker())
        masked, _ = LocalMasker().mask(text)
        flagged = {c["rule_id"] for c in r["clauses"] if c["risk"] in ("medium", "high") and c["rule_id"]}
        missed = sorted(set(exp["must_find"]) - flagged)
        false_pos = sorted(flagged & set(exp["must_not_find"]))
        bad_quotes = [c["clause_id"] for c in r["clauses"] if c["risk"] != "low" and not contains(masked, c["quote"])]
        ok = not missed and not false_pos and not bad_quotes and not r["unresolved"]
        ok_all &= ok
        rows.append({"sample": name, "found": f"{len(set(exp['must_find']) & flagged)}/{len(exp['must_find'])}",
                     "false_pos": false_pos, "missed": missed, "bad_quotes": bad_quotes,
                     "unresolved": len(r["unresolved"]), "score": r["score"], "confidence": r["confidence"],
                     "pass": ok})
    return {"rows": rows, "pass": ok_all}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="mock", choices=["mock", "bedrock"])
    ap.add_argument("--strictness", default="standard", choices=["lenient", "standard", "strict"])
    a = ap.parse_args()
    res = evaluate(get_provider(a.provider), a.strictness)
    print(f"provider={a.provider} strictness={a.strictness}")
    print("| sample | rules found | false pos | missed | bad quotes | unresolved | score | confidence | pass |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in res["rows"]:
        print(f"| {r['sample']} | {r['found']} | {r['false_pos'] or '-'} | {r['missed'] or '-'} | {r['bad_quotes'] or '-'} "
              f"| {r['unresolved']} | {r['score']} | {r['confidence']} | {'PASS' if r['pass'] else 'FAIL'} |")
    n = sum(r["pass"] for r in res["rows"])
    print(f"\n{n}/{len(res['rows'])} samples passed")
    sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()
