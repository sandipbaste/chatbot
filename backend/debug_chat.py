import requests
import json
import sys

def test_chat():
    """Test chat with debug info"""
    
    BASE_URL = "https://chatbot-b-x7il.onrender.com"
    SESSION_ID = "d587dafc-8cfa-4139-92b8-0d73baa5aaa8"
    
    print("🔍 Testing Chat API...")
    print(f"📝 Session ID: {SESSION_ID}")
    print("-" * 50)
    
    # 1. Test health
    print("\n1. Testing health endpoint...")
    response = requests.get(f"{BASE_URL}/health")
    print(f"   Status: {response.status_code}")
    print(f"   Response: {response.json()}")
    
    # 2. Check session
    print("\n2. Checking session...")
    response = requests.get(f"{BASE_URL}/sessions/{SESSION_ID}")
    print(f"   Status: {response.status_code}")
    if response.status_code == 200:
        print(f"   Session: {response.json()}")
    else:
        print(f"   Error: {response.text}")
        return
    
    # 3. Send a test message
    print("\n3. Sending test message...")
    payload = {
        "session_id": SESSION_ID,
        "message": "Tell me about Sandip"
    }
    
    print(f"   Payload: {json.dumps(payload, indent=2)}")
    
    try:
        response = requests.post(
            f"{BASE_URL}/chat",
            json=payload,
            timeout=30
        )
        
        print(f"\n   Status Code: {response.status_code}")
        print(f"   Headers: {dict(response.headers)}")
        
        if response.status_code == 200:
            print(f"\n   ✅ Success!")
            print(f"   Response: {json.dumps(response.json(), indent=2)}")
        else:
            print(f"\n   ❌ Error!")
            print(f"   Response: {response.text}")
            
    except requests.exceptions.Timeout:
        print("   ❌ Request timeout! Gemini might be taking too long.")
    except Exception as e:
        print(f"   ❌ Error: {str(e)}")

if __name__ == "__main__":
    test_chat()