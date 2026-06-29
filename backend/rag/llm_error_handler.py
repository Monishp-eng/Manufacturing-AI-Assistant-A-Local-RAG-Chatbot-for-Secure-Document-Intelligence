import logging
import traceback
import uuid
from typing import Awaitable, Callable, Any

log = logging.getLogger("manufacturing_chatbot.llm_error")

def _new_request_id() -> str:
    """Generate a short request ID for traceability."""
    return uuid.uuid4().hex[:8]

async def with_error_handling(
    llm_callable: Callable[..., Awaitable[Any]],
    *args,
    **kwargs,
) -> Any:
    """Wrap an async LLM call with centralized offline‑only error handling.

    - Generates a request ID and logs the full traceback on any exception.
    - Returns a user‑friendly error string that includes the request ID.
    - No cloud fallback is performed; the system stays strictly offline.
    """
    request_id = _new_request_id()
    try:
        return await llm_callable(*args, **kwargs)
    except Exception as exc:
        tb = traceback.format_exc()
        log.error(
            "LLM call failed | request_id=%s | error=%s\n%s",
            request_id,
            exc,
            tb,
        )
        return (
            f"⚠️ Service temporarily unavailable – please retry "
            f"(request_id={request_id})"
        )
def handle_error(exc: Exception) -> str:
    """Synchronous version of error handling for non‑async contexts.

    Returns the same user‑friendly error string with a request ID.
    """
    request_id = _new_request_id()
    tb = traceback.format_exc()
    log.error(
        "LLM call failed | request_id=%s | error=%s\n%s",
        request_id,
        exc,
        tb,
    )
    return (
        f"⚠️ Service temporarily unavailable – please retry "
        f"(request_id={request_id})"
    )
