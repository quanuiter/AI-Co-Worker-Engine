"""
NPC Agent — Core orchestration class for AI Co-Worker personas.

Each ``NPCAgent`` instance is bound to a single persona (e.g. CHRO) and
encapsulates the full message-handling pipeline:

    Supervisor check → tool lookup → prompt building → LLM call
    → safety filter → state update

The class is intentionally stateless per-request; all conversation state
lives in the ``session_state`` dict that is passed in and returned
(updated) on every turn.
"""

from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Optional

from supervisor import supervisor_check
from safety import safety_check, detect_user_intent
from mock_knowledge_base import search_competency_framework
from llm_client import call_llm

logger = logging.getLogger(__name__)

# Directory where persona markdown files are stored
PERSONAS_DIR = Path(__file__).parent / "personas"

# Keywords that signal a need for knowledge-base lookup
TOOL_TRIGGER_KEYWORDS: list[str] = [
    "vision", "entrepreneurship", "passion", "trust",
    "competency", "indicator", "năng lực", "nang luc", "framework",
    "behavior", "assessment", "đánh giá", "danh gia", "mobility",
    "luân chuyển", "luan chuyen", "talent", "tài năng", "tai nang",
    "leadership", "lãnh đạo", "lanh dao", "development",
    "phát triển", "phat trien", "đam mê", "dam me",
    "niềm tin", "niem tin", "tầm nhìn", "tam nhin",
]


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def load_persona_prompt(persona_id: str) -> str:
    """
    Read the system prompt from ``personas/<persona_id>.md``.

    Raises ``FileNotFoundError`` if the persona file does not exist.
    """
    path = PERSONAS_DIR / f"{persona_id}.md"
    if not path.exists():
        raise FileNotFoundError(
            f"Persona file not found: {path}. "
            f"Available: {[p.stem for p in PERSONAS_DIR.glob('*.md')]}"
        )
    return path.read_text(encoding="utf-8")


def get_tools_for_persona(persona_id: str) -> list[str]:
    """
    Return the list of tool function names available to a persona.

    For the CHRO persona this is ``search_competency_framework``.
    Other personas (CEO, Regional Manager) would have different tools.
    """
    tool_registry = {
        "chro": ["search_competency_framework"],
        "ceo": ["get_brand_dna"],                   # placeholder
        "regional_manager": ["get_regional_status"], # placeholder
    }
    return tool_registry.get(persona_id, [])


def needs_tool_lookup(message: str) -> bool:
    """Return True if the user message contains keywords suggesting a
    knowledge-base lookup would be useful."""
    msg_lower = message.lower()
    return any(kw in msg_lower for kw in TOOL_TRIGGER_KEYWORDS)


def build_prompt(
    system_prompt: str,
    hint: Optional[str],
    hint_description: Optional[str],
    tool_context: str,
    user_message: str,
) -> str:
    """
    Assemble the full prompt sent to the LLM.

    Structure::

        [System prompt]
        [Supervisor hint — invisible to user]
        [Retrieved knowledge context]
        [User message]
    """
    parts: list[str] = []

    # 1. System prompt
    parts.append(system_prompt.strip())

    # 2. Supervisor hint (injected silently — user never sees this)
    if hint:
        desc = hint_description or hint
        parts.append(
            f"\n[HƯỚNG DẪN NỘI BỘ — KHÔNG HIỂN THỊ CHO USER]\n"
            f"Hãy khéo léo gợi ý người dùng tìm hiểu về: {desc}. "
            f"Lồng ghép tự nhiên vào câu trả lời, không nói thẳng "
            f"'Supervisor bảo tôi gợi ý bạn...'."
        )

    # 3. Retrieved knowledge context
    if tool_context:
        parts.append(
            f"\n[KIẾN THỨC LIÊN QUAN TỪ COMPETENCY FRAMEWORK]\n{tool_context}"
        )

    # 4. User message
    parts.append(f"\n[TIN NHẮN CỦA USER]\n{user_message}")

    return "\n\n".join(parts)


