import base64
import json
from src.llm import chat_completion
from src.database import is_processed, mark_processed, save_task, get_pending_tasks


def _decode_gmail_body(payload: dict) -> str:
    if "parts" in payload:
        for part in payload["parts"]:
            if part.get("mimeType") == "text/plain" and "data" in part.get("body", {}):
                return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="ignore")
    elif "data" in payload.get("body", {}):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="ignore")
    return ""


def _analyze_with_ai(source_label: str, raw_text: str) -> dict:
    prompt = f"""Analyze this {source_label} message for a university student.
Return ONLY valid JSON with these exact keys:
- "is_academic": true or false (false for spam, promotions, newsletters, or non-academic alerts)
- "course": course name or code if mentioned, else "General"
- "title": short 5-8 word action title
- "summary": 1-2 sentence plain-English summary
- "due_date": due date in YYYY-MM-DD format if mentioned, else "None"

Message:
{raw_text[:2500]}
"""
    msg = chat_completion(
        messages=[{"role": "user", "content": prompt}],
        json_mode=True,
    )
    try:
        return json.loads(msg.content)
    except (json.JSONDecodeError, TypeError):
        return {"is_academic": False}


def sync_gmail_for_user(chat_id: int, gmail_svc, max_results: int = 8) -> int:
    results = gmail_svc.users().messages().list(
        userId="me", q="is:unread", maxResults=max_results
    ).execute()
    messages = results.get("messages", [])
    added = 0

    for msg_meta in messages:
        msg_id = msg_meta["id"]
        if is_processed(chat_id, msg_id):
            continue

        msg = gmail_svc.users().messages().get(userId="me", id=msg_id, format="full").execute()
        headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
        subject = headers.get("Subject", "(No Subject)")
        sender = headers.get("From", "Unknown")
        body = _decode_gmail_body(msg["payload"]) or msg.get("snippet", "")

        analysis = _analyze_with_ai("email", f"From: {sender}\nSubject: {subject}\n\n{body}")
        mark_processed(chat_id, msg_id, "gmail")

        if analysis.get("is_academic"):
            save_task(
                chat_id=chat_id,
                course=analysis.get("course", "General"),
                professor=sender,
                title=analysis.get("title", subject),
                summary=analysis.get("summary", ""),
                due_date=analysis.get("due_date", "None"),
            )
            added += 1

    return added


def sync_classroom_for_user(chat_id: int, classroom_svc) -> int:
    courses_resp = classroom_svc.courses().list(courseStates=["ACTIVE"]).execute()
    courses = courses_resp.get("courses", [])
    added = 0

    for course in courses:
        course_id = course["id"]
        course_name = course["name"]

        cw_resp = classroom_svc.courses().courseWork().list(courseId=course_id, pageSize=5).execute()
        for work in cw_resp.get("courseWork", []):
            work_id = work["id"]
            if is_processed(chat_id, work_id):
                continue

            due = work.get("dueDate")
            due_str = f"{due['year']}-{due['month']:02d}-{due['day']:02d}" if due else "None"
            desc = work.get("description", "No description provided.")
            title = work.get("title", "Untitled Assignment")

            analysis = _analyze_with_ai(
                "Google Classroom assignment",
                f"Course: {course_name}\nTitle: {title}\nDue: {due_str}\nDetails: {desc}",
            )
            mark_processed(chat_id, work_id, "classroom")
            save_task(
                chat_id=chat_id,
                course=course_name,
                professor="Classroom",
                title=title,
                summary=analysis.get("summary", desc[:150]),
                due_date=due_str,
            )
            added += 1

    return added


def sync_user_data(chat_id: int, gmail_svc, classroom_svc) -> str:
    """Syncs Gmail + Classroom for one user and returns a Telegram-ready summary."""
    new_emails = sync_gmail_for_user(chat_id, gmail_svc)
    new_assignments = sync_classroom_for_user(chat_id, classroom_svc)
    tasks = get_pending_tasks(chat_id)

    if not tasks:
        return f"Synced ({new_emails} new email tasks, {new_assignments} new assignments).\nNo pending academic tasks right now!"

    lines = [f"Synced (+{new_emails} emails, +{new_assignments} Classroom). Pending tasks:\n"]
    for t in tasks[:10]:
        lines.append(f"• [{t['course']}] {t['title']} (Due: {t['due_date']})\n  _{t['summary']}_")
    return "\n".join(lines)