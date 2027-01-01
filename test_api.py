#!/usr/bin/env python3
"""
Simple test script to test the server health and rebuild endpoints.
Set API_TOKEN in the environment for the authenticated endpoints.
"""
import os
import requests
import json

API_BASE = "http://localhost:8000"
AUTH = {"Authorization": f"Bearer {os.getenv('API_TOKEN', '')}"}


def test_health():
    """Test the health endpoint."""
    print("\n" + "="*60)
    print("Testing Health Endpoint")
    print("="*60)

    response = requests.get(f"{API_BASE}/api/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")


def test_rebuild():
    """Test manual rebuild."""
    print("\n" + "="*60)
    print("Manual Rebuild")
    print("="*60)

    response = requests.post(f"{API_BASE}/api/rebuild", headers=AUTH)
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")


def main():
    """Run tests."""
    import sys

    print("\n" + "="*60)
    print("SERVER API TEST SCRIPT")
    print("="*60)
    print(f"Server: {API_BASE}")
    print("\nNote: Recipes are submitted via POST /api/recipes (see IOS_SHORTCUT.md).")
    print("This script only tests utility endpoints.")
    print("="*60)

    # Test health
    try:
        test_health()
    except requests.exceptions.ConnectionError:
        print("\n❌ Error: Cannot connect to server!")
        print("Make sure the server is running: python server.py")
        sys.exit(1)

    # Test rebuild
    test_rebuild()

    print("\n" + "="*60)
    print("TESTS COMPLETE")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
