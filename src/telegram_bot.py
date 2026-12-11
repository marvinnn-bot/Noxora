import asyncio
import html
import os
from datetime import time
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from src.academic_sync import sync_user_data
from src.auth import (
    finish_auth_with_url_or_code,
    get_auth_url,
    get_services_for_user,
)
from src.database import (
    get_all_connected_users,
    get_pending_tasks,
    init_db,
    register_user,
)
from src.llm import ask_llm

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
IST = ZoneInfo("Asia/Kolkata")


async def safe_send(send_fn, text: str, **kwargs):
    """Splits messages >4000 chars and falls back to plain text if Markdown fails."""
    chunks = [text[i : i + 4000] for i in range(0, len(text), 4000)] or [""]
    for chunk in chunks:
        try:
            await send_fn(chunk, parse_mode="Markdown", **kwargs)
        except Exception:
            await send_fn(chunk, **kwargs)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    register_user(user.id, user.username or user.first_name)
    await update.message.reply_text(
        f"👋 Hey {user.first_name}! I'm *Noxora*, your personal AI Academic & Email Assistant.\n\n"
        "Here's what I can do for you:\n"
        "• `/connect` — Link your Google Account (Gmail & Classroom)\n"
        "• `/sync` — Scan unread emails & assignments right now\n"
        "• `/deadlines` — View your upcoming tasks & due dates\n"
        "• Ask me anything naturally, or say *\"Draft an email to...\"*\n\n"
        "⏰ Once connected, I'll also send you an automatic daily briefing every morning at *10:00 AM IST*!",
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
        await update.message.reply_text(
            "You haven't linked your Google Account yet. Tap /connect first!"
        )
        return

    await update.message.reply_text("Syncing your Gmail & Google Classroom...")
    summary = await asyncio.to_thread(sync_user_data, chat_id, gmail, classroom)
    await safe_send(update.message.reply_text, summary)


async def deadlines_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_user.id
    tasks = get_pending_tasks(chat_id)
    if not tasks:
        await update.message.reply_text(
            "No pending tasks saved yet. Run /sync to check for new coursework!"
        )
        return

    lines = ["📅 *Your Upcoming Academic Tasks:*\n"]
    for t in tasks:
        due = t.get("due_date") or "No due date"
        course = f" [{t['course']}]" if t.get("course") else ""
        lines.append(f"• {t['title']}{course} — Due: {due}")

    await safe_send(update.message.reply_text, "\n".join(lines))


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_user.id
    text = (update.message.text or "").strip()
    if not text:
        return

    # 1. Handle OAuth callback URL or authorization code
    if context.user_data.get("awaiting_auth") or "code=" in text or text.startswith("http://localhost"):
        try:
            await asyncio.to_thread(finish_auth_with_url_or_code, chat_id, text)
            context.user_data["awaiting_auth"] = False
            await update.message.reply_text(
                "✅ Google Account linked! Send /sync to run your first scan."
            )
        except Exception as e:
            await update.message.reply_text(
                f"❌ Could not verify link/code ({e}). Tap /connect to try again."
            )
        return

    # 2. Natural-language query with user's pending task context
    tasks = get_pending_tasks(chat_id)
    task_context = "\n".join(
        f"- {t['title']} (Due: {t.get('due_date') or 'N/A'})" for t in tasks
    ) or "No pending tasks."

    prompt = (
        "You are Noxora, a helpful academic and email assistant for a college student. "
        "Keep answers concise and clear.\n\n"
        f"Student's current pending tasks:\n{task_context}\n\n"
        f"Student's message: {text}"
    )

    reply = await asyncio.to_thread(ask_llm, prompt)
    await safe_send(update.message.reply_text, reply)


async def send_daily_briefing(context: ContextTypes.DEFAULT_TYPE):
    """Runs every day at 10:00 AM IST for all connected users."""
    users = get_all_connected_users()
    for chat_id in users:
        try:
            gmail, classroom, _ = get_services_for_user(chat_id)
            if not gmail:
                continue
            summary = await asyncio.to_thread(sync_user_data, chat_id, gmail, classroom)
            header = "☀️ *Good Morning! Here is your 10:00 AM Noxora Briefing:*\n\n"
            await safe_send(
                lambda msg, **kw: context.bot.send_message(
                    chat_id=chat_id, text=msg, **kw
                ),
                header + summary,
            )