# force_delete_collection.py
import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient

load_dotenv()

def force_delete():
    client = QdrantClient(
        url=os.getenv("QDRANT_URL"),
        api_key=os.getenv("QDRANT_API_KEY"),
    )
    
    # Delete all chatbot collections
    collections = client.get_collections()
    for col in collections.collections:
        if col.name.startswith("chatbot_"):
            client.delete_collection(col.name)
            print(f"✅ Deleted: {col.name}")
    
    print("✅ All collections deleted!")

if __name__ == "__main__":
    force_delete()