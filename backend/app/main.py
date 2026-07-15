from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import init_database
from app.routes import upload, chat, sessions
import os
from dotenv import load_dotenv

# Force import python-multipart to register it
try:
    import multipart
    import python_multipart
    print("✅ python-multipart imported successfully")
except ImportError as e:
    print(f"❌ python-multipart import error: {e}")

# Load environment variables
load_dotenv()

# Check Google API key
google_key = os.getenv("GOOGLE_API_KEY")
if not google_key:
    print("⚠️  WARNING: GOOGLE_API_KEY not found in .env file!")
else:
    print(f"✅ GOOGLE_API_KEY loaded: {google_key[:20]}...")

# Initialize database
init_database()

# Create FastAPI app
app = FastAPI(
    title="AI Chatbot with RAG (Gemini)",
    description="Backend API for AI Chatbot with RAG using Google Gemini",
    version="1.0.0"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(upload.router, tags=["Upload"])
app.include_router(chat.router, tags=["Chat"])
app.include_router(sessions.router, tags=["Sessions"])

@app.get("/")
async def root():
    return {
        "message": "AI Chatbot with RAG API (Gemini)",
        "version": "1.0.0",
        "endpoints": [
            "/upload - Upload documents",
            "/chat - Chat with AI",
            "/sessions - Manage sessions"
        ]
    }

@app.get("/health")
async def health_check():
    return {"status": "healthy", "ai_provider": "Google Gemini"}