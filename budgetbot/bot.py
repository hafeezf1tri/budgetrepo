"""Telegram bot: send a receipt photo, or type "12.50 lunch" / "+500 allowance"."""
import asyncio
import html
import logging
import re
import os
from datetime import datetime

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes,
                          MessageHandler, filters)

from . import categories, config, db, ocr, parsing

log = logging.getLogger("budgetbot")
METHODS = ["Bank / QR", "Cash", "Card", "E-wallet"]
WEB_URL = os.environ.get("WEB_URL", "")

HELP = """<b>How to log things</b>

📸 <b>Send a receipt</b>: share a Maybank QR receipt here, or snap a photo of a paper receipt. PDFs work too. Check the amount I read and tap 💰 Amount if it's wrong.

⌨️ <b>Or just type it</b>:
<code>12.50 nasi lemak</code>: spending
<code>12 cash grab</code>: cash spending
<code>+500 allowance</code>: money in
<code>+50 cash duit raya</code>: cash in
<code>atm 100</code>: took cash out (not spending)

<b>Commands</b>
/month: this month's totals
/today: what you logged today
/undo: delete the last entry
/cashnow 37: "I actually have RM37 cash" (fixes the cash count)
"""


# ---------- helpers ----------

def owner_ok(update: Update) -> bool:
    chat = update.effective_chat
    if chat is None:
        return False
    owner = config.OWNER_CHAT_ID or db.get_setting("owner_chat_id")
    if not owner and chat.type == "private":
        db.set_setting("owner_chat_id", str(chat.id))
        log.info("Bot claimed by chat %s", chat.id)
        return True
    return str(chat.id) == owner


def fmt_date(d: str) -> str:
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%-d %b")
    except ValueError:
        return d


def describe(tx) -> str:
    sign = {"income": "➕", "spending": "✅", "withdrawal": "🏧"}[tx["kind"]]
    title = html.escape(tx["merchant"] or tx["note"] or tx["category"])
    lines = [f"{sign} <b>{config.money(tx['amount'])}</b> · {title}"]
    detail = [categories.label(tx["category"]), tx["method"], fmt_date(tx["date"])]
    if tx["kind"] == "income":
        detail.insert(0, "Income")
    lines.append(" · ".join(html.escape(x) for x in detail))
    if tx["note"] and tx["merchant"]:
        lines.append(f"<i>{html.escape(tx['note'])}</i>")
    return "\n".join(lines)


def month_line() -> str:
    s = db.summarize(db.in_month(config.now().strftime("%Y-%m")))
    return (f"\n\n<i>This month: in {config.money(s['income'])}, out {config.money(s['spending'])}, "
            f"left {config.money(s['left'])} · cash {config.money(db.cash_in_hand())}</i>")


def actions_keyboard(tx_id: int, kind: str) -> InlineKeyboardMarkup:
    if kind == "withdrawal":
        return InlineKeyboardMarkup([[InlineKeyboardButton("📝 Name", callback_data=f"name:{tx_id}"),
                                      InlineKeyboardButton("🗑 Delete", callback_data=f"del:{tx_id}")]])
    flip = "↔️ It's spending" if kind == "income" else "↔️ It's income"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💰 Amount", callback_data=f"amt:{tx_id}"),
         InlineKeyboardButton("📝 Name", callback_data=f"name:{tx_id}")],
        [InlineKeyboardButton("✏️ Category", callback_data=f"cat:{tx_id}"),
         InlineKeyboardButton("💳 Paid with", callback_data=f"met:{tx_id}")],
        [InlineKeyboardButton(flip, callback_data=f"flip:{tx_id}"),
         InlineKeyboardButton("🗑 Delete", callback_data=f"del:{tx_id}")],
    ])


def category_keyboard(tx_id: int, kind: str) -> InlineKeyboardMarkup:
    cats = categories.SPENDING if kind == "spending" else categories.INCOME
    buttons = [InlineKeyboardButton(categories.label(c), callback_data=f"set:{tx_id}:{i}") for i, c in enumerate(cats)]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data=f"back:{tx_id}")])
    return InlineKeyboardMarkup(rows)


def method_keyboard(tx_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(m, callback_data=f"setm:{tx_id}:{i}") for i, m in enumerate(METHODS[:2])],
        [InlineKeyboardButton(m, callback_data=f"setm:{tx_id}:{i + 2}") for i, m in enumerate(METHODS[2:])],
        [InlineKeyboardButton("⬅️ Back", callback_data=f"back:{tx_id}")],
    ])


async def reply_tx(update: Update, tx_id: int, prefix: str = ""):
    tx = db.get(tx_id)
    await update.effective_message.reply_text(
        prefix + describe(tx) + month_line(), parse_mode=ParseMode.HTML,
        reply_markup=actions_keyboard(tx_id, tx["kind"]))


