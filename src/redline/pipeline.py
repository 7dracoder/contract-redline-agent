"""Reader -> Analyst <-> Skeptic loop. Orchestration is plain Python so rejection and the 2-rewrite cap are testable."""
from __future__ import annotations

from .cache import MemoryCache, cache_key
from .checks import check_clauses, check_findings
from .guard import LocalMasker
from .models import Clause, Finding, Issue
from .playbook import STRICTNESS, Playbook
from .providers import Provider, paragraph_clauses

MAX_REWRITES = 2
MAX_CHARS = 60_000
WEIGHT = {"high": 25, "medium": 10, "low": 0}


def analyze_contract(text: str, provider: Provider, playbook: Playbook | None = None, strictness: str = "standard",
                     masker=None, cache=None) -> dict:
    if strictness not in STRICTNESS:
        raise ValueError(f"strictness must be one of {STRICTNESS}")
    if not text.strip():
        raise ValueError("Contract text is empty")
    if len(text) > MAX_CHARS:
        raise ValueError(f"Contract is longer than {MAX_CHARS} characters")
    playbook = playbook or Playbook.load()
    masker = masker or LocalMasker()
    cache = cache if cache is not None else MemoryCache()

    key = cache_key(text, strictness, playbook.digest, provider.name + "+" + masker.name)
    hit = cache.get(key)
    if hit:
        hit["cached"] = True
        return hit

    masked, pii = masker.mask(text)  # agents only ever see `masked`
    trace: list[str] = []

    clauses = provider.read(masked).clauses
    bad = check_clauses(masked, clauses)
    if bad or not clauses:
        trace.append(f"Reader output failed {len(bad)} check(s); using deterministic paragraph splitter.")
        clauses = paragraph_clauses(masked)

    feedback: list[Issue] = []
    findings: list[Finding] = []
    issues: list[Issue] = []
    rewrites = 0
    for attempt in range(MAX_REWRITES + 1):
        findings = provider.analyze(clauses, playbook, strictness, feedback).findings
        issues = check_findings(masked, clauses, findings, playbook)  # deterministic first
        if not issues:
            issues = [Issue(clause_id=o.clause_id, code="SKEPTIC_OVERCLAIM", message=o.reason)
                      for o in provider.review(clauses, findings, playbook).objections]
        trace.append(f"Analyst pass {attempt + 1}: {len(issues)} Skeptic issue(s).")
        if not issues:
            break
        if attempt < MAX_REWRITES:
            rewrites += 1
            feedback = issues

    confidence = "low" if issues else ("high" if rewrites == 0 else "medium")
    flagged = {}
    for i in issues:
        flagged.setdefault(i.clause_id, []).append(f"{i.code}: {i.message}")

    cards = []
    by = {f.clause_id: f for f in findings}
    for c in clauses:
        f = by.get(c.id)
        cards.append({
            "clause_id": c.id, "heading": c.heading, "clause": c.quote,
            **(f.model_dump() if f else {"risk": "low", "rule_id": None, "issue": "No finding returned.", "quote": "", "rewrite": None}),
            "skeptic_flags": flagged.get(c.id, []),
        })
    counts = {r: sum(1 for k in cards if k["risk"] == r) for r in ("high", "medium", "low")}
    score = max(0, 100 - sum(WEIGHT[k["risk"]] for k in cards))

    result = {
        "provider": provider.name, "strictness": strictness, "playbook": playbook.data["name"],
        "score": score, "counts": counts, "confidence": confidence, "rewrites_used": rewrites,
        "unresolved": [i.model_dump() for i in issues], "pii_masked": pii, "trace": trace,
        "clauses": cards, "redline_markdown": redline(masked, cards), "cached": False,
    }
    cache.put(key, result)
    return result


def redline(text: str, cards: list[dict]) -> str:
    """Markdown redline: ~~old~~ **new** plus a risk note after the clause. Built from the MASKED text."""
    out = text
    for k in cards:
        if k["risk"] == "low" or not k.get("rewrite") or k["skeptic_flags"]:
            continue
        target = k["quote"] if k["quote"] and k["quote"] in out else None
        if target:
            out = out.replace(target, f"~~{target}~~ **{k['rewrite']}**", 1)
    return out
