"""Deterministic Skeptic checks. Plain code, no model: these cannot be talked out of a verdict."""
from __future__ import annotations

import re

from .models import Clause, Finding, Issue
from .playbook import Playbook


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def contains(haystack: str, needle: str) -> bool:
    return bool(needle.strip()) and norm(needle) in norm(haystack)


def check_clauses(text: str, clauses: list[Clause]) -> list[Issue]:
    issues = [Issue(clause_id=c.id, code="CLAUSE_QUOTE_NOT_FOUND", message="Clause text is not in the contract.")
              for c in clauses if not contains(text, c.quote)]
    ids = [c.id for c in clauses]
    issues += [Issue(clause_id=i, code="DUPLICATE_CLAUSE_ID", message="Clause id is used twice.")
               for i in set(ids) if ids.count(i) > 1]
    return issues


def check_findings(text: str, clauses: list[Clause], findings: list[Finding], playbook: Playbook) -> list[Issue]:
    by_id = {c.id: c for c in clauses}
    issues: list[Issue] = []
    seen = {f.clause_id for f in findings}
    for c in clauses:
        if c.id not in seen:
            issues.append(Issue(clause_id=c.id, code="CLAUSE_NOT_COVERED", message="No finding for this clause."))
    for f in findings:
        clause = by_id.get(f.clause_id)
        if clause is None:
            issues.append(Issue(clause_id=f.clause_id, code="UNKNOWN_CLAUSE", message="Finding points at a clause id that does not exist."))
            continue
        if not contains(text, f.quote):
            issues.append(Issue(clause_id=f.clause_id, code="QUOTE_NOT_VERBATIM", message="Quoted text does not appear in the contract."))
        elif not contains(clause.quote, f.quote):
            issues.append(Issue(clause_id=f.clause_id, code="QUOTE_OUTSIDE_CLAUSE", message="Quote is not inside the clause it is filed under."))
        if f.risk == "high" and f.rule_id not in playbook.rules:
            issues.append(Issue(clause_id=f.clause_id, code="HIGH_RISK_NO_RULE", message="High risk needs a cited playbook rule id."))
        if f.rule_id and f.rule_id not in playbook.rules:
            issues.append(Issue(clause_id=f.clause_id, code="UNKNOWN_RULE", message=f"Rule {f.rule_id} is not in the playbook."))
        if f.risk != "low":
            if not f.rewrite or not f.rewrite.strip():
                issues.append(Issue(clause_id=f.clause_id, code="REWRITE_MISSING", message="Medium/high risk needs a rewrite."))
            elif norm(f.rewrite) == norm(f.quote):
                issues.append(Issue(clause_id=f.clause_id, code="REWRITE_IDENTICAL", message="Rewrite is identical to the original."))
    return issues
