import os
import sqlite3

DB_PATH = os.path.join("database", "noxora.db")


def get_connection():
    os.makedirs("database", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            chat_id INTEGER PRIMARY KEY,
            first_name TEXT,
            daily_briefing_enabled INTEGER DEFAULT 1
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS processed_items (
            chat_id INTEGER,
            item_id TEXT,
            source TEXT,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (chat_id, item_id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            course TEXT,
            professor TEXT,
            title TEXT,
            summary TEXT,
            due_date TEXT,
            status TEXT DEFAULT 'pending'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER,
            name TEXT,
            course TEXT,
            email TEXT,
            UNIQUE(chat_id, email)
        )
    """)

    conn.commit()
    conn.close()


def register_user(chat_id: int, first_name: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO users (chat_id, first_name)
        VALUES (?, ?)
        ON CONFLICT(chat_id) DO UPDATE SET first_name=excluded.first_name
    """, (chat_id, first_name))
    conn.commit()
    conn.close()


def get_all_active_users():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT chat_id, first_name FROM users WHERE daily_briefing_enabled = 1")
    users = cursor.fetchall()
    conn.close()
    return users


def is_processed(chat_id: int, item_id: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT 1 FROM processed_items WHERE chat_id = ? AND item_id = ?",
        (chat_id, item_id),
    )
    exists = cursor.fetchone() is not None
    conn.close()
    return exists


def mark_processed(chat_id: int, item_id: str, source: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR IGNORE INTO processed_items (chat_id, item_id, source) VALUES (?, ?, ?)",
        (chat_id, item_id, source),
    )
    conn.commit()
    conn.close()


def save_task(chat_id: int, course: str, professor: str, title: str, summary: str, due_date: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO tasks (chat_id, course, professor, title, summary, due_date)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (chat_id, course, professor, title, summary, due_date))
    conn.commit()
    conn.close()


def get_pending_tasks(chat_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, course, title, summary, due_date FROM tasks WHERE chat_id = ? AND status = 'pending'",
        (chat_id,),
    )
    rows = cursor.fetchall()
    conn.close()
    return rows


def save_contact(chat_id: int, name: str, email: str, course: str = "General"):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO contacts (chat_id, name, course, email)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(chat_id, email) DO UPDATE SET name=excluded.name, course=excluded.course
    """, (chat_id, name, course, email))
    conn.commit()
    conn.close()


def lookup_contact(chat_id: int, query: str):
    conn = get_connection()
    cursor = conn.cursor()
    like_query = f"%{query}%"
    cursor.execute(
        "SELECT name, course, email FROM contacts WHERE chat_id = ? AND (name LIKE ? OR course LIKE ?)",
        (chat_id, like_query, like_query),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None