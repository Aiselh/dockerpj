from flask import Flask, Response, jsonify, request
import os
import socket
import time

# domainops comes from the base image (ghcr.io/aiselh/domainops); its code is not in this repo
from domainops import __version__ as DOMAINOPS_VERSION
from domainops import service
from domainops.harness import Harness, HarnessError, safe_domain

 
app = Flask(__name__)
START_TIME = time.time()

@app.route("/")
def index():
    return jsonify({
        "message": "Hello from domainops: domain health checks as a service!",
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
    try:
        domain = safe_domain(domain)
    except HarnessError as exc:
        return jsonify({"error": str(exc)}), 400
    result = service.audit_domain(Harness(), domain)
    if request.args.get("format") == "md":
        return Response(result["markdown"], mimetype="text/markdown")
    return jsonify({"domain": domain, "score": result["score"], "grade": result["grade"],
                    "report": result["report"]})


@app.route("/email-auth/<domain>")
def email_auth(domain):
    # SPF / DMARC status and the advised next step
    try:
        domain = safe_domain(domain)
    except HarnessError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(service.email_auth_status(Harness(), domain))


@app.route("/env")
def env():
    # Handy for showing ConfigMap / Secret injection in k8s demos.
    # Hide anything that looks like a credential: domainops reads API tokens from env vars.
    hidden = ("SECRET", "TOKEN", "PASSWORD", "KEY")
    safe_env = {k: v for k, v in os.environ.items() if not any(h in k.upper() for h in hidden)}
    return jsonify(safe_env)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port)