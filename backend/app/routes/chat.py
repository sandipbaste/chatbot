from fastapi import APIRouter, HTTPException
from uuid import UUID
import logging
from app.models import ChatRequest, ChatResponse
from app.session_manager import SessionManager
from app.rag_engine import RAGEngine

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter()
session_manager = SessionManager()
rag_engine = RAGEngine()

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Send a message to the chatbot"""
    logger.info(f"📨 Chat request received for session: {request.session_id}")
    logger.info(f"💬 Message: {request.message}")
    
    session_id = request.session_id
    message = request.message
    
    # Check if session exists
    session = session_manager.get_session(session_id)
    if not session:
        logger.error(f"❌ Session not found: {session_id}")
        raise HTTPException(status_code=404, detail="Session not found")
    
    logger.info(f"✅ Session found: {session_id}")
    
    # Get chat history for context
    history = session_manager.get_history(session_id, limit=20)
    logger.info(f"📚 Chat history length: {len(history)}")
    
    try:
        # Get response from RAG engine
        logger.info("🤖 Calling RAG engine...")
        result = rag_engine.get_response(session_id, message, history)
        logger.info(f"✅ RAG engine response received")
        logger.info(f"📝 Response preview: {result['response'][:100]}...")
        
        # Save user message
        logger.info("💾 Saving user message...")
        session_manager.add_message(session_id, "user", message)
        logger.info("✅ User message saved")
        
        # Save assistant response
        logger.info("💾 Saving assistant response...")
        session_manager.add_message(
            session_id, 
            "assistant", 
            result["response"],
            result["sources"]
        )
        logger.info("✅ Assistant response saved")
        
        return ChatResponse(
            session_id=session_id,
            response=result["response"],
            sources=result["sources"]
        )
        
    except Exception as e:
        logger.error(f"❌ Error in chat: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))