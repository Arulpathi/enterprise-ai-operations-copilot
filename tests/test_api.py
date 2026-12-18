from fastapi.testclient import TestClient
from ops_copilot.api import app

client = TestClient(app)


def test_api_investigate_and_capability_review():
    health = client.get("/health")
    assert health.json()["simulation_only"] and health.headers["cache-control"] == "no-store"
    assert len(client.get("/api/v1/scenarios").json()) == 8
    response = client.post("/api/v1/investigations", json={"scenario_id": "db-pool"})
    assert response.status_code == 201
    body = response.json()
    assert body["report"]["hypotheses"][0]["id"] == "db_pool"
    path = "/api/v1/investigations/" + body["investigation_id"] + "/decision"
    assert client.post(path, json={"approve": True}).status_code == 404
    hdr = {"X-Investigation-Token": body["review_token"]}
    assert client.post(path, json={"approve": True}, headers=hdr).json()["outcome"] == "Dry-run approved"
    assert client.post(path, json={"approve": False}, headers=hdr).status_code == 409


def test_api_invalid_input():
    assert client.post("/api/v1/investigations", json={"scenario_id": "bad"}).status_code == 404
    assert (
        client.post(
            "/api/v1/investigations", json={"scenario_id": "db-pool", "mode": "llm_directed"}
        ).status_code
        == 422
    )
    assert (
        client.post("/api/v1/investigations", json={"scenario_id": "db-pool", "extra": "secret"}).status_code
        == 422
    )


def test_store_capacity_expiry_and_wrong_token():
    from ops_copilot.api import Store, MAX_ACTIVE
    from ops_copilot.engine import investigate
    from fastapi import HTTPException
    import pytest

    store = Store()
    report = investigate("db-pool")
    for _ in range(MAX_ACTIVE):
        ident, token = store.add(report)
    with pytest.raises(HTTPException) as exc:
        store.add(report)
    assert exc.value.status_code == 503
    with pytest.raises(HTTPException) as exc:
        store.review(ident, "wrong", True)
    assert exc.value.status_code == 404
    store.entries[ident].expires = -1
    with pytest.raises(HTTPException) as exc:
        store.review(ident, token, True)
    assert exc.value.status_code == 404
    store.add(report)
