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
