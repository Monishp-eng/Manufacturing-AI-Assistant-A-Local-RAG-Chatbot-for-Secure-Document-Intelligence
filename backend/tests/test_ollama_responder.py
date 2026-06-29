import pytest
from unittest import mock
from backend.rag.ollama_responder import OllamaResponder

@pytest.fixture(autouse=True)
def patch_settings(monkeypatch):
    # Ensure settings.LLM_MODEL_NAME is set to dummy
    from backend import config
    monkeypatch.setattr(config.settings, "LLM_MODEL_NAME", "dummy-model", raising=False)

def test_ollama_responder_success(monkeypatch):
    # Mock ollama.generate to return a successful response
    mock_resp = {"response": "Generated answer"}
    monkeypatch.setattr("ollama.generate", lambda model, prompt: mock_resp)
    responder = OllamaResponder(model_name="dummy-model")
    answer = responder.generate(
        query="test query",
        context_chunks=[
            {
                "content": "Some context",
                "metadata": {
                    "document_name": "doc",
                    "page_number": 1,
                    "section_title": "sec",
                    "procedure_type": "proc",
                },
            }
        ],
        confidence=80,
    )
    assert answer == "Generated answer"

def test_ollama_responder_failure(monkeypatch):
    # Force ollama.generate to raise an exception
    def raise_exc(*args, **kwargs):
        raise RuntimeError("Ollama down")
    monkeypatch.setattr("ollama.generate", raise_exc)
    # Patch uuid to produce deterministic request_id
    monkeypatch.setattr("uuid.uuid4", lambda: type("obj", (), {"hex": "abcd1234ef567890"}))
    responder = OllamaResponder(model_name="dummy-model")
    answer = responder.generate(
        query="test query",
        context_chunks=[
            {
                "content": "Some context",
                "metadata": {
                    "document_name": "doc",
                    "page_number": 1,
                    "section_title": "sec",
                    "procedure_type": "proc",
                },
            }
        ],
        confidence=80,
    )
    expected_prefix = "⚠️ Service temporarily unavailable – please retry (request_id="
    assert answer.startswith(expected_prefix)
    assert "abcd1234" in answer

def test_ollama_responder_timeout(monkeypatch):
    # Simulate a timeout by raising TimeoutError
    def raise_timeout(*args, **kwargs):
        raise TimeoutError("timeout")
    monkeypatch.setattr("ollama.generate", raise_timeout)
    monkeypatch.setattr("uuid.uuid4", lambda: type("obj", (), {"hex": "deadbeef12345678"}))
    responder = OllamaResponder(model_name="dummy-model")
    answer = responder.generate(
        query="test query",
        context_chunks=[
            {
                "content": "Some context",
                "metadata": {
                    "document_name": "doc",
                    "page_number": 1,
                    "section_title": "sec",
                    "procedure_type": "proc",
                },
            }
        ],
        confidence=80,
    )
    expected_prefix = "⚠️ Service temporarily unavailable – please retry (request_id="
    assert answer.startswith(expected_prefix)
    assert "deadbeef" in answer
