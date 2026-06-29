"""
Retrieval accuracy validation test suite for Manufacturing RAG local query pipeline.
Contains 10 automated test cases with known Q&A pairs to verify lexical + semantic retrieval.
Runs 100% offline using the local grounded answer fallback by disabling the Gemini key.
"""
import pytest
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

# Configure settings to use a temporary directory before importing the engine
from backend.config import settings
from backend.api.db import init_db

# Create temporary directory for isolated test storage
temp_dir = tempfile.TemporaryDirectory()
temp_path = Path(temp_dir.name)

# Override paths to avoid polluting production data
settings.CHROMA_DB_PATH = temp_path / "chroma"
settings.DB_PATH = temp_path / "metadata.db"
settings.UPLOAD_DIR = temp_path / "uploads"
settings.SESSION_DIR = temp_path / "sessions"
settings.DOCUMENT_INDEX_PATH = temp_path / "documents.json"
settings.TEMP_DIR = temp_path / "temp"
settings.CACHE_DIR = temp_path / "text_cache"

# Force offline/local mode and disable Gemini API calls
settings.GEMINI_API_KEY = ""
settings.LLM_PROVIDER = "local"

settings.ensure_directories()
init_db()

from backend.rag.manufacturing_engine import LocalRAGEngine, IndexedChunk

@pytest.fixture(scope="module")
def rag_engine():
    """Fixture that initializes the LocalRAGEngine in local LLM mode."""
    # Force settings
    orig_provider = settings.LLM_PROVIDER
    orig_key = settings.GEMINI_API_KEY
    
    settings.LLM_PROVIDER = "local"
    settings.GEMINI_API_KEY = ""
    
    engine = LocalRAGEngine()
    
    yield engine
    
    # Restore original settings and clean up
    settings.LLM_PROVIDER = orig_provider
    settings.GEMINI_API_KEY = orig_key
    try:
        temp_dir.cleanup()
    except Exception:
        pass


