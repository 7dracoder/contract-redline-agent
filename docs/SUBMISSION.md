# Submission: Contract Redline Agent

## What I built and the problem it solves
Contract Redline Agent reviews a pasted or uploaded contract against a company playbook (liability, auto-renewal, IP assignment, termination, governing law, data protection). It returns per-clause risk cards, safer rewrites, an overall score and a downloadable redline. The problem: LLM contract review is hard to trust because models invent quotes and overstate risk. Here a Skeptic runs code checks first (every quote must appear verbatim, every clause covered, high risk must cite a real rule, rewrites must differ) and sends failures back to the Analyst, at most twice, then ships with low confidence and the reasons.

## How I built it
Python with Strands Agents and Pydantic structured output. On Amazon Bedrock: Claude Haiku 4.5 reads and splits clauses, Claude Sonnet 4.5 analyses and acts as the LLM half of the Skeptic. Bedrock Guardrails (ApplyGuardrail) mask names, emails and phones before any agent sees the text. DynamoDB caches results for 24h. The UI is a single HTML page served by a Lambda function URL (arm64, Python 3.13), gated by a shared access key, deployed with CDK. A mock provider keeps tests and evals runnable offline. 28 unit tests and 4 sample-contract evals pass with the mock. Live Bedrock runs are pending credentials, and the README says so.

## One thing I learned / what's next
Putting the checks in plain code makes the agent loop testable: I could prove the reject loop and the two-rewrite cap without any model. Next: run live evals, publish real numbers, and add playbook upload and real login.
