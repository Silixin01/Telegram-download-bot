import asyncio
import shutil
import os
import logging
import uuid
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton
from yt_dlp import YoutubeDL

# ================== CONFIGURATION ==================
TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    print("Error: BOT_TOKEN is not set")
    exit()

bot = Bot(token=TOKEN)
dp = Dispatcher()

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Stockage temporaire des liens
temp_links = {}

logging.basicConfig(level=logging.INFO)
COOKIE_SOURCE = "/etc/secrets/cookies.txt"
COOKIE_FILE = "/tmp/cookies.txt"

if os.path.isfile(COOKIE_SOURCE):
    shutil.copyfile(COOKIE_SOURCE, COOKIE_FILE)
    logging.info("Cookies copied to writable storage.")
else:
    COOKIE_FILE = None
    logging.warning("Cookies file not found on Render.")

# ================== DOWNLOAD OPTIONS ==================
def get_ydl_opts(quality: str):
    if quality == "audio":
        return {
            'format': 'bestaudio/best',
            'outtmpl': f'{DOWNLOAD_DIR}/%(title).80s.%(ext)s',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'quiet': True,
            'noplaylist': True,
            **({'cookiefile': COOKIE_FILE} if COOKIE_FILE else {}),
        }
    elif quality == "360":
        format_str = 'best[height<=360]/best'
    elif quality == "720":
        format_str = 'best[height<=720]/best'
    else:
        format_str = 'best'

    return {
        'format': format_str,
        'outtmpl': f'{DOWNLOAD_DIR}/%(title).80s.%(ext)s',
        'quiet': True,
        'noplaylist': True,
        'merge_output_format': 'mp4',
        **({'cookiefile': COOKIE_FILE} if COOKIE_FILE else {}),
    }

# ================== COMMANDS ==================
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "👋 Hello!\n\n"
        "Send me a link (YouTube, TikTok, Instagram, Twitter...)\n"
        "and I will download it for you.\n\n"
        "You can choose the quality."
    )

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(
        "📌 How to use the bot:\n\n"
        "1. Send a link\n"
        "2. Choose the quality\n"
        "3. Wait for the file\n\n"
        "⚠️ Very long or heavy videos may fail."
    )

# ================== RECEIVE LINK ==================
@dp.message(F.text.startswith("http"))
async def receive_link(message: types.Message):
    url = message.text.strip()
    status = await message.answer("🔍 Getting video info...")

    try:
        ydl_opts = {
    'quiet': True,
    'noplaylist': True,
    **({'cookiefile': COOKIE_FILE} if COOKIE_FILE else {}),
}
        }
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            title = info.get('title', 'Unknown title')[:60]

        # On crée un ID court pour ce lien
        link_id = str(uuid.uuid4())[:8]
        temp_links[link_id] = url

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="360p", callback_data=f"360|{link_id}"),
                InlineKeyboardButton(text="720p", callback_data=f"720|{link_id}"),
            ],
            [
                InlineKeyboardButton(text="Best quality", callback_data=f"best|{link_id}"),
                InlineKeyboardButton(text="🎵 Audio", callback_data=f"audio|{link_id}"),
            ]
        ])

        await status.edit_text(
    f"🎬 {title}\n\nChoose quality:",
    reply_markup=keyboard
)

    except Exception as e:
        await status.edit_text(f"❌ Error getting info:\n{str(e)[:200]}")

# ================== PROCESS DOWNLOAD ==================
@dp.callback_query(F.data.startswith(("360|", "720|", "best|", "audio|")))
async def process_download(callback: types.CallbackQuery):
    await callback.answer()

    data = callback.data.split("|", 1)
    quality = data[0]
    link_id = data[1]

    url = temp_links.get(link_id)
    if not url:
        await callback.message.answer("❌ Link expired, please send it again.")
        return

    status_msg = await callback.message.answer("⏳ Downloading...")

    ydl_opts = get_ydl_opts(quality)

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)

            if quality == "audio":
                filename = os.path.splitext(filename)[0] + ".mp3"

        if not os.path.exists(filename):
            await status_msg.edit_text("❌ File not found after download.")
            return

        file = FSInputFile(filename)

        if quality == "audio":
            await callback.message.answer_audio(file, caption="✅ Here's your audio")
        else:
            await callback.message.answer_video(file, caption="✅ Here's your video")

        await status_msg.delete()

        # On supprime le lien temporaire
        temp_links.pop(link_id, None)

    except Exception as e:
        await status_msg.edit_text(f"❌ Download error:\n{str(e)[:300]}")

    finally:
        try:
            if 'filename' in locals() and os.path.exists(filename):
                os.remove(filename)
        except:
            pass

# ================== UNKNOWN ==================
@dp.message()
async def unknown(message: types.Message):
    await message.answer("Please send a valid link (starting with http)")

# ================== START ==================
from aiohttp import web

async def health_check(request):
    return web.Response(text="Bot is running")

async def main():
    print("Bot started...")

    # Petit serveur web pour Render
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"Health check running on port {port}")

    # Lancer le bot
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