@pytest.fixture(scope="module", autouse=True)
def populate_test_documents(rag_engine):
    """Seed the temporary vector database with 10 standard manufacturing procedurial chunks."""
    test_chunks = [
        IndexedChunk(
            chunk_id="test_chunk_1",
            document_name="manufacturing_manual.pdf",
            section_title="CNC Startup Procedure",
            page_number=1,
            procedure_type="operations",
            content="CNC power-on sequence: First, turn on main circuit breaker; Second, release the E-stop; Third, press control power button; Fourth, home all axes.",
            section_text="CNC Startup Procedure",
            bm25_text="CNC Startup Procedure operations CNC power-on sequence: First, turn on main circuit breaker; Second, release the E-stop; Third, press control power button; Fourth, home all axes.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "CNC Startup Procedure",
                "page_number": 1,
                "procedure_type": "operations",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_2",
            document_name="manufacturing_manual.pdf",
            section_title="PPE Guidelines",
            page_number=2,
            procedure_type="safety",
            content="Required PPE in Assembly Area includes steel-toed boots, safety glasses with side shields, and anti-static wrist straps.",
            section_text="PPE Guidelines",
            bm25_text="PPE Guidelines safety Required PPE in Assembly Area includes steel-toed boots, safety glasses with side shields, and anti-static wrist straps.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "PPE Guidelines",
                "page_number": 2,
                "procedure_type": "safety",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_3",
            document_name="manufacturing_manual.pdf",
            section_title="Weekly Lathe Maintenance",
            page_number=3,
            procedure_type="maintenance",
            content="Lathe weekly maintenance: Clean lead screws, lubricate ways, inspect belt tension, and empty chip pans.",
            section_text="Weekly Lathe Maintenance",
            bm25_text="Weekly Lathe Maintenance maintenance Lathe weekly maintenance: Clean lead screws, lubricate ways, inspect belt tension, and empty chip pans.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "Weekly Lathe Maintenance",
                "page_number": 3,
                "procedure_type": "maintenance",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_4",
            document_name="manufacturing_manual.pdf",
            section_title="Quality Deviation Handling",
            page_number=4,
            procedure_type="quality",
            content="Tolerance deviation protocol: Stop the machine, mark the part as non-conforming, notify the quality inspector, and document the deviation.",
            section_text="Quality Deviation Handling",
            bm25_text="Quality Deviation Handling quality Tolerance deviation protocol: Stop the machine, mark the part as non-conforming, notify the quality inspector, and document the deviation.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "Quality Deviation Handling",
                "page_number": 4,
                "procedure_type": "quality",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_5",
            document_name="manufacturing_manual.pdf",
            section_title="Fire Safety Procedure",
            page_number=5,
            procedure_type="safety",
            content="Fire emergency procedure: Pull nearest fire alarm, exit through south fire exit, assemble at Muster Point A, and wait for roll call.",
            section_text="Fire Safety Procedure",
            bm25_text="Fire Safety Procedure safety Fire emergency procedure: Pull nearest fire alarm, exit through south fire exit, assemble at Muster Point A, and wait for roll call.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "Fire Safety Procedure",
                "page_number": 5,
                "procedure_type": "safety",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_6",
            document_name="manufacturing_manual.pdf",
            section_title="Coolant Concentration Settings",
            page_number=6,
            procedure_type="operations",
            content="Coolant concentration for aluminum machining must be maintained between 8% and 10% concentration.",
            section_text="Coolant Concentration Settings",
            bm25_text="Coolant Concentration Settings operations Coolant concentration for aluminum machining must be maintained between 8% and 10% concentration.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "Coolant Concentration Settings",
                "page_number": 6,
                "procedure_type": "operations",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_7",
            document_name="manufacturing_manual.pdf",
            section_title="LOTO Safety SOP",
            page_number=7,
            procedure_type="safety",
            content="LOTO steps for press machine: First, notify affected employees; Second, shut down machine; Third, isolate electrical source; Fourth, apply padlock and tag; Fifth, verify zero energy.",
            section_text="LOTO Safety SOP",
            bm25_text="LOTO Safety SOP safety LOTO steps for press machine: First, notify affected employees; Second, shut down machine; Third, isolate electrical source; Fourth, apply padlock and tag; Fifth, verify zero energy.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "LOTO Safety SOP",
                "page_number": 7,
                "procedure_type": "safety",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_8",
            document_name="manufacturing_manual.pdf",
            section_title="First-Article Quality Control",
            page_number=8,
            procedure_type="quality",
            content="First-article inspection is mandatory at the beginning of a new production run, after a machine setup change, or after a tool repair.",
            section_text="First-Article Quality Control",
            bm25_text="First-Article Quality Control quality First-article inspection is mandatory at the beginning of a new production run, after a machine setup change, or after a tool repair.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "First-Article Quality Control",
                "page_number": 8,
                "procedure_type": "quality",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_9",
            document_name="manufacturing_manual.pdf",
            section_title="Chemical Storage Rules",
            page_number=9,
            procedure_type="safety",
            content="Solvent containers must be stored in the flammable storage cabinet, tightly sealed, with MSDS sheets visible on the door.",
            section_text="Chemical Storage Rules",
            bm25_text="Chemical Storage Rules safety Solvent containers must be stored in the flammable storage cabinet, tightly sealed, with MSDS sheets visible on the door.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "Chemical Storage Rules",
                "page_number": 9,
                "procedure_type": "safety",
            }
        ),
        IndexedChunk(
            chunk_id="test_chunk_10",
            document_name="manufacturing_manual.pdf",
            section_title="Spindle Overheat Protocol",
            page_number=10,
            procedure_type="maintenance",
            content="If spindle motor exceeds 75C, shut down the spindle immediately, check the spindle cooling fan, and do not restart until temperature falls below 50C.",
            section_text="Spindle Overheat Protocol",
            bm25_text="Spindle Overheat Protocol maintenance If spindle motor exceeds 75C, shut down the spindle immediately, check the spindle cooling fan, and do not restart until temperature falls below 50C.",
            metadata={
                "document_name": "manufacturing_manual.pdf",
                "section_title": "Spindle Overheat Protocol",
                "page_number": 10,
                "procedure_type": "maintenance",
            }
        )
    ]
    
    with patch.object(rag_engine.pdf_processor, "build_indexed_chunks") as mock_build:
        mock_build.return_value = (test_chunks, 10, [(i, f"Page {i} text") for i in range(1, 11)])
        rag_engine.ingest_document(
            pdf_path="dummy_manual.pdf",
            original_filename="manufacturing_manual.pdf",
            session_id="test_session",
            document_id="test_doc"
        )


# --- 10 AUTOMATED RETRIEVAL ACCURACY TESTS ---

