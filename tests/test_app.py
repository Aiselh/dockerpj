"""Unit tests for the domainops web front.

They run inside the image the pipeline just built (see Dockerfile.test), so they test exactly
what ships. Nothing here makes network calls: DNS answers and domainops' audit functions are
replaced with fixed ones, so the tests are fast and give the same result every time."""

import socket

import pytest

import app as webapp


def fake_dns(address):
    """A stand-in for socket.getaddrinfo that answers every name with one fixed address."""
    def getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]
    return getaddrinfo


def fake_audit(harness, domain):
    """A stand-in for domainops' audit: the real one contacts the domain, which a unit test must not."""
    return {"score": 90, "grade": "A", "report": [], "markdown": f"# Audit of {domain}\n"}


def fake_email_auth(harness, domain):
    """A stand-in for domainops' SPF / DMARC check."""
    return {"domain": domain, "spf": "pass", "dmarc": "pass", "next_step": "nothing to do"}


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    # Every test starts with an empty rate-limit history, public DNS answers and no real audits
    webapp._hits.clear()
    monkeypatch.setattr(webapp.socket, "getaddrinfo", fake_dns("93.184.216.34"))
    monkeypatch.setattr(webapp, "Harness", lambda: None)
    monkeypatch.setattr(webapp.service, "audit_domain", fake_audit)
    monkeypatch.setattr(webapp.service, "email_auth_status", fake_email_auth)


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


@pytest.mark.parametrize("private_address", ["10.0.0.5", "127.0.0.1", "169.254.169.254", "192.168.1.10"])
def test_domains_pointing_to_private_addresses_are_refused(monkeypatch, private_address):
    # SSRF defence: a public-looking name that resolves to an internal or metadata address
    monkeypatch.setattr(webapp.socket, "getaddrinfo", fake_dns(private_address))
    response = client().get("/audit/example.com")
    assert response.status_code == 400
    assert "non-public" in response.get_json()["error"]


def test_public_domain_is_audited():
    response = client().get("/audit/example.com")
    assert response.status_code == 200
    body = response.get_json()
    assert body["domain"] == "example.com"
    assert body["score"] == 90 and body["grade"] == "A"


def test_markdown_report():
    response = client().get("/audit/example.com?format=md")
    assert response.status_code == 200
    assert response.mimetype == "text/markdown"
    assert "example.com" in response.get_data(as_text=True)


def test_email_auth():
    response = client().get("/email-auth/example.com")
    assert response.status_code == 200
    assert response.get_json()["domain"] == "example.com"


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(webapp, "RATE_LIMIT_PER_MINUTE", 2)
    c = client()
    assert c.get("/audit/example.com").status_code == 200
    assert c.get("/audit/example.com").status_code == 200
    assert c.get("/audit/example.com").status_code == 429


def test_security_headers():
    headers = client().get("/healthz").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"


def test_config_shows_only_allowlisted_values(monkeypatch):
    monkeypatch.setenv("PORT", "5001")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "not-a-real-token")
    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.96.0.1")
    body = client().get("/config").get_json()
    assert body["PORT"] == "5001"
    assert "CLOUDFLARE_API_TOKEN" not in body
    assert "KUBERNETES_SERVICE_HOST" not in body


def test_old_env_endpoint_is_gone():
    assert client().get("/env").status_code == 404
