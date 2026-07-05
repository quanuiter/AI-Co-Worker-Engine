# Quyết Định Thiết Kế — AI Co-Worker Engine

> Tài liệu ghi lại các quyết định kiến trúc & công nghệ, chốt từ đầu dự án.

---

## Quyết định chính

| # | Quyết định | Chọn | Phương án thay thế | Lý do |
|---|---|---|---|---|
| 1 | **NPC để code prototype** | CHRO (Chief HR Officer) | CEO, Regional Manager | Có Competency Framework 4 trục rõ ràng → dễ minh họa tool-use và knowledge retrieval. Persona phong phú nhất về hidden constraints. |
| 2 | **Framework backend** | FastAPI + Python thuần | LangChain, CrewAI, Flask | Ít phụ thuộc, dễ debug, code trong sáng. Giám khảo thấy rõ kiến trúc vì không bị ẩn sau abstraction layer. |
| 3 | **Vector DB / RAG** | Mock bằng list Python + keyword overlap | FAISS, Pinecone, ChromaDB | Đề bài chấp nhận "feasible plan". Interface `search_competency_framework()` giữ nguyên — swap sang FAISS chỉ cần thay implementation bên trong. |
| 4 | **LLM API** | Dual mode: real (OpenAI) + mock fallback | Chỉ mock / chỉ real | Mock cho demo không cần API key. Real API khi có key — swap tự động qua env var, interface `call_llm()` không đổi. |
| 5 | **State management** | In-memory dict per session | Redis, PostgreSQL, SQLite | Đủ cho prototype. Production chuyển sang Redis (session TTL) hoặc DB (audit trail). |
| 6 | **Supervisor architecture** | Rule-based, chạy trước LLM | LLM-based supervisor, sau LLM | Rule-based nhanh (~5-20ms), deterministic, dễ test. Hint inject vào prompt persona → user không biết Supervisor tồn tại. |
| 7 | **Safety filter** | Regex + keyword blocklist | LLM-based content moderation | Nhanh (~10-50ms), transparent, dễ audit. Production nên thêm LLM-based layer cho edge cases phức tạp hơn. |
| 8 | **Ngôn ngữ giao tiếp** | Tiếng Việt (primary) + English terms | Chỉ English | Phù hợp context Edtronaut (Vietnam-based), nhưng giữ technical terms bằng English cho consistency. |

---

## Trade-offs đã cân nhắc

### Latency vs Quality
- **Chọn**: Ưu tiên latency cho prototype (< 3s total)
- **Trade-off**: Mock RAG dùng keyword overlap thay vì semantic search → accuracy thấp hơn, nhưng tốc độ nhanh và không cần embedding model
- **Production path**: Thêm embedding model (e.g., `text-embedding-3-small`) + FAISS, cache top topics

### Complexity vs Time
- **Chọn**: Rule-based supervisor thay vì multi-agent LLM
- **Trade-off**: Không detect được edge cases tinh vi (ví dụ: user khéo léo dẫn dắt lạc đề), nhưng cover được 80% common cases
- **Production path**: Thêm LLM classifier cho intent detection, giữ rule-based làm fast-path

### Persona depth vs Multi-persona breadth
- **Chọn**: 1 NPC code đầy đủ (CHRO) + 2 NPC mô tả (CEO, Regional Manager)
- **Trade-off**: Chỉ demo được 1 persona, nhưng kiến trúc đã hỗ trợ multi-persona (thêm file `.md` + tool registry)
- **Production path**: Thêm `personas/ceo.md`, `personas/regional_manager.md`, mở rộng `get_tools_for_persona()`

---

## Constraints & Assumptions

1. **Không có production data thật** → tất cả Competency Framework content là mock, có gắn nhãn "ví dụ minh họa"
2. **Không yêu cầu authentication** → prototype không có auth layer (production cần JWT/OAuth)
3. **Single-threaded conversations** → mỗi session là 1 user nói chuyện với 1 NPC, không có multi-party
4. **Stateless deployment** → sessions mất khi restart server (acceptable cho demo)
