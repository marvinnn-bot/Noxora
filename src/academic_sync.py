import base64
import json
import ollama
from src.auth import get_services
from src.database import init_db, is_processed, mark_processed, save_task, get_pending_tasks

MODEL_NAME = "qwen3:4b"

def _decode_gmail_body(payload: dict) -> str:
    """Extracts plain text from a Gmail message payload."""
    if "parts" in payload:
        for part in payload["parts"]:
            if part.get("mimeType") == "text/plain" and "data" in part.get("body", {}):
                return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="ignore")
    elif "data" in payload.get("body", {}):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore")
    return ""

def _analyze_with_ai(source_label: str, raw_text: str) -> dict:
    """Uses qwen3:4b to classify, summarize, and extract any deadline."""
    prompt = f"""Analyze this {source_label} message for a university student.
Return ONLY valid JSON with these exact keys:
- "is_academic": true or false (false for spam, promotions, newsletters, or non-academic alerts)
- "course": course name or code if mentioned, else "General"
- "title": short 5-8 word action title
- "summary": 1-2 sentence plain-English summary
- "due_date": due date/time if mentioned (e.g., "2026-12-15 11:59 PM"), else "None"

Message:
{raw_text[:2500]}
"""
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        format="json",
        think=False,
    )
    try:
        return json.loads(response.message.content)
    except json.JSONDecodeError:
        return {"is_academic": False}

def sync_gmail(gmail_svc, max_results: int = 8):
    print("\n[Noxora] Checking recent unread Gmail messages...")
    results = gmail_svc.users().messages().list(
        userId="me", q="is:unread", maxResults=max_results
    ).execute()
    messages = results.get("messages", [])

    if not messages:
        print("  No unread emails found.")
        return

    for msg_meta in messages:
        msg_id = msg_meta["id"]
        if is_processed(msg_id):
            continue

        msg = gmail_svc.users().messages().get(userId="me", id=msg_id, format="full").execute()
        headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
        subject = headers.get("Subject", "(No Subject)")
        sender = headers.get("From", "Unknown")
        body = _decode_gmail_body(msg["payload"]) or msg.get("snippet", "")

        analysis = _analyze_with_ai("email", f"From: {sender}\nSubject: {subject}\n\n{body}")
        mark_processed(msg_id, "gmail")

        if analysis.get("is_academic"):
            save_task(
                course=analysis.get("course", "General"),
                professor=sender,
                title=analysis.get("title", subject),
                summary=analysis.get("summary", ""),
                due_date=analysis.get("due_date", "None"),
            )
            print(f"  + Saved Email Task: [{analysis.get('course')}] {analysis.get('title')} (Due: {analysis.get('due_date')})")

def sync_classroom(classroom_svc):
    print("\n[Noxora] Checking Google Classroom courses & assignments...")
    courses_resp = classroom_svc.courses().list(courseStates=["ACTIVE"]).execute()
    courses = courses_resp.get("courses", [])

    if not courses:
        print("  No active Google Classroom courses found on this account.")
        return

    for course in courses:
        course_id = course["id"]
        course_name = course["name"]

        cw_resp = classroom_svc.courses().courseWork().list(courseId=course_id, pageSize=5).execute()
        for work in cw_resp.get("courseWork", []):
            work_id = work["id"]
            if is_processed(work_id):
                continue

            due = work.get("dueDate")
            due_str = f"{due['year']}-{due['month']:02d}-{due['day']:02d}" if due else "None"
            desc = work.get("description", "No description provided.")
            title = work.get("title", "Untitled Assignment")

            analysis = _analyze_with_ai(
                "Google Classroom assignment",
                f"Course: {course_name}\nTitle: {title}\nDue: {due_str}\nDetails: {desc}",
            )
            mark_processed(work_id, "classroom")
            save_task(
                course=course_name,
                professor="Classroom",
                title=title,
                summary=analysis.get("summary", desc[:150]),
                due_date=due_str,
            )
            print(f"  + Saved Assignment: [{course_name}] {title} (Due: {due_str})")

def run_sync():
    init_db()
    gmail_svc, classroom_svc, _ = get_services()
    sync_gmail(gmail_svc)
    sync_classroom(classroom_svc)

    tasks = get_pending_tasks()
    print("\n" + "=" * 55)
    print(f"NOXORA ACADEMIC BRIEFING ({len(tasks)} Pending Tasks)")
    print("=" * 55)
    for t in tasks:
        print(f"• [{t['course']}] {t['title']} | Due: {t['due_date']}")
        print(f"  Summary: {t['summary']}\n")

if __name__ == "__main__":
    run_sync()