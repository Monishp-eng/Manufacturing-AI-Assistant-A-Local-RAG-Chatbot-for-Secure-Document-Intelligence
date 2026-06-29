import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from backend.main import app
from backend.rag.helpers import _cosine_similarity, _mmr_select
from backend.rag.manufacturing_engine import LocalRAGEngine

client = TestClient(app)

def test_cosine_similarity():
    v1 = [1.0, 0.0, 0.0]
    v2 = [1.0, 0.0, 0.0]
    v3 = [0.0, 1.0, 0.0]
    
    assert _cosine_similarity(v1, v2) == pytest.approx(1.0)
    assert _cosine_similarity(v1, v3) == pytest.approx(0.0)
    assert _cosine_similarity(v1, [0.0, 0.0, 0.0]) == 0.0


def test_mmr_select():
    # Candidate 1 is very relevant to query
    # Candidate 2 is similar to Candidate 1 (redundant)
    # Candidate 3 is less similar to query but different from Candidate 1 (novel information)
    query_emb = [1.0, 0.0]
    cands_emb = [
        [1.0, 0.0],     # Cand 0 (sim = 1.0)
        [0.99, 0.1],    # Cand 1 (sim = 0.99, highly similar to Cand 0)
        [0.5, 0.86]     # Cand 2 (sim = 0.5, different)
    ]
    candidates = [
        {"id": 0, "text": "A"},
        {"id": 1, "text": "B"},
        {"id": 2, "text": "C"}
    ]
    
    # Selecting top 2 with lambda = 0.3 (higher diversity push to resolve collinearity)
    selected = _mmr_select(query_emb, cands_emb, candidates, top_k=2, lambda_param=0.3)
    
    assert len(selected) == 2
    assert selected[0]["id"] == 0  # Highest relevance always selected first
    assert selected[1]["id"] == 2  # MMR prefers Cand 2 over Cand 1 due to high redundancy of Cand 1


@patch("backend.api.routes._session_store")
@patch("backend.api.routes._state_or_init")
def test_streaming_query_endpoint(mock_state_or_init, mock_session_store):
    # Mock session
    mock_session = MagicMock()
    mock_session.messages = []
    mock_session.title = "New Chat"
    mock_session_store.get_session.return_value = mock_session
    
    # Mock engine stream generator
    mock_engine = MagicMock()
    mock_engine.query_stream.return_value = [
        {"token": "Hello", "is_metadata": False},
        {"token": " world", "is_metadata": False},
        {
            "is_metadata": True,
            "answer": "Hello world",
            "sources": [{"document": "test.pdf", "page": 1, "chunk_index": 1, "excerpt": "Hello"}]
        }
    ]
    mock_state_or_init.return_value = mock_engine
    
    response = client.post(
        "/session/test-session-id/query/stream",
        json={"query": "Hello", "top_k": 2}
    )
    
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/event-stream; charset=utf-8"
    
    # Parse SSE events
    events = response.text.strip().split("\n\n")
    parsed_events = []
    for event in events:
        if event.strip().startswith("data: "):
            # Strip standard SSE headers
            clean_event = event.strip().replace("data: ", "", 1)
            parsed_events.append(json.loads(clean_event))
            
    assert len(parsed_events) == 3
    assert parsed_events[0]["token"] == "Hello"
    assert parsed_events[1]["token"] == " world"
    assert parsed_events[2]["sources"][0]["document"] == "test.pdf"
    assert parsed_events[2]["done"] is True
