"""Local/private API. No credentials or real infrastructure integrations."""

from dataclasses import dataclass
import hmac
import secrets
import threading
import time

from fastapi import FastAPI, Header, HTTPException

from ops_copilot.engine import decide, investigate
from ops_copilot.models import Decision, DecisionRequest, InvestigateRequest, Report
from ops_copilot.scenarios import BY_ID, SCENARIOS

app = FastAPI(title="Ops Copilot", version="1.0.0")
MAX_ACTIVE = 64
TTL = 1800


@dataclass
class Entry:
    token: str
    report: Report
    expires: float
    decision: Decision | None = None


class Store:
    def __init__(self):
        self.entries: dict[str, Entry] = {}
        self.lock = threading.Lock()

    def cleanup(self):
        now = time.monotonic()
        for key in list(self.entries):
            if self.entries[key].expires <= now:
                del self.entries[key]

    def add(self, report):
        with self.lock:
            self.cleanup()
            if len(self.entries) >= MAX_ACTIVE:
                raise HTTPException(503, "Investigation capacity reached. Try later.")
            ident, token = secrets.token_urlsafe(18), secrets.token_urlsafe(32)
            self.entries[ident] = Entry(token, report, time.monotonic() + TTL)
            return ident, token

    def review(self, ident, token, approved):
        with self.lock:
            self.cleanup()
            entry = self.entries.get(ident)
            if not entry or not token or not token.isascii() or not hmac.compare_digest(token, entry.token):
                raise HTTPException(404, "Investigation not found or expired.")
            try:
                entry.decision = decide(entry.report, entry.decision, approved)
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
            return entry.decision


store = Store()


@app.middleware("http")
async def no_store(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return {"status": "ok", "simulation_only": True}


@app.get("/api/v1/scenarios")
def scenarios():
    return [{"id": c.id, "title": c.title, "service": c.service, "symptom": c.symptom} for c in SCENARIOS]


@app.post("/api/v1/investigations", status_code=201)
def start(body: InvestigateRequest):
    if body.scenario_id not in BY_ID:
        raise HTTPException(404, "Unknown synthetic incident.")
    try:
        report = investigate(body.scenario_id, body.mode, body.consent)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    ident, token = store.add(report)
    return {"investigation_id": ident, "review_token": token, "report": report}


@app.post("/api/v1/investigations/{ident}/decision")
def review(
    ident: str,
    body: DecisionRequest,
    x_investigation_token: str | None = Header(default=None, max_length=128),
):
    return store.review(ident, x_investigation_token, body.approve)
