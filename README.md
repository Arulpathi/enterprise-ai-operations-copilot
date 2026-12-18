# Enterprise AI Operations Copilot

An interactive **synthetic incident investigation lab** for IT operations and site reliability engineering. Practice investigating service failures, corroborating observations, and reviewing a simulation-only recovery recommendation.

## Try it

**[Open the live application](https://enterprise-ai-operations-copilot.streamlit.app/)** — no login or personal API key required for local investigation.

Choose one of eight scenarios, investigate, inspect metrics and evidence, review the proposed recovery, and download the incident report. The public workspace is designed for free hosting with no account or API key needed in local mode.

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
    UI[Streamlit workspace] --> Engine[Bounded investigation engine]
    API[Local FastAPI] --> Engine
    Engine --> Plan{Optional AI routing}
    Plan -->|Consent and available| LLM[Groq function selection]
    Plan -->|Local or fallback| Tools[Five synthetic read-only tools]
    LLM -->|Validated allowlist| Tools
    Tools --> Evidence[Corroboration rules]
    Evidence --> Review[Simulation proposal and human review]
    Review --> Export[JSON and text report]
```

Python 3.12, Streamlit, FastAPI, Pydantic, httpx, pandas, Docker, GitHub Actions. The AI planner selects the order of diagnostic tools; the engine always completes all five checks. This constrained workflow is deliberately simpler and safer than an autonomous incident remediation agent.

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

## Optional AI routing

Disabled by default. Set environment variables `OPS_AI_ENABLED=true` and `GROQ_API_KEY` only on a confirmed free-tier Groq account. The application uses at most one API attempt per investigation, with a process-local budget of two attempts per minute and 30 per rolling 24 hours. Provider rate limits trigger a bounded cooldown honoring numeric Retry-After; authorization failures pause attempts for five minutes. No retries or unverified output. These limits are not shared across workers or restarts; provider account limits are authoritative. No key is necessary for local investigation. Live provider qualification is separate from mocked adapter tests. See [deployment verification and secure AI setup](docs/live-verification.md).

## Evaluation

`eval/run.py` checks eight authored synthetic scenarios against explicit acceptance criteria in local mode and mocked planner mode, including evidence references, severity, ambiguity handling and review semantics. It also runs 800 sequential synthetic investigations. See [recorded local results](eval/results.json). These are fixture regression checks, not independent real-world incident accuracy, and the timing is not a hosting SLA.

## Deployment

Use [Streamlit Community Cloud](https://share.streamlit.io/) with the repository's `main` branch, `app.py`, Python 3.12, and no secrets for initial deployment. The owner-created GitHub repository and deployed app are public; never commit secrets, real incident records or private data. No database or additional paid service is required. Optional AI may be enabled after live testing and confirmation of free-only quota. Hosting and provider free-tier availability can change.

See [security and limitations](docs/security.md).
