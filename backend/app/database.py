import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from uuid import UUID
import os

# Database path
DB_PATH = os.getenv("DB_PATH", "./chatbot.db")

def get_db_connection():
    """Create database connection"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # Enable foreign key constraints
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_database():
    """Initialize database tables"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create sessions table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Create messages table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            sources TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE
        )
    ''')
    
    # Create documents table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            upload_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions (session_id) ON DELETE CASCADE
        )
    ''')
    
    # Create indexes
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_documents_session_id ON documents(session_id)')
    
    # Create triggers for updating session timestamp
    cursor.execute('''
        CREATE TRIGGER IF NOT EXISTS update_sessions_timestamp 
        AFTER UPDATE ON sessions
        BEGIN
            UPDATE sessions SET updated_at = CURRENT_TIMESTAMP 
            WHERE session_id = NEW.session_id;
        END
    ''')
    
    cursor.execute('''
        CREATE TRIGGER IF NOT EXISTS update_session_on_message
        AFTER INSERT ON messages
        BEGIN
            UPDATE sessions SET updated_at = CURRENT_TIMESTAMP 
            WHERE session_id = NEW.session_id;
        END
    ''')
    
    conn.commit()
    conn.close()
    print("✅ Database initialized successfully!")

class DatabaseManager:
    @staticmethod
    def create_session(session_id: UUID) -> bool:
        """Create a new session"""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO sessions (session_id) VALUES (?)",
                (str(session_id),)
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False
        finally:
            conn.close()
    
    @staticmethod
    def get_session(session_id: UUID) -> Optional[Dict[str, Any]]:
        """Get session details"""
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM sessions WHERE session_id = ?",
            (str(session_id),)
        )
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    @staticmethod
    def get_all_sessions() -> List[Dict[str, Any]]:
        """Get all sessions with message and document counts"""
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT 
                s.*,
                COUNT(DISTINCT d.id) as document_count,
                COUNT(DISTINCT m.id) as message_count
            FROM sessions s
            LEFT JOIN documents d ON s.session_id = d.session_id
            LEFT JOIN messages m ON s.session_id = m.session_id
            GROUP BY s.session_id
            ORDER BY s.updated_at DESC
        ''')
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    @staticmethod
    def delete_session(session_id: UUID) -> bool:
        """Delete a session and all associated data"""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            # Foreign key constraints will handle cascade delete
            cursor.execute(
                "DELETE FROM sessions WHERE session_id = ?",
                (str(session_id),)
            )
            conn.commit()
            return True
        except Exception as e:
            print(f"Error deleting session: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()
    
    @staticmethod
    def add_message(session_id: UUID, role: str, content: str, sources: Optional[List[Dict]] = None):
        """Add a message to session history"""
        conn = get_db_connection()
        cursor = conn.cursor()
        sources_json = json.dumps(sources) if sources else None
        cursor.execute(
            """INSERT INTO messages (session_id, role, content, sources) 
               VALUES (?, ?, ?, ?)""",
            (str(session_id), role, content, sources_json)
        )
        conn.commit()
        conn.close()
    
    @staticmethod
    def get_session_history(session_id: UUID, limit: int = 50) -> List[Dict[str, Any]]:
        """Get session message history"""
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT role, content, sources, timestamp 
            FROM messages 
            WHERE session_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        ''', (str(session_id), limit))
        rows = cursor.fetchall()
        conn.close()
        
        history = []
        for row in rows:
            msg = dict(row)
            if msg['sources']:
                try:
                    msg['sources'] = json.loads(msg['sources'])
                except:
                    msg['sources'] = None
            history.append(msg)
        
        return history[::-1]  # Return in chronological order
    
    @staticmethod
    def add_document(session_id: UUID, filename: str, file_path: str):
        """Add document to session"""
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO documents (session_id, filename, file_path) VALUES (?, ?, ?)",
            (str(session_id), filename, file_path)
        )
        conn.commit()
        conn.close()
    
    @staticmethod
    def get_session_documents(session_id: UUID) -> List[str]:
        """Get list of documents in a session"""
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT filename FROM documents WHERE session_id = ?",
            (str(session_id),)
        )
        rows = cursor.fetchall()
        conn.close()
        return [row['filename'] for row in rows]
    
    @staticmethod
    def get_all_documents() -> List[Dict[str, Any]]:
        """Get all documents across all sessions"""
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT d.*, s.created_at as session_created
            FROM documents d
            JOIN sessions s ON d.session_id = s.session_id
            ORDER BY d.upload_time DESC
        ''')
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    
    @staticmethod
    def get_session_stats(session_id: UUID) -> Dict[str, Any]:
        """Get statistics for a session"""
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get message count
        cursor.execute(
            "SELECT COUNT(*) as message_count FROM messages WHERE session_id = ?",
            (str(session_id),)
        )
        message_count = cursor.fetchone()['message_count']
        
        # Get document count
        cursor.execute(
            "SELECT COUNT(*) as document_count FROM documents WHERE session_id = ?",
            (str(session_id),)
        )
        document_count = cursor.fetchone()['document_count']
        
        # Get last message timestamp
        cursor.execute('''
            SELECT timestamp FROM messages 
            WHERE session_id = ? 
            ORDER BY timestamp DESC 
            LIMIT 1
        ''', (str(session_id),))
        last_message = cursor.fetchone()
        
        conn.close()
        
        return {
            "message_count": message_count,
            "document_count": document_count,
            "last_message": last_message['timestamp'] if last_message else None
        }