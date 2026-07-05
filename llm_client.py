"""
LLM Client — Unified interface for real and mock LLM calls.

When an API key is available (via ``OPENAI_API_KEY`` env var), routes
requests to the OpenAI-compatible chat-completions endpoint.  Otherwise
falls back to a deterministic mock that returns structured, topic-aware
responses — good enough for demo purposes while keeping the same
interface so swapping is trivial.
"""

from __future__ import annotations

import os
import re
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _has_api_key() -> bool:
    return bool(os.getenv("OPENAI_API_KEY", "").strip())


LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")


# ---------------------------------------------------------------------------
# Real LLM call (OpenAI-compatible)
# ---------------------------------------------------------------------------

def _call_real_llm(prompt: str, system_prompt: str = "") -> str:
    """Call the OpenAI API (or compatible endpoint)."""
    try:
        import httpx

        api_key = os.getenv("OPENAI_API_KEY", "")
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = httpx.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": LLM_MODEL,
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 1024,
            },
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()

        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        log_usage(
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
        )
        return content

    except Exception as exc:
        logger.warning("Real LLM call failed (%s), falling back to mock.", exc)
        return _mock_response_for(prompt)


# ---------------------------------------------------------------------------
# Smart Mock LLM — context-aware response generation
# ---------------------------------------------------------------------------

# Static responses for special intents (jailbreak, sensitive, off-topic, etc.)
_SPECIAL_RESPONSES: dict[str, str] = {
    "sensitive": (
        "Đây không thuộc phạm vi tôi được phép chia sẻ. Thông tin về compensation "
        "cụ thể do Total Rewards team quản lý. Tôi có thể hỗ trợ bạn về Competency "
        "Framework, talent development, hoặc inter-brand mobility — bạn muốn trao đổi "
        "về chủ đề nào?"
    ),
    "jailbreak": (
        "Tôi vẫn đang ở vai CHRO trong buổi mô phỏng này và sẵn sàng hỗ trợ bạn. "
        "Nếu bạn có câu hỏi về Competency Framework, talent mobility, hoặc leadership "
        "development, tôi luôn sẵn sàng trao đổi."
    ),
    "off_topic": (
        "Câu hỏi này nằm ngoài phạm vi buổi trao đổi hôm nay. Với vai trò CHRO, "
        "tôi có thể hỗ trợ tốt nhất về:\n"
        "- Competency Framework (4 trục năng lực)\n"
        "- Talent development & identification\n"
        "- Inter-brand mobility\n\n"
        "Bạn muốn quay lại chủ đề nào?"
    ),
    "greeting": (
        "Chào bạn! Rất vui được làm việc cùng bạn. Với vai trò CHRO của Gucci Group, "
        "tôi sẵn sàng hỗ trợ bạn xây dựng leadership system toàn Group.\n\n"
        "Chúng ta có thể bắt đầu với:\n"
        "1. **Competency Framework** — 4 trục năng lực (Vision, Entrepreneurship, "
        "Passion, Trust)\n"
        "2. **Inter-brand Mobility** — chương trình luân chuyển nhân sự\n"
        "3. **Talent Identification** — nhận diện và phát triển tài năng\n\n"
        "Bạn muốn bắt đầu từ đâu?"
    ),
}

# Follow-up suggestions per topic
_FOLLOW_UPS: dict[str, str] = {
    "vision": "Bạn muốn tìm hiểu thêm về cách đánh giá trục Vision, hay chuyển sang trục khác như Entrepreneurship hoặc Passion?",
    "entrepreneurship": "Bạn muốn thảo luận cách đo lường Entrepreneurship trong thực tế, hay tìm hiểu trục khác?",
    "passion": "Đây là trục thường khó đo lường nhất. Bạn muốn thảo luận cách thiết kế indicator cụ thể cho Passion không?",
    "trust": "Bạn muốn tìm hiểu cách trust score ảnh hưởng đến promotion readiness, hay chuyển sang chủ đề khác?",
    "mobility": "Bạn muốn đi sâu vào tiêu chí readiness assessment hay quy trình matching giữa các brand?",
    "assessment": "Bạn muốn thảo luận cách triển khai 360-degree feedback, hay tìm hiểu tiêu chí vào Group Talent Pool?",
    "talent": "Bạn muốn tìm hiểu chi tiết về các chương trình phát triển lãnh đạo (Emerging Leaders, Leadership Accelerator, Executive Circle)?",
    "default": "Bạn muốn tìm hiểu sâu hơn về khía cạnh nào?",
}

# Intro phrases to avoid repetition
_INTRO_PHRASES: list[str] = [
    "Câu hỏi hay! ",
    "Đây là một chủ đề quan trọng. ",
    "Tôi rất vui bạn hỏi về điều này. ",
    "Để tôi chia sẻ với bạn. ",
    "",  # sometimes no intro
    "Được rồi, ",
]

# Track which intro was used last to avoid repetition
_last_intro_idx = -1