def test_retrieval_cnc_power_on(rag_engine):
    """Test 1: Steps to power on the CNC machine."""
    query = "What are the steps to power on the CNC machine?"
    response = rag_engine.query(query, session_id="test_session")
    
    # Assert correct chunk is retrieved as primary source
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "CNC Startup Procedure"
    assert top_source["page"] == 1
    
    # Assert generated answer contains critical keywords
    answer = response["answer"].lower()
    assert "circuit breaker" in answer or "breaker" in answer
    assert "e-stop" in answer
    assert "power button" in answer
    assert "home all axes" in answer


def test_retrieval_ppe_guidelines(rag_engine):
    """Test 2: Assembly area personal protective equipment (PPE)."""
    query = "What protective equipment is required in the assembly area?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "PPE Guidelines"
    assert top_source["page"] == 2
    
    answer = response["answer"].lower()
    assert "steel-toed" in answer or "boots" in answer
    assert "safety glasses" in answer or "glasses" in answer
    assert "wrist straps" in answer or "wrist" in answer


def test_retrieval_weekly_lathe_maintenance(rag_engine):
    """Test 3: Weekly maintenance requirements for the lathe."""
    query = "What maintenance tasks must be done weekly on the lathe?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "Weekly Lathe Maintenance"
    assert top_source["page"] == 3
    
    answer = response["answer"].lower()
    assert "lead screws" in answer or "screws" in answer
    assert "lubricate" in answer or "ways" in answer
    assert "belt tension" in answer or "tension" in answer
    assert "chip pans" in answer or "pans" in answer


def test_retrieval_tolerance_deviation(rag_engine):
    """Test 4: Handling tolerance deviation from drawing specifications."""
    query = "What is the procedure when a part deviates from tolerance?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "Quality Deviation Handling"
    assert top_source["page"] == 4
    
    answer = response["answer"].lower()
    assert "stop the machine" in answer or "stop" in answer
    assert "non-conforming" in answer or "conforming" in answer
    assert "quality inspector" in answer or "inspector" in answer


def test_retrieval_emergency_fire_response(rag_engine):
    """Test 5: Response procedure during a fire emergency."""
    query = "What is the response procedure for a warehouse fire?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "Fire Safety Procedure"
    assert top_source["page"] == 5
    
    answer = response["answer"].lower()
    assert "fire alarm" in answer or "alarm" in answer
    assert "fire exit" in answer or "exit" in answer
    assert "muster point" in answer or "muster" in answer


def test_retrieval_coolant_concentration(rag_engine):
    """Test 6: Correct coolant concentration for aluminum machining."""
    query = "What is the coolant concentration required for aluminum?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "Coolant Concentration Settings"
    assert top_source["page"] == 6
    
    answer = response["answer"].lower()
    assert "coolant concentration" in answer or "coolant" in answer
    assert "8%" in answer
    assert "10%" in answer


def test_retrieval_loto_steps(rag_engine):
    """Test 7: Lockout-Tagout (LOTO) steps on the press machine."""
    query = "How do I perform a LOTO Lockout Tagout on the press?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "LOTO Safety SOP"
    assert top_source["page"] == 7
    
    answer = response["answer"].lower()
    assert "notify" in answer
    assert "isolate" in answer
    assert "padlock" in answer
    assert "zero energy" in answer or "energy" in answer


def test_retrieval_first_article_inspection(rag_engine):
    """Test 8: First-article inspection requirements."""
    query = "When do I need to conduct a first-article inspection?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "First-Article Quality Control"
    assert top_source["page"] == 8
    
    answer = response["answer"].lower()
    assert "production run" in answer or "production" in answer
    assert "setup change" in answer or "setup" in answer
    assert "tool repair" in answer or "repair" in answer


def test_retrieval_chemical_storage(rag_engine):
    """Test 9: Chemical container storage requirements."""
    query = "Where should I store solvent and chemical containers?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "Chemical Storage Rules"
    assert top_source["page"] == 9
    
    answer = response["answer"].lower()
    assert "flammable" in answer
    assert "cabinet" in answer
    assert "tightly sealed" in answer or "sealed" in answer
    assert "msds" in answer


def test_retrieval_spindle_overheat(rag_engine):
    """Test 10: Action on spindle motor temperature alert."""
    query = "What happens if the spindle motor temperature exceeds 75 degrees?"
    response = rag_engine.query(query, session_id="test_session")
    
    assert len(response["sources"]) > 0
    top_source = response["sources"][0]
    assert top_source["section_title"] == "Spindle Overheat Protocol"
    assert top_source["page"] == 10
    
    answer = response["answer"].lower()
    assert "shut down" in answer or "shut" in answer
    assert "cooling fan" in answer or "fan" in answer
    assert "50c" in answer or "50" in answer
