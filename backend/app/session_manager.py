from uuid import UUID, uuid4
from typing import Dict, List, Optional, Any
from datetime import datetime
from app.database import DatabaseManager
from app.models import SessionResponse, SessionHistory, ChatMessage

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

class SessionManager:
    """Manages chat sessions with memory"""
    
    def __init__(self):
        self.active_sessions = {}
        self.max_history = 10
    
    def create_session(self, session_id: Optional[UUID] = None) -> UUID:
        if session_id is None:
            session_id = uuid4()
        
        if DatabaseManager.create_session(session_id):
            self.active_sessions[session_id] = []
            return session_id
        else:
            raise ValueError(f"Session {session_id} already exists")
    
    def get_session(self, session_id: UUID) -> Optional[SessionResponse]:
        session_data = DatabaseManager.get_session(session_id)
        if session_data:
            return SessionResponse(
                session_id=UUID(session_data['session_id']),
                created_at=safe_parse_datetime(session_data['created_at']),
                updated_at=safe_parse_datetime(session_data['updated_at']),
                document_count=len(DatabaseManager.get_session_documents(session_id)),
                message_count=len(DatabaseManager.get_session_history(session_id))
            )
        return None
    
    def get_all_sessions(self) -> List[SessionResponse]:
        sessions = DatabaseManager.get_all_sessions()
        result = []
        for s in sessions:
            result.append(
                SessionResponse(
                    session_id=UUID(s['session_id']),
                    created_at=safe_parse_datetime(s['created_at']),
                    updated_at=safe_parse_datetime(s['updated_at']),
                    document_count=s['document_count'],
                    message_count=s['message_count']
                )
            )
        return result
    
    def delete_session(self, session_id: UUID) -> bool:
        if session_id in self.active_sessions:
            del self.active_sessions[session_id]
        return DatabaseManager.delete_session(session_id)
    
    def add_message(self, session_id: UUID, role: str, content: str, sources: Optional[List[Dict]] = None):
        DatabaseManager.add_message(session_id, role, content, sources)
        
        if session_id in self.active_sessions:
            self.active_sessions[session_id].append({
                "role": role,
                "content": content,
                "sources": sources
            })
            if len(self.active_sessions[session_id]) > self.max_history * 2:
                self.active_sessions[session_id] = self.active_sessions[session_id][-20:]
    
    def get_history(self, session_id: UUID, limit: int = 50) -> List[Dict[str, Any]]:
        history = DatabaseManager.get_session_history(session_id, limit)
        # ✅ Ensure timestamps are properly formatted
        for msg in history:
            if msg.get('timestamp') and hasattr(msg['timestamp'], 'isoformat'):
                msg['timestamp'] = msg['timestamp'].isoformat()
        return history
    
    def get_summary(self, session_id: UUID) -> str:
        history = self.get_history(session_id, limit=20)
        if len(history) <= 10:
            return ""
        
        older_messages = history[:-10]
        summary = "Previous conversation summary:\n"
        for msg in older_messages:
            summary += f"{msg['role']}: {msg['content'][:100]}...\n"
        
        return summary