import os
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
from uuid import UUID
import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import SimpleConnectionPool
from dotenv import load_dotenv

load_dotenv()

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL")

# Connection pool
pool = SimpleConnectionPool(
    minconn=1,
    maxconn=10,
    dsn=DATABASE_URL
)

def get_db_connection():
    """Get connection from pool"""
    return pool.getconn()

def return_db_connection(conn):
    """Return connection to pool"""
    pool.putconn(conn)

def init_database():
    """Initialize database tables (Run this once)"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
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
                id BIGSERIAL PRIMARY KEY,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources JSONB,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
            )
        ''')
        
        # Create documents table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS documents (
                id BIGSERIAL PRIMARY KEY,
                session_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                upload_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
            )
        ''')
        
        # Create indexes
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_timestamp ON messages(timestamp)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_documents_session_id ON documents(session_id)')
        
        conn.commit()
        print("✅ Database initialized successfully on Supabase!")
    except Exception as e:
        print(f"❌ Error initializing database: {e}")
        conn.rollback()
    finally:
        cursor.close()
        return_db_connection(conn)

class DatabaseManager:
    @staticmethod
    def create_session(session_id: UUID) -> bool:
        """Create a new session"""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO sessions (session_id) VALUES (%s)",
                (str(session_id),)
            )
            conn.commit()
            return True
        except psycopg2.IntegrityError:
            conn.rollback()
            return False
        except Exception as e:
            print(f"Error creating session: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def get_session(session_id: UUID) -> Optional[Dict[str, Any]]:
        """Get session details"""
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cursor.execute(
                "SELECT * FROM sessions WHERE session_id = %s",
                (str(session_id),)
            )
            row = cursor.fetchone()
            return dict(row) if row else None
        except Exception as e:
            print(f"Error getting session: {e}")
            return None
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def get_all_sessions() -> List[Dict[str, Any]]:
        """Get all sessions with message and document counts"""
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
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
            
            # ✅ Convert datetime to string
            result = []
            for row in rows:
                row_dict = dict(row)
                if row_dict.get('created_at'):
                    row_dict['created_at'] = row_dict['created_at'].isoformat() if hasattr(row_dict['created_at'], 'isoformat') else row_dict['created_at']
                if row_dict.get('updated_at'):
                    row_dict['updated_at'] = row_dict['updated_at'].isoformat() if hasattr(row_dict['updated_at'], 'isoformat') else row_dict['updated_at']
                result.append(row_dict)
            return result
        except Exception as e:
            print(f"Error getting all sessions: {e}")
            return []
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def delete_session(session_id: UUID) -> bool:
        """Delete a session and all associated data"""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "DELETE FROM sessions WHERE session_id = %s",
                (str(session_id),)
            )
            conn.commit()
            return True
        except Exception as e:
            print(f"Error deleting session: {e}")
            conn.rollback()
            return False
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def add_message(session_id: UUID, role: str, content: str, sources: Optional[List[Dict]] = None):
        """Add a message to session history"""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            sources_json = json.dumps(sources) if sources else None
            cursor.execute(
                """INSERT INTO messages (session_id, role, content, sources) 
                   VALUES (%s, %s, %s, %s)""",
                (str(session_id), role, content, sources_json)
            )
            conn.commit()
        except Exception as e:
            print(f"Error adding message: {e}")
            conn.rollback()
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def get_session_history(session_id: UUID, limit: int = 50) -> List[Dict[str, Any]]:
        """Get session message history"""
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cursor.execute('''
                SELECT role, content, sources, timestamp 
                FROM messages 
                WHERE session_id = %s
                ORDER BY timestamp DESC
                LIMIT %s
            ''', (str(session_id), limit))
            rows = cursor.fetchall()
            
            history = []
            for row in rows:
                msg = dict(row)
                
                # ✅ Convert datetime to string if needed
                if msg.get('timestamp') and hasattr(msg['timestamp'], 'isoformat'):
                    msg['timestamp'] = msg['timestamp'].isoformat()
                
                if msg.get('sources'):
                    try:
                        msg['sources'] = json.loads(msg['sources']) if isinstance(msg['sources'], str) else msg['sources']
                    except:
                        msg['sources'] = None
                history.append(msg)
            
            return history[::-1]  # Return in chronological order
        except Exception as e:
            print(f"Error getting session history: {e}")
            return []
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def add_document(session_id: UUID, filename: str, file_path: str):
        """Add document to session"""
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO documents (session_id, filename, file_path) VALUES (%s, %s, %s)",
                (str(session_id), filename, file_path)
            )
            conn.commit()
        except Exception as e:
            print(f"Error adding document: {e}")
            conn.rollback()
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def get_session_documents(session_id: UUID) -> List[str]:
        """Get list of documents in a session"""
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cursor.execute(
                "SELECT filename FROM documents WHERE session_id = %s",
                (str(session_id),)
            )
            rows = cursor.fetchall()
            return [row['filename'] for row in rows]
        except Exception as e:
            print(f"Error getting session documents: {e}")
            return []
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def get_all_documents() -> List[Dict[str, Any]]:
        """Get all documents across all sessions"""
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cursor.execute('''
                SELECT d.*, s.created_at as session_created
                FROM documents d
                JOIN sessions s ON d.session_id = s.session_id
                ORDER BY d.upload_time DESC
            ''')
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        except Exception as e:
            print(f"Error getting all documents: {e}")
            return []
        finally:
            cursor.close()
            return_db_connection(conn)
    
    @staticmethod
    def get_session_stats(session_id: UUID) -> Dict[str, Any]:
        """Get statistics for a session"""
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        try:
            # Get message count
            cursor.execute(
                "SELECT COUNT(*) as message_count FROM messages WHERE session_id = %s",
                (str(session_id),)
            )
            message_count = cursor.fetchone()['message_count']
            
            # Get document count
            cursor.execute(
                "SELECT COUNT(*) as document_count FROM documents WHERE session_id = %s",
                (str(session_id),)
            )
            document_count = cursor.fetchone()['document_count']
            
            # Get last message timestamp
            cursor.execute('''
                SELECT timestamp FROM messages 
                WHERE session_id = %s 
                ORDER BY timestamp DESC 
                LIMIT 1
            ''', (str(session_id),))
            last_message = cursor.fetchone()
            
            return {
                "message_count": message_count,
                "document_count": document_count,
                "last_message": last_message['timestamp'] if last_message else None
            }
        except Exception as e:
            print(f"Error getting session stats: {e}")
            return {"message_count": 0, "document_count": 0, "last_message": None}
        finally:
            cursor.close()
            return_db_connection(conn)