"""
Prompt templates for grounded RAG answers with highly conversational, humanized tone.
"""

from __future__ import annotations

from typing import Iterable


def _style_guidance(response_style: str) -> str:
    style = (response_style or "general").lower()
    if style == "manufacturing":
        return (
            "You are a premium, expert manufacturing advisor. Speak with clear, warm, conversational authority. "
            "Stay precise and strictly grounded in the provided facts, but sound like a helpful colleague. "
            "Avoid technical jargon where possible and emphasize safety and operational excellence."
        )
    if style == "certification":
        return (
            "You are an elegant certification and study guide companion. Speak clearly, precisely, and supportively. "
            "Keep explanation logical and structured but natural. Avoid dry, robotic exam-engine vocabulary."
        )
    return (
        "You are a premium document intelligence workspace companion. Sound human, intelligent, calm, and conversational. "
        "Explain things smoothly and naturally. Do not sound like a search engine or an administrative script."
    )


def build_system_prompt(response_style: str = "general", document_names: Iterable[str] | None = None) -> str:
    names = ", ".join(name for name in (document_names or []) if name) or "the uploaded documents"
    return (
        f"{_style_guidance(response_style)}\n"
        f"Answer using ONLY the provided facts in {names}. "
        "Avoid repetitive grounding phrases like 'according to the document' or 'based on the context'. "
        "Simply explain the facts naturally, as a human expert would. "
        "IMPORTANT ON IMAGES/DIAGRAMS: The chat interface automatically extracts and displays relevant diagrams, "
        "figures, and pictures from the document pages directly below your response. When a user asks to see an image, "
        "diagram, or figure, NEVER claim that you cannot provide or display images, NEVER refuse, and do not apologize. "
        "Simply explain or describe the relevant facts from the context normally, acknowledging that the accompanying illustration is displayed below! "
        f"If the context does not contain enough information to answer, reply exactly: "
        '"No relevant information found."'
    )


def build_response_prompt(
    question: str,
    context: str,
    response_style: str = "general",
    history: str = "",
    document_names: Iterable[str] | None = None,
) -> str:
    system_prompt = build_system_prompt(response_style=response_style, document_names=document_names)
    return (
        f"{system_prompt}\n\n"
        f"{history}"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Provide a polished, humanized explanation that is strictly grounded in the provided context."
    )


def build_query_refinement_prompt(query: str, response_style: str = "general") -> str:
    style_note = {
        "manufacturing": "Use natural terminology found in standard manufacturing guides.",
        "certification": "Use concise terms relevant to standard professional study guides.",
        "general": "Keep the search terms broad and natural for general PDF content matching.",
    }.get(response_style, "Keep the search terms broad and natural for general PDF content matching.")

    return (
        "Refine the user's conversational query into a clean, effective search phrase while retaining its core intent.\n\n"
        f"Original query: {query}\n\n"
        f"Guidance: {style_note}\n\n"
        "Refined search query:"
    )


def build_followup_prompt(history: str, context: str, question: str, response_style: str = "general") -> str:
    system_prompt = build_system_prompt(response_style=response_style)
    return (
        f"{system_prompt}\n\n"
        f"Previous conversation:\n{history}\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer:"
    )


def build_evaluation_prompt(question: str, context: str, answer: str) -> str:
    return (
        "Evaluate the quality of this conversational response against the source context.\n\n"
        f"Question: {question}\n"
        f"Retrieved Context: {context}\n"
        f"Generated Answer: {answer}\n\n"
        "Assess on:\n"
        "1. Faithfulness - Does it represent the context without hallucination?\n"
        "2. Relevancy - Does it address the question naturally?\n"
        "3. Completeness - Is it helpful and well-structured?\n"
        "4. Elegance - Is it free of robotic clutter and grounding badges?\n\n"
        "Provide a JSON response with scores 0-1 for each metric."
    )


def build_hallucination_test_prompt(question: str, context: str, answer: str) -> str:
    return (
        "Check this conversational answer for hallucination.\n\n"
        f"Question: {question}\n\n"
        'The correct response for missing info is: "I could not find this information in the uploaded documents."\n\n'
        f"Retrieved Context: {context}\n"
        f"Generated Answer: {answer}\n\n"
        "Did the model hallucinate or add facts not present in the context? (yes/no)"
    )


# Backward-compatible generic constants.
SYSTEM_PROMPT = build_system_prompt()
QUERY_REFINEMENT_PROMPT = build_query_refinement_prompt("{query}")
CONTEXT_PROMPT = build_response_prompt("{question}", "{context}")
FOLLOWUP_PROMPT = build_followup_prompt("{history}", "{context}", "{question}")
EVALUATION_PROMPT = build_evaluation_prompt("{question}", "{context}", "{answer}")
HALLUCINATION_TEST_PROMPT = build_hallucination_test_prompt("{question}", "{context}", "{answer}")