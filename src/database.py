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
        CREATE TABLE IF NOT EXISTS processed_items (
            item_id TEXT PRIMARY KEY,
            source TEXT,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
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
            name TEXT,
            course TEXT,
            email TEXT UNIQUE
        )
    """)

    conn.commit()
    conn.close()

def save_contact(name: str, email: str, course: str = "General"):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO contacts (name, course, email)
        VALUES (?, ?, ?)
        ON CONFLICT(email) DO UPDATE SET name=excluded.name, course=excluded.course
    """, (name, course, email))
    conn.commit()
    conn.close()

def find_contact(query: str) -> str:
    conn = get_connection()
    cursor = conn.cursor()
    like_query = f"%{query}%"
    cursor.execute("""
        SELECT name, course, email FROM contacts
        WHERE name LIKE ? OR course LIKE ? OR email LIKE ?
    """, (like_query, like_query, like_query))
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return f"No saved contact found matching '{query}'."
    return "\n".join([f"{r['name']} ({r['course']}): {r['email']}" for r in rows])
def is_processed(item_id: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM processed_items WHERE item_id = ?", (item_id,))
    exists = cursor.fetchone() is not None
    conn.close()
    return exists

def mark_processed(item_id: str, source: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR IGNORE INTO processed_items (item_id, source) VALUES (?, ?)",
        (item_id, source),
    )
    conn.commit()
    conn.close()

def save_task(course: str, professor: str, title: str, summary: str, due_date: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO tasks (course, professor, title, summary, due_date)
        VALUES (?, ?, ?, ?, ?)
    """, (course, professor, title, summary, due_date))
    conn.commit()
    conn.close()

def get_pending_tasks():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, course, title, summary, due_date FROM tasks WHERE status = 'pending'")
    rows = cursor.fetchall()
    conn.close()
    return rows
if __name__ == "__main__":
    init_db()
    save_contact("Prof. Sharma", "sharma.example@dau.ac.in", "IC102")
    print("Database ready! Test lookup:", find_contact("IC102"))