"""
Mock Knowledge Base — Competency Framework RAG (keyword-based).

Provides a list of document chunks covering the Gucci Group Competency Framework
(4 axes × 3 levels) and a simple keyword-overlap search function that mimics
a real vector-search retrieval pipeline.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Mock document corpus — Competency Framework 4 axes × 3 levels
# ---------------------------------------------------------------------------

MOCK_COMPETENCY_DOCS: list[str] = [
    # ── VISION ──────────────────────────────────────────────────────────────
    "VISION — Associate Level: Hiểu chiến lược brand mình đang phục vụ. "
    "Có khả năng liên kết công việc hàng ngày với mục tiêu thương hiệu. "
    "Chủ động tìm hiểu xu hướng ngành luxury để đóng góp ý tưởng.",

    "VISION — Mid Level: Đóng góp vào chiến lược bộ phận, kết nối mục tiêu "
    "team với định hướng brand. Nhận diện được cơ hội và rủi ro chiến lược "
    "trong phạm vi chức năng của mình. Có tư duy liên ngành (cross-functional).",

    "VISION — Senior Level: Xây được roadmap 3 năm gắn với cả brand DNA và "
    "Group direction. Chủ động cảnh báo rủi ro chiến lược cho cả brand và "
    "Group. Định hình chiến lược dài hạn cho brand, trong khung Group DNA. "
    "Có khả năng truyền cảm hứng chiến lược cho toàn bộ team.",

    # ── ENTREPRENEURSHIP ────────────────────────────────────────────────────
    "ENTREPRENEURSHIP — Associate Level: Chủ động đề xuất cải tiến quy trình "
    "làm việc hàng ngày. Sẵn sàng thử nghiệm cách làm mới trong phạm vi "
    "được phép. Có tư duy 'ownership' với công việc được giao.",

    "ENTREPRENEURSHIP — Mid Level: Khởi xướng dự án cải tiến có quy mô vừa, "
    "quản lý rủi ro khi thử nghiệm. Có khả năng tính toán ROI cơ bản cho "
    "các đề xuất. Khuyến khích team thử nghiệm có kiểm soát.",

    "ENTREPRENEURSHIP — Senior Level: Dám thử nghiệm có kiểm soát, chịu "
    "trách nhiệm kết quả. Xây dựng văn hóa innovation trong tổ chức. "
    "Có khả năng balance giữa risk-taking và brand safety. Mentor cho "
    "các leader cấp dưới về entrepreneurial mindset.",

    # ── PASSION ─────────────────────────────────────────────────────────────
    "PASSION — Associate Level: Thể hiện đam mê với ngành luxury và brand "
    "mình đang phục vụ. Hiểu và sống với giá trị thương hiệu trong công "
    "việc hàng ngày. Tạo trải nghiệm tích cực cho khách hàng và đồng nghiệp.",

    "PASSION — Mid Level: Truyền cảm hứng cho team về giá trị brand. "
    "Kết nối đam mê cá nhân với mục tiêu tổ chức. Xây dựng môi trường "
    "làm việc nơi mọi người cảm thấy tự hào về brand mình phục vụ.",

    "PASSION — Senior Level: Là đại sứ thương hiệu (brand ambassador) trong "
    "mọi tương tác. Xây dựng văn hóa 'passion-driven performance' trong "
    "toàn bộ tổ chức. Kết nối sứ mệnh brand với câu chuyện lớn hơn của "
    "Group và ngành.",

    # ── TRUST ───────────────────────────────────────────────────────────────
    "TRUST — Associate Level: Trung thực, đáng tin cậy trong công việc. "
    "Giữ cam kết với deadline và chất lượng. Tôn trọng tính bảo mật của "
    "thông tin nội bộ. Xây dựng quan hệ tốt với đồng nghiệp.",

    "TRUST — Mid Level: Tạo môi trường an toàn tâm lý cho team bày tỏ ý "
    "kiến. Transparent trong giao tiếp với stakeholder. Xử lý conflict "
    "công bằng và dựa trên dữ liệu. Earn trust từ cross-functional partners.",

    "TRUST — Senior Level: Xây dựng văn hóa trust-based leadership trong "
    "tổ chức. Minh bạch trong quyết định chiến lược, chấp nhận accountability. "
    "Là người mà cả team và peer đều tin tưởng tham vấn. Bảo vệ lợi ích "
    "dài hạn của tổ chức trên lợi ích ngắn hạn cá nhân.",

    # ── GENERAL / CROSS-CUTTING ─────────────────────────────────────────────
    "INTER-BRAND MOBILITY: Chương trình luân chuyển nhân sự giữa 9 brand "
    "trong Group (Gucci, Bottega Veneta, Balenciaga, Saint Laurent, "
    "Alexander McQueen, Brioni, Boucheron, Pomellato, Qeelin). Mục tiêu: "
    "phát triển 'T-shaped leaders' có chuyên môn sâu ở 1 brand + hiểu biết "
    "rộng về Group. Quy trình: đề cử → đánh giá readiness → matching → "
    "onboarding tại brand mới. Điều kiện: tối thiểu 2 năm tại brand hiện tại.",

    "GROUP HR PHILOSOPHY: Group HR đóng vai trò 'support not impose' — "
    "hỗ trợ, không áp đặt. Mỗi brand giữ quyền tự chủ tuyển dụng và "
    "phát triển nhân sự, nhưng phải align với Group Competency Framework. "
    "Group cung cấp: framework, tools, best practices, và talent pool chung.",

    "COMPETENCY ASSESSMENT PROCESS: Đánh giá năng lực dựa trên Competency "
    "Framework 4 trục, thực hiện 2 lần/năm (mid-year review + year-end). "
    "Phương pháp: self-assessment + manager assessment + 360-degree feedback "
    "(tùy level). Kết quả dùng cho: development plan, promotion readiness, "
    "inter-brand mobility eligibility.",

    "TALENT IDENTIFICATION: Group HR duy trì một 'Group Talent Pool' bao gồm "
    "high-potential leaders từ tất cả 9 brands. Tiêu chí vào pool: đạt ít "
    "nhất 'Strong' trên 3/4 trục competency + được brand HR và line manager "
    "đề cử. Pool được review mỗi quý bởi Group HR Committee.",

    "LEADERSHIP DEVELOPMENT PROGRAMS: Group cung cấp 3 chương trình phát "
    "triển lãnh đạo: (1) Emerging Leaders — cho Associate → Mid transition, "
    "(2) Leadership Accelerator — cho Mid → Senior transition, (3) Executive "
    "Circle — cho Senior leaders chuẩn bị vai trò C-suite. Mỗi chương trình "
    "kéo dài 6-12 tháng, kết hợp coaching, mentoring, và project assignment.",
]


def keyword_overlap(query: str, document: str) -> float:
    """
    Calculate a simple keyword-overlap score between a query and a document.

    Normalises both strings to lowercase, splits into word tokens, and returns
    the ratio of shared unique tokens to the total unique query tokens.

    Returns
    -------
    float
        Score in [0.0, 1.0]. Higher means more overlap.
    """
    query_tokens = set(query.lower().split())
    doc_tokens = set(document.lower().split())

    # Remove very common stop-words to reduce noise
    stop_words = {
        "là", "của", "và", "cho", "với", "trong", "không", "có", "được",
        "một", "các", "này", "đó", "the", "a", "an", "is", "are", "to",
        "for", "and", "of", "in", "on", "at", "by", "what", "how", "do",
        "i", "you", "we", "it", "that", "this", "tôi", "bạn", "chúng",
        "về", "từ", "như", "khi", "nếu", "thì", "cũng", "rất", "đã",
    }
    query_tokens -= stop_words
    doc_tokens -= stop_words

    if not query_tokens:
        return 0.0

    overlap = query_tokens & doc_tokens
    return len(overlap) / len(query_tokens)


def search_competency_framework(query: str, top_k: int = 3) -> list[str]:
    """
    Mock RAG: find the most relevant chunks from the Competency Framework.

    Uses simple keyword-overlap scoring on a static list of document chunks.
    In production this would be replaced by a proper vector-search (FAISS,
    Pinecone, etc.) — the interface stays the same.

    Parameters
    ----------
    query : str
        The user's question or search string.
    top_k : int
        Maximum number of chunks to return.

    Returns
    -------
    list[str]
        Up to *top_k* document chunks with positive overlap scores,
        ordered by relevance (highest first).
    """
    scored = [(doc, keyword_overlap(query, doc)) for doc in MOCK_COMPETENCY_DOCS]
    scored.sort(key=lambda x: x[1], reverse=True)
    return [doc for doc, score in scored[:top_k] if score > 0]
