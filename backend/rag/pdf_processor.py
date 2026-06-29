"""PDF processor for text extraction and section-aware chunking."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Any

import fitz
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.config import settings
from .indexed_chunk import IndexedChunk
from .helpers import (
    _clean_heading,
    _is_heading,
    _normalize_text,
    _procedure_type_from_text,
)


class SectionAwarePDFProcessor:
    """Extract headings and chunk text without mixing SOP sections."""

    def __init__(self) -> None:
        self.splitter = RecursiveCharacterTextSplitter(
            separators=["\n\n", "\n", ".", " "],
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
            length_function=len,
            is_separator_regex=False,
        )

    def extract_page_text(self, pdf_path: Path) -> list[tuple[int, str]]:
        pages: list[tuple[int, str]] = []
        with fitz.open(pdf_path) as document:
            for page_number, page in enumerate(document, start=1):
                text = page.get_text("text") or ""
                if text.strip():
                    pages.append((page_number, text))
        return pages

    def build_indexed_chunks(
        self, pdf_path: Path, document_name: str
    ) -> tuple[list[IndexedChunk], int, list[tuple[int, str]]]:
        pages = self.extract_page_text(pdf_path)
        total_pages = len(pages)
        if not pages:
            return [], total_pages, []

        indexed_chunks: list[IndexedChunk] = []
        chunk_counter = 0
        current_section_title = "General"
        section_index = 1

        for page_number, page_text in pages:
            # We group the text on this page into sections, maintaining the current active heading.
            page_sections: list[dict[str, Any]] = []
            current_lines: list[str] = []

            lines = [line.rstrip() for line in page_text.splitlines()]
            for raw_line in lines:
                line = raw_line.strip()
                if not line:
                    continue
                if _is_heading(line):
                    # Flush the accumulated lines for the current section on this page
                    sect_text = _normalize_text("\n".join(current_lines))
                    if sect_text:
                        page_sections.append({
                            "section_title": current_section_title,
                            "section_text": sect_text,
                        })
                    current_section_title = _clean_heading(line)
                    section_index += 1
                    current_lines = []
                    continue
                current_lines.append(line)

            # Flush the last section on this page
            sect_text = _normalize_text("\n".join(current_lines))
            if sect_text:
                page_sections.append({
                    "section_title": current_section_title,
                    "section_text": sect_text,
                })

            # Process and chunk each section local to this page
            for page_sect in page_sections:
                sect_title = page_sect["section_title"]
                sect_text = page_sect["section_text"]
                procedure_type = _procedure_type_from_text(f"{sect_title} {sect_text}")

                split_parts = self.splitter.split_text(sect_text)
                if not split_parts:
                    split_parts = [sect_text]

                for part_index, part in enumerate(split_parts, start=1):
                    clean_part = _normalize_text(part)
                    if not clean_part:
                        continue

                    content = f"{sect_title}\n{clean_part}"
                    chunk_id = f"{sha256(f'{document_name}:{page_number}:{section_index}:{part_index}:{chunk_counter}:{clean_part[:120]}'.encode('utf-8')).hexdigest()[:24]}"
                    metadata = {
                        "section_title": sect_title,
                        "page_number": page_number,
                        "chunk_id": chunk_id,
                        "document_name": document_name,
                        "procedure_type": procedure_type,
                        "section_index": section_index,
                        "part_index": part_index,
                    }
                    bm25_text = f"{sect_title} {procedure_type} {document_name} {clean_part}".strip()
                    indexed_chunks.append(
                        IndexedChunk(
                            chunk_id=chunk_id,
                            document_name=document_name,
                            section_title=sect_title,
                            page_number=page_number,
                            procedure_type=procedure_type,
                            content=content,
                            section_text=sect_text,
                            bm25_text=bm25_text,
                            metadata=metadata,
                        )
                    )
                    chunk_counter += 1

        return indexed_chunks, total_pages, pages
