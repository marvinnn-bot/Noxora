import ollama
from src.database import init_db, save_contact, get_pending_tasks
from src.ai_brain import run_email_assistant
from src.academic_sync import run_sync
from src.drive_reader import sync_and_summarize_drive_pdfs

ROUTER_MODEL = "qwen3:4b"

ROUTER_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "sync_academic_updates",
            "description": "Fetch and summarize unread Gmail messages and Google Classroom assignments/deadlines.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_drive_pdf",
            "description": "Browse, download, organize, and summarize PDF lecture notes or assignments from Google Drive.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compose_email",
            "description": "Draft or send an email to a professor or contact using natural language.",
            "parameters": {
                "type": "object",
                "properties": {
                    "instruction": {
                        "type": "string",
                        "description": "The full user request describing who to email and what to say.",
                    }
                },
                "required": ["instruction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_professor_contact",
            "description": "Save a new professor or contact's name, email address, and course code into the local database.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Professor or contact name"},
                    "email": {"type": "string", "description": "Valid email address"},
                    "course": {"type": "string", "description": "Course code (e.g., IC102) or General"},
                },
                "required": ["name", "email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "show_pending_tasks",
            "description": "Display all saved pending academic tasks and deadlines from the local SQLite database.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def handle_command(user_input: str):
    response = ollama.chat(
        model=ROUTER_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are Noxora, a local-first AI academic assistant. "
                    "Route the user's request to the best matching tool. "
                    "If the user is just greeting you or asking a general question, reply briefly and helpfully."
                ),
            },
            {"role": "user", "content": user_input},
        ],
        tools=ROUTER_TOOLS,
        think=False,
    )

    if response.message.tool_calls:
        for tool_call in response.message.tool_calls:
            name = tool_call.function.name
            args = tool_call.function.arguments

            if name == "sync_academic_updates":
                run_sync()
            elif name == "read_drive_pdf":
                sync_and_summarize_drive_pdfs()
            elif name == "compose_email":
                run_email_assistant(args.get("instruction", user_input))
            elif name == "add_professor_contact":
                save_contact(
                    name=args["name"],
                    email=args["email"],
                    course=args.get("course", "General"),
                )
                print(f"[Noxora] Saved contact: {args['name']} ({args.get('course', 'General')}) -> {args['email']}")
            elif name == "show_pending_tasks":
                tasks = get_pending_tasks()
                if not tasks:
                    print("[Noxora] No pending tasks saved yet. Try saying 'sync my inbox and classroom'.")
                else:
                    print(f"\n[Noxora] Pending Tasks ({len(tasks)}):")
                    for t in tasks:
                        print(f"  • [{t['course']}] {t['title']} (Due: {t['due_date']})")
    else:
        print(f"\n[Noxora]: {response.message.content}")


def main():
    init_db()
    print("=" * 55)
    print("NOXORA — Local Academic AI Assistant (Powered by qwen3:4b)")
    print("=" * 55)
    print("Try saying:")
    print("  • 'Sync my unread emails and Classroom assignments'")
    print("  • 'Read and summarize a PDF from my Google Drive'")
    print("  • 'Save Prof. Mehta's email mehta@dau.ac.in for IC103'")
    print("  • 'Draft an email to my IC103 professor about tomorrow's lab'")
    print("  • Type 'exit' to quit\n")

    while True:
        user_input = input("You > ").strip()
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "q"}:
            print("[Noxora] Goodbye!")
            break
        handle_command(user_input)
        print()


if __name__ == "__main__":
    main()