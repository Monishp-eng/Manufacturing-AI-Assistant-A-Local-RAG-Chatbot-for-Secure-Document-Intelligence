from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SafetyIntent:
    intent: str
    confidence: float
    matched_phrase: Optional[str] = None


_SAFETY_COMMANDS: list[tuple[str, list[str]]] = [
    ("emergency_stop", [
        r"emergency\s+stop",
        r"e\s*[- ]?stop",
        r"stop\s+the\s+line",
        r"emergency\s+shutdown",
        r"e-stop",
    ]),
    ("evacuate", [
        r"evacuate",
        r"evacuation",
        r"clear\s+the\s+area",
        r"get\s+out",
    ]),
    ("lockout_tagout", [
        r"lockout",
        r"tagout",
        r"loto",
        r"lock\s*out",
        r"tag\s*out",
    ]),
    ("power_off", [
        r"power\s+off",
        r"turn\s+off",
        r"shut\s+down",
        r"shutdown",
        r"power\s+down",
    ]),
]


def detect_safety_intent(text: str) -> Optional[SafetyIntent]:
    t = (text or "").lower()
    if not t.strip():
        return None

    best: Optional[SafetyIntent] = None

    for intent, patterns in _SAFETY_COMMANDS:
        for pat in patterns:
            if re.search(pat, t, flags=re.IGNORECASE):
                # Simple heuristic confidence
                conf = 0.92
                matched = pat
                if best is None or conf > best.confidence:
                    best = SafetyIntent(intent=intent, confidence=conf, matched_phrase=matched)

    return best


def safety_response_template(intent: str) -> str:
    if intent == "emergency_stop":
        return (
            "EMERGENCY STOP recognized. "
            "Follow your site emergency procedure immediately: "
            "stop the line, secure the area, and notify the safety lead."
        )
    if intent == "evacuate":
        return (
            "EVACUATE recognized. "
            "Stop work, move to the designated assembly point, and wait for an all-clear from the responsible authority."
        )
    if intent == "lockout_tagout":
        return (
            "LOCKOUT/TAGOUT recognized. "
            "Implement LOTO per the site SOP: isolate energy sources, verify zero energy, "
            "apply tags, and perform required checks before maintenance."
        )
    if intent == "power_off":
        return (
            "POWER OFF recognized. "
            "Stop the process safely and power down according to the machine shutdown procedure. "
            "If unsure, consult the relevant SOP in your documents."
        )

    return "Safety command recognized. Follow the appropriate safety procedure immediately."

