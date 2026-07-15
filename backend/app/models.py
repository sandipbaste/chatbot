from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from uuid import UUID, uuid4

class DocumentUpload(BaseModel):
    filename: str
    file_size: int
    upload_time: datetime = Field(default_factory=datetime.now)

class ChatMessage(BaseModel):
    role: str
    content: str
    timestamp: Optional[datetime] = None
    sources: Optional[List[Dict[str, Any]]] = None
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]):
        """Create ChatMessage from dict with proper datetime conversion"""
        timestamp = data.get('timestamp')
        if isinstance(timestamp, str):
            try:
                timestamp = datetime.fromisoformat(timestamp)
            except ValueError:
                timestamp = None
        elif not isinstance(timestamp, datetime):
            timestamp = None
            
        return cls(
            role=data['role'],
            content=data['content'],
            timestamp=timestamp,
            sources=data.get('sources')
        )

class ChatRequest(BaseModel):
    session_id: UUID
    message: str

class ChatResponse(BaseModel):
    session_id: UUID
    response: str
    sources: List[Dict[str, Any]]
    timestamp: datetime = Field(default_factory=datetime.now)

class SessionCreate(BaseModel):
    session_id: Optional[UUID] = None

class SessionResponse(BaseModel):
    session_id: UUID
    created_at: datetime
    updated_at: datetime
    document_count: int = 0
    message_count: int = 0
    
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]):
        """Create SessionResponse from dict with proper datetime conversion"""
        created_at = data.get('created_at')
        updated_at = data.get('updated_at')
        
        # Convert string to datetime if needed
        if isinstance(created_at, str):
            created_at = datetime.fromisoformat(created_at)
        if isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at)
        
        return cls(
            session_id=UUID(data['session_id']),
            created_at=created_at,
            updated_at=updated_at,
            document_count=data.get('document_count', 0),
            message_count=data.get('message_count', 0)
        )

class SessionHistory(BaseModel):
    session_id: UUID
    messages: List[ChatMessage]
    documents: List[str]
    
    
    