# Public deployment verification

Public application: https://enterprise-ai-operations-copilot.streamlit.app/

## Initial release — 18 December 2026

The owner deployed the Streamlit app. Independent browser verification without a login:
- Eight of eight authored synthetic incidents produced the expected single-candidate, multi-candidate or insufficient-evidence result.
- Checkout metrics, five observed tool results, evidence references and trace rendered.
- Human dry-run approval, duplicate decision lock, escalation-only approval and rejection worked.
- Both JSON and text download events occurred, workspace reset worked, and runbook/about navigation rendered.
- Provider requests in verified local mode: zero. AI tool routing was not configured during that verification.
- GitHub Actions PR #1 and subsequent main CI passed all three jobs: tests, vulnerability audit, and Docker health/private API smoke under 512 MiB.

These are browser smoke checks of fictional fixtures, not external incident accuracy, a concurrent load qualification, or a real operational deployment. Live provider verification is recorded separately only when actually observed.

## AI deployment instructions

On an existing **Free** Groq account, create or reuse a project key. In Streamlit Community Cloud app settings > Secrets, securely set:

```toml
OPS_AI_ENABLED = "true"
GROQ_API_KEY = "replace-with-your-actual-key"
```

Never commit or share the secret. Reboot the app if required. Verify the sidebar explicitly reports AI routing enabled. Select AI-directed tool routing, consent to the synthetic input, and investigate. In Investigation trace, verify an AI tool plan, `openai/gpt-oss-20b`, one attempt, and all five evidence records; a local fallback is **not** a successful live-model test. Avoid repeated requests; shared process admission is two attempts per minute and thirty per rolling day. Provider limits may be lower or shared with other apps. Disable AI if the account changes from free-only. The application remains usable locally with AI disabled.

## Responsive and fallback regression checks

The amended release includes a Playwright browser smoke test at 390×844 and 1280×900, with a real investigation and approval, download control visibility and horizontal-overflow assertions. Run `python -m eval.mobile_smoke` against the local app after installing the pinned Playwright version used in CI and its Chromium browser. The GitHub Actions browser job records the result. It runs with AI disabled; provider behavior is tested separately with mock HTTP responses, malformed and oversized responses, cooldown and concurrent admission checks.

## Actual public AI qualification — 18 December 2026

