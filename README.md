# AI Co-Worker Engine

> NPC-based AI Simulation for Executive Leadership Training — Gucci 2.0 Case Study

## Overview

AI Co-Worker Engine là hệ thống mô phỏng NPC (Non-Player Character) cho đào tạo leadership trong luxury group. Learner "chat" trực tiếp với các AI executive (CHRO, CEO, Regional Manager) trong các tình huống thực tế, hệ thống theo dõi conversation state và đảm bảo NPC giữ vai xuyên suốt.

**Prototype hiện tại**: CHRO persona — Chief HR Officer, chuyên về Competency Framework & Talent Development.

## Features

- **Role-Playing Fidelity** — NPC giữ vai khi bị jailbreak, từ chối tiết lộ thông tin nhạy cảm
- **State Management** — Trust score, topic tracking, intent detection theo từng turn
- **Mock RAG** — 17 knowledge chunks với keyword-overlap search (cùng interface với FAISS)
- **Supervisor Agent** — Rule-based, phát hiện user "stuck" hoặc lặp câu hỏi, inject hint ngầm
- **Safety Guardrails** — Jailbreak detection, banned word redaction, system prompt leak protection
- **Chat UI** — Giao diện web dark-mode với real-time state panel

## Quick Start

```bash
# Clone repo
git clone <repo-url>
cd ai-coworker-engine

# Install dependencies
pip install -r requirements.txt

# Chạy test tự động (6 turn, không cần API key)
python test_run.py

# Hoặc khởi động server + chat UI
uvicorn main:app --reload
# Mở http://localhost:8000
```

## Project Structure

```
ai-coworker-engine/
├── main.py                     # FastAPI app — POST /chat + serve UI
├── agent.py                    # NPCAgent — orchestration pipeline
├── supervisor.py               # Rule-based supervisor + hint injection
├── safety.py                   # Jailbreak detection, safety filters
├── llm_client.py               # LLM client (real OpenAI hoặc mock)
├── mock_knowledge_base.py      # 17 document chunks + keyword search
├── test_run.py                 # Automated 6-turn test conversation
├── personas/
│   ├── chro.md                 # CHRO system prompt
│   └── dialogue_examples.md    # 5 dialogue scenarios
├── docs/
│   ├── state_management.md     # State design + turn-by-turn examples
│   └── slide_deck_content.md   # 15 slides content
├── static/
│   └── index.html              # Chat UI (dark-mode)
├── decisions.md                # Architectural decisions
├── requirements.txt            # Python dependencies
└── .env.example                # Environment variables template
```

## Architecture

```
User → FastAPI → NPCAgent Pipeline:
  1. Intent Detection (jailbreak? sensitive? off-topic?)
  2. Supervisor Check (hint injection nếu user stuck)
  3. Tool Lookup (mock RAG — keyword search)
  4. Prompt Assembly (system + hint + context + user msg)
  5. LLM Call (real API hoặc mock)
  6. Safety Filter (redaction, leak protection)
  7. State Update (trust score, topics, flags)
→ Response + Updated State
```

## API

### POST /chat

```json
{
  "persona_id": "chro",
  "message": "Cho tôi biết về trục Vision",
  "session_id": null
}
```

Response:
```json
{
  "session_id": "uuid",
  "response": "Về trục Vision trong Competency Framework...",
  "state": {
    "turn_count": 1,
    "trust_score": 1.0,
    "topics_covered": ["vision"],
    "last_intent": "on_topic"
  },
  "safety_flags": {}
}
```

### GET /health
Health check endpoint.

### GET /sessions/{session_id}
Retrieve session state (debug).

## LLM Configuration

Mặc định chạy **mock mode** (không cần API key). Để dùng LLM thật:

```bash
cp .env.example .env
# Sửa file .env:
OPENAI_API_KEY=sk-your-key-here
```

Hệ thống tự detect và switch — không cần sửa code.

## Tech Stack

| Component | Choice | Rationale |
|---|---|---|
| Language | Python 3.10+ | Best AI/ML ecosystem |
| Backend | FastAPI | Async, auto-docs, lightweight |
| LLM | OpenAI (optional) | Cheap, easy swap |
| RAG | Mock → FAISS | Same interface |
| Safety | Regex + blocklist | Fast, auditable |

## License

MIT
