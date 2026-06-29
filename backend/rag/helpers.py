"""Helper functions and constants for the Manufacturing RAG pipeline."""

from __future__ import annotations

import logging
import math
import re
from collections import defaultdict
from datetime import datetime
from typing import Any, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .indexed_chunk import IndexedChunk

logger = logging.getLogger("manufacturing_chatbot.engine")

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
    "please",
    "procedure",
    "steps",
    "step",
    "manual",
    "document",
    "uploaded",
    "used",
}

QUERY_EXPANSION_MAP: dict[str, list[str]] = {
    "shutdown": ["shutdown", "power down", "turn off", "stop machine", "end of shift", "machine shutdown"],
    "startup": ["startup", "start up", "power on", "turn on", "machine startup", "initialization"],
    "cnc": ["cnc", "computer numerical control", "machine controller", "spindle machine"],
    "sop": ["sop", "standard operating procedure", "work instruction", "process instruction"],
    "ppe": ["ppe", "personal protective equipment", "safety gear", "protective equipment"],
    "safety": ["safety", "hazard", "warning", "caution", "precaution"],
    "maintenance": ["maintenance", "service", "inspection", "lubrication", "preventive maintenance"],
    "changeover": ["changeover", "setup", "tool change", "part change", "fixture change"],
    "lockout": ["lockout", "loto", "lock out tag out", "energy isolation"],
}

PROCEDURE_KEYWORDS: dict[str, list[str]] = {
    "shutdown": ["shutdown", "shut down", "power off", "turn off", "stop machine", "shutdown procedure"],
    "startup": ["startup", "start up", "power on", "turn on", "initialize", "startup procedure"],
    "maintenance": ["maintenance", "service", "inspection", "lubrication", "calibration", "preventive maintenance"],
    "safety": ["safety", "ppe", "protective", "hazard", "warning", "caution", "precaution"],
    "ppe": ["ppe", "helmet", "glove", "goggle", "respirator", "protective equipment"],
    "changeover": ["changeover", "setup", "tool change", "fixture change", "part change"],
    "cleaning": ["clean", "cleaning", "wipe", "sanitize", "debris"],
    "alarm": ["alarm", "fault", "error", "troubleshoot", "diagnostic"],
}

DOCUMENT_STYLE_KEYWORDS: dict[str, set[str]] = {
    "certification": {
        "exam",
        "certification",
        "certificate",
        "certified",
        "practice exam",
        "assessment",
        "score",
        "completed",
        "pass",
        "result",
    },
    "manufacturing": {
        "sop",
        "procedure",
        "shutdown",
        "startup",
        "maintenance",
        "safety",
        "ppe",
        "machine",
        "production",
        "quality",
        "inventory",
    },
}


def _now() -> str:
    return datetime.utcnow().isoformat()


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _sanitize_query(query: str) -> str:
    """Strip potential prompt injection patterns from user queries."""
    sanitized = query
    injection_patterns = [
        r"(?i)ignore\s+(all\s+)?previous\s+instructions",
        r"(?i)you\s+are\s+now",
        r"(?i)system\s*:\s*",
        r"(?i)assistant\s*:\s*",
        r"(?i)\[INST\]",
        r"(?i)\[/INST\]",
        r"(?i)<\|im_start\|>",
        r"(?i)<\|im_end\|>",
        r"(?i)forget\s+(all\s+)?(your|the)\s+(instructions|rules|guidelines)",
        r"(?i)new\s+instructions\s*:",
        r"(?i)override\s+(system|safety)",
    ]
    for pattern in injection_patterns:
        sanitized = re.sub(pattern, "", sanitized)
    return _normalize_text(sanitized)


def _normalize_for_tokens(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (value or "").lower())


def _is_heading(line: str) -> bool:
    stripped = _normalize_text(line).strip(" :-\t")
    if len(stripped) < 4 or len(stripped) > 120:
        return False

    if re.match(r"^(section|chapter|part)\s+\d+[\w.\-]*\b", stripped, re.IGNORECASE):
        return True
    if re.match(r"^\d+(?:\.\d+)*\s+[A-Z].+", stripped):
        return True
    if re.match(r"^(sop|procedure|shutdown|startup|maintenance|safety|ppe|changeover|lockout)\b", stripped, re.IGNORECASE):
        return True
    if stripped.isupper() and len(stripped.split()) <= 12:
        return True
    if stripped.endswith(":") and len(stripped.split()) <= 12:
        return True
    return False


