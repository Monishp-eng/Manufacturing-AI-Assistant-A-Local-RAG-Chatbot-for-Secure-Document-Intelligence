import logging
import re
from typing import Any, Optional

import ollama
from backend.config import settings
from .helpers import _sanitize_query
from .llm_error_handler import with_error_handling, handle_error

logger = logging.getLogger("manufacturing_chatbot.engine")

class OllamaResponder:
    """Ollama responder using local Ollama model for generation."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.available = True
        logger.info("Ollama model initialized: %s", self.model_name)

    def _prompt(
        self,
        query: str,
        context_chunks: list[dict[str, Any]],
        chat_history: Optional[list[dict[str, Any]]] = None,
        response_style: str = "general",
    ) -> str:
        # Reuse same prompt construction as GeminiResponder
        context_lines = []
        for index, chunk in enumerate(context_chunks, start=1):
            metadata = chunk["metadata"]
            context_lines.append(
                f"[{index}] {metadata.get('document_name')} | Page {metadata.get('page_number')} | Section: {metadata.get('section_title')} | Procedure: {metadata.get('procedure_type')}\n{chunk['content']}"
            )
        context_text = "\n\n".join(context_lines)

        history_text = ""
        if chat_history:
            history_lines = []
            for msg in chat_history[-6:]:
                role = "User" if msg.get("role") == "user" else "Assistant"
                history_lines.append(f"{role}: {msg.get('content')}")
            if history_lines:
                history_text = "Previous Conversation History:\n" + "\n".join(history_lines) + "\n\n"

        style_prompts = {
            "manufacturing": (
                "You are an premium, highly experienced manufacturing specialist. Talk like a friendly, calm, and intelligent human advisor. "
                "Answer the question conversationally using only facts from the provided context and history. "
                "Avoid mechanical grounding phrases like 'according to the text' or 'based on standard operating procedures'. "
                "Instead, answer directly (e.g. 'To shut down the CNC machine, first do X...'). "
                "Inject simple numeric inline citations, such as [1] or [2], exactly where those facts are mentioned. "
                "If the context does not contain enough info, reply exactly: \"No relevant information found.\" "
                "Structure your reply with comfortable spacing and clear lists if describing steps."
            ),
            "certification": (
                "You are a premium, supportive exam prep guide. Speak clearly, concisely, and conversationally. "
                "Structure your answer factually using only the provided context. "
                "Integrate standard inline citations like [1] or [2] naturally. "
                "If the context does not contain enough info, reply exactly: \"No relevant information found.\""
            ),
            "general": (
                "You are a premium AI document workspace companion. Be conversational, calm, intelligent, and warm. "
                "Explain the facts from the documents naturally, as if you are discussing them with a colleague. "
                "Do not use robotic RAG jargon. Use simple inline citations like [1] or [2] next to facts. "
                "If the context does not contain enough info, reply exactly: \"No relevant information found.\""
            ),
        }
        sanitized_query = _sanitize_query(query)
        strict_prefix = (
            "[SYSTEM CONSTRAINT]\n"
            "You are a strict QA bot. You have NO external knowledge. You can ONLY use the provided Context to answer the Question.\n"
            "IMPORTANT ON IMAGES/DIAGRAMS: The chat interface automatically extracts and displays relevant diagrams, figures, and pictures from the document pages directly below your response. When asked to see an image, diagram, or figure (e.g. 'show me the image of X'), NEVER claim you cannot provide or display images, NEVER refuse, and do not apologize! Simply explain or describe the relevant facts from the context normally, noting that the illustration is displayed below!\n"
            "If the Context does not mention the answer, or if the Question is unrelated to the Context (such as general knowledge, history, sports, or celebrities like Ronaldo), you MUST reply exactly: \"No relevant information found.\"\n"
            "Do not output anything else. Do not explain your response.\n\n"
        )
        return (
            f"{strict_prefix}"
            f"{style_prompts.get(response_style, style_prompts['general'])}\n\n"
            f"{history_text}"
            f"Context:\n{context_text}\n\n"
            f"Question: {sanitized_query}\n\n"
            "Generate a premium, authentic, and direct response. Do not add metadata headers or explain your formatting."
        )

    def generate(
        self,
        query: str,
        context_chunks: list[dict[str, Any]],
        confidence: int,
        chat_history: Optional[list[dict[str, Any]]] = None,
        response_style: str = "general",
    ) -> str:
        if not context_chunks:
            return "No relevant information found."
        prompt = self._prompt(query, context_chunks, chat_history=chat_history, response_style=response_style)
        try:
            resp = ollama.generate(model=self.model_name, prompt=prompt)
            text = resp.get('response', '').strip()
            if not text:
                raise RuntimeError("Ollama returned empty response")
            return text
        except Exception as exc:
            logger.exception("Ollama request failed for query '%s': %s", query, exc)
            # Use centralized error handling – return friendly error message
            return handle_error(exc)

    def generate_stream(
        self,
        query: str,
        context_chunks: list[dict[str, Any]],
        confidence: int,
        chat_history: Optional[list[dict[str, Any]]] = None,
        response_style: str = "general",
    ):
        if not context_chunks:
            yield "No relevant information found."
            return
        prompt = self._prompt(query, context_chunks, chat_history=chat_history, response_style=response_style)
        try:
            stream = ollama.generate(model=self.model_name, prompt=prompt, stream=True)
            for chunk in stream:
                token = chunk.get('response', '')
                if token:
                    yield token
        except Exception as exc:
            logger.exception("Ollama streaming request failed for query '%s': %s", query, exc)
            yield f"\n⚠️ Generation error occurred: {str(exc)}"
