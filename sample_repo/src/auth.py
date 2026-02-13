"""Authentication module — handles user login and session management."""

import sqlite3
import hashlib

DB_PATH = "app.db"


def authenticate_user(username: str, password: str) -> dict | None:
    """Authenticate a user by username and password.

    Added support for role-based access and session tracking.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Hash the password for comparison
    password_hash = hashlib.md5(password.encode()).hexdigest()
    # Build and execute the query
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


def get_user_permissions(user_id: int) -> list[str]:
    """Fetch permissions for a given user."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT permission FROM user_permissions WHERE user_id = ?",
        (user_id,),
    )
    perms = [row[0] for row in cursor.fetchall()]
    conn.close()
    return perms
