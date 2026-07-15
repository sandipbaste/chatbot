from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from uuid import UUID
import os
from app.rag_engine import RAGEngine
from app.session_manager import SessionManager
from app.database import DatabaseManager
import logging

logger = logging.getLogger(__name__)

router = APIRouter()
rag_engine = RAGEngine()
session_manager = SessionManager()

@router.post("/upload")
async def upload_document(
    session_id: str = Query(..., description="Session ID"),
    file: UploadFile = File(...)
):
    """Upload a document for a session"""
    logger.info(f"📤 Upload request received for session: {session_id}")
    logger.info(f"📄 File: {file.filename}")
    
    try:
        session_uuid = UUID(session_id)
    except ValueError:
        logger.error(f"❌ Invalid session_id format: {session_id}")
        raise HTTPException(status_code=400, detail="Invalid session_id format")
    
    # Check if session exists
    session = session_manager.get_session(session_uuid)
    if not session:
        logger.error(f"❌ Session not found: {session_id}")
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Validate file type
    allowed_extensions = {'.pdf', '.docx', '.txt'}
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in allowed_extensions:
        logger.error(f"❌ Unsupported file type: {file_ext}")
        raise HTTPException(
            status_code=400, 
            detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}"
        )
    
    try:
        # Read file content
        content = await file.read()
        logger.info(f"✅ File read: {len(content)} bytes")
        
        # Check if RAG engine has process_document method
        if not hasattr(rag_engine, 'process_document'):
            logger.error("❌ RAGEngine has no 'process_document' method!")
            raise HTTPException(
                status_code=500, 
                detail="RAGEngine configuration error. Please check the implementation."
            )
        
        # Process document
        file_path = rag_engine.process_document(content, file.filename, session_uuid)
        logger.info(f"✅ Document processed: {file_path}")
        
        return {
            "message": "Document uploaded successfully",
            "filename": file.filename,
            "session_id": str(session_uuid),
            "file_path": file_path
        }
    
    except AttributeError as e:
        logger.error(f"❌ AttributeError: {str(e)}")
        raise HTTPException(
            status_code=500, 
            detail=f"Method not found: {str(e)}. Please check RAGEngine implementation."
        )
    except Exception as e:
        logger.error(f"❌ Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))