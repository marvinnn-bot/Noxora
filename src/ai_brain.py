import ollama
from src.auth import get_services
from src.database import init_db, find_contact
from src.gmail_service import create_draft, send_email

MODEL_NAME = "qwen3:4b"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_contact",
            "description": "Search the local database for a professor or person's email address by name or course code.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Name of professor, person, or course code (e.g., 'Sharma' or 'IC102')"
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "prepare_email",
            "description": "Prepare a structured email draft once the recipient's email address, subject, and body are ready.",
            "parameters": {
                "type": "object",
                "properties": {
                    "to_email": {"type": "string", "description": "Valid recipient email address"},
                    "subject": {"type": "string", "description": "Clear, concise email subject line"},
                    "body": {"type": "string", "description": "Well-written, polite email body"}
                },
                "required": ["to_email", "subject", "body"]
            }
        }
    }
]

def run_email_assistant(user_prompt: str):
    init_db()
    gmail_svc, _, _ = get_services()

    messages = [
        {
            "role": "system",
            "content": (
                "You are Noxora, an academic assistant. "
                "When asked to write or send an email, ALWAYS look up the recipient's email using `lookup_contact` first "
                "if the user did not provide an explicit email address. Once you have the address, call `prepare_email`."
            )
        },
        {"role": "user", "content": user_prompt}
    ]

    response = ollama.chat(model=MODEL_NAME, messages=messages, tools=TOOLS, think=False)

    while response.message.tool_calls:
        messages.append(response.message)

        for tool_call in response.message.tool_calls:
            func_name = tool_call.function.name
            args = tool_call.function.arguments

            if func_name == "lookup_contact":
                print(f"[Noxora] Looking up contact: '{args['query']}'...")
                contact_info = find_contact(args["query"])
                messages.append({
                    "role": "tool",
                    "tool_name": func_name,
                    "content": contact_info,
                })

            elif func_name == "prepare_email":
                to_email = args["to_email"]
                subject = args["subject"]
                body = args["body"]

                print("\n" + "=" * 50)
                print("NOXORA EMAIL PREVIEW")
                print("=" * 50)
                print(f"To:      {to_email}")
                print(f"Subject: {subject}")
                print("-" * 50)
                print(body)
                print("=" * 50)

                choice = input("\nAction? [S]end now | [D]raft in Gmail | [C]ancel: ").strip().lower()

                if choice == "s":
                    msg_id = send_email(gmail_svc, to_email, subject, body)
                    print(f"[Noxora] Email sent! (ID: {msg_id})")
                elif choice == "d":
                    draft_id = create_draft(gmail_svc, to_email, subject, body)
                    print(f"[Noxora] Saved to Gmail Drafts! (Draft ID: {draft_id})")
                else:
                    print("[Noxora] Cancelled. Nothing was sent or saved.")
                return

        response = ollama.chat(model=MODEL_NAME, messages=messages, tools=TOOLS, think=False)

    print(f"\n[Noxora]: {response.message.content}")

if __name__ == "__main__":
    command = input("Tell Noxora what email to write: ")
    run_email_assistant(command)