# ---------- handlers ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner_ok(update):
        return
    extra = f'\n📊 Dashboard: {html.escape(WEB_URL)}' if WEB_URL else ""
    await update.effective_message.reply_text("👋 Hi! I'm your budget bot.\n\n" + HELP + extra, parse_mode=ParseMode.HTML)


BARE_AMOUNT = re.compile(r"\s*(?:rm\s*)?\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?\s*|\s*(?:rm\s*)?\d+(?:\.\d{1,2})?\s*", re.I)


async def text_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner_ok(update):
        return
    text = update.effective_message.text or ""
    # After tapping 📝 Name, the next message is the new name.
    if "rename" in context.user_data and not text.startswith("/"):
        tx_id = context.user_data.pop("rename")
        tx = db.get(tx_id)
        if tx is None:
            await update.effective_message.reply_text("That entry was deleted, so I left it.")
            return
        # The name is the merchant; a typed entry's note was its name, so it moves over.
        db.update(tx_id, merchant=text.strip()[:200], note=tx["note"] if tx["merchant"] else "")
        await reply_tx(update, tx_id, "👍 Renamed\n\n")
        return
    context.user_data.pop("rename", None)
    # A bare number right after "what was the total?" or tapping 💰 Amount fills that in.
    if BARE_AMOUNT.fullmatch(text) and ("pending" in context.user_data or "fix_amount" in context.user_data):
        amount = parsing.parse(text).amount
        if "pending" in context.user_data:
            tx = context.user_data.pop("pending")
            tx_id = db.add(amount=amount, **tx)
        else:
            tx_id = context.user_data.pop("fix_amount")
            if db.get(tx_id) is None:
                await update.effective_message.reply_text("That entry was deleted, so I left it.")
                return
            db.update(tx_id, amount=amount)
        await reply_tx(update, tx_id, "👍 Saved\n\n")
        return
    context.user_data.pop("pending", None)
    context.user_data.pop("fix_amount", None)
    entry = parsing.parse(text)
    if entry is None:
        await update.effective_message.reply_text(
            "I didn't catch an amount. Try <code>12.50 lunch</code> or <code>+500 allowance</code>, or /help.",
            parse_mode=ParseMode.HTML)
        return
    tx_id = db.add(kind=entry.kind, amount=entry.amount, category=entry.category, note=entry.note,
                   method=entry.method, via="text")
    await reply_tx(update, tx_id)


async def file_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner_ok(update):
        return
    context.user_data.pop("rename", None)
    msg = update.effective_message
    if msg.photo:
        tg_file, media_type = await msg.photo[-1].get_file(), "image/jpeg"
    else:
        media_type = msg.document.mime_type or ""
        if media_type == "application/octet-stream" and (msg.document.file_name or "").lower().endswith(".pdf"):
            media_type = "application/pdf"
        if media_type not in ocr.SUPPORTED:
            await msg.reply_text("Send the receipt as a photo, screenshot or PDF and I'll read it.")
            return
        tg_file = await msg.document.get_file()
    await context.bot.send_chat_action(msg.chat_id, ChatAction.TYPING)
    data = bytes(await tg_file.download_as_bytearray())
    try:
        r = await asyncio.to_thread(ocr.read, data, media_type)
    except Exception:
        log.exception("OCR failed")
        await msg.reply_text("😕 I couldn't read that file. Just type it, like 12.50 lunch.")
        return
    dup = db.find_reference(r.reference)
    if dup:
        await msg.reply_text("👍 Already logged this one:\n\n" + describe(dup), parse_mode=ParseMode.HTML)
        return
    tx = dict(kind=r.kind, category=r.category, merchant=r.merchant, method=r.method, via="receipt",
              reference=r.reference)
    if r.date:
        tx["date"], tx["time"] = r.date, r.time
    if not r.amount:
        context.user_data["pending"] = tx
        what = f" from {html.escape(r.merchant)}" if r.merchant else ""
        await msg.reply_text(f"🧾 I couldn't find the total on this receipt{what}. What was it? Just type the number, like <code>23.40</code>.",
                             parse_mode=ParseMode.HTML)
        return
    tx_id = db.add(amount=r.amount, **tx)
    await reply_tx(update, tx_id)


