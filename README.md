# Noxora — Local Academic & Email AI Assistant

**Noxora** is a privacy-first, locally powered academic assistant built with Python, Ollama, and Google Workspace APIs. It monitors incoming emails and Google Classroom posts, summarizes assignments, organizes course files by professor, tracks deadlines, and drafts/sends emails on command.

## Core Capabilities
- **Inbox & Classroom Triage:** Summarizes unread emails, course announcements, and attached PDFs using local LLMs (Ollama).
- **Automated File Hub:** Downloads Classroom materials and organizes them locally by course and professor.
- **Deadline Tracker:** Extracts due dates into a local SQLite database and pushes daily reminders.
- **Voice/Text Email Composer:** Uses Ollama tool calling to draft and send emails via Gmail with human-in-the-loop confirmation.

## Project Structure
```text
noxora-assistant/
├── src/
│   ├── auth.py               # Google OAuth2 authentication handler
│   ├── gmail_service.py      # Email reader, drafter, and sender
│   ├── classroom_service.py  # Classroom & Drive file organizer
│   ├── ai_brain.py           # Local Ollama summarization & tool calling
│   └── database.py           # SQLite storage for tasks & contacts
├── main.py                   # Entry point & CLI/scheduler runner
├── requirements.txt          # Python dependencies
└── .gitignore                # Protects credentials and local dataP