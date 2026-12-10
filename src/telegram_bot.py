import asyncio
import html
import json
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from src.database import (
    init_db,
    register_user,
    get_all_active_users,
    get_pending_tasks,
    save_contact,
    lookup_contact,
    get_connection,
)
from src.auth import get_auth_url, finish_auth_with_url_or_code, get_services_for_user
from src.academic_sync import sync_user_data
from src.gmail_service import create_draft, send_email
from src.llm import chat_completion

load_dotenv()
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

BOT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "sync_now",
            "description": "Sync unread Gmail messages and Google Classroom assignments right now.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_deadlines",
            "description": "Show all saved pending academic tasks and project due dates.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_professor_contact",
            "description": "Save a professor or contact's name, email, and course code.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "email": {"type": "string"},
                    "course": {"type": "string"},
                },
                "required": ["name", "email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_gmail",
            "description": "Generate and save an email draft in the user's Gmail account.",
            "parameters": {
                "type": "object",
                "properties": {
                    "recipient_query": {"type": "string", "description": "Professor name, course code (e.g., IC102), or direct email address"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["recipient_query", "subject", "body"],
            },
        },
    },
]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    register_user(user.id, user.first_name)
    await update.message.reply_text(
        f"Hey {user.first_name}! Welcome to *Noxora*.\n\n"
        "Commands:\n"
        "• /connect — Link your Google Account (Gmail, Classroom, Drive)\n"
        "• /sync — Summarize unread emails & Classroom tasks now\n"
        "• /deadlines — View your upcoming project due dates\n\n"
        "You can also message me naturally (e.g., _'Draft an email to my IC102 prof about tomorrow's lab'_). "
        "I will automatically send your daily summary & due-date alerts every day at *10:00 AM IST*!",
        parse_mode="Markdown",
    )


