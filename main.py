"""
AI Co-Worker Engine — FastAPI Application.

Exposes a ``POST /chat`` endpoint that accepts user messages and returns
NPC responses along with updated conversation state and safety flags.
Sessions are stored in-memory (suitable for demo/prototype).
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from agent import NPCAgent

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-20s | %(levelname)-5s | %(message)s",
    datefmt="%H:%M:%S",
)

# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="AI Co-Worker Engine",
    description=(
        "Prototype API for AI NPC co-workers (Gucci 2.0 Case). "
        "Currently supports the CHRO persona with state management, "
        "mock RAG tool-use, supervisor hints, and safety guardrails."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve the chat UI
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# ---------------------------------------------------------------------------
# In-memory session store  (demo only — use Redis/DB in production)
# ---------------------------------------------------------------------------

sessions: dict[str, dict] = {}

# Pre-initialised NPC agents (one per persona type)
agents: dict[str, NPCAgent] = {}


def _get_agent(persona_id: str) -> NPCAgent:
    """Lazily create and cache an NPCAgent for the given persona."""
    if persona_id not in agents:
        try:
            agents[persona_id] = NPCAgent(persona_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return agents[persona_id]


def _default_state() -> dict:
    """Return a fresh session state dict."""
    return {
        "turn_count": 0,
        "trust_score": 1.0,
        "topics_covered": [],
        "last_intent": None,
        "flags": {"off_topic_count": 0, "jailbreak_attempt": False},
        "recent_turns": [],
    }


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    session_id: Optional[str] = Field(
        default=None,
        description="Existing session ID. Leave empty to start a new session.",
    )
    persona_id: str = Field(
        default="chro",
        description="Which NPC persona to talk to (e.g. 'chro').",
    )
    message: str = Field(
        ...,
        description="The user's chat message.",
        min_length=1,
    )


class ChatResponse(BaseModel):
    session_id: str
    response: str
    state: dict
    safety_flags: dict


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def root():
    """Redirect to the chat UI."""
    return RedirectResponse(url="/static/index.html")


@app.get("/health")
async def health_check():
    """Simple health-check endpoint."""
    return {"status": "ok", "service": "ai-coworker-engine", "version": "0.1.0"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """
    Send a message to an NPC co-worker and receive a response.

    - If ``session_id`` is omitted, a new session is created automatically.
    - The response includes the updated conversation state and any safety
      flags that were triggered.
    """
    # Resolve or create session
    if req.session_id and req.session_id in sessions:
        session_state = sessions[req.session_id]
        session_id = req.session_id
    else:
        session_id = req.session_id or str(uuid.uuid4())
        session_state = _default_state()

    # Get (or create) the agent for this persona
    agent = _get_agent(req.persona_id)

    # Process the message through the full pipeline
    response_text, new_state, safety_flags = agent.handle_message(
        req.message, session_state,
    )

    # Persist updated state
    sessions[session_id] = new_state

    return ChatResponse(
        session_id=session_id,
        response=response_text,
        state=new_state,
        safety_flags=safety_flags,
    )


@app.get("/sessions/{session_id}")
async def get_session(session_id: str):
    """Retrieve the current state of a session (for debugging)."""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session_id": session_id, "state": sessions[session_id]}


# ---------------------------------------------------------------------------
# Run with: uvicorn main:app --reload
# ---------------------------------------------------------------------------
