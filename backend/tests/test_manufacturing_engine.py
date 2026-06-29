"""Unit tests for SectionAwarePDFProcessor in manufacturing_engine.py"""

import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path
from backend.rag.manufacturing_engine import SectionAwarePDFProcessor

# Checklist:
# - [x] Create `helpers.py` containing constants and text processing utilities
# - [x] Create `indexed_chunk.py` defining `IndexedChunk` dataclass
# - [x] Create `pdf_processor.py` containing `SectionAwarePDFProcessor`
# - [x] Create `embeddings.py` containing `EmbeddingBackend`
# - [x] Create `responder.py` containing `GeminiResponder`
# - [x] Refactor `manufacturing_engine.py` to keep `LocalRAGEngine` and re-export modularized components
# - [x] Verify unit tests pass successfully

def test_section_aware_pdf_processor_page_by_page():
    processor = SectionAwarePDFProcessor()

    # Mock the fitz.open context manager and document structure
    mock_page1 = MagicMock()
    mock_page1.get_text.return_value = "Section 1.1 Introduction\nThis is text on page 1 of introduction."
    
    mock_page2 = MagicMock()
    # No heading here, should carry over current_section_title from page 1 ("Section 1.1 Introduction")
    mock_page2.get_text.return_value = "This is text on page 2, continuing introduction."
    
    mock_page3 = MagicMock()
    # New heading found on page 3, should update current_section_title to "SOP 2.0 Maintenance"
    mock_page3.get_text.return_value = "SOP 2.0 Maintenance\nThis is standard procedure on page 3."

    mock_doc = [mock_page1, mock_page2, mock_page3]

    with patch("backend.rag.pdf_processor.fitz.open") as mock_open:
        mock_open.return_value.__enter__.return_value = mock_doc
        
        chunks, total_pages, pages = processor.build_indexed_chunks(Path("dummy.pdf"), "dummy.pdf")
        
        assert total_pages == 3
        assert len(pages) == 3
        assert len(chunks) > 0
        
        # Verify page 1 chunk properties
        chunks_page1 = [c for c in chunks if c.page_number == 1]
        assert len(chunks_page1) > 0
        for chunk in chunks_page1:
            assert chunk.section_title == "Section 1.1 Introduction"
            assert "page 1" in chunk.content
            
        # Verify page 2 chunk properties: should inherit the section title "Section 1.1 Introduction" but have page_number == 2
        chunks_page2 = [c for c in chunks if c.page_number == 2]
        assert len(chunks_page2) > 0
        for chunk in chunks_page2:
            assert chunk.section_title == "Section 1.1 Introduction"
            assert "page 2" in chunk.content

        # Verify page 3 chunk properties: should have section title "SOP 2.0 Maintenance" and page_number == 3
        chunks_page3 = [c for c in chunks if c.page_number == 3]
        assert len(chunks_page3) > 0
        for chunk in chunks_page3:
            assert chunk.section_title == "SOP 2.0 Maintenance"
            assert "page 3" in chunk.content
