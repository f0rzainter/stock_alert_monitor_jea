from datetime import datetime, timezone

from app.services.worker_heartbeat import record_successful_cycle


def test_worker_status_endpoint_shape(api_client) -> None:
    client, _SessionLocal = api_client
    r = client.get("/api/v1/worker/status")
    assert r.status_code == 200
    body = r.json()
    assert body["stale"] is True
    assert body["within_market_session"] is True
    assert body["market_session_mode"] == "always_on"
    assert "last_successful_cycle_at" in body
    assert body["stale_threshold_seconds"] >= 60


def test_worker_status_reflects_recent_heartbeat(api_client) -> None:
    client, SessionLocal = api_client
    with SessionLocal() as db:
        record_successful_cycle(db, datetime.now(timezone.utc))

    r = client.get("/api/v1/worker/status")
    assert r.status_code == 200
    assert r.json()["stale"] is False
    assert r.json()["last_successful_cycle_at"] is not None