async def connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = get_auth_url(update.effective_user.id)
    safe_url = html.escape(url, quote=True)
    context.user_data["awaiting_auth"] = True
    await update.message.reply_text(
        f'1️⃣ <a href="{safe_url}">Tap here to sign in with Google</a>\n\n'
        "2️⃣ Choose your account (e.g., 202601111@dau.ac.in) and click <b>Allow</b>.\n"
        "3️⃣ Your browser will redirect to a <code>localhost</code> page that won't load. "
        "Copy the <b>entire URL</b> from your browser's address bar and paste it right here!",
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
 

async def sync_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_user.id
    gmail, classroom, _ = get_services_for_user(chat_id)
    if not gmail:
        await update.message.reply_text("You haven't linked your Google Account yet. Tap /connect first!")
        return

    await update.message.reply_text("Syncing your Gmail & Google Classroom...")
    summary = await asyncio.to_thread(sync_user_data, chat_id, gmail, classroom)
    await update.message.reply_text(summary, parse_mode="Markdown")


async def deadlines_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_user.id
    tasks = get_pending_tasks(chat_id)
    if not tasks:
        await update.message.reply_text("No pending tasks saved yet. Run /sync to check your inbox & Classroom!")
        return

    lines = ["📅 *Your Upcoming Academic Tasks:*\n"]
    for t in tasks:
        lines.append(f"• *[{t['course']}]* {t['title']} — Due: `{t['due_date']}`\n  _{t['summary']}_")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_user.id
    text = update.message.text.strip()

    # Step 2 of /connect OAuth flow
    if context.user_data.get("awaiting_auth"):
        try:
            finish_auth_with_url_or_code(chat_id, text)
            context.user_data["awaiting_auth"] = False
            await update.message.reply_text("✅ Google Account linked! Send /sync to run your first scan.")
        except Exception as e:
            await update.message.reply_text(f"❌ Could not verify link/code ({e}). Tap /connect to try again.")
        return

    # Natural-language AI routing via Groq
    msg = await asyncio.to_thread(
        chat_completion,
        [
            {
                "role": "system",
                "content": (
                    "You are Noxora, a helpful academic assistant on Telegram. "
                    "Use the provided tools when the user wants to sync emails/classroom, view deadlines, "
                    "save a professor's contact, or draft an email. Otherwise reply concisely."
                ),
            },
            {"role": "user", "content": text},
        ],
        BOT_TOOLS,
    )

    if msg.tool_calls:
        for tc in msg.tool_calls:
            fn = tc.function.name
            args = json.loads(tc.function.arguments or "{}")

            if fn == "sync_now":
                await sync_cmd(update, context)
            elif fn == "list_deadlines":
                await deadlines_cmd(update, context)
            elif fn == "save_professor_contact":
                save_contact(chat_id, args["name"], args["email"], args.get("course", "General"))
                await update.message.reply_text(f"✅ Saved contact: *{args['name']}* (`{args['email']}`)", parse_mode="Markdown")
            elif fn == "draft_gmail":
                gmail, _, _ = get_services_for_user(chat_id)
                if not gmail:
                    await update.message.reply_text("Link your Google Account first with /connect so I can save drafts to your Gmail!")
                    return

                query = args["recipient_query"]
                contact = lookup_contact(chat_id, query)
                to_email = contact["email"] if contact else (query if "@" in query else None)

                if not to_email:
                    await update.message.reply_text(
                        f"I couldn't find an email address for '{query}'. Tell me their email first (e.g., _'Save Prof. Sharma sharma@dau.ac.in for IC102'_).",
                        parse_mode="Markdown",
                    )
                    return

                draft_id = await asyncio.to_thread(create_draft, gmail, to_email, args["subject"], args["body"])
                await update.message.reply_text(
                    f"✉️ *Saved to your Gmail Drafts!*\n"
                    f"*To:* `{to_email}`\n"
                    f"*Subject:* {args['subject']}\n\n"
                    f"{args['body']}",
                    parse_mode="Markdown",
                )
    else:
        await update.message.reply_text(msg.content or "How can I help with your classes today?")


async def send_daily_10am_briefings(app: Application):
    """Runs automatically every day at 10:00 AM IST for every registered user."""
    today = datetime.now().strftime("%Y-%m-%d")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    for user in get_all_active_users():
        chat_id = user["chat_id"]
        gmail, classroom, _ = get_services_for_user(chat_id)
        if not gmail:
            continue

        try:
            summary_text = await asyncio.to_thread(sync_user_data, chat_id, gmail, classroom)

            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT course, title, due_date FROM tasks WHERE chat_id = ? AND status = 'pending' AND due_date IN (?, ?)",
                (chat_id, today, tomorrow),
            )
            urgent = cursor.fetchall()
            conn.close()

            reminder_block = ""
            if urgent:
                lines = [f"⚠️ *[{u['course']}]* {u['title']} — Due: `{u['due_date']}`" for u in urgent]
                reminder_block = "\n\n🚨 *DUE DATE REMINDERS:*\n" + "\n".join(lines)

            await app.bot.send_message(
                chat_id=chat_id,
                text=f"☀️ *Noxora 10:00 AM Daily Briefing*\n\n{summary_text}{reminder_block}",
                parse_mode="Markdown",
            )
        except Exception as e:
            print(f"[Noxora] Failed daily briefing for {chat_id}: {e}")


async def post_init(application: Application):
    """Starts APScheduler inside python-telegram-bot's active asyncio event loop."""
    scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(
        send_daily_10am_briefings,
        trigger=CronTrigger(hour=10, minute=0),
        args=[application],
    )
    scheduler.start()
    print("[Noxora] 10:00 AM IST Daily Briefing Scheduler active.")


def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("connect", connect))
    app.add_handler(CommandHandler("sync", sync_cmd))
    app.add_handler(CommandHandler("deadlines", deadlines_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("[Noxora] Multi-User Telegram Bot is live! Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()