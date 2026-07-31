# DevOps Demo App

A minimal Flask web app that listens on port 8080, containerized with Docker.
Designed as a starting point for CI/CD, AWS, and Kubernetes DevOps demos.

## Project structure

```
.
├── app.py              # Flask application
├── requirements.txt    # Python dependencies
├── Dockerfile           # Container image definition
└── README.md
```

## Endpoints

| Route      | Purpose                                              |
|------------|-------------------------------------------------------|
| `/`        | Returns a JSON greeting, hostname, and uptime          |
| `/healthz` | Liveness probe endpoint (for Kubernetes/monitoring)    |
| `/readyz`  | Readiness probe endpoint (for Kubernetes)              |
| `/env`     | Dumps non-sensitive environment variables (demo only)  |

## Running locally

### With Python

```bash
pip install -r requirements.txt
python app.py
```

The app will be available at http://localhost:8080

### With Docker

```bash
docker build -t demo-app .
docker run -p 8080:8080 demo-app
```

Then test it:

```bash
curl http://localhost:8080/
curl http://localhost:8080/healthz
```

## Configuration

| Env var | Default | Description                  |
|---------|---------|-------------------------------|
| `PORT`  | `8080`  | Port the Flask app listens on |

## Pushing to a container registry (AWS ECR example)

```bash
# Authenticate Docker to ECR
aws ecr get-login-password --region <region> | docker login --username AWS --password-stdin <account-id>.dkr.ecr.<region>.amazonaws.com

# Create a repository (one-time)
aws ecr create-repository --repository-name demo-app

# Tag and push
docker tag demo-app:latest <account-id>.dkr.ecr.<region>.amazonaws.com/demo-app:latest
docker push <account-id>.dkr.ecr.<region>.amazonaws.com/demo-app:latest
```

## Deploying to Kubernetes (basic example)

A minimal `Deployment` + `Service` might look like this:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-app
spec:
  replicas: 2
  selector:
    matchLabels:
      app: demo-app
  template:
    metadata:
      labels:
        app: demo-app
    spec:
      containers:
        - name: demo-app
          image: <account-id>.dkr.ecr.<region>.amazonaws.com/demo-app:latest
          ports:
            - containerPort: 8080
          livenessProbe:
            httpGet:
              path: /healthz
              port: 8080
          readinessProbe:
            httpGet:
              path: /readyz
              port: 8080
---
apiVersion: v1
kind: Service
metadata:
  name: demo-app
spec:
  selector:
    app: demo-app
  ports:
    - port: 80
      targetPort: 8080
  type: ClusterIP
```

Apply it with:

```bash
kubectl apply -f deployment.yaml
```

## Ideas for extending this project

- **CI/CD**: Build and push the image automatically with GitHub Actions or GitLab CI, then deploy to EKS.
- **Autoscaling**: Add a Horizontal Pod Autoscaler and load-test with `k6` or `hey`.
- **GitOps**: Manage manifests with Argo CD or Flux for automatic sync to the cluster.
- **Infrastructure as Code**: Provision the EKS cluster, VPC, and ECR repo with Terraform.
- **Observability**: Add Prometheus metrics and visualize with Grafana, or use CloudWatch Container Insights.
- **Secrets management**: Integrate AWS Secrets Manager via the External Secrets Operator.
- **Progressive delivery**: Try blue/green or canary deployments with an ALB Ingress Controller or service mesh.

## License

Use freely for learning and demo purposes.
