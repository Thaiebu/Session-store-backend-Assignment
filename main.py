from fastapi import FastAPI, HTTPException, Path, Query
from pydantic import BaseModel, Field
from typing import List, Optional, Literal
from uuid import UUID, uuid4
from datetime import datetime
from threading import Lock
import uvicorn

app = FastAPI(title="GenAI Chat App Backend", version="1.0")

# Thread-safety lock for in-memory store
store_lock = Lock()

# In-memory store structure:
# sessions: { str(session_id) : {"id": str, "created_at": str, "messages": [ ... ] } }
sessions = {}


def now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


class MessageIn(BaseModel):
    role: Literal["user", "assistant", "system"] = Field(..., description="Role who sent the message")
    content: str = Field(..., min_length=1, description="Message text")


class MessageOut(MessageIn):
    id: UUID = Field(..., description="Message unique id")
    created_at: str = Field(..., description="ISO timestamp UTC")


class SessionOut(BaseModel):
    id: UUID
    created_at: str
    message_count: int


@app.post("/sessions", response_model=SessionOut, status_code=201)
def create_session():
    """Create a new chat session. Returns session id and metadata."""
    session_id = uuid4()
    new_session = {
        "id": str(session_id),
        "created_at": now_iso(),
        "messages": [],
    }
    with store_lock:
        sessions[str(session_id)] = new_session
    return SessionOut(id=session_id, created_at=new_session["created_at"], message_count=0)


@app.post("/sessions/{session_id}/messages", response_model=MessageOut, status_code=201)
def add_message(
    session_id: UUID = Path(..., description="Session UUID to add message to"),
    message: MessageIn = ...,
):
    """Add a message to an existing session. Returns the stored message with id and timestamp."""
    sid = str(session_id)
    with store_lock:
        session = sessions.get(sid)
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")
        msg_id = uuid4()
        msg = {
            "id": str(msg_id),
            "role": message.role,
            "content": message.content,
            "created_at": now_iso(),
        }
        session["messages"].append(msg)
    return MessageOut(id=msg_id, role=msg["role"], content=msg["content"], created_at=msg["created_at"])


@app.get("/sessions/{session_id}/messages", response_model=List[MessageOut])
def get_messages(
    session_id: UUID = Path(..., description="Session UUID to fetch messages from"),
    limit: Optional[int] = Query(None, ge=1, description="Maximum number of messages to return (most recent first)"),
    offset: Optional[int] = Query(0, ge=0, description="Skip this many messages from most recent side"),
):
    """Retrieve messages for a session.

    Behavior:
    - Messages are stored in chronological order (oldest first).
    - By default returns the full list.
    - If `limit` is provided, returns up to `limit` messages taken from the most recent side.
    - `offset` can be used to paginate when `limit` is set.
    """
    sid = str(session_id)
    with store_lock:
        session = sessions.get(sid)
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")
        msgs = list(session["messages"])  # chronological oldest-first

    # If limit is provided, slice from the end (most recent)
    if limit is not None:
        # calculate start/end indices on the chronological list
        total = len(msgs)
        # start index (inclusive) of the slice we will return
        start = max(0, total - offset - limit)
        end = max(0, total - offset)
        sliced = msgs[start:end]
    else:
        # apply offset from the start (skip oldest messages)
        if offset:
            sliced = msgs[offset:]
        else:
            sliced = msgs

    # convert to MessageOut list
    out = []
    for m in sliced:
        out.append(MessageOut(id=m["id"], role=m["role"], content=m["content"], created_at=m["created_at"]))
    return out


@app.get("/sessions", response_model=List[SessionOut])
def list_sessions():
    """List all sessions (lightweight metadata). Useful for debugging/testing."""
    with store_lock:
        out = []
        for sid, s in sessions.items():
            out.append(SessionOut(id=UUID(sid), created_at=s["created_at"], message_count=len(s["messages"])))
    return out


@app.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: UUID = Path(...)):
    """Delete a session and its messages. Returns 204 No Content."""
    sid = str(session_id)
    with store_lock:
        if sid not in sessions:
            raise HTTPException(status_code=404, detail="Session not found")
        del sessions[sid]
    return


if __name__ == "__main__":
    

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
