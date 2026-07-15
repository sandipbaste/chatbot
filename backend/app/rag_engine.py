import os
from typing import List, Dict, Any, Optional
from uuid import UUID
import tempfile
from pathlib import Path
from dotenv import load_dotenv
import logging
import time

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load .env file
load_dotenv()

# LangChain imports
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.prompts import PromptTemplate

# ✅ Try to import docx2txt
try:
    from langchain_community.document_loaders import Docx2txtLoader
    logger.info("✅ Docx2txtLoader imported successfully")
except ImportError:
    logger.warning("⚠️ Docx2txtLoader not found, installing...")
    import subprocess
    subprocess.check_call(['pip', 'install', 'docx2txt'])
    from langchain_community.document_loaders import Docx2txtLoader

# Google Gemini imports
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.database import DatabaseManager

class RAGEngine:
    def __init__(self):
        logger.info("🔧 Initializing RAG Engine...")
        
        # Check for Google API key
        google_api_key = os.getenv("GOOGLE_API_KEY")
        if not google_api_key:
            logger.error("❌ GOOGLE_API_KEY not found!")
            raise ValueError("GOOGLE_API_KEY is required.")
        else:
            logger.info(f"✅ GOOGLE_API_KEY loaded: {google_api_key[:20]}...")
        
        # Check for Qdrant credentials
        qdrant_url = os.getenv("QDRANT_URL")
        qdrant_api_key = os.getenv("QDRANT_API_KEY")
        
        if not qdrant_url or not qdrant_api_key:
            logger.warning("⚠️ Qdrant credentials not found. Using local ChromaDB...")
            self.use_qdrant = False
        else:
            self.use_qdrant = True
            logger.info(f"✅ Qdrant Cloud configured")
        
        try:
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
        
        self.vector_stores = {}
        self.embedding_dim = None
        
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
        logger.info("✅ RAG Engine initialized successfully!")
    
    def _get_embedding_dimension(self):
        if self.embedding_dim is None:
            test_vector = self.embeddings.embed_query("test")
            self.embedding_dim = len(test_vector)
            logger.info(f"📊 Embedding dimension: {self.embedding_dim}")
        return self.embedding_dim
    
    def _get_vector_store(self, session_id: UUID):
        if session_id in self.vector_stores:
            return self.vector_stores[session_id]
        
        if self.use_qdrant:
            try:
                from langchain_qdrant import Qdrant
                from qdrant_client import QdrantClient
                from qdrant_client.http.models import Distance, VectorParams
                
                collection_name = f"chatbot_{str(session_id).replace('-', '_')}"
                
                client = QdrantClient(
                    url=os.getenv("QDRANT_URL"),
                    api_key=os.getenv("QDRANT_API_KEY"),
                    timeout=120,
                )
                
                embedding_dim = self._get_embedding_dimension()
                
                try:
                    collection_info = client.get_collection(collection_name)
                    current_dim = collection_info.config.params.vectors.size
                    if current_dim != embedding_dim:
                        client.delete_collection(collection_name)
                        client.create_collection(
                            collection_name=collection_name,
                            vectors_config=VectorParams(
                                size=embedding_dim,
                                distance=Distance.COSINE
                            )
                        )
                except Exception:
                    client.create_collection(
                        collection_name=collection_name,
                        vectors_config=VectorParams(
                            size=embedding_dim,
                            distance=Distance.COSINE
                        )
                    )
                
                vector_store = Qdrant(
                    client=client,
                    collection_name=collection_name,
                    embeddings=self.embeddings,
                )
                self.vector_stores[session_id] = vector_store
                logger.info(f"✅ Qdrant collection ready: {collection_name}")
                return vector_store
            except Exception as e:
                logger.error(f"❌ Qdrant error: {e}. Falling back to ChromaDB...")
                self.use_qdrant = False
                return self._get_vector_store(session_id)
        else:
            from langchain_community.vectorstores import Chroma
            persist_dir = f"./chroma_db/{session_id}"
            os.makedirs(persist_dir, exist_ok=True)
            
            vector_store = Chroma(
                persist_directory=persist_dir,
                embedding_function=self.embeddings
            )
            self.vector_stores[session_id] = vector_store
            logger.info(f"✅ ChromaDB ready at {persist_dir}")
            return vector_store
    
    def process_document(self, file_content: bytes, filename: str, session_id: UUID) -> str:
        """Process uploaded document and add to vector store"""
        logger.info(f"📄 Processing document: {filename}")
        
        with tempfile.NamedTemporaryFile(delete=False, suffix=Path(filename).suffix) as tmp_file:
            tmp_file.write(file_content)
            tmp_path = tmp_file.name
        
        try:
            # ✅ Load document based on file type - Support all formats
            file_ext = Path(filename).suffix.lower()
            logger.info(f"📂 File extension: {file_ext}")
            
            if file_ext == '.pdf':
                logger.info("📄 Loading PDF...")
                loader = PyPDFLoader(tmp_path)
            elif file_ext == '.docx':
                logger.info("📄 Loading DOCX...")
                try:
                    loader = Docx2txtLoader(tmp_path)
                except Exception as e:
                    logger.error(f"❌ Docx2txtLoader failed: {e}")
                    # Fallback to python-docx
                    from langchain_community.document_loaders import UnstructuredWordDocumentLoader
                    loader = UnstructuredWordDocumentLoader(tmp_path)
            elif file_ext == '.txt':
                logger.info("📄 Loading TXT...")
                loader = TextLoader(tmp_path)
            elif file_ext == '.doc':
                logger.info("📄 Loading DOC (old format)...")
                try:
                    from langchain_community.document_loaders import UnstructuredWordDocumentLoader
                    loader = UnstructuredWordDocumentLoader(tmp_path)
                except ImportError:
                    raise ValueError("UnstructuredWordDocumentLoader not available. Please install: pip install unstructured")
            else:
                raise ValueError(f"Unsupported file type: {filename}. Please upload PDF, DOCX, DOC, or TXT files.")
            
            documents = loader.load()
            logger.info(f"✅ Loaded {len(documents)} pages/documents")
            
            # Split into chunks
            chunks = self.text_splitter.split_documents(documents)
            logger.info(f"✅ Split into {len(chunks)} chunks")
            
            for chunk in chunks:
                chunk.metadata["source"] = filename
                chunk.metadata["session_id"] = str(session_id)
                chunk.metadata["file_type"] = file_ext
            
            vector_store = self._get_vector_store(session_id)
            
            # Add with retry logic
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    if self.use_qdrant and hasattr(vector_store, 'add_documents'):
                        batch_size = 20
                        for i in range(0, len(chunks), batch_size):
                            batch = chunks[i:i+batch_size]
                            vector_store.add_documents(batch)
                            logger.info(f"✅ Added batch {i//batch_size + 1}")
                    else:
                        vector_store.add_documents(chunks)
                    
                    logger.info(f"✅ Added chunks to vector store")
                    break
                except Exception as e:
                    logger.warning(f"⚠️ Attempt {attempt + 1} failed: {e}")
                    if attempt == max_retries - 1:
                        raise
                    time.sleep(3 * (attempt + 1))
            
            DatabaseManager.add_document(session_id, filename, tmp_path)
            logger.info(f"✅ Document saved")
            
            return tmp_path
            
        except Exception as e:
            logger.error(f"❌ Error: {e}")
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise e
    
    def get_response(self, session_id: UUID, query: str, chat_history: List[Dict[str, str]]) -> Dict[str, Any]:
        """Get response from RAG system"""
        logger.info(f"🔍 Getting response for: {query[:50]}...")
        
        general_questions = ["hi", "hello", "hey", "how are you", "what's up", "good morning", "good evening", "thanks", "thank you"]
        is_general = query.lower().strip() in general_questions or len(query.strip()) < 5
        
        docs = []
        sources = []
        context = ""
        
        if not is_general:
            try:
                vector_store = self._get_vector_store(session_id)
                if vector_store:
                    docs = vector_store.similarity_search(query, k=3)
                    if docs:
                        context = "\n\n".join([doc.page_content for doc in docs])
                        for doc in docs:
                            sources.append({
                                "source": doc.metadata.get("source", "Unknown"),
                                "content": doc.page_content[:200] + "...",
                                "page": doc.metadata.get("page", 1),
                                "file_type": doc.metadata.get("file_type", "Unknown")
                            })
                        logger.info(f"📄 Found {len(docs)} relevant documents")
            except Exception as e:
                logger.error(f"❌ Search error: {e}")
        
        history_str = "\n".join([
            f"{msg['role']}: {msg['content']}" 
            for msg in chat_history[-6:]
        ])
        
        prompt = self.prompt_template.format(
            context=context if context else "No documents uploaded yet.",
            chat_history=history_str,
            question=query
        )
        
        try:
            logger.info("🤖 Sending to Gemini...")
            response = self.llm.invoke(prompt)
            response_text = response.content.strip() if hasattr(response, 'content') else str(response).strip()
            logger.info(f"✅ Response received: {response_text[:100]}...")
            
            return {
                "response": response_text,
                "sources": sources
            }
        except Exception as e:
            logger.error(f"❌ Error: {e}")
            return {
                "response": f"Error: {str(e)}",
                "sources": []
            }
    
    def delete_session(self, session_id: UUID):
        """Delete vector store for session"""
        if session_id in self.vector_stores:
            del self.vector_stores[session_id]
        
        if self.use_qdrant:
            try:
                from qdrant_client import QdrantClient
                client = QdrantClient(
                    url=os.getenv("QDRANT_URL"),
                    api_key=os.getenv("QDRANT_API_KEY"),
                    timeout=60,
                )
                collection_name = f"chatbot_{str(session_id).replace('-', '_')}"
                client.delete_collection(collection_name)
                logger.info(f"✅ Deleted Qdrant collection: {collection_name}")
            except Exception as e:
                logger.error(f"❌ Error deleting Qdrant collection: {e}")
        else:
            persist_dir = f"./chroma_db/{session_id}"
            if os.path.exists(persist_dir):
                import shutil
                shutil.rmtree(persist_dir)
                logger.info(f"✅ Deleted ChromaDB at {persist_dir}")