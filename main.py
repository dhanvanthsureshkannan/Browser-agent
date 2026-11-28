from __future__ import annotations

import sys
import socket
import asyncio
from typing import Any

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    MessageHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

from config import TELEGRAM_BOT_TOKEN
from browser import start_browser, stop_browser
from classifier import classify, casual_reply
from goal_decomposer import decompose_goal, Goal
from stream_manager import run_stream_manager
from merger import merge
from conciser import make_concise, no_results_reply
from deterministic_answers import answer_deterministic_query


# ─────────────────────────────────────────
# Single instance lock
# ─────────────────────────────────────────

def check_single_instance() -> socket.socket:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("localhost", 47200))
        sock.listen(1)
        return sock
    except OSError:
        print("❌ Bot already running! Close the other instance first.")
        sys.exit(1)


# ─────────────────────────────────────────
# /start command
# ─────────────────────────────────────────

async def start_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.message is None:
        return
    await update.message.reply_text(
        "👋 Hello! I'm the Jamaru AI assistant.\n\n"
        "I can help you with:\n"
        "• Our services and expertise\n"
        "• Industries we serve\n"
        "• Technologies we use\n"
        "• Case studies and resources\n"
        "• How to contact us\n\n"
        "Just ask me anything!"
    )


# ─────────────────────────────────────────
# /reset command
# ─────────────────────────────────────────

async def reset_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.message is None:
        return
    await update.message.reply_text(
        "🔄 Conversation reset! How can I help you?"
    )


# ─────────────────────────────────────────
# Typing indicator loop
# Keeps "typing..." alive during long browsing
# ─────────────────────────────────────────

async def keep_typing(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    while True:
        try:
            await context.bot.send_chat_action(
                chat_id=chat_id,
                action="typing"
            )
            await asyncio.sleep(4)
        except asyncio.CancelledError:
            break
        except Exception:
            break


# ─────────────────────────────────────────
# Main message handler
# ─────────────────────────────────────────

async def handle_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.message is None or update.message.text is None:
        return
    if update.effective_chat is None:
        return

    user_msg: str = str(update.message.text).strip()
    chat_id: int  = update.effective_chat.id

    print(f"\n{'='*50}")
    print(f"📩 New message: '{user_msg}'")
    print(f"{'='*50}")

    # ── Initial typing indicator ──
    await context.bot.send_chat_action(
        chat_id=chat_id,
        action="typing"
    )

    try:
        # ── Step 1: Classify ──
        intent: str = await classify(user_msg)
        print(f"🏷️  Intent: {intent}")

        # ── Step 2: Casual — reply directly ──
        if intent == "casual":
            reply: str = await casual_reply(user_msg)
            await update.message.reply_text(reply)
            print("💬 Casual reply sent")
            return

        # ── Step 3: Non-casual — start typing loop ──
        typing_task = asyncio.create_task(
            keep_typing(context, chat_id)
        )

        try:
            direct_reply = await answer_deterministic_query(user_msg)
            if direct_reply:
                await update.message.reply_text(direct_reply)
                print(f"✅ Deterministic reply sent ({len(direct_reply)} chars)")
                return

            # ── Step 4: Decompose goal ──
            goal: Goal = await decompose_goal(user_msg)

            # ── Step 5: BFS + DFS via stream manager ──
            results: list[dict[str, Any]] = await run_stream_manager(
                user_msg, goal
            )

            # ── Step 6: No results — irrelevant query ──
            if not results:
                reply = no_results_reply(user_msg)
                await update.message.reply_text(reply)
                print("🔴 No results — irrelevant query reply sent")
                return

            # ── Step 7: Merge all stream results ──
            merged: str = merge(results)

            # ── Step 8: Make concise ──
            reply = await make_concise(merged, user_msg)

            # ── Step 9: Send reply ──
            await update.message.reply_text(reply)
            print(f"✅ Reply sent ({len(reply)} chars)")

        finally:
            # ── Always stop typing loop ──
            typing_task.cancel()
            try:
                await typing_task
            except asyncio.CancelledError:
                pass

    except Exception as e:
        print(f"❌ Error in handle_message: {e}")
        if update.message:
            await update.message.reply_text(
                "⚠️ Something went wrong while searching. "
                "Please try again or visit https://jamaru.ai"
            )


# ─────────────────────────────────────────
# Bot lifecycle
# ─────────────────────────────────────────

async def on_startup(app) -> None:
    await start_browser()
    print("🤖 Bot is running...")


async def on_shutdown(app) -> None:
    await stop_browser()
    print("🛑 Bot stopped")


# ─────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────

def main() -> None:
    # ── Prevent multiple instances ──
    _lock = check_single_instance()

    print("🚀 Starting Jamaru AI bot...")

    if not TELEGRAM_BOT_TOKEN:
        raise ValueError(
            "TELEGRAM_BOT_TOKEN not set. Check your .env file."
        )

    app = (
        ApplicationBuilder()
        .token(str(TELEGRAM_BOT_TOKEN))
        .post_init(on_startup)
        .post_shutdown(on_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_message
        )
    )

    print("📡 Polling for messages...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
