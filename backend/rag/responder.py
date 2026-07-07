"""GeminiResponder service for prompt execution with grounded local fallback."""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

try:
    import google.generativeai as genai
except Exception:
    genai = None

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from backend.config import settings
from .helpers import _sanitize_query

logger = logging.getLogger("manufacturing_chatbot.engine")


class GeminiResponder:
    """Generate grounded answers with Gemini and strict retries."""

    def __init__(self, api_key: str, model_name: str) -> None:
        self.api_key = api_key.strip()
        self.model_name = model_name
        self.available = bool(self.api_key and genai is not None)
        self.model = None

        if not self.api_key:
            logger.error("GEMINI_API_KEY is empty; Gemini generation is disabled")
            return

        if genai is None:
            logger.warning("google-generativeai is not available; Gemini generation is disabled")
            return

        try:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(self.model_name)
            logger.info("Gemini model initialized: %s", self.model_name)
        except Exception as exc:  # pragma: no cover - runtime dependent
            self.available = False
            logger.exception("Gemini initialization failed: %s", exc)

    def _prompt(
        self,
        query: str,
        context_chunks: list[dict[str, Any]],
        chat_history: Optional[list[dict[str, Any]]] = None,
        response_style: str = "general",
    ) -> str:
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

        image_guidance = (
            "IMPORTANT ON IMAGES/DIAGRAMS: The UI automatically extracts and displays relevant diagrams, "
            "figures, and pictures from the document pages directly below your response. When asked to see an image, "
            "diagram, or figure, NEVER claim you cannot show/provide images, NEVER refuse, and do not apologize! "
            "Simply explain or describe the relevant facts from the context normally, noting that the illustration is displayed below!\n\n"
        )

        return (
            f"{image_guidance}"
            f"{style_prompts.get(response_style, style_prompts['general'])}\n\n"
            f"{history_text}"
            f"Context:\n{context_text}\n\n"
            f"Question: {sanitized_query}\n\n"
            "Generate a premium, authentic, and direct response. Do not add metadata headers or explain your formatting."
        )

    @retry(
        retry=retry_if_exception_type((RuntimeError, ConnectionError, TimeoutError, OSError)),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    def _generate_with_retry(self, prompt: str) -> str:
        if self.model is None:
            raise RuntimeError("Gemini model is not initialized")

        response = self.model.generate_content(
            prompt,
            generation_config={
                "temperature": settings.LLM_TEMPERATURE,
                "max_output_tokens": settings.LLM_MAX_OUTPUT_TOKENS,
            },
            request_options={"timeout": settings.GEMINI_TIMEOUT_SECONDS},
        )
        text = getattr(response, "text", "") or ""
        if not text.strip():
            raise RuntimeError("Gemini returned an empty response")
        return text.strip()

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

        if not self.available or self.model is None:
            logger.warning("Gemini unavailable; using local grounded formatter")
            return self._local_answer(query, context_chunks, confidence, response_style=response_style)

        prompt = self._prompt(query, context_chunks, chat_history=chat_history, response_style=response_style)
        try:
            text = self._generate_with_retry(prompt)
            if "i could not find this information in the uploaded documents" in text.lower() or "no relevant information found" in text.lower():
                return "No relevant information found."
            return text
        except Exception as exc:  # pragma: no cover - network/model dependent
            logger.exception("Gemini request failed for query '%s': %s", query, exc)
            return self._local_answer(query, context_chunks, confidence, response_style=response_style)

    def generate_stream(
        self,
        query: str,
        context_chunks: list[dict[str, Any]],
        confidence: int,
        chat_history: Optional[list[dict[str, Any]]] = None,
        response_style: str = "general",
    ):
        """Streams the LLM generation or simulates streaming for the local fallback responder."""
        if not context_chunks:
            yield "No relevant information found."
            return

        if not self.available or self.model is None:
            logger.warning("Gemini unavailable; streaming local grounded fallback")
            local_ans = self._local_answer(query, context_chunks, confidence, response_style=response_style)
            for phrase in local_ans.split(" "):
                yield phrase + " "
                import time
                time.sleep(0.01)
            return

        prompt = self._prompt(query, context_chunks, chat_history=chat_history, response_style=response_style)
        try:
            response = self.model.generate_content(
                prompt,
                generation_config={
                    "temperature": settings.LLM_TEMPERATURE,
                    "max_output_tokens": settings.LLM_MAX_OUTPUT_TOKENS,
                },
                request_options={"timeout": settings.GEMINI_TIMEOUT_SECONDS},
                stream=True,
            )
            for chunk in response:
                text_chunk = getattr(chunk, "text", "") or ""
                if text_chunk:
                    yield text_chunk
        except Exception as exc:
            logger.exception("Gemini streaming request failed for query '%s': %s", query, exc)
            local_ans = self._local_answer(query, context_chunks, confidence, response_style=response_style)
            for phrase in local_ans.split(" "):
                yield phrase + " "
                import time
                time.sleep(0.01)

    def _local_answer(
        self,
        query: str,
        context_chunks: list[dict[str, Any]],
        confidence: int,
        response_style: str = "general",
    ) -> str:
        if not context_chunks:
            return "No relevant information found."

        paragraphs = []
        for idx, chunk in enumerate(context_chunks[:3], start=1):
            content = chunk["content"]
            metadata = chunk["metadata"]

            # Clean up the content to extract a natural paragraph
            sect_title = metadata.get("section_title", "")
            if content.startswith(sect_title + "\n"):
                body_text = content[len(sect_title) + 1 :]
            else:
                body_text = content

            # Split the body text into sentences using simple regex
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", body_text) if s.strip()]
            if not sentences:
                continue

            # Keep only the top 4 sentences to remain concise and professional
            clean_sentences = []
            for s in sentences[:4]:
                # Clean up leading list/bullet markers to avoid double list numbering
                cleaned = re.sub(r"^[-•*#\d+.)\s]+", "", s).strip()
                cleaned = cleaned.rstrip(".")
                if cleaned:
                    clean_sentences.append(cleaned)

            if clean_sentences:
                paragraph = ". ".join(clean_sentences) + f". [{idx}]"
                paragraphs.append(paragraph)

        if not paragraphs:
            return "No relevant information found."

        return "\n\n".join(paragraphs)
