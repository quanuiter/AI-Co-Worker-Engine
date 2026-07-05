"""
Supervisor Agent — Rule-based conversation quality monitor.

Runs BEFORE the persona LLM responds.  Produces an optional "hint" that gets
injected *silently* into the persona prompt so the NPC can steer the
conversation without breaking character.  The user never sees the Supervisor
directly.
"""

from __future__ import annotations


# The four competency axes the CHRO persona covers — used for topic tracking
# and next-topic suggestion.
ALL_TOPICS = ["vision", "entrepreneurship", "passion", "trust", "mobility", "assessment"]


def has_repeated_intent(recent_turns: list[str], window: int = 3) -> bool:
    """
    Detect whether the user is repeating roughly the same question/intent.

    Uses a very lightweight heuristic: if any two messages in the last
    *window* turns share ≥ 40 % of their non-stop-word tokens, consider
    the intent repeated.
    """
    stop_words = {
        "là", "của", "và", "cho", "với", "trong", "không", "có", "được",
        "một", "các", "này", "đó", "the", "a", "an", "is", "are", "to",
        "for", "and", "of", "in", "on", "at", "by", "what", "how", "do",
        "i", "you", "we", "it", "tôi", "bạn", "chúng", "về", "từ",
    }

    recent = recent_turns[-window:]
    if len(recent) < 2:
        return False

    def tokens(text: str) -> set[str]:
        return set(text.lower().split()) - stop_words

    for i in range(len(recent)):
        for j in range(i + 1, len(recent)):
            t_i = tokens(recent[i])
            t_j = tokens(recent[j])
            if not t_i or not t_j:
                continue
            overlap = len(t_i & t_j) / min(len(t_i), len(t_j))
            if overlap >= 0.4:
                return True
    return False


def suggest_next_topic(session_state: dict) -> str:
    """
    Pick the next uncovered topic from the competency axes.

    Falls back to 'vision' (the most foundational axis) if everything
    has already been covered.
    """
    covered = set(session_state.get("topics_covered", []))
    for topic in ALL_TOPICS:
        if topic not in covered:
            return topic
    return "vision"  # safe default


def supervisor_check(session_state: dict, recent_turns: list[str]) -> dict:
    """
    Main entry point — called BEFORE the persona LLM builds its response.

    Parameters
    ----------
    session_state : dict
        The current conversation state (turn_count, topics_covered, flags, …).
    recent_turns : list[str]
        The last few *user* messages (not assistant responses).

    Returns
    -------
    dict
        ``{"trigger_hint": True, "hint_topic": "<topic>"}`` when the
        Supervisor decides to nudge the conversation, or
        ``{"trigger_hint": False}`` otherwise.
    """
    repeated = has_repeated_intent(recent_turns, window=3)

    stuck = (
        session_state.get("turn_count", 0) >= 3
        and len(session_state.get("topics_covered", [])) == 0
    )

    # Also trigger if user has gone off-topic multiple times
    high_off_topic = session_state.get("flags", {}).get("off_topic_count", 0) >= 2

    if repeated or stuck or high_off_topic:
        next_topic = suggest_next_topic(session_state)

        # Map internal topic key to a human-friendly Vietnamese description
        topic_descriptions = {
            "vision": "trục Vision trong Competency Framework — cách xây dựng tầm nhìn chiến lược",
            "entrepreneurship": "trục Entrepreneurship — tinh thần khởi nghiệp và đổi mới",
            "passion": "trục Passion — đam mê và gắn kết với thương hiệu",
            "trust": "trục Trust — xây dựng niềm tin trong tổ chức",
            "mobility": "chương trình Inter-brand Mobility — luân chuyển nhân sự giữa các brand",
            "assessment": "quy trình đánh giá năng lực (Competency Assessment)",
        }

        return {
            "trigger_hint": True,
            "hint_topic": next_topic,
            "hint_description": topic_descriptions.get(next_topic, next_topic),
        }

    return {"trigger_hint": False}