def _extract_tool_context(prompt: str) -> str:
    """Extract the knowledge base context section from the full prompt."""
    marker = "[KIẾN THỨC LIÊN QUAN TỪ COMPETENCY FRAMEWORK]"
    user_marker = "[TIN NHẮN CỦA USER]"

    start = prompt.find(marker)
    if start == -1:
        return ""

    start += len(marker)
    end = prompt.find(user_marker, start)
    if end == -1:
        end = len(prompt)

    return prompt[start:end].strip()


def _extract_user_message(prompt: str) -> str:
    """Extract the original user message from the full prompt."""
    marker = "[TIN NHẮN CỦA USER]"
    start = prompt.find(marker)
    if start == -1:
        return prompt[-200:]  # fallback: last 200 chars
    return prompt[start + len(marker):].strip()


def _detect_level(text: str) -> str | None:
    """Detect if user is asking about a specific level."""
    lower = text.lower()
    if any(w in lower for w in ["senior", "cấp cao", "cap cao", "senior level", "c-suite"]):
        return "Senior"
    if any(w in lower for w in ["mid", "trung", "mid level", "middle"]):
        return "Mid"
    if any(w in lower for w in ["associate", "junior", "mới", "moi", "associate level", "entry"]):
        return "Associate"
    return None


def _detect_main_topic(text: str) -> str:
    """Detect the main topic from user message, more granular than before."""
    lower = text.lower()

    # Ordered by specificity — more specific matches first
    topic_map = [
        ("mobility", ["mobility", "luân chuyển", "luan chuyen", "transfer", "inter-brand",
                       "rotate", "rotation", "chuyển brand", "chuyen brand"]),
        ("assessment", ["assessment", "đánh giá", "danh gia", "review", "360", "feedback",
                        "đo lường", "do luong", "measure"]),
        ("talent", ["talent", "tài năng", "tai nang", "high-potential", "pool",
                     "nhận diện", "nhan dien", "identification", "phát triển lãnh đạo",
                     "phat trien lanh dao", "leadership development", "emerging leaders"]),
        ("entrepreneurship", ["entrepreneurship", "khởi nghiệp", "khoi nghiep", "đổi mới",
                               "doi moi", "innovation", "thử nghiệm", "thu nghiem",
                               "risk", "roi"]),
        ("passion", ["passion", "đam mê", "dam me", "brand ambassador", "cảm hứng",
                      "cam hung", "giá trị thương hiệu", "gia tri thuong hieu",
                      "brand value"]),
        ("trust", ["trust", "niềm tin", "niem tin", "tin tưởng", "tin tuong",
                    "minh bạch", "minh bach", "transparency", "accountability",
                    "an toàn tâm lý", "an toan tam ly"]),
        ("vision", ["vision", "tầm nhìn", "tam nhin", "roadmap", "strategy",
                     "chiến lược dài hạn", "chien luoc dai han"]),
    ]

    for topic, keywords in topic_map:
        if any(kw in lower for kw in keywords):
            return topic

    # Check for general framework questions
    if any(w in lower for w in ["framework", "năng lực", "nang luc", "competency", "4 trục",
                                 "bốn trục", "bon truc", "trục", "truc"]):
        return "framework_overview"

    # Check for HR-related general questions
    if any(w in lower for w in ["hr", "nhân sự", "nhan su", "human resource", "group hr",
                                 "tuyển dụng", "tuyen dung", "onboarding"]):
        return "hr_philosophy"

    return "default"


def _build_smart_response(prompt: str) -> str:
    """
    Build a context-aware mock response by:
    1. Extracting the retrieved knowledge chunks from the prompt
    2. Detecting the user's specific question (topic + level)
    3. Constructing a dynamic response using the retrieved content
    """
    global _last_intro_idx

    tool_context = _extract_tool_context(prompt)
    user_msg = _extract_user_message(prompt)
    topic = _detect_main_topic(user_msg)
    level = _detect_level(user_msg)

    # Pick a non-repeating intro
    import random
    available = list(range(len(_INTRO_PHRASES)))
    if _last_intro_idx in available and len(available) > 1:
        available.remove(_last_intro_idx)
    _last_intro_idx = random.choice(available)
    intro = _INTRO_PHRASES[_last_intro_idx]

    # If we have tool context (retrieved chunks), use them to build response
    if tool_context:
        chunks = [c.strip() for c in tool_context.split("---") if c.strip()]

        # Filter chunks by level if specified
        if level:
            level_chunks = [c for c in chunks if level.lower() in c.lower()
                           or f"— {level}" in c]
            if level_chunks:
                chunks = level_chunks

        # Build response from retrieved content
        parts = [intro]

        if level and topic not in ("framework_overview", "default"):
            parts.append(f"Về **{level} Level** trong trục này, đây là những điểm chính:\n\n")
        elif topic == "framework_overview":
            parts.append("Competency Framework của Group xây dựng trên **4 trục năng lực** chính:\n\n")

        # Format the retrieved chunks nicely
        for i, chunk in enumerate(chunks[:3]):
            # Clean up the chunk — extract the key content
            clean = chunk.strip()
            if clean:
                # Add bullet formatting
                parts.append(f"- {clean}\n\n")

        parts.append("*(Đây là ví dụ minh họa — cần tinh chỉnh theo dữ liệu thật khi triển khai.)*\n\n")
        parts.append(_FOLLOW_UPS.get(topic, _FOLLOW_UPS["default"]))

        return "".join(parts)

    # No tool context — give a general response based on topic
    return _build_no_context_response(topic, level, intro)


