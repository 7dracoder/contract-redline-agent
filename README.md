# Contract Redline Agent

**Paste a contract, get per-clause risk cards and safer rewrites against your company playbook. A Skeptic that runs code checks first rejects any finding whose quote isn't really in the contract.**

Built for the AWS re:Invent hackathon *Prompt and Circumstance* (Amazon Bedrock, Strands Agents).

![results](docs/screenshots/03-risk-cards.png)

## Status: read this first

| Part | Status |
|---|---|
| Pipeline, Skeptic checks, reject loop, cache logic, PII masking (regex), HTTP handler, UI, evals, CDK synth | **Verified offline** (mock provider, fakes, `cdk synth`) |
| Real Claude models through Strands + Bedrock | **Written, NOT yet run live.** No AWS credentials were available when this was built |
| Bedrock Guardrails `ApplyGuardrail`, DynamoDB cache, deployed Lambda | **Written, tested only against fakes. Not deployed.** |

The mock provider is rule-based and reads the same regexes as the playbook. Its eval scores prove the pipeline and the evaluator work. They say nothing about how well Claude analyses contracts. Run the live commands below to get that number.

## Problem

Legal review of vendor paper is slow, and "ask an LLM" is risky: models invent quotes and overstate risk. Reviewers need findings they can trust, or at least see are unproven.

## How it works

```mermaid
flowchart LR
  U[Contract text/PDF] --> G[Guardrail: mask names, emails, phones]
  G --> R[Reader - Haiku 4.5 - clauses + exact quotes]
  R --> A[Analyst - Sonnet 4.5 - score vs playbook, rewrite]
  A --> D{Skeptic: code checks}
  D -- fail --> A
  D -- pass --> S{Skeptic: LLM overclaim review}
  S -- objections --> A
  S -- ok --> O[Result + redline]
  D -. 2 rewrites used .-> L[Ship with confidence = low + unresolved reasons]
  C[(DynamoDB cache, TTL 24h)] <--> O
```

1. **Mask**: PII is masked before any agent sees text (Bedrock Guardrails in AWS, regex locally).
2. **Reader** splits the contract into clauses with ids. Code checks each clause text exists in the contract, otherwise a deterministic paragraph splitter takes over.
3. **Analyst** gives each clause a finding: risk, playbook rule id, issue, exact quote, rewrite.
4. **Skeptic, part 1 (code)**: every quote is in the contract (whitespace-insensitive) and inside its clause; every clause has a finding; high risk cites a real playbook rule; medium/high has a rewrite that differs from the original.
5. **Skeptic, part 2 (model)**: only if code passes, a model looks for overclaiming.
6. **Reject loop**: failures go back to the Analyst with reasons. Max 2 rewrites. If still failing, the result ships with `confidence: low` and the unresolved reasons, and flagged findings are left out of the redline.
7. **Cache** by SHA-256 of contract + strictness + playbook digest + provider, TTL 24h.

Orchestration is a plain Python loop, not Strands `GraphBuilder`. The loop, the 2-rewrite cap and the "ship low confidence" exit are easy to unit-test that way. Strands is used for the model calls and Pydantic structured output (`Agent(..., structured_output_model=...)`).

## Features

- Editable YAML playbook (`src/redline/playbook.yaml`): unlimited liability, auto-renewal, IP assignment, termination, governing law, data protection.
- Strictness: lenient (medium rules become low), standard, strict (medium rules become high).
- Contract health score (100 minus 25 per high, 10 per medium), per-clause cards, Skeptic flags, downloadable redline (`~~old~~ **new**`).
- `.txt` and `.pdf` input. Provider interface with Bedrock and mock implementations.

## Stack

| Piece | Tech |
|---|---|
| Agents | Strands Agents, Pydantic structured output |
| Models | Claude Haiku 4.5 (Reader), Claude Sonnet 4.5 (Analyst, Skeptic) on Bedrock |
| PII | Bedrock Guardrails `ApplyGuardrail` (NAME, EMAIL, PHONE: ANONYMIZE) |
| Cache | DynamoDB on-demand, TTL attribute `expires_at` |
| Hosting | Lambda arm64 Python 3.13, function URL, one HTML page |
| IaC | AWS CDK (Python) in `infra/` |

## Quick start (offline, mock provider)

```bash
uv sync
uv run pytest                                   # 28 tests
uv run python -m evals.run                      # eval table
uv run python -m cli samples/saas_vendor_risky.txt --redline-out out.md
uv run python -m app.local                      # UI at http://127.0.0.1:8765 (loopback only)
```

## Run live on Bedrock

Needs credentials and model access for the two Claude models in your region.

```bash
AWS_PROFILE=<p> AWS_REGION=us-east-1 uv run python -m cli samples/saas_vendor_risky.txt --provider bedrock
AWS_PROFILE=<p> uv run python -m evals.run --provider bedrock
AWS_PROFILE=<p> PROVIDER=bedrock uv run python -m app.local
# with a deployed guardrail:  GUARDRAIL_ID=<id> GUARDRAIL_VERSION=1 ...
```

Override models with `FAST_MODEL_ID` and `STRONG_MODEL_ID`.

## Deploy

```bash
./scripts/build_lambda.sh                       # arm64 wheels into build/lambda, no Docker
cd infra && ACCESS_KEY=$(openssl rand -hex 24) npx aws-cdk deploy
```

The stack prints the function URL. Open it, enter the access key, analyze. The key is also visible in the Lambda environment.

**Cost and teardown:** idle cost is about zero (Lambda, on-demand DynamoDB and the guardrail bill per use). Each analysis costs Bedrock tokens for one Haiku call and 1 to 3 Sonnet passes. To remove the stack, run the CDK `destroy` command for `ContractRedlineAgent` from `infra/`. The table is set to be deleted with the stack.

## Evals

`evals/expected.yaml` lists, per sample in `samples/`, the rules that must be flagged and those that must not. The evaluator also fails on non-verbatim quotes or unresolved Skeptic issues.

| Run | Result |
|---|---|
| mock, standard | 4/4 samples pass (rules found 4/4, 3/3, 0/0, 3/3; 0 false positives) |
| mock, strict | 4/4 pass |
| mock, lenient | 1/4 pass. Expected: lenient downgrades medium rules to low, so they are not flagged |
| bedrock | **not run yet** |

## Security notes

- The function URL is public. The API requires header `x-access-key`, compared in constant time. With no `ACCESS_KEY` set the Lambda refuses requests (fails closed). A shared key is not user auth; rotate it, or put Cognito/WAF in front for real use.
- PII masking: the Guardrail does real name detection. The offline regex masker only catches emails, phones, SSNs, and names after Mr./Ms./Dr./"By:"/"Name:".
- Contract text is treated as data in prompts, but prompt injection is not eliminated. The code checks limit what an injected instruction can pass off as a finding.
- IAM is scoped to the two models and the one guardrail. Errors return a generic message; details go to logs.
- The page renders model output with `textContent`, never `innerHTML`.

## Limits

- Not legal advice. Playbook rules are examples.
- The redline is built from the masked text, so names show as `{NAME}`.
- The mock splits clauses by blank line. Contracts over 60k characters are refused.
- Strands `GraphBuilder` is not used (see above). Model output quality is unmeasured until the live run.
- The 74 MB Lambda bundle was built but not executed on Lambda.

## What's next

Run and publish live eval numbers, playbook upload, Cognito login, unmasking names in the redline, DOCX output.

## License

MIT
