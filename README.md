# Enterprise AI Operations Copilot

An interactive **evidence-based incident investigation workspace** for IT operations and site reliability engineering. Practice with eight fictional incidents or investigate your own authorized, sanitized technical observations; review a simulation-only recovery recommendation. No live production connection or remediation.

## Try it

**[Open the live application](https://enterprise-ai-operations-copilot.streamlit.app/)** — no login or personal API key required for local investigation.

Choose one of eight practice scenarios or open **Custom incident** to submit sanitized logs and metrics. Inspect evidence, review the proposed recovery, and download the report. Local investigations require no account, external model or user API key.

- Custom incident intake: paste or upload UTF-8 logs; manual metric snapshot or strict CSV/JSON time series; independent dependency/release observations.
- Local diagnostic pattern extraction, best-effort secret redaction, source line references, unknown-input abstention and fixed-category-only AI requests.
- Six singly supported incident patterns (database, release, dependency, capacity, authentication, queue)
- Ambiguous multi-signal and insufficient-evidence scenarios
- Five read-only tools and an auditable execution trace
- Evidence-gated hypotheses, severity, and deterministic runbooks
- Human approval/rejection; no real infrastructure changes
- JSON and readable report exports
- Optional bounded Groq function calling with explicit consent, local fallback, and no model-generated commands
- Local/private FastAPI interface with expiring capability-token review

## Architecture

```mermaid
flowchart TD
    UI[Streamlit practice / custom workspace] --> Input[Bounded local validation and log classification]
    Input --> Engine[Bounded investigation engine]
    API[Local FastAPI] --> Engine
    Engine --> Plan{Optional AI routing}
    Plan -->|Consent and available| LLM[Groq function selection]
    Plan -->|Local or fallback| Tools[Five synthetic read-only tools]
    LLM -->|Validated allowlist| Tools
    Tools --> Evidence[Corroboration rules]
    Evidence --> Review[Simulation proposal and human review]
    Review --> Export[JSON and text report]
```

Python 3.12, Streamlit, FastAPI, Pydantic, httpx, pandas, Docker, GitHub Actions. In practice mode the AI planner selects diagnostic tools. In custom mode evidence is preflighted locally, then optional Groq prioritizes the five evidence categories using only a fixed allowlist of signal names. The engine always considers all five categories. This constrained workflow is deliberately simpler and safer than an autonomous incident remediation agent.

## Run locally

```bash
python -m venv .venv
# Activate .venv using your shell's activation command.
pip install -r requirements-dev.txt
streamlit run app.py
pytest -q
python -m eval.run
```

Private API: `uvicorn ops_copilot.api:app --host 127.0.0.1 --port 8000` then open http://127.0.0.1:8000/docs. Start an investigation with `POST /api/v1/investigations` and review with the returned token in the `X-Investigation-Token` header. Do not expose this local API on the public internet.

Docker: `docker build -t ops-copilot .` and `docker run --rm -p 8501:8501 --memory 512m ops-copilot`.

## Investigate your own sanitized data

1. Select **Custom incident**; optionally choose **Load example incident**.
2. Enter an incident title, optional context and non-confidential service label (redacted best-effort; context is not treated as evidence). Paste a log or upload a UTF-8 TXT/LOG file (64 KiB; at most 500 lines and 2,048 characters per line). Provide a manual metric snapshot or upload CSV/JSON (64 KiB; 1–120 records). You can also omit metrics; severity is then unknown.
3. Report deployment/dependency status only if actually observed. Leave unknown otherwise. Confirm authorization and choose local mode, or explicitly consent to one fixed-category AI request.
4. Inspect candidate causes, source line numbers and all five evidence records. Review a dry run, then export JSON/TXT. Changes invalidate old results and consent. Clear the workspace or navigate away to remove custom session inputs.

Metrics CSV must have exactly this header, with strictly increasing ISO-8601 timestamps including time zone (1970–2100):
```csv
timestamp,error_rate_pct,p95_latency_ms,cpu_pct
2026-01-01T14:00:00Z,0.3,180,38
2026-01-01T14:10:00Z,18.1,3200,53
```
JSON accepts an array of objects with the same four fields. In-app sample downloads are provided. Metrics are bounded (CPU and error rate 0–100%, latency 0–600,000 ms). No values are imputed. Supported log categories: database pool exhausted, missing configuration, upstream timeout, CPU overload, service token expired, queue backlog (canonical codes or documented phrases in [custom parser](ops_copilot/custom.py)). A warning/error level and a corroborating separate observation are required for a known candidate; unrecognized/unsupported patterns abstain. This does not establish the truth of user-supplied data.

### Capture your own measured lab telemetry

```bash
python -m eval.capture_incident --output local-capture
```

The script runs a loopback-only HTTP test server, sends 24 real HTTP requests, deliberately saturates a simulated connection pool in two stages, and measures HTTP error rates, p95 latency and local process CPU. It creates `incident.log` and `metrics.csv`; upload both, set Dependency status to **Database pool saturated** (the deliberately injected condition), and investigate. The failure is controlled/artificial; HTTP measurements are real, not production traffic. No third-party system is contacted. CPU represents the combined local test process.

## Optional AI routing

Disabled by default. Set environment variables `OPS_AI_ENABLED=true` and `GROQ_API_KEY` only on a confirmed free-tier Groq account. The application uses at most one API attempt per investigation, with a process-local budget of two attempts per minute and 30 per rolling 24 hours. Provider rate limits trigger a bounded cooldown honoring numeric Retry-After; authorization failures pause attempts for five minutes. No retries or unverified output. Custom AI receives only fixed signal categories (never raw log text, user labels, filenames, or metric values); reports omit raw log text. No user data is written to a database. These limits are not shared across workers or restarts; provider account limits are authoritative. No key is necessary for local investigation. Live provider qualification is separate from mocked adapter tests. See [deployment verification and secure AI setup](docs/live-verification.md).

## Evaluation

`eval/run.py` checks eight authored synthetic scenarios against explicit acceptance criteria in local mode and mocked planner mode, including evidence references, severity, ambiguity handling and review semantics. It also runs 800 sequential synthetic investigations. See [recorded local results](eval/results.json). These are fixture regression checks, not independent real-world incident accuracy, and the timing is not a hosting SLA. Custom regression tests cover the eight known/ambiguous/unknown patterns, malformed input, strict parsing, redaction, outbound privacy, clear/consent behavior, quota fallback and an actual local fault-injection capture. Browser tests exercise custom file upload, diagnosis, review and reset at desktop and mobile viewports.

## Deployment

Use [Streamlit Community Cloud](https://share.streamlit.io/) with the repository's `main` branch, `app.py`, Python 3.12, and no secrets for initial deployment. The owner-created GitHub repository and deployed app are public; never commit or submit secrets, private employer/customer incident records, personal data or private infrastructure details. Upload only sanitized observations you are authorized to share; no public API or production connector is deployed. No database or additional paid service is required. Optional AI may be enabled after live testing and confirmation of free-only quota. Hosting and provider free-tier availability can change.

See [security and limitations](docs/security.md).
