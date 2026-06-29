import pytest
from fastapi.testclient import TestClient
import httpx

from backend.api.routes import router
from backend.config import settings

client = TestClient(router)

def test_health_llm_success(monkeypatch):
    # Mock httpx.AsyncClient.get to simulate a healthy Ollama service
    class MockResponse:
        def raise_for_status(self):
            pass
    async def fake_get(url, *args, **kwargs):
        return MockResponse()
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    
    response = client.get("/health/llm")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["components"]["llm"] == "healthy"

def test_health_llm_failure(monkeypatch):
    # Simulate connection error on async request
    async def fake_get(url, *args, **kwargs):
        raise httpx.RequestError("Connection failed")
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    
    response = client.get("/health/llm")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "unavailable"
    assert data["components"]["llm"] == "unavailable"
