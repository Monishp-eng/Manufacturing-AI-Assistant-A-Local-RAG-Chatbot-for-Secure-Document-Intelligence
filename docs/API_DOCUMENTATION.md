# Manufacturing RAG Chatbot - API Documentation

## Base URL
```
http://localhost:8000
```

## Authentication
Currently no authentication required. For production, add API key authentication.

## Response Format

All endpoints return JSON responses with consistent structure:

### Success Response
```json
{
  "status": "success",
  "data": {...}
}
```

### Error Response
```json
{
  "status": "error",
  "error_code": "VALIDATION_ERROR",
  "message": "Error description",
  "details": {...}
}
```

## Endpoints Reference

### 1. Health Check
Check if API is running and healthy.

**Endpoint:** `GET /health`

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-15T10:30:00Z",
  "version": "1.0.0",
  "components": {
    "rag_pipeline": "ready",
    "session_manager": "ready"
  }
}
```

**Status Codes:**
- `200` - Service is healthy
- `500` - Service is unhealthy

---

### 2. Create Session
Create a new chat session.

**Endpoint:** `POST /session`

**Parameters:** None

**Response:**
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "created_at": "2024-01-15T10:30:00Z"
}
```

**Status Codes:**
- `200` - Session created successfully
- `500` - Failed to create session

**Example:**
```bash
curl -X POST http://localhost:8000/session
```

---

### 3. Upload Document
Upload a PDF document for ingestion into the RAG system.

**Endpoint:** `POST /upload`

**Parameters:**
- `file` (required, multipart/form-data): PDF file
- `session_id` (optional, string): Session ID to associate with upload

**Response:**
```json
{
  "status": "success",
  "document_id": "550e8400-e29b-41d4-a716-446655440001",
  "filename": "manufacturing_manual.pdf",
  "chunks_created": 156,
  "pages": 42,
  "upload_time": "2024-01-15T10:30:00Z"
}
```

**Status Codes:**
- `200` - Document uploaded and processed
- `400` - Invalid file or validation error
- `413` - File too large
- `500` - Server error

**Constraints:**
- Maximum file size: 500MB
- Supported formats: PDF only
- Maximum concurrent uploads: 5

**Example:**
```bash
curl -X POST http://localhost:8000/upload \
  -F "file=@manufacturing_manual.pdf" \
  -F "session_id=550e8400-e29b-41d4-a716-446655440000"
```

---

### 4. Query Documents
Query uploaded documents using RAG.

**Endpoint:** `POST /query`

**Request Body:**
```json
{
  "query": "How do I operate the CNC machine?",
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "top_k": 5
}
```

**Parameters:**
- `query` (required, string): User question
  - Min length: 3 characters
  - Max length: 1000 characters
- `session_id` (optional, string): Session ID (creates new if not provided)
- `top_k` (optional, integer): Number of documents to retrieve (default: 5)

**Response:**
```json
{
  "answer": "To operate the CNC machine, follow these steps... According to the manual on page 15, you must...",
  "sources": [
    {
      "document": "manufacturing_manual.pdf",
      "page": 15,
      "chunk_index": 3
    },
    {
      "document": "manufacturing_manual.pdf",
      "page": 18,
      "chunk_index": 5
    }
  ],
  "query": "How do I operate the CNC machine?",
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "timestamp": "2024-01-15T10:35:00Z",
  "retrieval_scores": [0.92, 0.87, 0.84, 0.81, 0.78]
}
```

**Status Codes:**
- `200` - Query processed successfully
- `400` - Invalid query or validation error
- `404` - Session not found
- `500` - Server error

**Response Fields:**
- `answer`: Generated answer from LLM
- `sources`: List of source documents with citations
- `query`: Original query
- `session_id`: Associated session ID
- `timestamp`: Response timestamp
- `retrieval_scores`: Relevance scores for retrieved documents

**Example:**
```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "How do I operate the CNC machine?",
    "session_id": "550e8400-e29b-41d4-a716-446655440000",
    "top_k": 5
  }'
```

---

### 5. Get Chat History
Retrieve conversation history for a session.

**Endpoint:** `GET /session/{session_id}/history`

**Parameters:**
- `session_id` (path, required): Session ID

