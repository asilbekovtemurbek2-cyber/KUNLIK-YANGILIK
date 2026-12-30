
import asyncio
import json
import os
from datetime import datetime

from aiohttp import web

from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup


# ==============================
# ENVIRONMENT VARIABLES
# ==============================

BOT_TOKEN = os.getenv("BOT_TOKEN")
PORT = int(os.getenv("PORT", "10000"))

ADMIN_ID = 8606845078
CHANNEL_ID = -1005616507608

NEWS_FILE = "news.json"

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN Environment Variable topilmadi!")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

pending_posts = {}


# ==============================
# FSM
# ==============================

class EditState(StatesGroup):
    waiting_for_text = State()


# ==============================
# KEYBOARD
# ==============================

def kb(post_id: int):

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Kanal va Saytga joylash",
                    callback_data=f"pub_{post_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="✏️ Tahrirlash",
                    callback_data=f"edit_{post_id}"
                ),
                InlineKeyboardButton(
                    text="❌ Rad etish",
                    callback_data=f"rej_{post_id}"
                )
            ]
        ]
    )


# ==============================
# NEWS SAVE
# ==============================

def save_news(text: str):

    data = []

    if os.path.exists(NEWS_FILE):

        try:
            with open(NEWS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)

        except (json.JSONDecodeError, OSError):
            data = []

    title = (text.strip().splitlines() or ["Yangi xabar"])[0][:100]

    data.insert(0, {
        "id": int(datetime.now().timestamp()),
        "title": title,
        "text": text.strip(),
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "channel": "@kunlik_yangilik_uz"
    })

    with open(NEWS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ==============================
# START COMMAND
# ==============================

@dp.message(CommandStart())
async def start_cmd(m: Message):

    await m.answer(
        "✅ Telegram yangiliklar boti faol ishlamoqda!"
    )


# ==============================
# ADMIN EDIT TEXT
# ==============================

@dp.message(EditState.waiting_for_text, F.from_user.id == ADMIN_ID)
async def edited_text(m: Message, state: FSMContext):

    st = await state.get_data()
    pid = st.get("pid")

    if pid not in pending_posts:
        await state.clear()
        await m.answer("Post topilmadi.")
        return

    if not m.text:
        await m.answer("Iltimos, yangi matnni oddiy xabar shaklida yuboring.")
        return

    pending_posts[pid]["text"] = m.text

    await state.clear()

    await send_preview(pid, "✏️ Yangilangan variant:\n\n")


# ==============================
# PREVIEW
# ==============================

async def send_preview(pid: int, prefix: str):

    post = pending_posts[pid]

    caption = (prefix + post["text"])[:1024]

    if post["video"]:

        await bot.send_video(
            ADMIN_ID,
            post["video"],
            caption=caption,
            reply_markup=kb(pid)
        )

    elif post["photo"]:

        await bot.send_photo(
            ADMIN_ID,
            post["photo"],
            caption=caption,
            reply_markup=kb(pid)
        )

    else:

        await bot.send_message(
            ADMIN_ID,
            caption or "Media xabar",
            reply_markup=kb(pid)
        )


# ==============================
# ADMIN INBOX
# ==============================

@dp.message(F.from_user.id == ADMIN_ID)
async def admin_test_inbox(m: Message):

    pid = m.message_id

    text = m.text or m.caption or ""

    photo = m.photo[-1].file_id if m.photo else None

    video = m.video.file_id if m.video else None

    pending_posts[pid] = {
        "text": text,
        "photo": photo,
        "video": video
    }

    await send_preview(pid, "🧪 Moderatsiya:\n\n")


# ==============================
# PUBLISH
# ==============================

@dp.callback_query(
    F.from_user.id == ADMIN_ID,
    F.data.startswith("pub_")
)
async def pub_cb(c: CallbackQuery):

    pid = int(c.data.split("_")[1])

    post = pending_posts.get(pid)

    if not post:
        await c.answer("Topilmadi", show_alert=True)
        return

    final_text = (
        post["text"] + "\n\n👉 @kunlik_yangilik_uz"
    ).strip()

    if post["video"]:

        await bot.send_video(
            CHANNEL_ID,
            post["video"],
            caption=final_text[:1024]
        )

    elif post["photo"]:

        await bot.send_photo(
            CHANNEL_ID,
            post["photo"],
            caption=final_text[:1024]
        )

    else:

        await bot.send_message(
            CHANNEL_ID,
            final_text or "Yangi xabar"
        )

    save_news(post["text"])

    pending_posts.pop(pid, None)

    await c.message.edit_reply_markup(reply_markup=None)

    await c.answer("Joylandi ✅")


# ==============================
# EDIT
# ==============================

@dp.callback_query(
    F.from_user.id == ADMIN_ID,
    F.data.startswith("edit_")
)
async def edit_cb(c: CallbackQuery, state: FSMContext):

    pid = int(c.data.split("_")[1])

    if pid not in pending_posts:
        await c.answer("Topilmadi", show_alert=True)
        return

    await state.update_data(pid=pid)

    await state.set_state(EditState.waiting_for_text)

    await c.message.reply("✏️ Yangi matnni yuboring:")

    await c.answer()


# ==============================
# REJECT
# ==============================

@dp.callback_query(
    F.from_user.id == ADMIN_ID,
    F.data.startswith("rej_")
)
async def rej_cb(c: CallbackQuery):

    pid = int(c.data.split("_")[1])

    pending_posts.pop(pid, None)

    await c.message.edit_reply_markup(reply_markup=None)

    await c.answer("Rad etildi ❌")


# ==============================
# AIOHTTP WEB SERVER
# ==============================

async def health(request):

    return web.json_response({
        "status": "ok",
        "bot": "running",
        "service": "telegram-news-bot"
    })


async def home(request):

    return web.Response(
        text="Telegram News Bot is running!",
        content_type="text/plain"
    )


async def start_web_server():

    app = web.Application()

    app.router.add_get("/", home)
    app.router.add_get("/health", health)

    runner = web.AppRunner(app)

    await runner.setup()

    site = web.TCPSite(
        runner,
        host="0.0.0.0",
        port=PORT
    )

    await site.start()

    print(f"Web server ishga tushdi: PORT={PORT}")

    return runner


# ==============================
# MAIN
# ==============================

async def main():

    print("Telegram bot ishga tushmoqda...")

    runner = await start_web_server()

    try:

        await dp.start_polling(bot)

    finally:

        await runner.cleanup()

        await bot.session.close()


if __name__ == "__main__":

    asyncio.run(main())
