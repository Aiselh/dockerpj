# Base image: the private domainops image (itself built on python:3.12-slim).
# Bump the version here, or pass --build-arg DOMAINOPS_VERSION=x.y.z, to use a newer domainops.
ARG DOMAINOPS_VERSION=0.1.1
FROM ghcr.io/aiselh/domainops:${DOMAINOPS_VERSION}

# The base image ends as the non-root "domainuser" user; installing packages needs root
USER root

# Set working directory
WORKDIR /web

# Install dependencies first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore --disable-pip-version-check -r requirements.txt

# Copy application code
COPY app.py .

# Run as a non-root user (good practice for k8s/security scanning) - reuse the base image's user
USER domainuser

# Document the port the container listens on
EXPOSE 5001

# Environment variable so the app knows what port to bind to
ENV PORT=5001

# Basic container-level healthcheck (optional, k8s probes usually replace this)
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import os,urllib.request as u; u.urlopen('http://localhost:%s/healthz' % os.environ.get('PORT','5001'))" || exit 1

# The base image starts "domainops serve" (MCP over stdin/stdout); this image runs the web app instead.
# Production server: gunicorn with 2 processes x 4 threads and a 30 s request timeout
# (Flask's own server is for development only). exec makes gunicorn PID 1, so it receives stop signals.
ENTRYPOINT []
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-5001} --workers 2 --threads 4 --timeout 30 --access-logfile - app:app"]