**Response:**
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "messages": [
    {
      "role": "user",
      "content": "How do I operate the CNC machine?",
      "timestamp": "2024-01-15T10:35:00Z"
    },
    {
      "role": "assistant",
      "content": "To operate the CNC machine...",
      "timestamp": "2024-01-15T10:35:05Z",
      "sources": [
        {
          "document": "manual.pdf",
          "page": 15,
          "chunk_index": 3
        }
      ]
    }
  ],
  "created_at": "2024-01-15T10:30:00Z",
  "updated_at": "2024-01-15T10:35:05Z"
}
```

**Status Codes:**
- `200` - History retrieved successfully
- `404` - Session not found
- `500` - Server error

**Example:**
```bash
curl http://localhost:8000/session/550e8400-e29b-41d4-a716-446655440000/history
```

---

### 6. Delete Session
Delete a chat session and all associated data.

**Endpoint:** `DELETE /session/{session_id}`

**Parameters:**
- `session_id` (path, required): Session ID

**Response:**
```json
{
  "status": "success",
  "message": "Session 550e8400-e29b-41d4-a716-446655440000 deleted"
}
```

**Status Codes:**
- `200` - Session deleted successfully
- `404` - Session not found
- `500` - Server error

**Example:**
```bash
curl -X DELETE http://localhost:8000/session/550e8400-e29b-41d4-a716-446655440000
```

---

### 7. Get System Information
Get detailed information about the RAG system configuration.

**Endpoint:** `GET /system-info`

**Response:**
```json
{
  "embeddings_model": {
    "model_name": "BAAI/bge-large-en-v1.5",
    "embedding_dimension": 1024
  },
  "llm_model": {
    "provider": "gemini",
    "model": "gemini-1.5-pro",
    "temperature": 0.1,
    "max_tokens": 2048
  },
  "vector_store_stats": {
    "collection_name": "manufacturing_docs",
    "document_count": 1256,
    "persist_directory": "./data/chroma_db"
  },
  "reranking_enabled": true,
  "hybrid_search_enabled": true,
  "chunk_size": 700,
  "chunk_overlap": 150,
  "top_k_retrieval": 5
}
```

**Status Codes:**
- `200` - Information retrieved successfully
- `500` - Server error

**Example:**
```bash
curl http://localhost:8000/system-info
```

---

## Error Codes

| Code | Message | Resolution |
|------|---------|-----------|
| `VALIDATION_ERROR` | Input validation failed | Check request parameters |
| `FILE_NOT_FOUND` | Uploaded file not found | Ensure file exists and is readable |
| `PDF_PROCESSING_ERROR` | Failed to process PDF | Verify PDF is valid and not corrupted |
| `EMBEDDING_ERROR` | Failed to generate embeddings | Check embedding service is running |
| `VECTOR_STORE_ERROR` | Vector store operation failed | Check database connectivity |
| `RETRIEVAL_ERROR` | Failed to retrieve context | Check if documents are ingested |
| `LLM_ERROR` | LLM API call failed | Verify API key and connectivity |
| `SESSION_NOT_FOUND` | Session does not exist | Create a new session first |
| `INTERNAL_ERROR` | Unexpected server error | Contact support with error details |

---

## Rate Limiting

Currently no rate limiting is implemented. For production:
- Recommend 100 requests/minute per IP
- 10 MB upload size limit per request
- 5-minute timeout per query

---

## Pagination

Not applicable for current endpoints. Chat history is returned in full.

---

## Versioning

API Version: `1.0.0`

Breaking changes will be indicated with version number change in response headers.

---

## SDKs & Client Libraries

### Python
```python
from backend.api import api

# Use the api client
response = api.query_documents("How do I operate the machine?")
```

### JavaScript/Node.js
```javascript
import { queryDocuments } from 'frontend/src/utils/api';

const response = await queryDocuments('How do I operate the machine?');
```

---

## WebSocket Support

Not currently implemented. Polling recommended for real-time updates.

---

## CORS

CORS is enabled for:
- `http://localhost:3000`
- `http://localhost:5173`
- Other origins can be configured in `.env`

---

## Support

For API issues:
1. Check detailed error messages in response
2. Review logs: `docker logs manufacturing-rag-backend`
3. Test with provided curl examples
4. Verify API key configuration
