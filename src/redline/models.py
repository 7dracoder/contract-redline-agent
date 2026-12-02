from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Risk = Literal["low", "medium", "high"]


class Clause(BaseModel):
    id: str = Field(description="Stable id such as C1, C2")
    heading: str = Field(default="", description="Short title of the clause")
    quote: str = Field(description="The clause text copied EXACTLY from the contract")


class ReaderOut(BaseModel):
    clauses: list[Clause]


class Finding(BaseModel):
    clause_id: str
    risk: Risk
    rule_id: str | None = Field(default=None, description="Playbook rule id that justifies the risk")
    issue: str = Field(description="One or two sentences on why this is a problem (or why it is fine)")
    quote: str = Field(description="The risky sentence, copied EXACTLY from the clause")
    rewrite: str | None = Field(default=None, description="Safer replacement text for the quote; null if risk is low")


class AnalystOut(BaseModel):
    findings: list[Finding]


class Objection(BaseModel):
    clause_id: str
    reason: str


class SkepticOut(BaseModel):
    objections: list[Objection] = Field(default_factory=list, description="Findings that overclaim or are unsupported")


class Issue(BaseModel):
    clause_id: str
    code: str
    message: str
