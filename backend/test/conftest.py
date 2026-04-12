#!/usr/bin/env python3
"""
Pytest configuration and shared fixtures for MedAlert API tests.

This module provides:
- test_user fixture: Creates a test user for authentication
- session_client: Authenticated HTTP session with session cookie
- Setup/teardown hooks for test database state
"""

import pytest
import requests
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from database import get_connection, hash_password

BASE_URL = "http://127.0.0.1:5000"
TEST_USERNAME = "pytest_user"
TEST_PASSWORD = "pytest_password_123"


# ─────────────────────────────
# SESSION SCOPE: Run once per test session
# ─────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def setup_test_user():
    """Create/update test user in database before running any tests.
    
    This fixture:
    1. Connects to database
    2. Checks if test user exists
    3. Creates or updates password
    4. Prints confirmation
    
    Runs once per test session (not per test).
    """
    try:
        db = get_connection()
        cur = db.cursor()
        
        # Check if user exists
        cur.execute("SELECT user_id FROM users WHERE username = %s", (TEST_USERNAME,))
        user = cur.fetchone()
        
        if user:
            # Update existing user's password
            pwd_hash = hash_password(TEST_PASSWORD)
            cur.execute(
                "UPDATE users SET password_hash = %s WHERE username = %s",
                (pwd_hash, TEST_USERNAME)
            )
            db.commit()
            print(f"\n✓ Updated password for test user '{TEST_USERNAME}'")
        else:
            # Create new user
            pwd_hash = hash_password(TEST_PASSWORD)
            cur.execute(
                "INSERT INTO users (username, email, password_hash, role, status) VALUES (%s, %s, %s, %s, %s)",
                (TEST_USERNAME, f"{TEST_USERNAME}@test.local", pwd_hash, "user", "active")
            )
            db.commit()
            print(f"\n✓ Created test user '{TEST_USERNAME}'")
        
        db.close()
        yield
        
    except Exception as e:
        print(f"\n✗ Error setting up test user: {e}")
        raise


# ─────────────────────────────
# FUNCTION SCOPE: Run once per test function
# ─────────────────────────────

@pytest.fixture
def session_client():
    """Create an authenticated HTTP session with valid session cookie.
    
    This fixture:
    1. Creates a requests.Session() object
    2. Logs in with test credentials
    3. Returns session with valid session cookie
    4. Session persists across multiple requests within the test
    
    Usage:
        def test_example(session_client):
            response = session_client.get("/dashboard-data")
            assert response.status_code == 200
    
    Yields:
        requests.Session: Authenticated session ready for API calls
    """
    session = requests.Session()
    
    # Login and get session cookie
    response = session.post(
        f"{BASE_URL}/login",
        json={"username": TEST_USERNAME, "password": TEST_PASSWORD}
    )
    
    assert response.status_code == 200, f"Login failed: {response.text}"
    assert "session_id" in response.cookies, "No session cookie in response"
    
    yield session
    
    # Cleanup: logout after test
    try:
        session.post(f"{BASE_URL}/logout")
    except:
        pass


@pytest.fixture
def unauthenticated_session():
    """Create an unauthenticated HTTP session (no session cookie).
    
    Usage:
        def test_auth_required(unauthenticated_session):
            response = unauthenticated_session.get("/dashboard-data")
            assert response.status_code == 401
    
    Yields:
        requests.Session: Session with no authentication
    """
    session = requests.Session()
    yield session


# ─────────────────────────────
# PYTEST HOOKS
# ─────────────────────────────

def pytest_configure(config):
    """Register custom pytest markers."""
    config.addinivalue_line(
        "markers", "auth: tests for authentication functionality"
    )
    config.addinivalue_line(
        "markers", "protected_route: tests for protected endpoints"
    )
    config.addinivalue_line(
        "markers", "validation: tests for input validation"
    )
    config.addinivalue_line(
        "markers", "integration: end-to-end integration tests"
    )


def pytest_collection_modifyitems(config, items):
    """Automatically add markers to tests based on class names."""
    for item in items:
        # Mark auth tests
        if "TestAuthentication" in str(item.fspath):
            item.add_marker(pytest.mark.auth)
        # Mark dashboard tests as protected routes
        if "TestDashboard" in str(item.fspath):
            item.add_marker(pytest.mark.protected_route)
        # Mark patient tests - some are validation tests
        if "TestPatients" in str(item.fspath):
            if "validation" in item.name or "requires" in item.name:
                item.add_marker(pytest.mark.validation)
        # Mark adherence report tests
        if "TestAdherenceReport" in str(item.fspath):
            item.add_marker(pytest.mark.protected_route)
        # Mark integration tests
        if "TestIntegration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