async def month(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner_ok(update):
        return
    now = config.now()
    s = db.summarize(db.in_month(now.strftime("%Y-%m")))
    lines = [f"📅 <b>{now.strftime('%B %Y')}</b>",
             f"Money in: <b>{config.money(s['income'])}</b>",
             f"Spent: <b>{config.money(s['spending'])}</b> (cash {config.money(s['cash_spending'])})",
             f"Left: <b>{config.money(s['left'])}</b>",
             f"Cash in hand: <b>{config.money(db.cash_in_hand())}</b>"]
    if s["by_category"]:
        lines.append("\n<b>Where it went</b>")
        top = max(s["by_category"].values())
        for cat, amt in s["by_category"].items():
            bar = "▇" * max(1, round(8 * amt / top))
            lines.append(f"{categories.label(cat)}  {config.money(amt)}  {bar}")
    if WEB_URL:
        lines.append(f"\n📊 {html.escape(WEB_URL)}")
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner_ok(update):
        return
    rows = db.on_day(config.now().strftime("%Y-%m-%d"))
    if not rows:
        await update.effective_message.reply_text("Nothing logged today yet ✨")
        return
    spent = sum(r["amount"] for r in rows if r["kind"] == "spending")
    lines = [f"<b>Today</b>: spent {config.money(spent)}"]
    for r in rows:
        sign = {"income": "+", "spending": "−", "withdrawal": "🏧"}[r["kind"]]
        what = html.escape(r["merchant"] or r["note"] or r["category"])
        lines.append(f"{r['time'] or ''} {sign}{config.money(r['amount'])} {what}".strip())
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def undo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner_ok(update):
        return
    tx = db.last()
    if not tx:
        await update.effective_message.reply_text("Nothing to undo.")
        return
    db.delete(tx["id"])
    await update.effective_message.reply_text("🗑 Deleted:\n\n" + describe(tx), parse_mode=ParseMode.HTML)


async def cashnow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner_ok(update):
        return
    entry = parsing.parse(" ".join(context.args or []))
    if entry is None:
        await update.effective_message.reply_text(
            f"Tell me how much cash you have, like /cashnow 37. Right now I think it's {config.money(db.cash_in_hand())}.")
        return
    diff = round(entry.amount - db.cash_in_hand(), 2)
    if diff:
        db.add(kind="withdrawal", amount=diff, category="Cash adjustment", note="Cash count fix",
               method="Cash", via="text")
    await update.effective_message.reply_text(f"👍 Cash in hand is now {config.money(entry.amount)}.")


async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not owner_ok(update):
        await query.answer()
        return
    action, tx_id, *rest = query.data.split(":")
    tx_id = int(tx_id)
    tx = db.get(tx_id)
    if tx is None:
        await query.answer("That entry was already deleted.")
        await query.edit_message_reply_markup(None)
        return
    if action == "cat":
        await query.answer()
        await query.edit_message_reply_markup(category_keyboard(tx_id, tx["kind"]))
        return
    if action == "name":
        context.user_data.pop("pending", None)
        context.user_data.pop("fix_amount", None)
        context.user_data["rename"] = tx_id
        await query.answer()
        now = tx["merchant"] or tx["note"] or tx["category"]
        await query.message.reply_text(f"What should it be called? (now “{now}”) Just type the name.")
        return
    if action == "amt":
        context.user_data.pop("rename", None)
        context.user_data.pop("pending", None)
        context.user_data["fix_amount"] = tx_id
        await query.answer()
        await query.message.reply_text(f"What's the right amount? (now {config.money(tx['amount'])}) Just type the number.")
        return
    if action == "met":
        await query.answer()
        await query.edit_message_reply_markup(method_keyboard(tx_id))
        return
    if action == "del":
        db.delete(tx_id)
        await query.answer("Deleted")
        await query.edit_message_text("🗑 <s>" + describe(tx) + "</s>", parse_mode=ParseMode.HTML)
        return
    if action == "set":
        cats = categories.SPENDING if tx["kind"] == "spending" else categories.INCOME
        db.update(tx_id, category=cats[int(rest[0])])
    elif action == "setm":
        db.update(tx_id, method=METHODS[int(rest[0])])
    elif action == "flip":
        kind = "income" if tx["kind"] == "spending" else "spending"
        db.update(tx_id, kind=kind, category=categories.guess(kind, f"{tx['merchant']} {tx['note']}"))
    await query.answer("Updated")
    tx = db.get(tx_id)
    await query.edit_message_text(describe(tx) + month_line(), parse_mode=ParseMode.HTML,
                                  reply_markup=actions_keyboard(tx_id, tx["kind"]))


async def post_init(app: Application):
    await app.bot.set_my_commands([
        BotCommand("month", "This month's totals"),
        BotCommand("today", "What I logged today"),
        BotCommand("undo", "Delete the last entry"),
        BotCommand("cashnow", "Set how much cash I have"),
        BotCommand("help", "How to log things"),
    ])


def build_app() -> Application:
    app = Application.builder().token(config.TELEGRAM_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler(["start", "help"], start))
    app.add_handler(CommandHandler(["month", "summary"], month))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CommandHandler("undo", undo))
    app.add_handler(CommandHandler("cashnow", cashnow))
    app.add_handler(CommandHandler(["spent", "spend", "income", "in", "cash", "atm", "withdraw"], text_entry))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.ALL, file_entry))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_entry))
    app.add_handler(CallbackQueryHandler(button))
    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not config.TELEGRAM_TOKEN:
        raise SystemExit("TELEGRAM_TOKEN is not set (see .env.example)")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log.warning("ANTHROPIC_API_KEY is not set: typed entries work, receipt photos won't.")
    build_app().run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
