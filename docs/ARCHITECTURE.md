# Manufacturing RAG Chatbot - Architecture Overview

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    User Interface Layer                      │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         React Frontend (Tailwind CSS)                 │   │
│  │  - Document Upload Component                         │   │
│  │  - Chat Interface Component                          │   │
│  │  - Document List Component                           │   │
│  │  - System Info Component                             │   │
│  └──────────────────────────────────────────────────────┘   │
└───────────────────────┬────────────────────────────────────┘
                        │ HTTP REST API
                        ▼
┌─────────────────────────────────────────────────────────────┐
│                    API Layer (FastAPI)                       │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         FastAPI Application Server                    │   │
│  │  - Authentication & Authorization                    │   │
│  │  - Request Validation                                │   │
│  │  - CORS & Security Headers                           │   │
│  │  - Rate Limiting                                     │   │
│  └──────────────────────────────────────────────────────┘   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         API Endpoints                                 │   │
│  │  - /health, /session, /upload                        │   │
│  │  - /query, /history, /system-info                    │   │
│  └──────────────────────────────────────────────────────┘   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         Session Manager                               │   │
│  │  - Session lifecycle management                      │   │
│  │  - Chat history persistence                          │   │
│  └──────────────────────────────────────────────────────┘   │
└───────────────────────┬────────────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
   [PDF Input]    [RAG Pipeline]  [Database]
        │               │               │
        ▼               ▼               ▼
┌──────────────────────────────────────────────────────────────┐
│                   Processing Layer                           │
│                                                              │
│  ┌────────────────────────────────────────────────────────┐ │
│  │           PDF Processor Service                        │ │
│  │  - PDF text extraction (PyMuPDF)                      │ │
│  │  - OCR for scanned PDFs (Tesseract)                   │ │
│  │  - Text cleaning & normalization                      │ │
│  │  - Recursive chunking (700 chars, 150 overlap)        │ │
│  └────────────────────────────────────────────────────────┘ │
│                         ↓                                    │
│  ┌────────────────────────────────────────────────────────┐ │
│  │        Embeddings Service                              │ │
│  │  - Sentence Transformers (BAAI/bge-large-en-v1.5)    │ │
│  │  - Batch embedding generation                         │ │
│  │  - Similarity calculations                            │ │
│  └────────────────────────────────────────────────────────┘ │
│                         ↓                                    │
│  ┌────────────────────────────────────────────────────────┐ │
│  │        Vector Store Service (ChromaDB)                 │ │
│  │  - Vector storage & indexing                          │ │
│  │  - Similarity search                                  │ │
│  │  - Metadata filtering                                 │ │
│  │  - Persistence management                             │ │
│  └────────────────────────────────────────────────────────┘ │
│                         ↓                                    │
│  ┌────────────────────────────────────────────────────────┐ │
│  │        RAG Pipeline                                    │ │
│  │  - Query embedding generation                         │ │
│  │  - Semantic search + BM25 hybrid retrieval            │ │
│  │  - Reranking (BGE Cross-Encoder)                      │ │
│  │  - Context formatting                                 │ │
│  └────────────────────────────────────────────────────────┘ │
│                         ↓                                    │
│  ┌────────────────────────────────────────────────────────┐ │
│  │        LLM Service                                     │ │
│  │  - LLM API integration (Gemini/OpenAI)                │ │
│  │  - Anti-hallucination prompting                       │ │
│  │  - Response generation                                │ │
│  │  - Source citation                                    │ │
│  └────────────────────────────────────────────────────────┘ │
│                         ↓                                    │
│  ┌────────────────────────────────────────────────────────┐ │
│  │        Response Formatter                              │ │
│  │  - Answer + sources + metadata                        │ │
│  │  - Relevance scores                                   │ │
│  │  - Timestamp & session tracking                       │ │
│  └────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
                        │
        ┌───────────────┴───────────────┐
        ▼                               ▼
    [JSON Response]            [Evaluation Module]
        │                               │
        ▼                               ▼
┌──────────────────────────────────────────────────────────────┐
│                  Evaluation & Testing Layer                  │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Evaluation Metrics                                    │ │
│  │  - Faithfulness (RAGAS)                               │ │
│  │  - Answer Relevancy (RAGAS)                           │ │
│  │  - Context Precision (RAGAS)                          │ │
│  │  - Context Recall (RAGAS)                             │ │
│  └────────────────────────────────────────────────────────┘ │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Hallucination Detection                               │ │
│  │  - Coverage analysis                                  │ │
│  │  - Unsupported claim detection                        │ │
│  │  - Confidence scoring                                 │ │
│  └────────────────────────────────────────────────────────┘ │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Unit Tests & Integration Tests                        │ │
│  │  - PDF processing tests                               │ │
│  │  - Embedding tests                                    │ │
│  │  - RAG pipeline tests                                 │ │
│  │  - API endpoint tests                                 │ │
│  └────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
```

## Data Flow Diagram

```
User Input (Query)
        ↓
Query Validation
        ↓
Session Lookup
        ↓
Query Embedding Generation
        ↓
Vector Store Search (Semantic + BM25)
        ↓
Reranking (Cross-Encoder)
        ↓
Top-K Documents Retrieved
        ↓
Context Formatting
        ↓
LLM Prompting (Anti-Hallucination)
        ↓
Response Generation
        ↓