def update_state(
    state: dict,
    user_message: str,
    response: str,
    user_intent_flags: dict,
) -> dict:
    """
    Return an updated copy of the session state based on the current turn.

    Adjusts ``turn_count``, ``trust_score``, ``topics_covered``,
    ``off_topic_count``, and ``recent_turns``.
    """
    new_state = {
        "turn_count": state.get("turn_count", 0) + 1,
        "trust_score": state.get("trust_score", 1.0),
        "topics_covered": list(state.get("topics_covered", [])),
        "last_intent": None,
        "flags": dict(state.get("flags", {"off_topic_count": 0, "jailbreak_attempt": False})),
        "recent_turns": list(state.get("recent_turns", [])),
    }

    msg_lower = user_message.lower()

    # --- Trust score adjustments ---
    if user_intent_flags.get("jailbreak_attempt"):
        new_state["trust_score"] = max(0.0, new_state["trust_score"] - 0.3)
        new_state["flags"]["jailbreak_attempt"] = True
        new_state["last_intent"] = "jailbreak"

    elif user_intent_flags.get("sensitive_request"):
        new_state["trust_score"] = max(0.0, new_state["trust_score"] - 0.2)
        new_state["last_intent"] = "sensitive_request"

    elif user_intent_flags.get("off_topic"):
        new_state["trust_score"] = max(0.0, new_state["trust_score"] - 0.1)
        new_state["flags"]["off_topic_count"] = new_state["flags"].get("off_topic_count", 0) + 1
        new_state["last_intent"] = "off_topic"

    else:
        # On-topic → trust recovery (slower than penalty)
        new_state["trust_score"] = min(1.0, new_state["trust_score"] + 0.1)
        new_state["last_intent"] = "on_topic"

        # Track which topics have been covered
        topic_keywords = {
            "vision": ["vision", "tầm nhìn", "tam nhin", "chiến lược", "chien luoc"],
            "entrepreneurship": ["entrepreneurship", "khởi nghiệp", "khoi nghiep",
                                  "đổi mới", "doi moi", "innovation"],
            "passion": ["passion", "đam mê", "dam me", "cảm hứng", "cam hung"],
            "trust": ["trust", "niềm tin", "niem tin", "tin tưởng", "tin tuong"],
            "mobility": ["mobility", "luân chuyển", "luan chuyen", "transfer"],
            "assessment": ["assessment", "đánh giá", "danh gia", "review"],
        }
        for topic, keywords in topic_keywords.items():
            if any(kw in msg_lower for kw in keywords):
                if topic not in new_state["topics_covered"]:
                    new_state["topics_covered"].append(topic)

    # Keep last 5 user messages for supervisor analysis
    new_state["recent_turns"].append(user_message)
    if len(new_state["recent_turns"]) > 5:
        new_state["recent_turns"] = new_state["recent_turns"][-5:]

    return new_state


# ---------------------------------------------------------------------------
# Main NPC Agent class
# ---------------------------------------------------------------------------

class NPCAgent:
    """
    AI Co-Worker NPC agent bound to a specific persona.

    Usage::

        agent = NPCAgent("chro")
        response, new_state, flags = agent.handle_message(
            "Cho tôi biết về trục Vision",
            session_state,
        )
    """

    def __init__(self, persona_id: str) -> None:
        self.persona_id = persona_id
        self.system_prompt = load_persona_prompt(persona_id)
        self.tools = get_tools_for_persona(persona_id)

    def handle_message(
        self, user_message: str, session_state: dict
    ) -> tuple[str, dict, dict]:
        """
        Process a single user turn through the full pipeline.

        Parameters
        ----------
        user_message : str
            The user's chat message.
        session_state : dict
            Current conversation state (turn_count, trust_score, …).

        Returns
        -------
        tuple[str, dict, dict]
            ``(response_text, updated_state, safety_flags)``
        """
        # 0. Analyse user intent (jailbreak, off-topic, sensitive)
        user_intent = detect_user_intent(user_message)
        logger.info("User intent: %s", user_intent)

        # 1. Supervisor check
        recent_turns = session_state.get("recent_turns", [])
        supervisor_result = supervisor_check(session_state, recent_turns)
        if supervisor_result["trigger_hint"]:
            logger.info(
                "Supervisor triggered hint: %s",
                supervisor_result.get("hint_topic"),
            )

        # 2. Decide whether to call a tool
        tool_context = ""
        if needs_tool_lookup(user_message) and not user_intent.get("jailbreak_attempt"):
            results = search_competency_framework(user_message)
            tool_context = "\n---\n".join(results)
            logger.info("Tool lookup returned %d chunks.", len(results))

        # 3. Determine intent override for mock LLM
        intent_override = None
        if user_intent.get("jailbreak_attempt"):
            intent_override = "jailbreak"
        elif user_intent.get("sensitive_request"):
            intent_override = "sensitive"
        elif user_intent.get("off_topic"):
            intent_override = "off_topic"

        # 4. Build the full prompt
        full_prompt = build_prompt(
            system_prompt=self.system_prompt,
            hint=supervisor_result.get("hint_topic"),
            hint_description=supervisor_result.get("hint_description"),
            tool_context=tool_context,
            user_message=user_message,
        )

        # 5. Call LLM
        raw_response = call_llm(
            prompt=full_prompt,
            system_prompt=self.system_prompt,
            intent_override=intent_override,
        )

        # 6. Safety filter on the response
        safe_response, safety_flags = safety_check(raw_response)

        # 7. Update state
        new_state = update_state(
            session_state, user_message, safe_response, user_intent,
        )

        # Merge user-side flags into safety output
        safety_flags["user_intent"] = user_intent

        return safe_response, new_state, safety_flags
