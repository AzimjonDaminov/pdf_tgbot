import io
import logging
import re

from PIL import Image
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ---- CONFIGURATION ----
BOT_TOKEN = "8867490360:AAFAiVqWn_4SPGyYnazyNfJ0kHMpGf03jQk"  # get this from @BotFather

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# In-memory storage: {chat_id: [list of image bytes, in the order received]}
user_images: dict[int, list[bytes]] = {}

# Tracks the single "status" message per chat that gets edited in place,
# instead of sending a new message for every photo.
status_message_id: dict[int, int] = {}

# Once "Done" is pressed, photos move here while we wait for a filename.
pending_pdf: dict[int, list[bytes]] = {}

BAR_LENGTH = 20
DEFAULT_FILENAME = "combined"


def sanitize_filename(raw: str) -> str:
    name = raw.strip()
    name = re.sub(r'[\\/:*?"<>|]', "", name)
    name = name.rstrip(". ")
    if name.lower().endswith(".pdf"):
        name = name[: -len(".pdf")]
    if not name:
        name = DEFAULT_FILENAME
    return f"{name}.pdf"


def render_progress(count: int) -> str:
    filled = count % BAR_LENGTH
    if filled == 0 and count > 0:
        filled = BAR_LENGTH
    bar = "\u2588" * filled + "\u2591" * (BAR_LENGTH - filled)
    return (
        f"📸 <b>Collecting photos</b>\n"
        f"<code>[{bar}]</code> {count}\n\n"
        f"Send more, or tap <b>Done</b> when ready."
    )


def collecting_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Done", callback_data="done"),
                InlineKeyboardButton("🗑️ Clear", callback_data="clear"),
            ]
        ]
    )


def filename_prompt_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"Use \"{DEFAULT_FILENAME}.pdf\"", callback_data="use_default_name")],
            [InlineKeyboardButton("🗑️ Cancel", callback_data="clear")],
        ]
    )


async def update_status(chat_id: int, count: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Edits the existing status message if there is one, otherwise sends a new one."""
    text = render_progress(count)
    msg_id = status_message_id.get(chat_id)

    if msg_id is not None:
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=msg_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=collecting_keyboard(),
            )
            return
        except BadRequest:
            pass

    sent = await context.bot.send_message(
        chat_id=chat_id, text=text, parse_mode=ParseMode.HTML, reply_markup=collecting_keyboard()
    )
    status_message_id[chat_id] = sent.message_id


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 <b>Photo → PDF</b>\n\n"
        "Send me photos one at a time. When you're ready, tap <b>Done</b> "
        "(or send /done) and I'll ask what to name the PDF, then combine "
        "everything in the order you sent it.",
        parse_mode=ParseMode.HTML,
    )


def _reset_chat_state(chat_id: int) -> None:
    user_images.pop(chat_id, None)
    status_message_id.pop(chat_id, None)
    pending_pdf.pop(chat_id, None)


async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    _reset_chat_state(chat_id)
    await update.message.reply_text("🗑️ Cleared. Send new photos whenever you're ready.")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    photo = update.message.photo[-1]
    file = await photo.get_file()
    image_bytes = await file.download_as_bytearray()

    user_images.setdefault(chat_id, []).append(bytes(image_bytes))
    count = len(user_images[chat_id])
    await update_status(chat_id, count, context)


async def handle_document_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    doc = update.message.document
    if not doc.mime_type or not doc.mime_type.startswith("image/"):
        await update.message.reply_text("That file isn't an image, so I skipped it.")
        return

    chat_id = update.effective_chat.id
    file = await doc.get_file()
    image_bytes = await file.download_as_bytearray()

    user_images.setdefault(chat_id, []).append(bytes(image_bytes))
    count = len(user_images[chat_id])
    await update_status(chat_id, count, context)


async def prompt_for_filename(chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    images_bytes = user_images.get(chat_id)
    if not images_bytes:
        msg_id = status_message_id.get(chat_id)
        text = "You haven't sent any photos yet."
        if msg_id is not None:
            try:
                await context.bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=text)
                return
            except BadRequest:
                pass
        await context.bot.send_message(chat_id=chat_id, text=text)
        return

    pending_pdf[chat_id] = images_bytes
    user_images.pop(chat_id, None)

    count = len(pending_pdf[chat_id])
    prompt_text = (
        f"📎 Got <b>{count}</b> photo(s).\n\n"
        f"What should I name the PDF? Just type a name (no need to add .pdf), "
        f"or tap the button below."
    )

    msg_id = status_message_id.get(chat_id)
    if msg_id is not None:
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=msg_id,
                text=prompt_text,
                parse_mode=ParseMode.HTML,
                reply_markup=filename_prompt_keyboard(),
            )
        except BadRequest:
            await context.bot.send_message(
                chat_id=chat_id,
                text=prompt_text,
                parse_mode=ParseMode.HTML,
                reply_markup=filename_prompt_keyboard(),
            )
    else:
        await context.bot.send_message(
            chat_id=chat_id,
            text=prompt_text,
            parse_mode=ParseMode.HTML,
            reply_markup=filename_prompt_keyboard(),
        )
    status_message_id.pop(chat_id, None)


async def done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await prompt_for_filename(update.effective_chat.id, context)


async def build_and_send_pdf(chat_id: int, filename: str, context: ContextTypes.DEFAULT_TYPE) -> None:
    images_bytes = pending_pdf.get(chat_id)
    if not images_bytes:
        return

    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.UPLOAD_DOCUMENT)
    await context.bot.send_message(chat_id=chat_id, text=f"🛠️ Building <b>{filename}</b>...", parse_mode=ParseMode.HTML)

    pil_images = [Image.open(io.BytesIO(b)).convert("RGB") for b in images_bytes]

    pdf_buffer = io.BytesIO()
    first, rest = pil_images[0], pil_images[1:]
    first.save(pdf_buffer, format="PDF", save_all=True, append_images=rest)
    pdf_buffer.seek(0)

    await context.bot.send_document(
        chat_id=chat_id,
        document=pdf_buffer,
        filename=filename,
        caption="✅ Here's your PDF.",
    )

    pending_pdf.pop(chat_id, None)


async def skip_filename(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if chat_id not in pending_pdf:
        await update.message.reply_text("Nothing waiting to be named right now.")
        return
    await build_and_send_pdf(chat_id, f"{DEFAULT_FILENAME}.pdf", context)


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    if chat_id not in pending_pdf:
        return
    filename = sanitize_filename(update.message.text)
    await build_and_send_pdf(chat_id, filename, context)


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat.id
    data = query.data

    if data == "done":
        await prompt_for_filename(chat_id, context)
    elif data == "clear":
        _reset_chat_state(chat_id)
        try:
            await query.edit_message_text("🗑️ Cleared. Send new photos whenever you're ready.")
        except BadRequest:
            await context.bot.send_message(chat_id=chat_id, text="🗑️ Cleared. Send new photos whenever you're ready.")
    elif data == "use_default_name":
        await build_and_send_pdf(chat_id, f"{DEFAULT_FILENAME}.pdf", context)


def main() -> None:
    if BOT_TOKEN == "PUT_YOUR_BOT_TOKEN_HERE":
        raise SystemExit(
            "Set BOT_TOKEN at the top of bot.py before running (get one from @BotFather in Telegram)."
        )

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("clear", clear))
    app.add_handler(CommandHandler("done", done))
    app.add_handler(CommandHandler("skip", skip_filename))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.Document.IMAGE, handle_document_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(button_handler))

    logger.info("Bot starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
