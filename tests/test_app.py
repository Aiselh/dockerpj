"""Unit tests for the domainops web front.

They run inside the image the pipeline just built (see Dockerfile.test), so they test exactly
what ships. Nothing here makes network calls: invalid domains are rejected before any lookup."""

import app as webapp


def client():
    webapp.app.config["TESTING"] = True
    return webapp.app.test_client()


def test_index_shows_message_and_version():
    response = client().get("/")
    assert response.status_code == 200
    body = response.get_json()
    assert "domainops" in body["message"]
    assert body["domainops_version"]
    assert body["uptime_seconds"] >= 0


def test_health_endpoints():
    c = client()
    assert c.get("/healthz").get_json() == {"status": "ok"}
    assert c.get("/readyz").get_json() == {"status": "ready"}


def test_invalid_domains_are_rejected():
    for bad in ["nonsense", "bad..domain", "-start.com"]:
        response = client().get(f"/audit/{bad}")
        assert response.status_code == 400, bad
        assert "error" in response.get_json()


def test_env_hides_credentials(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "not-a-real-token")
    monkeypatch.setenv("SMTP_PASSWORD", "not-a-real-password")
    monkeypatch.setenv("APP_COLOR", "blue")
    env = client().get("/env").get_json()
    assert "CLOUDFLARE_API_TOKEN" not in env
    assert "SMTP_PASSWORD" not in env
    assert env["APP_COLOR"] == "blue"