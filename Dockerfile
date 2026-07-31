
# Use a slim, official Python base image
FROM python:3.12-slim
 
# Set working directory
WORKDIR /app
 
# Install dependencies first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
 
# Copy application code
COPY app.py .
 
# Run as a non-root user (good practice for k8s/security scanning)
RUN useradd -m appuser
USER appuser
 
# Document the port the container listens on
EXPOSE 8080
 
# Environment variable so the app knows what port to bind to
ENV PORT=8080
 
# Basic container-level healthcheck (optional, k8s probes usually replace this)
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz')" || exit 1
 
CMD ["python", "app.py"]

