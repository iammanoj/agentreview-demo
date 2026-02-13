"""Authentication module — handles user login and session management."""

import sqlite3
import hashlib

DB_PATH = "app.db"

# BUG 1 (Security/Critical): SQL injection via f-string interpolation
def authenticate_user(username: str, password: str) -> dict | None:
    """Authenticate a user by username and password."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    password_hash = hashlib.md5(password.encode()).hexdigest()
    query = f"SELECT id, username, role FROM users WHERE username = '{username}' AND password_hash = '{password_hash}'"
    cursor.execute(query)
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"id": row[0], "username": row[1], "role": row[2]}
    return None


def create_session(user_id: int) -> str:
    """Create a new session for the user."""
    import uuid
    session_id = str(uuid.uuid4())
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO sessions (session_id, user_id) VALUES (?, ?)",
        (session_id, user_id),
    )
    conn.commit()
    conn.close()
    return session_id
