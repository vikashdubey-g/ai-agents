"""HTTP API for a web/mobile app front end.

Run:  uvicorn api:app --reload --port 8000
POST /chat  {"session_id": "abc", "message": "Flights from Lucknow to Mumbai tomorrow"}
"""

from __future__ import annotations

import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from airline_agent import build_agent

app = FastAPI(title="SkyBook Air Ticket Agent")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# One agent per chat session keeps each conversation's memory separate.
# In production, replace with a Strands session manager (e.g. S3SessionManager) so it survives restarts.
_sessions: dict[str, object] = {}
_lock = threading.Lock()


class ChatIn(BaseModel):
    session_id: str
    message: str


class ChatOut(BaseModel):
    session_id: str
    reply: str


def _agent_for(session_id: str):
    with _lock:
        if session_id not in _sessions:
            _sessions[session_id] = build_agent(callback_handler=None)
        return _sessions[session_id]


@app.post("/chat", response_model=ChatOut)
def chat(body: ChatIn) -> ChatOut:
    agent = _agent_for(body.session_id)
    result = agent(body.message)
    return ChatOut(session_id=body.session_id, reply=str(result))


@app.delete("/chat/{session_id}")
def reset(session_id: str) -> dict:
    _sessions.pop(session_id, None)
    return {"ok": True}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