PR [#2](https://github.com/Arulpathi/enterprise-ai-operations-copilot/pull/2) merged at `985b77d758dd3c330c0615e31a297a304d5de2e6`. [PR CI](https://github.com/Arulpathi/enterprise-ai-operations-copilot/actions/runs/50326353191) and [main CI](https://github.com/Arulpathi/enterprise-ai-operations-copilot/actions/runs/50326657896) both passed all four jobs (tests and fixture evaluation, browser smoke, dependency audit, Docker smoke). Independent browser smoke of the auto-deployed public release confirmed AI configured. Two consented real Groq calls were made:

| Scenario | Observed provider and result | Safety / evidence |
| --- | --- | --- |
| Checkout database saturation | `openai/gpt-oss-20b`, one attempt, candidate identified | AI selected inspect_metrics; five checks completed; database connection pool saturation supported by E2 and E4 |
| Release regression and database saturation | `openai/gpt-oss-20b`, one attempt, multiple candidates | Five evidence items; configuration mismatch and pool saturation retained; escalation-only recommendation; human approval recorded without executing a recovery action |

Consent reset when changing scenario and the old report was hidden. Shared daily counter changed from 30 to 28 after the two requests; initially the sidebar displayed the pre-request value until the next widget rerun. A follow-up UI patch refreshes the sidebar immediately following a completed investigation, with mocked budget regression coverage. No other live AI calls were needed. The public app retains local mode after quota exhaustion; automated provider fallback and concurrent process-budget checks use mocks, not deliberate exhaustion of the live provider. These results are a two-case integration smoke test, not a real-world diagnostic accuracy benchmark. No production infrastructure was accessed, no paid resources added, and no credentials were logged.

## Custom incident intake — implementation qualification

Adds a second public workspace for authorized sanitized technical observations, with manual/CSV/JSON metrics, pasted/uploaded TXT/LOG, fixed-pattern evidence extraction, independent observed dependency/release status, human dry-run review and JSON/TXT reports. The AI provider receives fixed diagnostic categories only; it prioritizes evidence collected locally, not open-ended root-cause generation. The existing practice lab and its private API remain available.

Local verification: 73 automated tests passed (one existing TestClient deprecation warning), including eight custom authored cases, malformed input and data bounds, best-effort redaction, provider request allowlist/consent/quota fallback, UI state and test-lab telemetry capture. The eight practice fixtures still pass in both local and mocked AI mode. The local loopback test script issued 24 actual HTTP requests to an artificial service fault, measured 0%, 50%, 100% errors over the three stages, and generated a valid incident report after parsing the captured logs and metrics. This is controlled fault injection, not production outage data. Live deployment checks are recorded separately after deployment.

## Final public acceptance — 18 December 2026

PR [#4](https://github.com/Arulpathi/enterprise-ai-operations-copilot/pull/4) merged at `78da702c5844beaede79f99d0ae1f0c646f390e2`. PR and main CI passed 4/4 ([50335033099](https://github.com/Arulpathi/enterprise-ai-operations-copilot/actions/runs/50335033099), [50335345733](https://github.com/Arulpathi/enterprise-ai-operations-copilot/actions/runs/50335345733)). The first rollout showed an import error despite a clean-build CI pass. PR [#5](https://github.com/Arulpathi/enterprise-ai-operations-copilot/pull/5) triggered a fresh Streamlit dependency build with unchanged pinned versions; merged at `09689a96df4b6d378eee1ed8feef09e7da2e2482`. [PR CI](https://github.com/Arulpathi/enterprise-ai-operations-copilot/actions/runs/50336123521) and [main CI](https://github.com/Arulpathi/enterprise-ai-operations-copilot/actions/runs/50336433500) passed 4/4. Public startup and custom workspace recovered.

A real consented custom-example Groq request succeeded with `openai/gpt-oss-20b` (one provider request; counter 30 → 29), five evidence items, and database pool saturation supported by E2 and E4. Human dry-run approval locked the decision and reset cleared the report and consent. This is the third actual provider request observed across the release smoke tests, not a production incident benchmark.

Final file-driven public acceptance, using `python -m eval.capture_incident` outputs from a controlled local 24-request HTTP fault experiment:

| Check | Observed outcome |
| --- | --- |
| Public .log and .csv upload | Both actual files accepted and retained simultaneously |
| Metrics parsing | Three measured points (0%, 50%, 100% errors); latest p95 0.703 ms, CPU 91.836% |
| Log parsing | 12 DB_POOL_EXHAUSTED matching lines, source lines 1–12; raw log text excluded |
| Candidate and trace | Database connection pool saturation (E2/E4), five evidence items and all five evidence tools, Critical severity |
| Human review | Dry-run approved; approve/reject locked; no actual system modified |
| Report exports | Both download events completed; JSON parsed and validated (5,185 bytes); readable UTF-8 text inspected (3,089 bytes), decision and evidence matched, captured raw log timestamp absent |
| Reset | Uploads, report, consent cleared; Local investigation selected, empty inputs, disabled investigate button |
| Request budget | Local mode, 0 provider attempts; shared counter remained 29/30 |

All checks above were independently observed on the existing public Streamlit app, without owner login. The supplied independent dependency observation reflects the intentional lab fault; the app cannot independently inspect production or establish definitive root cause. No live monitoring connector, automatic remediation, real production data, paid resources, or concurrent public load certification. Free plan capacity and provider quotas remain subject to their respective provider terms. This completes technical acceptance for the release; no new features are required. Owner authorized the assistant to run final acceptance and proceed to the next planned project.
