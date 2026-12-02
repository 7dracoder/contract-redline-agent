import json
import time

import pytest

from redline.cache import DynamoCache, MemoryCache, cache_key
from redline.checks import check_clauses, check_findings
from redline.guard import BedrockGuardrailMasker, LocalMasker
from redline.models import AnalystOut, Clause, Finding, ReaderOut, SkepticOut
from redline.pipeline import MAX_REWRITES, analyze_contract
from redline.playbook import Playbook
from redline.providers import BedrockProvider, MockProvider, get_provider

PB = Playbook.load()
TEXT = (
    "1. Liability. Provider's liability is unlimited for all claims.\n\n"
    "2. Payment. Customer shall pay invoices within thirty (30) days of receipt.\n\n"
    "3. Law. This Agreement is governed by the laws of the State of Texas."
)


def codes(issues):
    return {i.code for i in issues}


# ---- deterministic checks
def test_quote_must_be_verbatim():
    cl = [Clause(id="C1", quote="1. Liability. Provider's liability is unlimited for all claims.")]
    f = Finding(clause_id="C1", risk="medium", rule_id="LIAB-01", issue="x", quote="made up text", rewrite="y")
    assert "QUOTE_NOT_VERBATIM" in codes(check_findings(TEXT, cl, [f], PB))


def test_quote_matching_ignores_whitespace_only():
    cl = [Clause(id="C1", quote="1. Liability. Provider's liability\nis unlimited for all claims.")]
    f = Finding(clause_id="C1", risk="low", issue="x", quote="liability is   unlimited")
    assert not check_findings("1. Liability. Provider's liability\nis unlimited for all claims.", cl, [f], PB)


def test_every_clause_must_be_covered():
    cl = [Clause(id="C1", quote="1. Liability."), Clause(id="C2", quote="2. Payment.")]
    f = Finding(clause_id="C1", risk="low", issue="x", quote="1. Liability.")
    assert [i.clause_id for i in check_findings("1. Liability. 2. Payment.", cl, [f], PB)] == ["C2"]


def test_high_risk_needs_known_rule():
    cl = [Clause(id="C1", quote="1. Liability.")]
    no_rule = Finding(clause_id="C1", risk="high", issue="x", quote="1. Liability.", rewrite="r")
    fake = Finding(clause_id="C1", risk="high", rule_id="NOPE-9", issue="x", quote="1. Liability.", rewrite="r")
    assert "HIGH_RISK_NO_RULE" in codes(check_findings("1. Liability.", cl, [no_rule], PB))
    assert "UNKNOWN_RULE" in codes(check_findings("1. Liability.", cl, [fake], PB))


def test_rewrite_must_differ_and_exist():
    cl = [Clause(id="C1", quote="1. Liability.")]
    same = Finding(clause_id="C1", risk="medium", rule_id="LAW-01", issue="x", quote="1. Liability.", rewrite="1.  Liability.")
    none = Finding(clause_id="C1", risk="medium", rule_id="LAW-01", issue="x", quote="1. Liability.")
    assert "REWRITE_IDENTICAL" in codes(check_findings("1. Liability.", cl, [same], PB))
    assert "REWRITE_MISSING" in codes(check_findings("1. Liability.", cl, [none], PB))


def test_quote_must_sit_in_its_clause():
    cl = [Clause(id="C1", quote="alpha clause text"), Clause(id="C2", quote="beta clause text")]
    f = [Finding(clause_id="C1", risk="low", issue="x", quote="beta clause text"),
         Finding(clause_id="C2", risk="low", issue="x", quote="beta clause text")]
    assert "QUOTE_OUTSIDE_CLAUSE" in codes(check_findings("alpha clause text beta clause text", cl, f, PB))


def test_clause_quotes_checked_against_contract():
    assert "CLAUSE_QUOTE_NOT_FOUND" in codes(check_clauses("abc", [Clause(id="C1", quote="zzz")]))


# ---- pipeline
def run(provider, text=TEXT, **kw):
    return analyze_contract(text, provider, masker=LocalMasker(), cache=MemoryCache(), **kw)


