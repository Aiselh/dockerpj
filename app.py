from flask import Flask, jsonify
import os
import socket
import time
 
app = Flask(__name__)
 
START_TIME = time.time()
 
@app.route("/")
def index():
    return jsonify({
        "message": "Hello from the DevOps demo app!",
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
 
 
@app.route("/env")
def env():
    # Handy for showing ConfigMap / Secret injection in k8s demos
    safe_env = {k: v for k, v in os.environ.items() if not k.upper().startswith("AWS_SECRET")}
    return jsonify(safe_env)
 
 
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
 

