# domainops-web

Web front for **domainops**: a Flask application, served by gunicorn on port 5001, that exposes
read-only domain health checks (DNS, TLS, SPF/DKIM/DMARC, DNSSEC) over HTTP.
It is built on a private domainops base image (see `Dockerfile`), so domainops' own code
is not in this repository.

Part of an end-to-end DevOps project:

| Repository             | Role                                                                  |
|------------------------|-----------------------------------------------------------------------|
| `dockerpj` (this repo) | Application, Dockerfiles, tests, Jenkinsfile, Helm chart              |
| `gitopspj`             | Rendered manifests and Argo CD configuration (GitOps), platform tools |
| `terraformpj`          | Infrastructure as code (Terraform, tested locally on Floci)           |

## Repository layout

    app.py               Flask application (input validation, rate limiting, security headers)
    requirements.txt     Pinned dependencies (Flask, gunicorn)
    Dockerfile           Production image: non-root (uid 10001), gunicorn, port 5001
    Dockerfile.test      Runs the unit tests inside the built image
    tests/test_app.py    pytest unit tests (no network calls)
    Jenkinsfile          CI/CD pipeline
    helmchart/           Helm chart, with values-dev.yaml / values-qa.yaml / values-prd.yaml
    SECURITY.md          How to report a vulnerability

## Endpoints

| Route                  | Purpose                                                              |
|------------------------|----------------------------------------------------------------------|
| `/`                    | Welcome message, domainops version, hostname, uptime                 |
| `/healthz`, `/readyz`  | Liveness and readiness probes                                        |
| `/audit/<domain>`      | Domain audit with a 0-100 score (`?format=md` for a readable report) |
| `/email-auth/<domain>` | SPF / DMARC status and advice                                        |
| `/config`              | The application's non-secret settings (`PORT`, `DOMAINOPS_HOME`)     |

## Security

- **Read-only by design:** the application holds no provider credentials and can't change any domain.
- **Input validation:** invalid domain names are rejected with `400` before any lookup.
- **SSRF protection:** domains that resolve to private, loopback, link-local or cloud-metadata addresses
  are refused; the chart's NetworkPolicy blocks the same ranges at the network level.
- **Rate limiting:** audits are limited per client (`429` when exceeded).
- **No secrets in responses:** `/config` shows an explicit allowlist of settings only.
- **Security headers** on every response (`nosniff`, `DENY` framing, a strict Content-Security-Policy, `no-store`).
- **Hardened container:** non-root user, read-only root filesystem, all Linux capabilities dropped,
  seccomp `RuntimeDefault`, no Kubernetes API token mounted, size-limited scratch space.
- **Supply chain:** pinned dependencies and base image version, Trivy scans of the repository and the image
  as quality gates, an SBOM for every build, credentials scoped to the steps that need them.

Found a problem? See [`SECURITY.md`](SECURITY.md); please don't open a public issue.

## Run locally

```bash
docker build . -t domainops-web:local
docker run --rm -p 127.0.0.1:5001:5001 domainops-web:local
curl -s localhost:5001/healthz
curl -s "localhost:5001/audit/example.com?format=md"
```

`127.0.0.1:` publishes the port on this machine only, not on your whole network.
Building needs read access to the private base image.

## Configuration

| Env var                       | Default               | Description                                                           |
|-------------------------------|-----------------------|-----------------------------------------------------------------------|
| `PORT`                        | `5001`                | Port gunicorn listens on (set by the chart's ConfigMap in Kubernetes) |
| `AUDIT_RATE_LIMIT_PER_MINUTE` | `10`                  | Audits allowed per client per minute (per worker process)             |
| `DOMAINOPS_HOME`              | set in the base image | Where domainops keeps its audit log and DNS cache                     |

## Tests

```bash
docker build -f Dockerfile.test --build-arg IMAGE=domainops-web:local .
```

The unit tests run inside the image that will ship, as the same non-root user, with DNS replaced by
fixed answers, so the security checks are tested without any network access.

## CI/CD (Jenkinsfile)

1. **Checkout**
2. **Build & Scan** in parallel: `docker build` and a Trivy repository scan (vulnerabilities, secrets,
   misconfigurations; fails on HIGH/CRITICAL)
3. **Test:** pytest inside the image, then a smoke test against the running container
4. **Deploy:** Trivy image scan (fails on fixable CRITICAL) and SBOM, push to the private registry
   (build number + `latest`), render `helmchart/` into the GitOps repository, commit and push

Registry and Git credentials exist only inside the steps that need them, in throwaway login stores,
never in the scanners' environment. Scan reports and the SBOM are archived on each build.

## Kubernetes (helmchart/)

|                    | dev          | qa           | prd          |
|--------------------|--------------|--------------|--------------|
| Replicas           | 1            | 2            | 3            |
| Service            | ClusterIP    | ClusterIP    | LoadBalancer |
| CPU / memory limit | 500m / 256Mi | 500m / 256Mi | 1 / 512Mi    |

The image repository and tag are set at render time; the pull secret is created on the cluster, never stored in git.
NetworkPolicy enforcement requires a network plugin that supports it (for example Calico or Cilium).

## Roadmap

Done: CI/CD with Jenkins and security gates, GitOps with Argo CD, infrastructure as code with Terraform,
Kubernetes dashboard (Headlamp), backups with Velero, application and container hardening.

Next:
- **Secrets management:** Sealed Secrets or External Secrets, so cluster credentials can live in git encrypted
- **Shared rate limiting** (Redis or the Ingress) once there are several replicas
- **Dependency hashes:** `pip-compile --generate-hashes` and `pip install --require-hashes`
- **Image signing** with cosign, verified before deployment
- **Observability:** Prometheus metrics and Grafana dashboards
- **Autoscaling** and **canary releases** (Argo Rollouts)

## License


© 2026 Aiselh. All rights reserved.