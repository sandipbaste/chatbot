import streamlit as st
import requests
import json
from uuid import uuid4
import os
from datetime import datetime
import time

# API Base URL
API_BASE_URL = "https://chatbot-b-x7il.onrender.com"
# API_BASE_URL = "http://localhost:8000"

st.set_page_config(
    page_title="AI Chatbot with RAG",
    page_icon="🤖",
    layout="wide"
)

# Custom CSS for better UI
st.markdown("""
<style>
    /* Hide Streamlit branding */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Upload prompt styling */
    .upload-prompt {
        text-align: center;
        padding: 40px 20px;
        background: #f8f9fa;
        border-radius: 12px;
        border: 2px dashed #dee2e6;
        margin: 20px 0;
    }
    .upload-prompt-icon {
        font-size: 48px;
        margin-bottom: 12px;
    }
    .upload-prompt-title {
        font-size: 1.3rem;
        font-weight: 600;
        color: #2d3748;
        margin-bottom: 8px;
    }
    .upload-prompt-subtitle {
        color: #718096;
        font-size: 0.95rem;
    }
    .upload-prompt-files {
        display: flex;
        gap: 15px;
        justify-content: center;
        margin-top: 15px;
        flex-wrap: wrap;
    }
    .upload-prompt-file {
        background: white;
        padding: 8px 16px;
        border-radius: 8px;
        border: 1px solid #e2e8f0;
        font-size: 0.85rem;
        color: #4a5568;
    }
    
    /* Upload area styling */
    .upload-area {
        background: #f8f9fa;
        border: 2px dashed #dee2e6;
        border-radius: 12px;
        padding: 20px;
        margin: 10px 0 20px 0;
        text-align: center;
        transition: all 0.3s;
    }
    .upload-area:hover {
        border-color: #667eea;
        background: #f0f2ff;
    }
    .upload-area-title {
        font-weight: 600;
        color: #2d3748;
        margin-bottom: 8px;
    }
    .upload-area-subtitle {
        color: #718096;
        font-size: 0.85rem;
    }
    .uploaded-files-list {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin-top: 10px;
        justify-content: center;
    }
    .uploaded-file-item {
        background: #e8f5e9;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 0.8rem;
        color: #2e7d32;
        display: inline-flex;
        align-items: center;
        gap: 4px;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if "session_id" not in st.session_state:
    st.session_state.session_id = None
    st.session_state.messages = []
    st.session_state.sessions = []
    st.session_state.uploaded_files = set()
    st.session_state.is_loading = False
    st.session_state.show_upload_prompt = False

def create_new_chat():
    """Create a new chat session"""
    try:
        response = requests.post(f"{API_BASE_URL}/sessions")
        if response.status_code == 200:
            data = response.json()
            st.session_state.session_id = data["session_id"]
            st.session_state.messages = []
            st.session_state.uploaded_files = set()
            st.session_state.is_loading = False
            st.session_state.show_upload_prompt = True
            return True
    except Exception as e:
        st.error(f"Error creating chat: {str(e)}")
    return False

def load_sessions():
    """Load all sessions"""
    try:
        response = requests.get(f"{API_BASE_URL}/sessions")
        if response.status_code == 200:
            st.session_state.sessions = response.json()
    except Exception as e:
        st.error(f"Error loading sessions: {str(e)}")

def load_session_history(session_id):
    """Load chat history for a session"""
    try:
        response = requests.get(f"{API_BASE_URL}/sessions/{session_id}/history")
        if response.status_code == 200:
            data = response.json()
            st.session_state.messages = [
                {
                    "role": msg["role"],
                    "content": msg["content"],
                    "sources": msg.get("sources", [])
                }
                for msg in data["messages"]
            ]
            st.session_state.session_id = session_id
            st.session_state.uploaded_files = set()
            st.session_state.is_loading = False
            st.session_state.show_upload_prompt = len(st.session_state.messages) == 0
            return True
    except Exception as e:
        st.error(f"Error loading history: {str(e)}")
    return False

def upload_document(session_id, file):
    """Upload a document"""
    try:
        file_key = f"{session_id}_{file.name}"
        if file_key in st.session_state.uploaded_files:
            st.warning(f"⚠️ {file.name} already uploaded!")
            return False
        
        files = {"file": (file.name, file.getvalue(), file.type)}
        response = requests.post(
            f"{API_BASE_URL}/upload",
            params={"session_id": session_id},
            files=files
        )
        
        if response.status_code == 200:
            data = response.json()
            if data.get("duplicate", False):
                st.warning(f"⚠️ {file.name} already uploaded!")
            else:
                st.success(f"✅ {file.name} uploaded successfully!")
                st.session_state.uploaded_files.add(file_key)
                st.session_state.show_upload_prompt = False
            return True
        else:
            st.error(f"Upload failed: {response.text}")
            return False
    except Exception as e:
        st.error(f"Error uploading: {str(e)}")
        return False

def send_message(session_id, message):
    """Send a message and get response"""
    try:
        st.session_state.is_loading = True
        
        payload = {
            "session_id": session_id,
            "message": message
        }
        
        response = requests.post(
            f"{API_BASE_URL}/chat",
            json=payload,
            timeout=60
        )
        
        st.session_state.is_loading = False
        
        if response.status_code == 200:
            data = response.json()
            st.session_state.messages.append({
                "role": "assistant",
                "content": data["response"],
                "sources": data.get("sources", [])
            })
            return True
        else:
            st.error(f"Chat error: {response.text}")
            return False
            
    except requests.exceptions.Timeout:
        st.session_state.is_loading = False
        st.error("⏰ Request timeout! Please try again.")
        return False
    except requests.exceptions.ConnectionError:
        st.session_state.is_loading = False
        st.error("🔌 Cannot connect to backend! Please make sure server is running.")
        return False
    except Exception as e:
        st.session_state.is_loading = False
        st.error(f"Error: {str(e)}")
        return False

def delete_session(session_id):
    """Delete a session"""
    try:
        response = requests.delete(f"{API_BASE_URL}/sessions/{session_id}")
        if response.status_code == 200:
            st.success("Chat deleted")
            if st.session_state.session_id == session_id:
                st.session_state.session_id = None
                st.session_state.messages = []
                st.session_state.uploaded_files = set()
                st.session_state.show_upload_prompt = False
            load_sessions()
            st.rerun()
    except Exception as e:
        st.error(f"Error deleting chat: {str(e)}")

# Main UI
st.sidebar.title("🤖 AI Chatbot")

# Sidebar
with st.sidebar:
    st.markdown("---")
    
    # New Chat Button
    if st.button("💬 New Chat", use_container_width=True, type="primary"):
        if create_new_chat():
            load_sessions()
            st.rerun()
    
    st.markdown("---")
    
    st.subheader("📚 Recent Chats")
    load_sessions()
    
    if st.session_state.sessions:
        for session in st.session_state.sessions:
            col1, col2 = st.columns([3, 1])
            with col1:
                if st.button(
                    f"Chat {str(session['session_id'])[:8]}...",
                    key=f"btn_{session['session_id']}",
                    use_container_width=True
                ):
                    if load_session_history(session['session_id']):
                        st.rerun()
            with col2:
                if st.button("🗑️", key=f"del_{session['session_id']}"):
                    delete_session(session['session_id'])
    else:
        st.info("No chats yet. Start a new chat!")
    
    st.markdown("---")
    st.caption("Built with FastAPI, LangChain, ChromaDB, and Streamlit")

# Main chat area
if st.session_state.session_id:
    # Chat header with session info
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.markdown(f"### 💬 Chat: {str(st.session_state.session_id)[:8]}...")
    with col2:
        st.metric("Messages", len(st.session_state.messages))
    with col3:
        if st.session_state.messages:
            st.markdown("🟢 Active")
        else:
            st.markdown("⏳ Waiting")
    
    st.divider()
    
    # ============================================
    # UPLOAD SECTION - Above chat messages
    # ============================================
    
    # Show upload area when no documents are uploaded OR when it's a new chat
    if st.session_state.show_upload_prompt or len(st.session_state.uploaded_files) == 0:
        st.markdown("""
        <div class="upload-area">
            <div class="upload-area-title">📎 Upload Documents</div>
            <div class="upload-area-subtitle">Upload PDF, DOCX, or TXT files to ask questions about them</div>
        </div>
        """, unsafe_allow_html=True)
        
        # File uploader - placed here above chat
        uploaded_file = st.file_uploader(
            "Choose a file or drag and drop",
            type=["pdf", "docx", "txt"],
            key="chat_uploader",
            label_visibility="collapsed"
        )
        
        if uploaded_file:
            if upload_document(st.session_state.session_id, uploaded_file):
                st.rerun()
    
    # Show uploaded files
    if st.session_state.uploaded_files:
        st.markdown('<div class="uploaded-files-list">', unsafe_allow_html=True)
        for file_key in list(st.session_state.uploaded_files):
            if file_key.startswith(st.session_state.session_id):
                filename = file_key.replace(f"{st.session_state.session_id}_", "")
                st.markdown(f'<span class="uploaded-file-item">✅ {filename}</span>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
        st.markdown("---")
    
    # Check if new chat with no documents - Show upload prompt
    if st.session_state.show_upload_prompt and len(st.session_state.messages) == 0 and len(st.session_state.uploaded_files) == 0:
        st.markdown("""
        <div class="upload-prompt">
            <div class="upload-prompt-icon">📄</div>
            <div class="upload-prompt-title">Upload Documents to Start</div>
            <div class="upload-prompt-subtitle">
                Upload PDF, DOCX, or TXT files to ask questions about them.
            </div>
            <div class="upload-prompt-files">
                <span class="upload-prompt-file">📄 PDF</span>
                <span class="upload-prompt-file">📝 DOCX</span>
                <span class="upload-prompt-file">📃 TXT</span>
            </div>
        </div>
        """, unsafe_allow_html=True)
        
        # Disable chat input when no documents
        st.chat_input("Upload a document first to start chatting...", disabled=True)
    
    else:
        # Display chat messages
        chat_container = st.container()
        with chat_container:
            for message in st.session_state.messages:
                with st.chat_message(message["role"]):
                    st.write(message["content"])
                    
                    # Show sources for assistant messages
                    if message["role"] == "assistant" and message.get("sources"):
                        with st.expander("📚 Sources"):
                            for i, source in enumerate(message["sources"], 1):
                                st.write(f"**Source {i}:** {source['source']}")
                                st.write(f"*{source['content']}*")
                                if source.get('page'):
                                    st.write(f"Page: {source['page']}")
                                st.divider()
        
        # Chat input
        prompt = st.chat_input(
            "Ask a question...", 
            disabled=st.session_state.is_loading
        )
        
        if prompt:
            # Add user message
            st.session_state.messages.append({
                "role": "user",
                "content": prompt,
                "sources": []
            })
            
            # Send message and get response
            with st.spinner("🤔 Thinking..."):
                send_message(st.session_state.session_id, prompt)
            
            st.rerun()
        
        # Show loading indicator
        if st.session_state.is_loading:
            st.info("⏳ Waiting for response...")

else:
    # Welcome screen when no session
    st.markdown("""
    <div style="text-align: center; padding: 60px 20px;">
        <div style="font-size: 64px; margin-bottom: 20px;">🤖</div>
        <h2 style="color: #2d3748;">Welcome to AI Chatbot</h2>
        <p style="color: #718096; font-size: 1.1rem; max-width: 500px; margin: 0 auto;">
            Click <strong>"New Chat"</strong> in the sidebar to start a conversation.
            Upload documents and ask questions about them.
        </p>
        <div style="margin-top: 30px; display: flex; gap: 20px; justify-content: center; flex-wrap: wrap;">
            <div style="background: #f8f9fa; padding: 15px 20px; border-radius: 10px; min-width: 150px;">
                <h4>📄 Document Q&A</h4>
                <p style="font-size: 0.85rem; color: #718096;">Upload PDF, DOCX, TXT</p>
            </div>
            <div style="background: #f8f9fa; padding: 15px 20px; border-radius: 10px; min-width: 150px;">
                <h4>🧠 Memory</h4>
                <p style="font-size: 0.85rem; color: #718096;">Remembers conversation</p>
            </div>
            <div style="background: #f8f9fa; padding: 15px 20px; border-radius: 10px; min-width: 150px;">
                <h4>🔗 Sources</h4>
                <p style="font-size: 0.85rem; color: #718096;">See document references</p>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

# Footer at bottom
st.divider()
st.caption("💡 Tip: Upload documents to get specific answers based on your content")