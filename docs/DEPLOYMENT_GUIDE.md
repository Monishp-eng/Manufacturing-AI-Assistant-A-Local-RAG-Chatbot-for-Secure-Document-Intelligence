# Deployment Guide - Manufacturing RAG Chatbot

## Deployment Options

### Option 1: Docker Compose (Local/Development)

Best for: Development, testing, quick deployment

```bash
docker-compose up --build
```

**Accessing:**
- Frontend: http://localhost:80
- Backend: http://localhost:8000
- API Docs: http://localhost:8000/docs

---

### Option 2: Google Cloud Run

Best for: Serverless, auto-scaling, low maintenance

#### Prerequisites
- Google Cloud account
- `gcloud` CLI installed
- Docker installed

#### Deployment Steps

```bash
# 1. Set your GCP project
gcloud config set project YOUR_PROJECT_ID

# 2. Create .gcloudignore
cat > .gcloudignore << EOF
venv/
node_modules/
*.pyc
__pycache__/
.env
.env.local
EOF

# 3. Deploy backend
gcloud run deploy manufacturing-rag-backend \
  --source . \
  --entry-point main:app \
  --runtime python311 \
  --memory 4Gi \
  --timeout 3600 \
  --set-env-vars "GEMINI_API_KEY=$(cat .env | grep GEMINI)" \
  --region us-central1

# 4. Deploy frontend (optional)
# Use Cloud Storage + Cloud CDN for static hosting
gsutil mb gs://manufacturing-rag-frontend
gsutil -m cp -r frontend/dist/* gs://manufacturing-rag-frontend/
```

#### Configuration for Cloud Run

```bash
# Update CORS in backend
gcloud run services update manufacturing-rag-backend \
  --set-env-vars "CORS_ORIGINS=['https://your-domain.com']"
```

---

### Option 3: AWS ECS (Elastic Container Service)

Best for: AWS ecosystem, high availability, enterprise features

#### Prerequisites
- AWS account
- AWS CLI configured
- ECR repository created

#### Deployment Steps

```bash
# 1. Authenticate with ECR
aws ecr get-login-password --region us-east-1 | docker login \
  --username AWS \
  --password-stdin YOUR_ACCOUNT.dkr.ecr.us-east-1.amazonaws.com

# 2. Build and push images
docker build -f docker/Dockerfile.backend -t manufacturing-rag-backend .
docker tag manufacturing-rag-backend:latest \
  YOUR_ACCOUNT.dkr.ecr.us-east-1.amazonaws.com/manufacturing-rag-backend:latest
docker push YOUR_ACCOUNT.dkr.ecr.us-east-1.amazonaws.com/manufacturing-rag-backend:latest

# 3. Deploy with ECS
# Use AWS Console or:
# aws ecs create-service --cluster rag-cluster --task-definition manufacturing-rag ...
```

---

### Option 4: Kubernetes (AKS, GKE, EKS)

Best for: Multi-cloud, scaling, orchestration

#### Prerequisites
- Kubernetes cluster running
- `kubectl` configured
- Docker images pushed to registry

#### Deployment Steps

```bash
# 1. Create namespace
kubectl create namespace manufacturing-rag

# 2. Create secrets
kubectl create secret generic rag-secrets \
  --from-literal=GEMINI_API_KEY=$(cat .env | grep GEMINI) \
  -n manufacturing-rag

# 3. Deploy
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml

# 4. Check status
kubectl get pods -n manufacturing-rag
kubectl logs -f deployment/manufacturing-rag -n manufacturing-rag

# 5. Expose service
kubectl port-forward svc/manufacturing-rag 8000:8000 -n manufacturing-rag
```

#### Sample Kubernetes Deployment

Create `k8s/deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: manufacturing-rag
  namespace: manufacturing-rag
spec:
  replicas: 3
  selector:
    matchLabels:
      app: manufacturing-rag
  template:
    metadata:
      labels:
        app: manufacturing-rag
    spec:
      containers:
      - name: backend
        image: YOUR_REGISTRY/manufacturing-rag-backend:latest
        ports:
        - containerPort: 8000
        env:
        - name: GEMINI_API_KEY
          valueFrom:
            secretKeyRef:
              name: rag-secrets
              key: GEMINI_API_KEY
        resources:
          requests:
            memory: "2Gi"
            cpu: "1000m"
          limits:
            memory: "4Gi"
            cpu: "2000m"
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
---
apiVersion: v1
kind: Service
metadata:
  name: manufacturing-rag
  namespace: manufacturing-rag
spec:
  type: LoadBalancer
  ports:
  - port: 8000
    targetPort: 8000
  selector:
    app: manufacturing-rag
```

