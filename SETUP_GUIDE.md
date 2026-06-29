# Manufacturing RAG Chatbot - Complete Setup Guide

## Prerequisites

- Python 3.11+
- Node.js 20+
- Docker & Docker Compose (optional)
- Gemini API Key or OpenAI API Key
- Tesseract-OCR (for scanned PDF support)

## Quick Start

### 1. Clone and Setup

```bash
cd manufacturing-rag
cp .env.example .env
# Edit .env with your API keys
```

### 2. Backend Setup

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run backend
python backend/main.py
```

Backend will be available at: `http://localhost:8000`
API docs: `http://localhost:8000/docs`

### 3. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Run development server
npm run dev
```

Frontend will be available at: `http://localhost:5173`

### 4. Docker Deployment (Optional)

```bash
# Build and run with Docker Compose
docker-compose up --build

# Access:
# - Frontend: http://localhost:80
# - Backend: http://localhost:8000
# - API Docs: http://localhost:8000/docs
```

## Configuration

### Backend Configuration (.env)

#### LLM Settings
```env
# Google Gemini
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_key_here

# Or OpenAI
LLM_PROVIDER=openai
OPENAI_API_KEY=your_key_here

LLM_MODEL_NAME=gemini-1.5-pro
LLM_TEMPERATURE=0.1
```

#### RAG Settings
```env
CHUNK_SIZE=700              # Size of text chunks
CHUNK_OVERLAP=150          # Overlap between chunks
TOP_K_RETRIEVAL=5          # Number of documents to retrieve
ENABLE_RERANKING=true      # Use cross-encoder reranking
ENABLE_HYBRID_SEARCH=true  # Combine semantic + BM25 search
```

#### Vector Store
```env
CHROMA_DB_PATH=./data/chroma_db
CHROMA_COLLECTION_NAME=manufacturing_docs
```

## API Endpoints

### Health Check
```bash
GET /health
```

### Create Session
```bash
POST /session
Response: { "session_id": "..." }
```

### Upload Document
```bash
POST /upload
Content-Type: multipart/form-data
- file: PDF file
- session_id: Optional session ID

Response: {
  "status": "success",
  "document_id": "...",
  "filename": "...",
  "chunks_created": 42,
  "pages": 10
}
```

### Query Documents
```bash
POST /query
Content-Type: application/json
{
  "query": "How do I operate the CNC machine?",
  "session_id": "...",
  "top_k": 5
}

Response: {
  "answer": "...",
  "sources": [
    {
      "document": "manual.pdf",
      "page": 15,
      "chunk_index": 3
    }
  ],
  "query": "...",
  "session_id": "...",
  "timestamp": "..."
}
```

### Get Chat History
```bash
GET /session/{session_id}/history

Response: {
  "session_id": "...",
  "messages": [...],
  "created_at": "...",
  "updated_at": "..."
}
```

### Get System Info
```bash
GET /system-info

Response: {
  "embeddings_model": {...},
  "llm_model": {...},
  "vector_store_stats": {...},
  "reranking_enabled": true,
  ...
}
```

## Usage Examples

### Python Example
```python
import requests

API_URL = "http://localhost:8000"

# Create session
session_resp = requests.post(f"{API_URL}/session")
session_id = session_resp.json()["session_id"]

# Upload document
with open("manual.pdf", "rb") as f:
    files = {"file": f}
    data = {"session_id": session_id}
    upload_resp = requests.post(f"{API_URL}/upload", files=files, data=data)

# Query
query_data = {
    "query": "How do I operate the CNC machine?",
    "session_id": session_id,
    "top_k": 5
}
response = requests.post(f"{API_URL}/query", json=query_data)
result = response.json()

print("Answer:", result["answer"])
print("Sources:", result["sources"])
```

### cURL Examples

```bash
# Create session
curl -X POST http://localhost:8000/session

# Upload PDF
curl -X POST http://localhost:8000/upload \
  -F "file=@manual.pdf" \
  -F "session_id=<session_id>"

# Query
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "How do I operate the CNC machine?",
    "session_id": "<session_id>",
    "top_k": 5
  }'
```

## Running Tests

### Unit Tests
```bash
cd backend
pytest tests/test_backend.py -v
```

### With Coverage
```bash
pytest tests/test_backend.py --cov=. --cov-report=html
```

### Specific Tests
```bash
# PDF Processing Tests
pytest tests/test_backend.py::TestPDFProcessing -v

# Embedding Tests
pytest tests/test_backend.py::TestEmbeddings -v

# RAG Pipeline Tests
pytest tests/test_backend.py::TestRAGPipeline -v
```

