
import uuid
import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.dependencies import get_current_user
from app.agent.agent import TwiggyAgent

router = APIRouter(prefix="/api/genie", tags=["Genie"])

# In-memory sessions for the hackathon demo.
sessions = {}
session_locks = {}
sessions_lock = asyncio.Lock()


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


@router.post("/chat")
async def chat(
    data: ChatRequest,
    request: Request,
    user=Depends(get_current_user),
):
    token = request.headers.get("authorization", "")

    if not token.startswith("Bearer "):
        raise HTTPException(401, "Bearer token required")

    conversation_id = data.conversation_id or str(uuid.uuid4())
    session_key = f"{user.id}:{conversation_id}"

    async with sessions_lock:
        agent = sessions.get(session_key)

        if agent is None:
            agent = TwiggyAgent(token.split(" ", 1)[1])
            sessions[session_key] = agent
            session_locks[session_key] = asyncio.Lock()

        lock = session_locks[session_key]

    async with lock:
        try:
            if not agent.connected:
                await agent.start()

            result = await agent.chat(data.message)

            return {
                "conversation_id": conversation_id,
                "reply": result["reply"],
                "tool_calls": result["tool_calls"],
            }

        except Exception as exc:
            raise HTTPException(
                500,
                f"Genie error: {str(exc)}"
            )