---

## Environment Configuration for Production

### Recommended Settings

```env
# Security
DEBUG=false
API_PORT=8000

# LLM - Use production credentials
LLM_PROVIDER=gemini
GEMINI_API_KEY=<use-cloud-secrets>
LLM_TEMPERATURE=0.1

# RAG Performance
CHUNK_SIZE=700
TOP_K_RETRIEVAL=5
ENABLE_RERANKING=true
ENABLE_HYBRID_SEARCH=true

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json

# Database
DATABASE_URL=<production-db-url>

# CORS - Restrict to your domain
CORS_ORIGINS=['https://your-domain.com', 'https://www.your-domain.com']

# File Upload
MAX_UPLOAD_SIZE_MB=500
UPLOAD_DIR=/mnt/uploads  # Use persistent volume

# Vector Store
CHROMA_DB_PATH=/mnt/data/chroma_db  # Use persistent volume
```

---

## Scaling Considerations

### Horizontal Scaling
- Use container orchestration (Kubernetes, ECS)
- Configure auto-scaling groups
- Distribute across multiple replicas
- Use load balancer

### Vertical Scaling
- Increase memory allocation
- Upgrade CPU resources
- Enable GPU for embeddings (optional)

### Database Scaling
- Use managed database service
- Enable replication for HA
- Implement caching layer

### Vector Store Scaling
- ChromaDB supports clustering
- Consider Elasticsearch, Milvus for large scale
- Implement vector cache

---

## Monitoring & Logging

### Logging Setup

```python
# AWS CloudWatch
import watchtower
import logging

logging.basicConfig(
    handlers=[
        watchtower.CloudWatchLogHandler()
    ]
)

# Google Cloud Logging
from google.cloud import logging as cloud_logging
client = cloud_logging.Client()
client.setup_logging()
```

### Metrics to Monitor

- API response time
- Error rate
- Vector store size
- API usage
- Cost per query

### Health Checks

All platforms support health endpoint:
```
GET /health
```

---

## Database Migration

### PostgreSQL Setup (Production Recommended)

```bash
# Create database
createdb manufacturing_rag

# Apply migrations
alembic upgrade head

# Backup
pg_dump manufacturing_rag > backup.sql
```

---

## CI/CD Pipeline

### GitHub Actions Example

```yaml
name: Deploy to Cloud Run

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Build Docker image
        run: docker build -f docker/Dockerfile.backend -t manufacturing-rag .
      
      - name: Deploy to Cloud Run
        run: |
          gcloud run deploy manufacturing-rag \
            --image manufacturing-rag \
            --platform managed \
            --region us-central1 \
            --set-env-vars GEMINI_API_KEY=${{ secrets.GEMINI_API_KEY }}
```

---

## Disaster Recovery

### Backup Strategy
- Daily CloudSQL snapshots
- Weekly vector store exports
- Monthly full system backup
- Off-site backup replication

### Recovery Plan
- RTO (Recovery Time Objective): < 1 hour
- RPO (Recovery Point Objective): 24 hours
- Test recovery monthly

---

## Security Hardening

### For Production Deployment

1. **API Security**
   - Enable authentication (OAuth2, API Keys)
   - Rate limiting per user
   - Request validation
   - HTTPS only

2. **Data Security**
   - Encrypt data at rest
   - Encrypt data in transit
   - Secure key management (use KMS)

3. **Network Security**
   - VPC isolation
   - Security groups/Firewall rules
   - Private endpoints for databases

4. **Compliance**
   - GDPR compliance for EU data
   - Data retention policies
   - Audit logging

---

## Cost Optimization

### Tips for Production
- Use regional endpoints
- Implement caching
- Batch operations
- Monitor and optimize queries
- Use spot instances for non-critical workloads

---

## Support & Troubleshooting

For deployment issues:
1. Check service logs
2. Verify environment variables
3. Test health endpoint
4. Review resource allocation
5. Contact support with logs
