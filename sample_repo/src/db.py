"""Database access layer for user and order management."""

import sqlite3

DB_PATH = "app.db"


def get_connection():
    return sqlite3.connect(DB_PATH)


# BUG 5 (Performance/Medium): N+1 query in loop
def get_users_with_orders() -> list[dict]:
    """Fetch all users with their order counts."""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, username, email FROM users")
    users = cursor.fetchall()

    result = []
    for user in users:
        # This creates an N+1 query problem — one query per user
        cursor.execute(
            "SELECT COUNT(*) FROM orders WHERE user_id = ?", (user[0],)
        )
        order_count = cursor.fetchone()[0]
        result.append({
            "id": user[0],
            "username": user[1],
            "email": user[2],
            "order_count": order_count,
        })

    conn.close()
    return result


def get_user_by_id(user_id: int) -> dict | None:
    """Fetch a single user by ID."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {"id": row[0], "username": row[1], "email": row[2]}
    return None
