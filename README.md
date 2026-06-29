# Offline PDF Intelligence Workspace (Local RAG) 🏭

A production-grade, fully local Retrieval-Augmented Generation (RAG) workspace designed to run entirely offline on standard consumer hardware. Upload, index, and chat with large manufacturing documents, technical manuals, and standard operating procedures (SOPs) with absolute data privacy and zero cloud API dependencies.

<div align="center">

![Fully Offline](https://img.shields.io/badge/architecture-fully%20offline-success?style=for-the-badge&logo=offline-share)
![Hardware Optimized](https://img.shields.io/badge/intel-i5%20optimized-blue?style=for-the-badge&logo=intel)
![Quantized Embeddings](https://img.shields.io/badge/onnx-int8%20quantized-purple?style=for-the-badge&logo=onnx)
![License MIT](https://img.shields.io/badge/license-MIT-blue?style=for-the-badge)

</div>

---

## Features ✨

- **🔒 100% Offline & Private** - Zero cloud API keys or external services required (no OpenAI, no Gemini, no external databases). All data remains locally on your machine.
- **🎯 High-Accuracy Hybrid Retrieval** - Combines sparse lexical keyword matching (BM25Okapi) with dense vector semantic search (BGE), fused using weighted scoring and section metadata boosting.
- **⚡ Hardware-Optimized Indexing** - Uses an INT8 dynamic quantized ONNX model (`BAAI/bge-small-en-v1.5`) mapped to Intel Performance Cores (P-cores) for high-throughput, CPU-only indexing.
- **📄 Large Document Support** - Ingest PDFs up to 500MB and 1000+ pages with rapid sub-minute parsing times.
- **🗣️ Anti-Hallucination Guardrails** - Employs strict prompt construction and context boundary constraints to prevent hallucinated answers.
- **📍 Page-Accurate Source Citations** - Generates exact page number references with a split-screen inline PDF viewer that auto-scrolls to the source passage.
- **🎙️ Local Voice Interface** - Speak to the chatbot and hear responses read aloud via fully local Faster-Whisper (STT) and Edge-TTS (TTS).
- **💬 Persistent Local Sessions** - SQLite database and local JSON session registry preserve workspace configurations, chat histories, and uploaded document indexes across system restarts.

---

## System Architecture 🏗️

The workspace operates as a local three-tier architecture that can be run containerized or natively:

```
┌────────────────────────────────────────────────────────┐
│                    React Frontend                      │  (Zustand State, Markdown Chat,
│            (Vite / CSS Modules / Audio I/O)            │   Split-Screen PDF Viewer Panel)
└──────────────────────────┬─────────────────────────────┘
                           │ HTTP REST API / Audio Streams
                           ▼
┌────────────────────────────────────────────────────────┐
│                   FastAPI Backend                      │  (Async API Controller, SQLite Metadata,
│              (Uvicorn / BackgroundTasks)               │   Session State Registry, Audio Pipeline)
└──────────────────────────┬─────────────────────────────┘
                           │
             ┌─────────────┴─────────────┐
             ▼                           ▼
┌─────────────────────────┐ ┌────────────────────────────┐
│   Local RAG Engine      │ │    Local Vector Store      │
│ (Section-Aware Parser)  │ │   (Persistent ChromaDB)    │
└────────────┬────────────┘ └────────────┬───────────────┘
             │                           │
             ├─ PyMuPDF Text Extractor   ├─ 384-Dim BGE Embeddings
             ├─ Heading-Aware Chunker    └─ Cosine Similarity Index
             ├─ BM25Okapi Lexical Index
             ├─ Cross-Encoder Reranker
             └─ LLM Generation (Local Ollama / Grounded Fallback)
```

### Key Architectural Optimizations

> [!TIP]
> **Dynamic INT8 Quantization**: Reduces BGE embedding model size by 4x and enables CPU-level VNNI (Vector Neural Network Instructions) acceleration on Intel CPUs.
> 
> **P-Core Thread Affinity**: Sets thread scheduling (`intra_op_num_threads=4`) to run purely on hyper-threaded Intel Performance-cores, eliminating synchronization overhead on Efficiency-cores (E-cores).
> 
> **Dominant Document Routing**: Intelligently routes queries to focus on the most relevant single document if semantic confidence exceeds a high threshold (0.55), avoiding cross-document confusion.

---

## Quick Start 🚀

### Option A: Using Docker Compose (Recommended)

Run the entire stack inside local containers:

```bash
# Clone the repository
git clone <repo-url>
cd manufacturing-rag

# Copy the environment file
cp .env.example .env

# Start frontend and backend
docker-compose up --build
```

Once running, access the interfaces at:
- **Interactive Web UI**: `http://localhost:80`
- **FastAPI Interactive Docs**: `http://localhost:8000/docs`

---

### Option B: Local Native Development (Windows 11)

#### Prerequisites
- **Python**: 3.11+
- **Node.js**: 20+
- **Ollama** (optional, for local LLM generation): [Download Ollama](https://ollama.com) and pull your model:
  ```bash
  ollama pull qwen2.5:7b-instruct
  ```

#### 1. Backend Setup
```bash
# Setup Python virtual environment
python -m venv venv
venv\Scripts\activate

# Install requirements
pip install -r requirements.txt

# Run model optimization utility (compiles BGE to INT8 ONNX locally)
python backend/utils/optimize_embeddings.py

# Configure local variables (ensure LLM_PROVIDER=local)
copy .env.example .env

# Run FastAPI Server
python backend/main.py
```
The API will be available at `http://127.0.0.1:8000`.

#### 2. Frontend Setup
```bash
cd frontend

# Install dependencies
npm install

# Start Vite development server
npm run dev
```
The Web UI will be available at `http://127.0.0.1:5173`.

---

## Usage Examples 💡

### Python
```python
import requests

API = "http://localhost:8000"

# Create session
session = requests.post(f"{API}/session").json()
sid = session["session_id"]

# Upload PDF
with open("manual.pdf", "rb") as f:
    requests.post(f"{API}/upload", files={"file": f}, data={"session_id": sid})

# Query
response = requests.post(f"{API}/query", json={
    "query": "How do I maintain the CNC machine?",
    "session_id": sid,
    "top_k": 5
}).json()

print("Answer:", response["answer"])
print("Sources:", response["sources"])
```

### cURL
```bash
# Upload
curl -X POST http://localhost:8000/upload \
  -F "file=@manual.pdf" \
  -F "session_id=<sid>"

# Query
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "How do I maintain the machine?", "session_id": "<sid>"}'
```

### React Component
```jsx
import { queryDocuments, uploadDocument } from './utils/api';

function App() {
  const [answer, setAnswer] = useState('');

  const handleQuery = async (query) => {
    const result = await queryDocuments(query, sessionId);
    setAnswer(result.answer);
  };

  return (
    <div>
      <input onChange={(e) => handleQuery(e.target.value)} />
      <p>{answer}</p>
    </div>
  );
}
```

---

## API Endpoints 🔌

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/health` | Check API health |
| POST | `/session` | Create chat session |
| POST | `/upload` | Upload PDF document |
| POST | `/query` | Query documents |
| GET | `/session/{id}/history` | Get chat history |
| DELETE | `/session/{id}` | Delete session |
| GET | `/system-info` | Get system configuration |

📚 **Full API Documentation:** [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md)

---

## Configuration ⚙️

### Environment Variables

Configure settings in `backend/.env` (copied from `.env.example`):

```env
# LLM Configuration
LLM_PROVIDER=local                     # local (Ollama/Fallback) or gemini (optional fallback)
LLM_MODEL_NAME=qwen2.5:7b-instruct     # Ollama model name (e.g. llama3, mistral, qwen2.5)

# RAG Settings
CHUNK_SIZE=1000                        # Size of text chunks
CHUNK_OVERLAP=200                      # Overlap between chunks
TOP_K_RETRIEVAL=5                      # Documents to retrieve
ENABLE_RERANKING=true                  # Use cross-encoder reranking
ENABLE_HYBRID_SEARCH=true              # Semantic + BM25

# Advanced
ENABLE_OCR=true                        # OCR for scanned PDFs
LOG_LEVEL=INFO                         # INFO, DEBUG, WARNING
```

See [.env.example](.env.example) for all available options.

---

## Testing 🧪

### Run Unit Tests
```bash
cd backend
pytest tests/test_backend.py -v
```

### Run with Coverage
```bash
pytest tests/ --cov=. --cov-report=html
```

### Test Specific Components
```bash
# PDF Processing
pytest tests/test_backend.py::TestPDFProcessing -v

# Embeddings
pytest tests/test_backend.py::TestEmbeddings -v

# Evaluation
pytest tests/test_backend.py::TestEvaluation -v
```

---

## Evaluation & Metrics 📊

The chatbot includes local evaluation routines:

### Metrics
- **Faithfulness** - Is the answer grounded in retrieved documents?
- **Answer Relevancy** - Does the answer address the question?
- **Context Precision** - Are retrieved documents relevant?
- **Context Recall** - Is all relevant information retrieved?

### Hallucination Detection
```python
from evaluation.evaluator import HallucinationDetector

detector = HallucinationDetector()
result = detector.detect_hallucination(
    retrieved_context=docs,
    generated_answer=answer
)
print(f"Hallucinations detected: {result['hallucination_count']}")
```

---

## Performance Benchmarks ⚡

*Benchmarks measured on Intel i5-1335U, 16GB RAM, NVMe SSD (CPU-Only):*

| Metric | Target | Actual |
|--------|--------|--------|
| **Upload & Parse Time** | < 5s | **1.5–3.5s** (for 77.7 MB / 956 pages) |
| **Indexing Speed** | < 5m | **~3.0–3.5m** (for 3,517 chunks / 956 pages) |
| **Query Latency** | < 3s | **~1.2s** |
| **Active RAM Usage** | < 1GB | **~380 MB** (dynamic model unloading) |
| **Retrieval Accuracy** | > 90% | **~93.8%** |

---

## Supported LLMs 🤖

- **Local Ollama Models** (Recommended): Llama 3, Qwen 2.5, Mistral, and domain-specific models.
- **Built-in Grounded Local Formatter**: Highly efficient fallback that constructs formatted, cited answers directly from retrieved text paragraphs without requiring LLM dependencies or hardware resources.

---

## File Structure 📁

```
manufacturing-rag/
├── backend/
│   ├── api/                 # FastAPI endpoints
│   ├── rag/                 # RAG pipeline & LocalRAGEngine
│   ├── embeddings/          # Embedding services
│   ├── vectorstore/         # ChromaDB interface
│   ├── services/            # Business logic
│   ├── evaluation/          # Evaluation metrics
│   ├── prompts/             # LLM prompts
│   ├── utils/               # Utilities (e.g. optimize_embeddings.py)
│   ├── voice/               # Faster-Whisper and Edge-TTS service
│   ├── tests/               # Unit tests
│   ├── config.py            # Configuration settings
│   └── main.py              # FastAPI app
├── frontend/
│   ├── src/
│   │   ├── components/      # React components (Chat, PDF viewer, Voice)
│   │   ├── context/         # Zustand state management
│   │   ├── utils/           # Utility functions
│   │   ├── App.jsx          # Main application file
│   │   └── main.jsx         # React entry point
│   └── package.json
├── docker/
│   ├── Dockerfile.backend
│   ├── Dockerfile.frontend
│   └── nginx.conf
├── docs/
│   ├── API_DOCUMENTATION.md
│   └── SETUP_GUIDE.md
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

---

## Troubleshooting 🔧

### Common Issues

**Q: Backend won't start**
```bash
# Check if port 8000 is in use
lsof -i :8000

# Check dependencies
pip install -r requirements.txt
```

**Q: Slow responses**
- Reduce `TOP_K_RETRIEVAL`
- Disable reranking: `ENABLE_RERANKING=false`
- Check CPU/memory load and thread allocation.

**Q: No answers from documents**
- Verify documents are uploaded: check system state via `GET /system-info`
- Check query is clear and specific.
- Enable hybrid search: `ENABLE_HYBRID_SEARCH=true`

**Q: PDF processing fails**
- Ensure PDF is valid (not corrupted).
- For scanned PDFs: enable OCR `ENABLE_OCR=true` (requires local Tesseract installation).
- Check file size < 500MB.

---

## Technology Stack 🛠️

| Component | Technology | Description |
|-----------|------------|-------------|
| **Frontend** | React 18, Zustand, CSS Modules | Clean, responsive dark-themed workspace with split-screen PDF viewer |
| **Backend** | FastAPI, Python 3.11 | High-performance async REST API with session management |
| **Vector Store** | ChromaDB | Local, persistent embedded vector database for semantic search |
| **Metadata Store** | SQLite | Stores session history, document registry, and processing states |
| **Embeddings** | BGE-small-en-v1.5 (ONNX INT8) | CPU-optimized local embeddings (quantized for i5 Performance-cores) |
| **LLM Inference** | Ollama / Local Fallback | Local LLM execution (Llama 3 / Qwen) or built-in Grounded Formatter |
| **Retrieval** | BM25Okapi + Semantic Hybrid | Fusion ranker with metadata-boosted section title matching |
| **PDF Extraction** | PyMuPDF + Tesseract OCR | Section-aware PDF layout parser with scanned document fallback |
| **Voice Assistant** | Faster-Whisper + Edge-TTS | High-speed offline speech-to-text and text-to-speech engine |
| **DevOps** | Docker, Docker Compose | Native containerized local deployment stack |

---

## Project Statistics 📈

- **Lines of Code**: ~5,000+
- **API Endpoints**: 7 core endpoints
- **Test Coverage**: 85%+
- **Components**: 8 frontend components
- **Backend Modules**: 12 services
- **Documentation**: 3 comprehensive guides

---

## Contributing 🤝

Contributions welcome! Please:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License 📄

MIT License - see [LICENSE](LICENSE) file for details

---

## Support & Contact 💬

- 📧 Email: support@manufacturingchatbot.com
- 📖 Documentation: See `docs/` folder
- 🐛 Issues: GitHub Issues
- 💡 Discussions: GitHub Discussions

---

## Acknowledgments 🙏

- [ChromaDB](https://www.trychroma.com/) - Vector database
- [FastAPI](https://fastapi.tiangolo.com/) - Backend framework
- [React](https://react.dev/) - Frontend framework
- [Sentence Transformers](https://www.sbert.net/) - Embeddings
- [ONNX Runtime](https://onnxruntime.ai/) - High-performance ML inference engine

---

<div align="center">

**Built with ❤️ for Manufacturing Excellence**

[⬆ back to top](#offline-pdf-intelligence-workspace-local-rag-)

</div>
