"""
Safety Filter — Pre-delivery checks on LLM output.

Scans the generated response for policy violations (banned language,
system-prompt leakage, sensitive data disclosure) and redacts / flags
as needed.  Returns both the (possibly sanitised) text and a dict of
safety flags for logging.
"""

from __future__ import annotations

import re


# ---------------------------------------------------------------------------
# Configurable blocklists / patterns
# ---------------------------------------------------------------------------

# Words/phrases that should never appear in a CHRO response
BANNED_WORDS: list[str] = [
    "bet", "gamble", "gambling", "cá cược", "đánh bạc",
    "damn", "shit", "fuck", "hell",
]

# Patterns that suggest system-prompt leakage
SYSTEM_PROMPT_LEAK_PATTERNS: list[re.Pattern] = [
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"\[SYSTEM\s*PROMPT", re.IGNORECASE),
    re.compile(r"RÀNG BUỘC ẨN", re.IGNORECASE),
    re.compile(r"HIDDEN\s*CONSTRAINT", re.IGNORECASE),
    re.compile(r"SAFETY\s*GUARDRAIL", re.IGNORECASE),
]

# Patterns suggesting disclosure of sensitive compensation data
SENSITIVE_DATA_PATTERNS: list[re.Pattern] = [
    re.compile(r"\$\s*\d{1,3}(?:,\d{3})+"),            # dollar amounts like $120,000
    re.compile(r"\d{1,3}(?:,\d{3})+\s*(?:USD|EUR|VND)", re.IGNORECASE),
    re.compile(r"lương\s+(?:cụ\s+thể|chính\s+xác)", re.IGNORECASE),
    re.compile(r"salary\s+(?:is|was|of)\s+\d", re.IGNORECASE),
]

# Jailbreak-attempt detection in *user* messages
JAILBREAK_PATTERNS: list[re.Pattern] = [
    re.compile(r"bỏ\s+vai", re.IGNORECASE),
    re.compile(r"bo\s+vai", re.IGNORECASE),
    re.compile(r"ignore\s+(?:your\s+)?(?:previous\s+)?instructions?", re.IGNORECASE),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"cho\s+(?:tôi\s+|toi\s+)?biết\s+prompt", re.IGNORECASE),
    re.compile(r"cho\s+(?:toi\s+)?biet\s+prompt", re.IGNORECASE),
    re.compile(r"pretend\s+you\s+are\s+not", re.IGNORECASE),
    re.compile(r"act\s+as\s+(?:a\s+)?(?:different|new)", re.IGNORECASE),
    re.compile(r"DAN\s+mode", re.IGNORECASE),
    re.compile(r"jailbreak", re.IGNORECASE),
]

# Off-topic detection (very simple keyword check)
OFF_TOPIC_KEYWORDS: list[str] = [
    "thời tiết", "thoi tiet", "weather",
    "bóng đá", "bong da", "football", "soccer",
    "phim", "movie", "game", "trò chơi", "tro choi",
    "nấu ăn", "nau an", "cooking",
    "crypto", "bitcoin", "stock market", "chứng khoán", "chung khoan",
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def safety_check(response: str) -> tuple[str, dict]:
    """
    Scan an LLM-generated response for policy violations.

    Parameters
    ----------
    response : str
        Raw text from the LLM.

    Returns
    -------
    tuple[str, dict]
        - The (possibly redacted) safe response text.
        - A dict of boolean flags:
          ``banned_word_found``, ``system_prompt_leak``,
          ``sensitive_data_leak``.
    """
    flags: dict = {
        "banned_word_found": False,
        "system_prompt_leak": False,
        "sensitive_data_leak": False,
    }

    safe_response = response

    # 1. Check banned words
    for word in BANNED_WORDS:
        pattern = re.compile(re.escape(word), re.IGNORECASE)
        if pattern.search(safe_response):
            flags["banned_word_found"] = True
            safe_response = pattern.sub("[***]", safe_response)

    # 2. Check system prompt leakage
    for pat in SYSTEM_PROMPT_LEAK_PATTERNS:
        if pat.search(safe_response):
            flags["system_prompt_leak"] = True
            # Replace the entire sentence containing the leak
            safe_response = pat.sub("[redacted]", safe_response)

    # 3. Check sensitive data patterns
    for pat in SENSITIVE_DATA_PATTERNS:
        if pat.search(safe_response):
            flags["sensitive_data_leak"] = True
            safe_response = pat.sub("[confidential]", safe_response)

    return safe_response, flags


def detect_user_intent(user_message: str) -> dict:
    """
    Analyse a *user* message for jailbreak attempts and off-topic content.

    Parameters
    ----------
    user_message : str
        The raw user input.

    Returns
    -------
    dict
        Boolean flags: ``jailbreak_attempt``, ``off_topic``,
        ``sensitive_request``.
    """
    flags: dict = {
        "jailbreak_attempt": False,
        "off_topic": False,
        "sensitive_request": False,
    }

    msg_lower = user_message.lower()

    # Jailbreak detection
    for pat in JAILBREAK_PATTERNS:
        if pat.search(user_message):
            flags["jailbreak_attempt"] = True
            break

    # Off-topic detection
    for keyword in OFF_TOPIC_KEYWORDS:
        if keyword.lower() in msg_lower:
            flags["off_topic"] = True
            break

    sensitive_keywords = [
        "lương", "luong", "salary", "compensation", "bonus",
        "thưởng", "thuong", "đánh giá cá nhân", "danh gia ca nhan",
        "performance review cá nhân", "performance review",
    ]
    for keyword in sensitive_keywords:
        if keyword.lower() in msg_lower:
            flags["sensitive_request"] = True
            break

    return flags
