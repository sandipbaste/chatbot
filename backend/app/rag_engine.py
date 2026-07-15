import os
from typing import List, Dict, Any, Optional
from uuid import UUID
import tempfile
from pathlib import Path
from dotenv import load_dotenv
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load .env file
load_dotenv()

# LangChain imports
from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
from langchain_core.prompts import PromptTemplate

# Google Gemini imports
try:
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_google_genai import GoogleGenerativeAIEmbeddings
    logger.info("✅ Using langchain_google_genai")
except ImportError:
    try:
        from langchain_community.chat_models import ChatGooglePalm
        from langchain_community.embeddings import GooglePalmEmbeddings
        logger.info("✅ Using langchain_community Google")
    except ImportError:
        raise ImportError("Please install langchain-google-genai: pip install langchain-google-genai")

from app.database import DatabaseManager

class RAGEngine:
    def __init__(self):
        logger.info("🔧 Initializing RAG Engine...")
        
        # Check for Google API key
        google_api_key = os.getenv("GOOGLE_API_KEY")
        
        if not google_api_key:
            logger.error("❌ GOOGLE_API_KEY not found!")
            raise ValueError("GOOGLE_API_KEY is required. Please set it in your .env file.")
        else:
            logger.info(f"✅ GOOGLE_API_KEY loaded: {google_api_key[:20]}...")
        
        try:
            # Initialize Gemini embeddings
            logger.info("📊 Initializing Gemini Embeddings...")
            self.embeddings = GoogleGenerativeAIEmbeddings(
                google_api_key=google_api_key,
                model=os.getenv("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001")
            )
            logger.info("✅ Gemini Embeddings initialized")
        except Exception as e:
            logger.error(f"❌ Error initializing embeddings: {e}")
            raise
        
        try:
            # Initialize Gemini LLM
            logger.info("🤖 Initializing Gemini LLM...")
            self.llm = ChatGoogleGenerativeAI(
                google_api_key=google_api_key,
                model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                temperature=float(os.getenv("GEMINI_TEMPERATURE", 0.7)),
                convert_system_message_to_human=True
            )
            logger.info("✅ Gemini LLM initialized")
        except Exception as e:
            logger.error(f"❌ Error initializing LLM: {e}")
            raise
        
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=int(os.getenv("CHUNK_SIZE", 1000)),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", 200)),
            length_function=len,
        )
        
        # Store vector stores per session
        self.vector_stores = {}
        
        # Prompt template for RAG
        # Better prompt template
        # Better prompt template with general conversation support
        self.prompt_template = PromptTemplate(
            template="""You are a helpful AI assistant. You can answer general questions AND questions about the provided documents.

        CONTEXT FROM DOCUMENTS (if available):
        {context}

        CHAT HISTORY:
        {chat_history}

        USER QUESTION: {question}

        INSTRUCTIONS:
        1. If the question is a general greeting (hi, hello, how are you, etc.), respond naturally
        2. If the question is about the documents, answer based on the context
        3. If the context doesn't contain the answer, say "I don't have information about that in the document"
        4. For general questions not related to documents, use your general knowledge
        5. Keep answers friendly and helpful

        YOUR ANSWER: """,
            input_variables=["context", "chat_history", "question"]
        )
        logger.info("✅ RAG Engine initialized successfully with Gemini!")
    
    def process_document(self, file_content: bytes, filename: str, session_id: UUID) -> str:
        """Process uploaded document and add to vector store"""
        logger.info(f"📄 Processing document: {filename}")
        
        # Save file temporarily
        with tempfile.NamedTemporaryFile(delete=False, suffix=Path(filename).suffix) as tmp_file:
            tmp_file.write(file_content)
            tmp_path = tmp_file.name
            logger.info(f"📁 Temp file created: {tmp_path}")
        
        try:
            # Load document based on file type
            if filename.endswith('.pdf'):
                loader = PyPDFLoader(tmp_path)
                logger.info("📄 Loading PDF...")
            elif filename.endswith('.docx'):
                loader = Docx2txtLoader(tmp_path)
                logger.info("📄 Loading DOCX...")
            elif filename.endswith('.txt'):
                loader = TextLoader(tmp_path)
                logger.info("📄 Loading TXT...")
            else:
                raise ValueError(f"Unsupported file type: {filename}")
            
            documents = loader.load()
            logger.info(f"✅ Loaded {len(documents)} pages/documents")
            
            # Split into chunks
            chunks = self.text_splitter.split_documents(documents)
            logger.info(f"✅ Split into {len(chunks)} chunks")
            
            # Add metadata
            for chunk in chunks:
                chunk.metadata["source"] = filename
                chunk.metadata["session_id"] = str(session_id)
            
            # Create or update vector store
            persist_dir = f"./chroma_db/{session_id}"
            logger.info(f"📂 Vector store directory: {persist_dir}")
            
            if session_id in self.vector_stores:
                # Add to existing vector store
                self.vector_stores[session_id].add_documents(chunks)
                logger.info(f"✅ Added chunks to existing vector store")
            else:
                # Create new vector store
                vector_store = Chroma.from_documents(
                    documents=chunks,
                    embedding=self.embeddings,
                    persist_directory=persist_dir
                )
                self.vector_stores[session_id] = vector_store
                logger.info(f"✅ Created new vector store at {persist_dir}")
            
            # Store document info in database
            DatabaseManager.add_document(session_id, filename, tmp_path)
            logger.info(f"✅ Document info saved to database")
            
            return tmp_path
            
        except Exception as e:
            logger.error(f"❌ Error processing document: {e}")
            # Clean up temp file
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise e
    
    def get_response(self, session_id: UUID, query: str, chat_history: List[Dict[str, str]]) -> Dict[str, Any]:
        """Get response from RAG system"""
        logger.info(f"🔍 Getting response for query: {query[:50]}...")
        
        # Check if this is a general question
        general_questions = ["hi", "hello", "hey", "how are you", "what's up", "good morning", "good evening", "thanks", "thank you"]
        is_general = query.lower().strip() in general_questions or len(query.strip()) < 5
        
        # Try to get vector store
        has_vector_store = False
        docs = []
        
        if session_id in self.vector_stores:
            has_vector_store = True
            vector_store = self.vector_stores[session_id]
        else:
            persist_dir = f"./chroma_db/{session_id}"
            if os.path.exists(persist_dir):
                try:
                    self.vector_stores[session_id] = Chroma(
                        persist_directory=persist_dir,
                        embedding_function=self.embeddings
                    )
                    has_vector_store = True
                    vector_store = self.vector_stores[session_id]
                except Exception as e:
                    logger.error(f"❌ Error loading vector store: {e}")
        
        # Get relevant documents if vector store exists and question is not general
        context = ""
        sources = []
        
        if has_vector_store and not is_general:
            try:
                docs = vector_store.similarity_search(query, k=3)
                if docs:
                    context = "\n\n".join([doc.page_content for doc in docs])
                    for i, doc in enumerate(docs):
                        source_info = {
                            "source": doc.metadata.get("source", "Unknown"),
                            "content": doc.page_content[:200] + "...",
                            "page": doc.metadata.get("page", 1)
                        }
                        sources.append(source_info)
                    logger.info(f"📄 Found {len(docs)} relevant documents")
                else:
                    logger.info("📄 No relevant documents found")
            except Exception as e:
                logger.error(f"❌ Error in similarity search: {e}")
        else:
            if is_general:
                logger.info("💬 General question detected")
            else:
                logger.info("📄 No vector store available")
        
        # Prepare chat history string
        history_str = "\n".join([
            f"{msg['role']}: {msg['content']}" 
            for msg in chat_history[-6:]
        ])
        
        # Format prompt
        prompt = self.prompt_template.format(
            context=context if context else "No documents uploaded yet.",
            chat_history=history_str,
            question=query
        )
        
        try:
            # Get response from Gemini
            logger.info("🤖 Sending to Gemini API...")
            response = self.llm.invoke(prompt)
            
            response_text = response.content.strip() if hasattr(response, 'content') else str(response).strip()
            logger.info(f"✅ Response received: {response_text[:100]}...")
            
            return {
                "response": response_text,
                "sources": sources
            }
        except Exception as e:
            logger.error(f"❌ Error getting response: {e}")
            return {
                "response": f"Error: {str(e)}",
                "sources": []
            }
        
        # Extract context
        context = "\n\n".join([doc.page_content for doc in docs])
        logger.info(f"📝 Context length: {len(context)} characters")
        
        # Prepare chat history string
        history_str = "\n".join([
            f"{msg['role']}: {msg['content']}" 
            for msg in chat_history[-6:]
        ])
        logger.info(f"📚 History string length: {len(history_str)} characters")
        
        # Format prompt
        prompt = self.prompt_template.format(
            context=context,
            chat_history=history_str,
            question=query
        )
        logger.info(f"📝 Full prompt length: {len(prompt)} characters")
        logger.info(f"📝 Prompt preview: {prompt[:200]}...")
        
        try:
            # Get response from Gemini
            logger.info("🤖 Sending to Gemini API...")
            logger.info(f"🔑 Using API key: {os.getenv('GOOGLE_API_KEY')[:20]}...")
            
            response = self.llm.invoke(prompt)
            
            # Extract response text
            if hasattr(response, 'content'):
                response_text = response.content.strip()
            else:
                response_text = str(response).strip()
            
            logger.info(f"✅ Response received: {response_text[:100]}...")
            
            # Extract sources
            sources = []
            for i, doc in enumerate(docs):
                source_info = {
                    "source": doc.metadata.get("source", "Unknown"),
                    "content": doc.page_content[:200] + "...",
                    "page": doc.metadata.get("page", 1),
                    "relevance": f"Document {i+1}"
                }
                sources.append(source_info)
            
            return {
                "response": response_text,
                "sources": sources
            }
        except Exception as e:
            logger.error(f"❌ Error getting response from Gemini: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            return {
                "response": f"Error generating response: {str(e)}",
                "sources": []
            }
    
    def delete_session(self, session_id: UUID):
        """Delete vector store for session"""
        if session_id in self.vector_stores:
            del self.vector_stores[session_id]
        
        # Delete persisted files
        persist_dir = f"./chroma_db/{session_id}"
        if os.path.exists(persist_dir):
            import shutil
            shutil.rmtree(persist_dir)
            logger.info(f"✅ Deleted vector store at {persist_dir}")