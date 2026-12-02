# Build Report

Repo: https://github.com/7dracoder/contract-redline-agent (public, branch master)

## Commands run and results
| Command | Result |
|---|---|
| `uv sync` | OK (Python 3.14 venv; Lambda targets 3.13) |
| `uv run pytest -q` | **28 passed, 0 failed** |
| `uv run python -m evals.run` (mock, standard) | **4/4 samples pass**; rules found 4/4, 3/3, 0/0, 3/3; 0 false positives, 0 bad quotes, 0 unresolved |
| `uv run python -m evals.run --strictness strict` | 4/4 pass |
| `uv run python -m evals.run --strictness lenient` | 1/4 pass (expected: lenient downgrades medium rules to low) |
| `./scripts/build_lambda.sh` | OK, 74 MB arm64/py3.13 bundle in build/lambda (not executed on Lambda) |
| `npx aws-cdk synth` (ACCESS_KEY placeholder) | OK: Lambda arm64 python3.13, DynamoDB w/ TTL, Guardrail + version, IAM role/policy, function URL |
| `scripts/screenshots.py` (local UI, headless Chrome) | 3 screenshots in docs/screenshots/ |
| `aws sts get-caller-identity` | NoCredentials |

## Verified offline
Skeptic code checks, reject loop and 2-rewrite cap, low-confidence exit, strictness, PII masking before the provider, cache hit/key, Lambda handler auth (fail closed, 401, 200, 400), PDF path (blank PDF gives 400), local UI end to end, CDK synth. Bedrock provider wiring, ApplyGuardrail and DynamoDB cache are tested against fakes only.

## Needs live AWS (not done)
- Real Haiku 4.5 / Sonnet 4.5 calls through Strands (`structured_output_model`), including model ids `us.anthropic.claude-haiku-4-5-20251001-v1:0` and `us.anthropic.claude-sonnet-4-5-20250929-v1:0` and model access.
- Real Guardrail ANONYMIZE output, DynamoDB read/write, deployed Lambda (bundle import on arm64), IAM sufficiency.
- Live eval numbers. Commands are in the README ("Run live on Bedrock").

## Deviations
- Orchestration is a plain Python loop, not Strands `GraphBuilder` (testability of the reject loop). Strands is used for model calls and structured output.
- Mock eval scores are not a quality measure for Claude; the mock uses the same regexes as the playbook.
- One mock bug found by evals and fixed: "with no reminder" wrongly counted as a reminder (RENEW-01).

Not checked: screenshot 02/03 after the CSS fix were regenerated but not re-viewed; CDK deploy never run.
