from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from uuid import UUID, uuid4

class DocumentUpload(BaseModel):
    filename: str
    file_size: int
    upload_time: datetime = Field(default_factory=datetime.now)

class ChatMessage(BaseModel):
    role: str  # 'user' or 'assistant'
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    sources: Optional[List[Dict[str, Any]]] = None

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
    document_count: int
    message_count: int

class SessionHistory(BaseModel):
    session_id: UUID
    messages: List[ChatMessage]
    documents: List[str]