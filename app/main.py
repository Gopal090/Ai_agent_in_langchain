"""FastAPI server: streaming chat API under /api and the web UI at /."""

import json
import logging
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from groq import APIError, AuthenticationError, GroqError, NotFoundError, RateLimitError
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel, Field

from .agent import stream_agent
from .config import settings

log = logging.getLogger("uvicorn.error")

app = FastAPI(title="AI Agent in LangChain", version="1.0.0")


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(..., min_length=1)


def _error_message(exc: Exception) -> str:
    if isinstance(exc, AuthenticationError):
        return "Groq rejected the API key. Check GROQ_API_KEY in .env."
    if isinstance(exc, RateLimitError):
        return "Groq rate limit reached. Wait a moment and try again."
    if isinstance(exc, NotFoundError):
        return f"Groq model '{settings.chat_model}' was not found. Set CHAT_MODEL in .env to a current model."
    if isinstance(exc, GraphRecursionError):
        return f"The agent stopped after {settings.max_steps} tool steps without finishing. Try a simpler question."
    if isinstance(exc, APIError) and exc.message:
        return f"Groq request failed: {exc.message}"
    if isinstance(exc, GroqError):
        return f"Groq request failed: {type(exc).__name__}"
    log.exception("Agent run failed")
    return f"Something went wrong: {type(exc).__name__}"


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "model": settings.chat_model,
        "groq_key_configured": bool(settings.groq_api_key),
        "weatherstack_key_configured": bool(settings.weatherstack_api_key),
    }


@app.post("/api/chat")
def chat(req: ChatRequest) -> StreamingResponse:
    if not settings.groq_api_key:
        raise HTTPException(500, "GROQ_API_KEY is not set. Add it to the .env file and restart the server.")
    if req.messages[-1].role != "user":
        raise HTTPException(400, "The last message must be from the user.")
    history = [m.model_dump() for m in req.messages]

    def events():
        try:
            for event in stream_agent(history):
                yield _sse(event)
        except Exception as exc:  # report any failure to the UI instead of cutting the stream
            yield _sse({"type": "error", "message": _error_message(exc)})
        yield _sse({"type": "done"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# Serve the frontend last so /api routes take precedence.
app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="static")