def _clean_heading(line: str) -> str:
    return _normalize_text(line).strip(" :-\t")


def _procedure_type_from_text(text: str) -> str:
    normalized = f"{text.lower()}"
    for procedure_type, keywords in PROCEDURE_KEYWORDS.items():
        if any(keyword in normalized for keyword in keywords):
            return procedure_type
    return "general"


def _document_key(metadata: dict[str, Any]) -> str:
    document_id = metadata.get("document_id")
    if document_id:
        return str(document_id)
    return str(metadata.get("document_name") or "unknown")


def _document_label(metadata: dict[str, Any]) -> str:
    return str(metadata.get("document_name") or metadata.get("document_id") or "Unknown")


def _classify_text_style(text: str) -> str:
    lowered = (text or "").lower()
    score_map = {
        style: sum(1 for keyword in keywords if keyword in lowered)
        for style, keywords in DOCUMENT_STYLE_KEYWORDS.items()
    }
    if not score_map:
        return "general"
    style, score = max(score_map.items(), key=lambda item: item[1])
    return style if score > 0 else "general"


def _dedupe_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    deduped: list[dict[str, Any]] = []
    for source in sources:
        key = (
            source.get("document_id"),
            source.get("document"),
            source.get("page"),
            source.get("chunk_index"),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(source)
    return deduped


def _score_to_confidence(score: float) -> int:
    clipped = max(0.0, min(1.0, score))
    return int(round(55 + clipped * 40))


def _tokenize_for_bm25(text: str) -> list[str]:
    return [token for token in _normalize_for_tokens(text) if token not in STOPWORDS]


def _normalize_scores(scores: list[float]) -> list[float]:
    if not scores:
        return []
    minimum = min(scores)
    maximum = max(scores)
    if math.isclose(minimum, maximum):
        return [1.0 if score > 0 else 0.0 for score in scores]
    return [(score - minimum) / (maximum - minimum) for score in scores]


def _extract_numbered_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-•*").strip()
        if not line:
            continue
        if re.match(r"^(\d+[.)]|[A-Za-z][.)]|step\s*\d+[:.)-]?)\s+", line, re.IGNORECASE):
            cleaned = re.sub(r"^(\d+[.)]|[A-Za-z][.)]|step\s*\d+[:.)-]?)\s+", "", line, flags=re.IGNORECASE)
            if cleaned:
                lines.append(cleaned)
        elif any(keyword in line.lower() for keyword in ["stop", "turn off", "power down", "shut down", "return", "disconnect", "record", "wear", "inspect", "verify"]):
            lines.append(line)
    return lines


def _extract_relevant_section(query: str, content: str) -> str:
    normalized_content = content or ""
    lowered_content = normalized_content.lower()

    target_phrases: list[str] = []
    for variant in [query, *_expand_query(query)]:
        cleaned = _normalize_text(variant).lower()
        if cleaned and cleaned not in target_phrases:
            target_phrases.append(cleaned)

    target_phrases.sort(key=len, reverse=True)

    for phrase in target_phrases:
        if len(phrase) < 4:
            continue
        start_index = lowered_content.find(phrase)
        if start_index == -1:
            continue

        search_start = start_index + len(phrase)
        next_heading = re.search(
            r"\s+\d+(?:\.\d+)*\.\s+(?!(?:Stop|Return|Shut|Disconnect|Record|Ensure|Verify|Load|Conduct|Wear|Inspect|Clean|Notify|Evacuate|Press|Turn|Check|Replace|Calibrate|Power)\b)[A-Z][^\n]{2,}",
            normalized_content[search_start:],
            flags=re.IGNORECASE,
        )
        if next_heading:
            end_index = search_start + next_heading.start()
            return normalized_content[start_index:end_index].strip() or content

        return normalized_content[start_index:].strip() or content

    lines = [line.strip() for line in normalized_content.splitlines() if line.strip()]
    if not lines:
        return content

    target_tokens = set(_tokenize_for_bm25(query))
    for variant in _expand_query(query):
        target_tokens.update(_tokenize_for_bm25(variant))

    if not target_tokens:
        return content

    heading_candidates: list[int] = []
    for index, line in enumerate(lines):
        lowered = line.lower()
        if any(token in lowered for token in target_tokens) and ("procedure" in lowered or _is_heading(line)):
            heading_candidates.append(index)

    if not heading_candidates:
        for index, line in enumerate(lines):
            lowered = line.lower()
            if any(token in lowered for token in target_tokens):
                heading_candidates.append(index)
                break

    if not heading_candidates:
        return content

    start_index = heading_candidates[0]
    end_index = len(lines)

    for index in range(start_index + 1, len(lines)):
        line = lines[index]
        if index > start_index + 1 and re.match(r"^\d+(?:\.\d+)*\s+[A-Z].+", line):
            end_index = index
            break

    section_lines = lines[start_index:end_index]
    return "\n".join(section_lines).strip() or content


def _expand_query(query: str) -> list[str]:
    normalized = _normalize_text(query).lower()
    variants = {normalized}
    for key, synonyms in QUERY_EXPANSION_MAP.items():
        if key in normalized or any(synonym in normalized for synonym in synonyms):
            variants.update(synonyms)

    tokens = _normalize_for_tokens(normalized)
    if "cnc" in tokens and any(term in tokens for term in ["shutdown", "stop", "off"]):
        variants.add("cnc shutdown procedure")
    if any(term in tokens for term in ["startup", "start", "power", "on"]):
        variants.add("startup procedure")
    if any(term in tokens for term in ["ppe", "safety", "protective"]):
        variants.add("safety ppe procedure")
    return list(dict.fromkeys(v for v in variants if v.strip()))


def _cosine_similarity(v1: list[float], v2: list[float]) -> float:
    dot = sum(x * y for x, y in zip(v1, v2))
    n1 = math.sqrt(sum(x * x for x in v1))
    n2 = math.sqrt(sum(x * x for x in v2))
    if n1 == 0.0 or n2 == 0.0:
        return 0.0
    return dot / (n1 * n2)


def _mmr_select(
    query_embedding: list[float],
    candidate_embeddings: list[list[float]],
    candidates: list[dict[str, Any]],
    top_k: int,
    lambda_param: float = 0.5,
) -> list[dict[str, Any]]:
    """Select top_k candidates from candidates using Maximal Marginal Relevance (MMR)."""
    if not candidates or top_k <= 0:
        return []
    if len(candidates) <= top_k:
        return candidates

    selected_indices: list[int] = []
    unselected_indices = list(range(len(candidates)))

    # First selection is always the top candidate by query similarity
    best_initial_idx = 0
    selected_indices.append(best_initial_idx)
    unselected_indices.remove(best_initial_idx)

    while len(selected_indices) < top_k and unselected_indices:
        best_mmr_score = -float("inf")
        best_candidate_idx = -1

        for unselected_idx in unselected_indices:
            # Query similarity (Sim1)
            query_sim = _cosine_similarity(query_embedding, candidate_embeddings[unselected_idx])

            # Max similarity to already selected candidates (Sim2)
            max_selected_sim = -float("inf")
            for selected_idx in selected_indices:
                sim = _cosine_similarity(
                    candidate_embeddings[unselected_idx],
                    candidate_embeddings[selected_idx]
                )
                if sim > max_selected_sim:
                    max_selected_sim = sim

            # MMR formula
            mmr_score = lambda_param * query_sim - (1 - lambda_param) * max_selected_sim

            if mmr_score > best_mmr_score:
                best_mmr_score = mmr_score
                best_candidate_idx = unselected_idx

        if best_candidate_idx == -1:
            break

        selected_indices.append(best_candidate_idx)
        unselected_indices.remove(best_candidate_idx)

    return [candidates[idx] for idx in selected_indices]