def test_clean_run_finds_rules_with_high_confidence():
    r = run(MockProvider())
    risks = {c["rule_id"]: c["risk"] for c in r["clauses"] if c["rule_id"]}
    assert risks == {"LIAB-01": "high", "LAW-01": "medium"}
    assert r["confidence"] == "high" and r["rewrites_used"] == 0 and not r["unresolved"]
    assert r["score"] == 100 - 25 - 10


def test_skeptic_rejects_then_analyst_recovers():
    p = MockProvider(flaky=True)
    r = run(p)
    assert p.calls == 2 and r["rewrites_used"] == 1
    assert r["confidence"] == "medium" and not r["unresolved"]


def test_rewrites_capped_and_ships_low_confidence():
    p = MockProvider(flaky=True, stubborn=True)
    r = run(p)
    assert p.calls == MAX_REWRITES + 1 == 3
    assert r["confidence"] == "low" and r["unresolved"]
    flagged = [c for c in r["clauses"] if c["skeptic_flags"]]
    assert flagged and "invented" not in r["redline_markdown"]  # bad finding never reaches the redline


def test_strictness_changes_risk():
    assert {c["risk"] for c in run(MockProvider(), strictness="strict")["clauses"]} >= {"high"}
    strict = [c for c in run(MockProvider(), strictness="strict")["clauses"] if c["rule_id"] == "LAW-01"][0]
    lenient = [c for c in run(MockProvider(), strictness="lenient")["clauses"] if c["rule_id"] == "LAW-01"][0]
    assert strict["risk"] == "high" and lenient["risk"] == "low" and lenient["rewrite"] is None


def test_redline_marks_original_and_replacement():
    r = run(MockProvider())
    assert "~~Provider's liability is unlimited for all claims.~~" in r["redline_markdown"]
    assert "**Each party's total aggregate liability" in r["redline_markdown"]


def test_pii_masked_before_provider_sees_text():
    seen = []

    class Spy(MockProvider):
        def read(self, text):
            seen.append(text)
            return super().read(text)

    t = "1. Notice. Email jane.doe@example.com or call 415-555-0142 about this agreement today."
    r = run(Spy(), text=t)
    assert "jane.doe" not in seen[0] and "415-555" not in seen[0] and "{EMAIL}" in seen[0]
    assert r["pii_masked"]["EMAIL"] == 1 and r["pii_masked"]["PHONE"] == 1


def test_bad_reader_falls_back_to_paragraphs():
    class BadReader(MockProvider):
        def read(self, text):
            return ReaderOut(clauses=[Clause(id="C1", quote="not in the contract")])

    r = run(BadReader())
    assert len(r["clauses"]) == 3 and any("paragraph splitter" in t for t in r["trace"])


def test_cache_hit_skips_models():
    cache, p = MemoryCache(), MockProvider()
    analyze_contract(TEXT, p, masker=LocalMasker(), cache=cache)
    n = p.calls
    r = analyze_contract(TEXT, p, masker=LocalMasker(), cache=cache)
    assert r["cached"] and p.calls == n


def test_cache_key_depends_on_settings():
    a = cache_key("t", "standard", "pb", "mock")
    assert a != cache_key("t", "strict", "pb", "mock") and a != cache_key("t", "standard", "pb2", "mock")


@pytest.mark.parametrize("text,msg", [("", "empty"), ("x" * 60_001, "longer")])
def test_input_validation(text, msg):
    with pytest.raises(ValueError, match=msg):
        run(MockProvider(), text=text)


def test_bad_strictness():
    with pytest.raises(ValueError):
        run(MockProvider(), strictness="nuclear")


# ---- AWS adapters against fakes (no network)
def test_guardrail_masker_uses_apply_guardrail_output():
    class Fake:
        def apply_guardrail(self, **kw):
            assert kw["source"] == "INPUT" and kw["guardrailIdentifier"] == "gid"
            return {"outputs": [{"text": kw["content"][0]["text"]["text"].replace("Jane", "{NAME}")}]}

    out, meta = BedrockGuardrailMasker("gid", client=Fake()).mask("Contact Jane today")
    assert out == "Contact {NAME} today" and meta["chunks"] == 1


