#!/usr/bin/env python3
"""
Test script for PantryPal API endpoints
Run this after deployment to validate the workflow
"""

import requests
import json
import time
import uuid

def test_pantrypal_api(base_url):
    """Test the complete PantryPal workflow"""
    
    print(f"🧪 Testing PantryPal API at {base_url}")
    
    # Test 1: Health Check
    print("\n1️⃣ Testing health endpoint...")
    try:
        response = requests.get(f"{base_url}/health")
        assert response.status_code == 200
        print(f"✅ Health check passed: {response.json()}")
    except Exception as e:
        print(f"❌ Health check failed: {e}")
        return
    
    # Test 2: Get presigned upload URL
    print("\n2️⃣ Testing presigned URL generation...")
    try:
        user_id = str(uuid.uuid4())
        upload_payload = {
            "user_id": user_id,
            "file_extension": "jpg"
        }
        response = requests.post(f"{base_url}/upload-url", json=upload_payload)
        assert response.status_code == 200
        upload_data = response.json()
        print(f"✅ Presigned URL generated: {upload_data['image_key']}")
        
        # For testing, we'll use a mock image URL
        test_image_url = f"s3://test-bucket/{upload_data['image_key']}"
        
    except Exception as e:
        print(f"❌ Presigned URL generation failed: {e}")
        return
    
    # Test 3: Create detection session
    print("\n3️⃣ Testing session creation...")
    try:
        session_payload = {
            "user_id": user_id,
            "image_url": test_image_url
        }
        response = requests.post(f"{base_url}/sessions", json=session_payload)
        assert response.status_code == 200
        session_data = response.json()
        session_id = session_data["session_id"]
        print(f"✅ Session created: {session_id}")
        
    except Exception as e:
        print(f"❌ Session creation failed: {e}")
        return
    
    # Test 4: Poll session status
    print("\n4️⃣ Testing session polling...")
    max_attempts = 10
    for attempt in range(max_attempts):
        try:
            response = requests.get(f"{base_url}/sessions/{session_id}")
            assert response.status_code == 200
            session_status = response.json()
            
            print(f"📊 Attempt {attempt + 1}: Status = {session_status['status']}")
            
            if session_status["status"] == "awaiting_confirmation":
                print(f"✅ Processing complete! Found {len(session_status.get('detected_items', []))} items")
                detected_items = session_status.get('detected_items', [])
                
                for item in detected_items:
                    print(f"   🥫 {item['raw_text']}")
                    if item.get('matched_candidates'):
                        for candidate in item['matched_candidates']:
                            print(f"      → {candidate['name']} (confidence: {candidate['confidence']})")
                break
                
            elif session_status["status"] == "error":
                print("❌ Session processing failed")
                return
                
            time.sleep(2)  # Wait 2 seconds before next poll
            
        except Exception as e:
            print(f"❌ Session polling failed: {e}")
            return
    else:
        print("⏰ Session polling timed out")
        return
    
    # Test 5: Confirm items
    print("\n5️⃣ Testing item confirmation...")
    try:
        # Confirm all detected items for testing
        confirmed_items = []
        for item in detected_items:
            if item.get('matched_candidates'):
                # Take the first candidate
                candidate = item['matched_candidates'][0]
                confirmed_items.append({
                    "item_id": item["item_id"],
                    "product_id": candidate["product_id"],
                    "confirmed": True
                })
        
        confirm_payload = {
            "confirmed_items": confirmed_items
        }
        
        response = requests.post(f"{base_url}/sessions/{session_id}/confirm", json=confirm_payload)
        assert response.status_code == 200
        result = response.json()
        print(f"✅ Items confirmed: {result['message']}")
        
    except Exception as e:
        print(f"❌ Item confirmation failed: {e}")
        return
    
    print("\n🎉 All tests passed! PantryPal is ready for iOS integration.")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) != 2:
        print("Usage: python3 test_api.py <API_BASE_URL>")
        print("Example: python3 test_api.py https://abc123.execute-api.us-east-1.amazonaws.com/Prod")
        sys.exit(1)
    
    base_url = sys.argv[1].rstrip('/')
    test_pantrypal_api(base_url)