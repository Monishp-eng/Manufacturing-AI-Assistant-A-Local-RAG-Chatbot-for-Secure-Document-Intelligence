"""IndexedChunk dataclass definition."""

from dataclasses import dataclass
from typing import Any

@dataclass
class IndexedChunk:
    chunk_id: str
    document_name: str
    section_title: str
    page_number: int
    procedure_type: str
    content: str
    section_text: str
    bm25_text: str
    metadata: dict[str, Any]