## RAG Evaluation

### Running Evaluation

```python
from backend.evaluation.evaluator import RAGEvaluator, HallucinationDetector

evaluator = RAGEvaluator()

# Evaluate response
metrics = evaluator.evaluate_response(
    query="How do I maintain the machine?",
    ground_truth="Maintenance should be done every 500 hours",
    retrieved_context=["Regular maintenance...", "Every 500 hours..."],
    generated_answer="The machine requires maintenance every 500 hours"
)

print(f"Faithfulness: {metrics.faithfulness}")
print(f"Answer Relevancy: {metrics.answer_relevancy}")
print(f"Context Precision: {metrics.context_precision}")
print(f"Context Recall: {metrics.context_recall}")
print(f"Average Score: {metrics.average_score}")

# Detect hallucinations
detector = HallucinationDetector()
result = detector.detect_hallucination(
    retrieved_context=context,
    generated_answer=answer
)
print(f"Hallucinations: {result['hallucination_count']}")
```

## Production Deployment

### Google Cloud Run

```bash
# Create .gcloudignore
echo "venv/" > .gcloudignore
echo "node_modules/" >> .gcloudignore
echo ".env" >> .gcloudignore

# Deploy
gcloud run deploy manufacturing-rag \
  --source . \
  --platform managed \
  --region us-central1 \
  --memory 4Gi \
  --timeout 3600 \
  --set-env-vars GEMINI_API_KEY=<your_key>
```

### AWS ECS

```bash
# Build and push image
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <account>.dkr.ecr.us-east-1.amazonaws.com

docker tag manufacturing-rag:latest <account>.dkr.ecr.us-east-1.amazonaws.com/manufacturing-rag:latest
docker push <account>.dkr.ecr.us-east-1.amazonaws.com/manufacturing-rag:latest
```

### Kubernetes

```bash
# Create secrets
kubectl create secret generic rag-secrets --from-literal=GEMINI_API_KEY=<key>

# Deploy
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml

# Check status
kubectl get pods -l app=manufacturing-rag
kubectl logs -f deployment/manufacturing-rag
```

## Troubleshooting

### API Connection Issues
- Verify backend is running: `curl http://localhost:8000/health`
- Check CORS configuration in `.env`
- Check firewall rules

### PDF Processing Errors
- Ensure PDF is valid and not corrupted
- For scanned PDFs, enable OCR: `ENABLE_OCR=true`
- Install Tesseract: `apt-get install tesseract-ocr`

### Slow Responses
- Reduce `TOP_K_RETRIEVAL` value
- Disable reranking: `ENABLE_RERANKING=false`
- Increase `LLM_TEMPERATURE` for faster responses

### Out of Memory
- Reduce `CHUNK_SIZE`
- Reduce `EMBEDDING_BATCH_SIZE`
- Use smaller embedding model

### No Answers from Documents
- Increase `TOP_K_RETRIEVAL`
- Enable `ENABLE_HYBRID_SEARCH`
- Check if documents are actually ingested via `/system-info`
- Verify query is clear and specific

## Performance Metrics

### Target Performance
- Document ingestion: < 5 seconds per page
- Query response: < 3 seconds
- Embedding generation: < 100ms per query
- Reranking: < 200ms

### Monitoring
- Check logs: `tail -f logs/app.log`
- API metrics available at: `/system-info`
- Chat history: `/session/{id}/history`

## Features

✅ PDF Upload and Processing
✅ RAG with Semantic Search
✅ Reranking for Better Accuracy
✅ Hybrid Search (Semantic + BM25)
✅ Source Citations
✅ Chat History Management
✅ Anti-Hallucination Prompts
✅ Evaluation Metrics (RAGAS)
✅ OCR Support for Scanned PDFs
✅ Multiple LLM Support (Gemini, OpenAI)
✅ Production-Ready Docker Setup
✅ Comprehensive API Documentation

## Architecture

```
Frontend (React + Tailwind)
         ↓
Backend (FastAPI)
         ↓
RAG Pipeline
    ↙    ↓    ↘
   PDF   ↓   LLM
   |     ↓    |
   ↓  Vector Store
   └─→ Embeddings
        (ChromaDB)
```

## Support & Troubleshooting

For issues or questions:
1. Check logs: `docker logs manufacturing-rag-backend`
2. Review API docs: `http://localhost:8000/docs`
3. Test endpoints: Use provided cURL examples
4. Run tests: `pytest tests/ -v`

## License

MIT License - See LICENSE file
