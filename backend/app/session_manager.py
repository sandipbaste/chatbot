from uuid import UUID, uuid4
from typing import Dict, List, Optional, Any
from datetime import datetime
from app.database import DatabaseManager
from app.models import SessionResponse, SessionHistory, ChatMessage

class SessionManager:
    """Manages chat sessions with memory"""
    
    def __init__(self):
        self.active_sessions = {}  # In-memory cache for active sessions
        self.max_history = 10  # Keep last 10 exchanges
    
    def create_session(self, session_id: Optional[UUID] = None) -> UUID:
        """Create a new session"""
        if session_id is None:
            session_id = uuid4()
        
        # Store in database
        if DatabaseManager.create_session(session_id):
            self.active_sessions[session_id] = []
            return session_id
        else:
            raise ValueError(f"Session {session_id} already exists")
    
    def get_session(self, session_id: UUID) -> Optional[SessionResponse]:
        """Get session details"""
        session_data = DatabaseManager.get_session(session_id)
        if session_data:
            return SessionResponse(
                session_id=UUID(session_data['session_id']),
                created_at=datetime.fromisoformat(session_data['created_at']),
                updated_at=datetime.fromisoformat(session_data['updated_at']),
                document_count=len(DatabaseManager.get_session_documents(session_id)),
                message_count=len(DatabaseManager.get_session_history(session_id))
            )
        return None
    
    def get_all_sessions(self) -> List[SessionResponse]:
        """Get all sessions"""
        sessions = DatabaseManager.get_all_sessions()
        return [
            SessionResponse(
                session_id=UUID(s['session_id']),
                created_at=datetime.fromisoformat(s['created_at']),
                updated_at=datetime.fromisoformat(s['updated_at']),
                document_count=s['document_count'],
                message_count=s['message_count']
            )
            for s in sessions
        ]
    
    def delete_session(self, session_id: UUID) -> bool:
        """Delete a session"""
        if session_id in self.active_sessions:
            del self.active_sessions[session_id]
        return DatabaseManager.delete_session(session_id)
    
    def add_message(self, session_id: UUID, role: str, content: str, sources: Optional[List[Dict]] = None):
        """Add a message to session history"""
        DatabaseManager.add_message(session_id, role, content, sources)
        
        # Update cache
        if session_id in self.active_sessions:
            self.active_sessions[session_id].append({
                "role": role,
                "content": content,
                "sources": sources
            })
            # Keep only last 10 exchanges
            if len(self.active_sessions[session_id]) > self.max_history * 2:
                self.active_sessions[session_id] = self.active_sessions[session_id][-20:]
    
    def get_history(self, session_id: UUID, limit: int = 50) -> List[Dict[str, Any]]:
        """Get session history"""
        return DatabaseManager.get_session_history(session_id, limit)
    
    def get_summary(self, session_id: UUID) -> str:
        """Generate summary of older conversation history"""
        history = self.get_history(session_id, limit=20)
        if len(history) <= 10:
            return ""
        
        # Summarize older messages (beyond last 10)
        older_messages = history[:-10]
        summary = "Previous conversation summary:\n"
        for msg in older_messages:
            summary += f"{msg['role']}: {msg['content'][:100]}...\n"
        
        return summary