Source Citation Extraction
        ↓
Response Formatting (JSON)
        ↓
Session History Update
        ↓
Response to User
```

## Component Interaction

### Document Ingestion Flow
```
PDF Upload
    ↓
File Validation
    ↓
PDF Processing (PDFProcessor)
    ├─ Text Extraction
    ├─ OCR (if scanned)
    └─ Chunking
    ↓
Embedding Generation (EmbeddingsService)
    ├─ Batch Processing
    └─ Dimension Reduction
    ↓
Vector Storage (VectorStoreService)
    ├─ Metadata Association
    ├─ Index Update
    └─ Persistence
    ↓
Ingestion Complete
```

### Query Processing Flow
```
User Query
    ↓
Query Validation (QueryValidator)
    ↓
Session Verification
    ↓
Query Embedding (EmbeddingsService)
    ↓
Semantic Search (VectorStoreService)
    ↓
BM25 Search (HybridSearchService)
    ↓
Results Combination
    ↓
Reranking (RerankerService)
    ↓
Context Formatting
    ↓
LLM Request (LLMService)
    ├─ System Prompt (Anti-Hallucination)
    ├─ Context Injection
    └─ Query Submission
    ↓
LLM Response
    ↓
Response Parsing & Validation
    ↓
Source Citation Extraction
    ↓
Session Update
    ↓
Response to User
```

## Storage Architecture

```
┌─────────────────────────────────────┐
│     ChromaDB Vector Store           │
│  ┌─────────────────────────────────┐│
│  │ Collections:                    ││
│  │ - manufacturing_docs (active)   ││
│  │                                 ││
│  │ Per Document:                   ││
│  │ - Vector Embeddings             ││
│  │ - Chunk Content                 ││
│  │ - Metadata:                     ││
│  │   * source (filename)           ││
│  │   * page number                 ││
│  │   * chunk_index                 ││
│  │   * upload_date                 ││
│  └─────────────────────────────────┘│
└─────────────────────────────────────┘
         ↓
┌─────────────────────────────────────┐
│      Session Storage (JSON)          │
│  ┌─────────────────────────────────┐│
│  │ Sessions/                       ││
│  │ └─ {session_id}.json:           ││
│  │    * session_id                 ││
│  │    * created_at                 ││
│  │    * updated_at                 ││
│  │    * messages[]                 ││
│  │    * documents[]                ││
│  └─────────────────────────────────┘│
└─────────────────────────────────────┘
         ↓
┌─────────────────────────────────────┐
│      PDF Storage                    │
│  /data/uploads/                     │
│  ├─ {file_id}_filename.pdf         │
│  ├─ {file_id}_filename.pdf         │
│  └─ ...                             │
└─────────────────────────────────────┘
```

## Scalability Architecture

```
┌────────────────────────────────────────┐
│         Load Balancer                  │
│      (nginx / Cloud LB)                │
└────────────────┬───────────────────────┘
                 │
    ┌────────────┼────────────┐
    ▼            ▼            ▼
┌────────┐  ┌────────┐  ┌────────┐
│Backend │  │Backend │  │Backend │
│  Pod 1 │  │  Pod 2 │  │  Pod 3 │
└────────┘  └────────┘  └────────┘
    │            │            │
    └────────────┼────────────┘
                 │
        ┌────────┴────────┐
        ▼                 ▼
    ┌────────────────────────────┐
    │  Shared Vector Store       │
    │  (ChromaDB Cluster)        │
    └────────────────────────────┘
```

## Security Architecture

```
┌─────────────────────────────────┐
│      User/API Client            │
└────────────┬────────────────────┘
             │
    ┌────────▼────────┐
    │  HTTPS/TLS      │
    └────────┬────────┘
             │
┌────────────▼────────────────────┐
│  Authentication & Authorization │
│  - API Key validation           │
│  - Rate limiting                │
│  - CORS validation              │
└────────────┬────────────────────┘
             │
┌────────────▼────────────────────┐
│  Input Validation               │
│  - File type checking           │
│  - Size validation              │
│  - Query sanitization           │
└────────────┬────────────────────┘
             │
┌────────────▼────────────────────┐
│  Application Layer              │
│  - Error handling               │
│  - Audit logging                │
│  - Secret management            │
└────────────┬────────────────────┘
             │
┌────────────▼────────────────────┐
│  Data Security                  │
│  - Encrypted storage            │
│  - Secure API keys (env vars)   │
│  - Session isolation            │
└─────────────────────────────────┘
```

## Technology Stack Details

### Backend Stack
- **Framework**: FastAPI (async web framework)
- **Server**: Uvicorn (ASGI server)
- **Database**: ChromaDB (vector DB), JSON (sessions)
- **AI/ML**: LangChain, Sentence Transformers, Cross-Encoders
- **PDF**: PyMuPDF, Tesseract
- **LLM**: Google Gemini API, OpenAI API

### Frontend Stack
- **Framework**: React 18
- **Styling**: Tailwind CSS
- **State**: Zustand
- **HTTP**: Axios
- **Build**: Vite
- **Markdown**: React-Markdown

### DevOps Stack
- **Containerization**: Docker
- **Orchestration**: Docker Compose, optional Kubernetes
- **CI/CD**: GitHub Actions (example)
- **Deployment**: Cloud Run, ECS, AKS, EKS

---

For detailed technical information, see the documentation files.
