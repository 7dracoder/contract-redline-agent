# Draft report

## Part 1: clean-clone check (offline mock provider; no AWS used)
Fresh `git clone --filter=blob:none` of https://github.com/7dracoder/contract-redline-agent, then:

| Command | Result |
|---|---|
| `uv sync` | PASS |
| `uv run pytest` | PASS, 28 passed |
| `uv run python -m evals.run` | PASS, 4/4 samples (score 30/40/100/30, confidence high) |
| `uv run python -m cli samples/saas_vendor_risky.txt --redline-out out.md` | PASS, score 30, 2 high / 2 medium, wrote 1614-byte redline |
| `uv run python -m app.local` (127.0.0.1:8765) | PASS, `/health` = provider mock |
| `POST /api/analyze` with saas_vendor_risky.txt | PASS, 200, score 30, redline_markdown returned |
| UI flow in headless Chrome (`scripts/screenshots.py`) | PASS, results and download button render |

README commands were all correct; no README change needed.

## Bugs / changes
- No functional bug found.
- UI had no visible mock marker. Added an "Offline demo mode" banner, shown when `/health` reports provider `mock` (`src/app/index.html`).
- Regenerated all 3 screenshots. I viewed 02 and 03: both show the banner and correct cards. 01-empty comes from the same script and page.

## PR
- https://github.com/7dracoder/contract-redline-agent/pull/1 : banner, screenshots, BUILD_REPORT.md (build-report branch folded in). State: MERGED (squash). The repo has no CI checks; the gate was local pytest (28 pass).
- This report went in through a second PR (draft-report branch), because direct pushes to master are blocked by policy.

## Part 2: Builder Center draft
NOT DONE. The browser tool could not start: "your browser is not accepting debugging connections ... its own Chromium is not downloaded yet: click Install in Settings > Browser". Nothing was filled, saved or submitted. No draft URL exists.
To finish: install the browser in Settings > Browser (or start Chrome with remote debugging so the logged-in session is usable), then re-run. Text source: `docs/SUBMISSION.md`. Upload `docs/screenshots/*.png`. Repo link above. State offline mock mode, live Bedrock pending. Save draft only.

## Still needs live AWS
Real Claude runs via Strands/Bedrock, live eval numbers, Guardrails ApplyGuardrail, DynamoDB cache, deployed Lambda (bundle built, not executed).
