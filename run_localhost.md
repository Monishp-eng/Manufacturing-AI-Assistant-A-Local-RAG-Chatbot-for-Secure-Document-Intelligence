# Localhost Execution Runbook - Manufacturing RAG Chatbot

This runbook details how to configure, execute, and verify the Manufacturing RAG AI Chatbot project entirely on `localhost`.

---

## 🏗️ System Requirements

- **Python**: 3.11+ (verified working with Python 3.11.9)
- **Node.js**: 20+ (verified working with Node 20+)
- **FFmpeg**: Required for voice processing (STT webm/ogg transcoding)
- **Tesseract-OCR**: Optional (required for scanned PDF OCR fallback)

---

## ⚙️ Configuration Setup

Verify that you have a valid `.env` file at the `backend/` directory level. Below is the verified default configuration:

```env
API_HOST=127.0.0.1
API_PORT=8000
DEBUG=true
LOG_LEVEL=INFO
LOG_FORMAT=json

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
FRONTEND_URL=http://localhost:5173

DATA_DIR=backend/data
UPLOAD_DIR=backend/data/uploads
SESSION_DIR=backend/data/sessions
CHROMA_DB_PATH=backend/data/chroma
DOCUMENT_INDEX_PATH=backend/data/documents.json
CHROMA_COLLECTION_NAME=manufacturing_documents
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
RERANKER_MODEL=BAAI/bge-reranker-large

CHUNK_SIZE=500
CHUNK_OVERLAP=100
TOP_K_INITIAL_RETRIEVAL=20
TOP_K_RETRIEVAL=5
SEMANTIC_WEIGHT=0.6
BM25_WEIGHT=0.4
RETRIEVAL_SCORE_THRESHOLD=0.2
MAX_UPLOAD_SIZE_MB=500

LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-flash-latest
LLM_TEMPERATURE=0.2
LLM_MAX_OUTPUT_TOKENS=1024
GEMINI_TIMEOUT_SECONDS=30
GEMINI_MAX_RETRIES=3
ENABLE_LOCAL_FALLBACK=true
ALLOWED_FILE_TYPES=pdf
```

---

## 🚀 Execution Instructions

Follow these steps in separate terminals to start the RAG AI chatbot locally.

### Step 1: Start the Backend API

1. Open a PowerShell/Terminal window in the project root directory (`c:\Users\Monish P\Downloads\CHATBOT\manufacturing-rag`).
2. Activate the Python virtual environment:
   ```powershell
   .\venv\Scripts\activate
   ```
3. Run the FastAPI development server:
   ```powershell
   python backend/main.py
   ```
4. Verify the backend is online by opening `http://127.0.0.1:8000` or the Interactive API docs at `http://127.0.0.1:8000/docs`.

### Step 2: Start the Frontend UI

1. Open a second PowerShell/Terminal window in the project frontend directory (`c:\Users\Monish P\Downloads\CHATBOT\manufacturing-rag\frontend`).
2. Run the Vite development server:
   ```bash
   npm run dev
   ```
3. Open `http://localhost:5173` in your browser.

---

## 🧪 Automated Testing

To run the complete suite of unit and integration tests:

1. Open a PowerShell/Terminal in the project root directory.
2. Execute the tests through the virtual environment runner:
   ```powershell
   .\venv\Scripts\python -m pytest backend/tests/ -v
   ```
3. All 16 tests will run and pass successfully.

---

## 🔍 Manual End-to-End Verification

Once both the backend and frontend are running, you can verify the systems end-to-end:

1. **Upload Manufacturing Manual**:
   - On the frontend dashboard, click **Select PDF** under "Upload PDF" and select any manufacturing SOP or manual.
   - The document is processed, parsed section-by-section, converted to vector embeddings, and indexed into local ChromaDB.
2. **Retrieve with Context**:
   - In the **Chat** panel, submit a question (e.g., *"How do I operate the machine?"*).
   - The hybrid retrieval system will retrieve the most relevant page chunks using a combined Semantic + BM25 score.
3. **Structured Responses & Citations**:
   - The chatbot displays the answer clearly structured, showing citations (document name, page number) and a confidence score indicator.
4. **Safety Intent & Emergency Detection**:
   - Submit an emergency keyword like *"emergency stop"* or *"evacuate"* or use **Hold to Talk** voice recorder.
   - The safety detection module will bypass retriever latency and instantly override with an emergency-stop response template.
5. **Speech Synthesis**:
   - Any query answered by voice query yields audio playback on the frontend via edge-tts synthesis.