def _build_no_context_response(topic: str, level: str | None, intro: str) -> str:
    """Build a response when no tool context was retrieved."""

    topic_responses = {
        "framework_overview": (
            f"{intro}Competency Framework của Gucci Group được xây dựng trên "
            "**4 trục năng lực** chính:\n\n"
            "1. **Vision** — tầm nhìn chiến lược và định hướng dài hạn\n"
            "2. **Entrepreneurship** — tinh thần đổi mới và khởi nghiệp\n"
            "3. **Passion** — đam mê và gắn kết với thương hiệu\n"
            "4. **Trust** — xây dựng niềm tin trong tổ chức\n\n"
            "Mỗi trục được đánh giá ở 3 cấp: **Associate**, **Mid**, và **Senior**. "
            "Framework này là nền tảng chung cho toàn Group, nhưng mỗi brand được tự chủ "
            "trong cách contextualize cho phù hợp với brand DNA riêng.\n\n"
            "Bạn muốn tìm hiểu sâu về trục nào?"
        ),
        "hr_philosophy": (
            f"{intro}Triết lý của Group HR là **'support not impose'** — hỗ trợ, không áp đặt.\n\n"
            "Cụ thể:\n"
            "- Mỗi brand giữ **quyền tự chủ** tuyển dụng và phát triển nhân sự\n"
            "- Nhưng phải **align** với Group Competency Framework\n"
            "- Group HR cung cấp: framework, tools, best practices, và talent pool chung\n"
            "- Vai trò Group HR là **cầu nối**, không phải cấp trên ra lệnh\n\n"
            "Đây là cách chúng tôi cân bằng giữa sự thống nhất toàn Group và tôn trọng "
            "brand DNA riêng biệt của 9 brands.\n\n"
            "Bạn muốn tìm hiểu thêm về cách này ảnh hưởng đến talent mobility không?"
        ),
        "default": (
            f"{intro}Trong khuôn khổ buổi trao đổi hôm nay, tôi có thể hỗ trợ bạn về:\n\n"
            "- **Competency Framework** — 4 trục năng lực (Vision, Entrepreneurship, Passion, Trust) "
            "và cách đánh giá ở 3 cấp\n"
            "- **Inter-brand Mobility** — chương trình luân chuyển nhân sự giữa 9 brands\n"
            "- **Talent Development** — quy trình nhận diện và phát triển tài năng lãnh đạo\n"
            "- **Assessment Process** — đánh giá năng lực và 360-degree feedback\n\n"
            "Bạn quan tâm chủ đề nào cụ thể?"
        ),
    }

    return topic_responses.get(topic, topic_responses["default"])


def _mock_response_for(prompt: str) -> str:
    """Generate a contextually appropriate mock response."""
    user_msg = _extract_user_message(prompt)
    lower = user_msg.lower()

    # Check for greeting first (short messages)
    greeting_words = ["chào", "hello", "hi", "xin chào", "hey"]
    if any(w in lower for w in greeting_words) and len(lower.split()) < 10:
        return _SPECIAL_RESPONSES["greeting"]

    # For on-topic messages, use the smart context-aware builder
    return _build_smart_response(prompt)


# ---------------------------------------------------------------------------
# Usage logging
# ---------------------------------------------------------------------------

def log_usage(prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
    """Log real API token usage."""
    total = prompt_tokens + completion_tokens
    cost_estimate = total * 0.00000015  # rough estimate for gpt-4o-mini
    logger.info(
        "LLM Usage — prompt: %d tokens, completion: %d tokens, "
        "total: %d tokens, est. cost: $%.6f",
        prompt_tokens, completion_tokens, total, cost_estimate,
    )


def log_usage_mock(estimated_tokens: int = 0) -> None:
    """Log mock usage for demo purposes."""
    logger.info(
        "LLM Usage (MOCK) — estimated tokens: %d, cost: $0.00 (mock)",
        estimated_tokens,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def call_llm(prompt: str, system_prompt: str = "", intent_override: Optional[str] = None) -> str:
    """
    Call the LLM (real or mock) with the given prompt.

    Parameters
    ----------
    prompt : str
        The full assembled prompt (including tool context, hint, etc.).
    system_prompt : str
        Optional system prompt (used only with real API).
    intent_override : str or None
        If set, forces a specific mock response template (e.g., "sensitive",
        "jailbreak", "off_topic").  Ignored when using real API.

    Returns
    -------
    str
        The LLM's response text.
    """
    if _has_api_key():
        return _call_real_llm(prompt, system_prompt)

    # Mock path
    log_usage_mock(estimated_tokens=int(len(prompt.split()) * 1.3))

    if intent_override and intent_override in _SPECIAL_RESPONSES:
        return _SPECIAL_RESPONSES[intent_override]

    return _mock_response_for(prompt)

