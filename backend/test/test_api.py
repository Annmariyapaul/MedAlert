#!/usr/bin/env python3
"""Test script for the patient endpoint"""

import requests
import json

BASE_URL = "http://127.0.0.1:5000"

def test_add_patient():
    """Test adding a new patient"""
    
    print("\n" + "="*50)
    print("🧪 Testing Patient Endpoint")
    print("="*50)
    
    # Test data
    patient_data = {
        "patientName": "John Smith",
        "age": "45",
        "gender": "Male",
        "bloodGroup": "O+",
        "phone": "+1-555-0123",
        "address": "Ward 5, Bed 12",
        "status": "Stable",
        "doctor": "Dr. Sarah Johnson",
        "diagnosis": "Hypertension",
        "allergies": "Penicillin"
    }
    
    try:
        print("\n📤 Sending POST request to /patient...")
        print(f"   Patient: {patient_data['patientName']}")
        print(f"   Age: {patient_data['age']}")
        
        response = requests.post(f"{BASE_URL}/patient", data=patient_data)
        
        print(f"\n✓ Response Status: {response.status_code}")
        
        result = response.json()
        print(f"✓ Response: {json.dumps(result, indent=2)}")
        
        if result.get("status") == "success":
            print(f"\n✅ SUCCESS! Patient ID: {result.get('patient_id')}")
            return True
        else:
            print(f"\n❌ FAILED: {result.get('message', 'Unknown error')}")
            return False
            
    except Exception as e:
        print(f"\n❌ Error: {e}")
        return False

def test_dashboard_data():
    """Test getting dashboard data"""
    
    print("\n" + "="*50)
    print("🧪 Testing Dashboard Data Endpoint")
    print("="*50)
    
    try:
        print("\n📤 Sending GET request to /dashboard-data...")
        
        response = requests.get(f"{BASE_URL}/dashboard-data")
        
        print(f"\n✓ Response Status: {response.status_code}")
        
        result = response.json()
        print(f"✓ Response: {json.dumps(result, indent=2)}")
        
        print(f"\n✅ Dashboard Data Retrieved Successfully")
        return True
            
    except Exception as e:
        print(f"\n❌ Error: {e}")
        return False

if __name__ == "__main__":
    print("\n🚀 MedAlert Backend Tests\n")
    
    # Test dashboard first
    test_dashboard_data()
    
    # Test adding patient
    test_add_patient()
    
    # Test dashboard again to see updated counts
    test_dashboard_data()
    
    print("\n" + "="*50)
    print("✅ Tests completed!")
    print("="*50 + "\n")
