from flask import Flask, Response, jsonify, request
import ipaddress
import os
import socket
import threading
import time
from collections import defaultdict, deque

# domainops comes from the base image (ghcr.io/aiselh/domainops); its code is not in this repo
from domainops import __version__ as DOMAINOPS_VERSION
from domainops import service
from domainops.harness import Harness, HarnessError, safe_domain

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024   # the API takes no request bodies: refuse anything large
START_TIME = time.time()

# Audits make this server contact the domain someone types, so each client gets a small budget
RATE_LIMIT_PER_MINUTE = int(os.environ.get("AUDIT_RATE_LIMIT_PER_MINUTE", "10"))
_hits = defaultdict(deque)
_hits_lock = threading.Lock()

# The only settings /config may show (an allowlist: nothing else from the environment leaks)
PUBLIC_CONFIG = ("PORT", "DOMAINOPS_HOME")


def _rate_limited(client):
    """True when this client already used its audits for the last 60 seconds."""
    now = time.monotonic()
    with _hits_lock:
        recent = _hits[client]
        while recent and now - recent[0] > 60:
            recent.popleft()
        if len(recent) >= RATE_LIMIT_PER_MINUTE:
            return True
        recent.append(now)
        return False


def _resolves_to_public_only(domain):
    """True if the domain and its www host point only at public internet addresses.

    Refuses domains that point at private, loopback, link-local or cloud-metadata addresses,
    so the audit's TLS check can't be used to probe the cluster's own network (SSRF).
    The chart's NetworkPolicy blocks those ranges too: two independent layers.
    """
    addresses = set()
    for host in (domain, f"www.{domain}"):
        try:
            for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP):
                addresses.add(info[4][0])
        except (socket.gaierror, UnicodeError):
            continue
    return all(ipaddress.ip_address(addr.split("%")[0]).is_global for addr in addresses)


def _checked_domain(domain):
    """Rate limit, validate and SSRF-check a domain. Returns (domain, None) or (None, error response)."""
    if _rate_limited(request.remote_addr or "unknown"):
        return None, (jsonify({"error": "too many requests, try again in a minute"}), 429)
    try:
        domain = safe_domain(domain)
    except HarnessError as exc:
        return None, (jsonify({"error": str(exc)}), 400)
    if not _resolves_to_public_only(domain):
        return None, (jsonify({"error": "domain points to a non-public address"}), 400)
    return domain, None


@app.after_request
def security_headers(response):
    # A JSON/markdown API: no scripts, no framing, no sniffing, nothing cached
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/")
def index():
    return jsonify({
        "message": "Hello from domainops v2: deployed by Jenkins and Argo CD",
        "domainops_version": DOMAINOPS_VERSION,
        "try": ["/audit/<domain>", "/audit/<domain>?format=md", "/email-auth/<domain>"],
        "hostname": socket.gethostname(),
        "uptime_seconds": round(time.time() - START_TIME, 2),
    })


@app.route("/healthz")
def healthz():
    # Simple liveness probe endpoint
    return jsonify({"status": "ok"}), 200


@app.route("/readyz")
def readyz():
    # Simple readiness probe endpoint
    return jsonify({"status": "ready"}), 200


@app.route("/audit/<domain>")
def audit(domain):
    # Read-only audit: registration, nameservers, TLS, SPF/DKIM/DMARC, DNSSEC -> score 0-100.
    # No provider tokens here, so domainops uses public DNS only. Nothing can change DNS.
    domain, error = _checked_domain(domain)
    if error:
        return error
    result = service.audit_domain(Harness(), domain)
    if request.args.get("format") == "md":
        return Response(result["markdown"], mimetype="text/markdown")
    return jsonify({"domain": domain, "score": result["score"], "grade": result["grade"],
                    "report": result["report"]})


@app.route("/email-auth/<domain>")
def email_auth(domain):
    # SPF / DMARC status and the advised next step
    domain, error = _checked_domain(domain)
    if error:
        return error
    return jsonify(service.email_auth_status(Harness(), domain))


@app.route("/config")
def config():
    # Shows that ConfigMap values reach the container, without exposing the rest of the environment
    return jsonify({key: os.environ.get(key) for key in PUBLIC_CONFIG})


if __name__ == "__main__":
    # Local development only; the container runs gunicorn (see Dockerfile)
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port)