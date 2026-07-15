from fastapi import APIRouter, HTTPException
from uuid import UUID
from typing import List
from datetime import datetime
from app.models import SessionResponse, SessionHistory, ChatMessage
from app.session_manager import SessionManager
from app.database import DatabaseManager

router = APIRouter()
session_manager = SessionManager()

def safe_parse_datetime(value):
    """Safely parse datetime from string or return as is"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return value
    return value

@router.get("/sessions", response_model=List[SessionResponse])
async def get_sessions():
    """Get all sessions"""
    return session_manager.get_all_sessions()

@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session(session_id: UUID):
    """Get session details"""
    session = session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session

@router.get("/sessions/{session_id}/history", response_model=SessionHistory)
async def get_session_history(session_id: UUID):
    """Get session chat history"""
    session = session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    history = session_manager.get_history(session_id)
    documents = DatabaseManager.get_session_documents(session_id)
    
    # ✅ Fix: Handle datetime objects properly
    messages = []
    for msg in history:
        timestamp = msg.get('timestamp')
        # If timestamp is datetime object, keep as is
        # If it's string, parse it
        if isinstance(timestamp, str):
            try:
                timestamp = datetime.fromisoformat(timestamp)
            except ValueError:
                timestamp = timestamp
        
        messages.append(
            ChatMessage(
                role=msg['role'],
                content=msg['content'],
                timestamp=timestamp,
                sources=msg.get('sources')
            )
        )
    
    return SessionHistory(
        session_id=session_id,
        messages=messages,
        documents=documents
    )

@router.delete("/sessions/{session_id}")
async def delete_session(session_id: UUID):
    """Delete a session"""
    if session_manager.delete_session(session_id):
        return {"message": "Session deleted successfully"}
    raise HTTPException(status_code=404, detail="Session not found")

@router.post("/sessions")
async def create_session():
    """Create a new session"""
    session_id = session_manager.create_session()
    return {"session_id": str(session_id)}