def test_dynamo_cache_roundtrip_and_expiry():
    class Table:
        items = {}

        def put_item(self, Item): self.items[Item["pk"]] = Item
        def get_item(self, Key): return {"Item": self.items[Key["pk"]]} if Key["pk"] in self.items else {}

    class Res:
        def Table(self, n): return Table()

    c = DynamoCache("t", client=Res())
    c.put("k", {"a": 1})
    assert c.get("k") == {"a": 1} and c.table.items["k"]["expires_at"] > time.time()
    c.table.items["k"]["expires_at"] = int(time.time()) - 1
    assert c.get("k") is None


def test_bedrock_provider_wiring_without_network(monkeypatch):
    calls = []

    def fake(self, model_id, system, prompt, out_model):
        calls.append((model_id, out_model))
        return {ReaderOut: ReaderOut(clauses=[]), AnalystOut: AnalystOut(findings=[]), SkepticOut: SkepticOut()}[out_model]

    monkeypatch.setattr(BedrockProvider, "_call", fake)
    p = BedrockProvider(fast_model="fast", strong_model="strong")
    p.read("t"); p.analyze([], PB, "standard", []); p.review([], [], PB)
    assert [c[0] for c in calls] == ["fast", "strong", "strong"]


def test_get_provider():
    assert get_provider("mock").name == "mock"
    with pytest.raises(ValueError):
        get_provider("nope")


# ---- HTTP surface (Lambda handler)
@pytest.fixture
def lam(monkeypatch):
    from app import core
    monkeypatch.setenv("PROVIDER", "mock")
    core._deps.cache_clear()
    from app.handler import handler

    def call(method="POST", path="/api/analyze", headers=None, body=None):
        ev = {"requestContext": {"http": {"method": method}}, "rawPath": path, "headers": headers or {},
              "body": json.dumps(body) if body is not None else ""}
        return handler(ev, None)
    return call


def test_lambda_fails_closed_without_access_key(lam, monkeypatch):
    monkeypatch.delenv("ACCESS_KEY", raising=False)
    assert lam(body={"text": TEXT})["statusCode"] == 503


def test_lambda_rejects_wrong_key_and_accepts_right_key(lam, monkeypatch):
    monkeypatch.setenv("ACCESS_KEY", "s3cret")
    assert lam(headers={"x-access-key": "nope"}, body={"text": TEXT})["statusCode"] == 401
    assert lam(body={"text": TEXT})["statusCode"] == 401
    ok = lam(headers={"X-Access-Key": "s3cret"}, body={"text": TEXT})
    assert ok["statusCode"] == 200 and json.loads(ok["body"])["counts"]["high"] == 1


def test_lambda_bad_input_is_400_and_page_is_served(lam, monkeypatch):
    monkeypatch.setenv("ACCESS_KEY", "k")
    assert lam(headers={"x-access-key": "k"}, body={"text": ""})["statusCode"] == 400
    page = lam("GET", "/")
    assert page["statusCode"] == 200 and "Contract Redline Agent" in page["body"]
    assert lam("GET", "/nope")["statusCode"] == 404


def test_pdf_upload_path(lam, monkeypatch):
    import base64
    from pypdf import PdfWriter
    import io

    w = PdfWriter(); w.add_blank_page(200, 200)
    buf = io.BytesIO(); w.write(buf)
    monkeypatch.setenv("ACCESS_KEY", "k")
    r = lam(headers={"x-access-key": "k"}, body={"pdf_b64": base64.b64encode(buf.getvalue()).decode()})
    assert r["statusCode"] == 400  # a blank PDF has no text: clean 400, not a crash


# ---- evals gate
def test_evals_pass_with_mock():
    from evals.run import evaluate
    assert evaluate(MockProvider())["pass"]
