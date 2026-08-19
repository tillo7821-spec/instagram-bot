import asyncio
import logging
import os
import re
import uuid
from pathlib import Path

import yt_dlp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, FSInputFile
from aiogram.exceptions import TelegramEntityTooLarge

# ============ SOZLAMALAR ============
BOT_TOKEN = "SIZNING_BOT_TOKENINGIZ"  # @BotFather dan olingan token
DOWNLOAD_DIR = Path("downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)

# Telegram bot orqali oddiy API bilan 50MB dan katta faylni yuborib bo'lmaydi
MAX_FILE_SIZE_MB = 50

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

INSTAGRAM_URL_PATTERN = re.compile(
    r"(https?://(?:www\.)?instagram\.com/(?:reel|reels|p|tv|stories)/[^\s]+)"
)


# ============ YORDAMCHI FUNKSIYALAR ============
def build_ydl_opts(file_id: str) -> dict:
    return {
        "outtmpl": str(DOWNLOAD_DIR / f"{file_id}.%(ext)s"),
        "format": "mp4/best",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        # Agar Instagram cookie fayli bo'lsa (private/limitli kontent uchun):
        # "cookiefile": "cookies.txt",
    }


async def download_instagram_media(url: str) -> Path | None:
    """Instagram videosini yuklab, fayl yo'lini qaytaradi."""
    file_id = str(uuid.uuid4())
    opts = build_ydl_opts(file_id)

    loop = asyncio.get_event_loop()

    def _download():
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])

    try:
        await loop.run_in_executor(None, _download)
    except yt_dlp.utils.DownloadError as e:
        logger.error(f"yt-dlp xatosi: {e}")
        return None

    # Yuklangan faylni topish (kengaytmasi mp4 bo'lmasligi ham mumkin)
    for f in DOWNLOAD_DIR.glob(f"{file_id}.*"):
        return f
    return None


def get_file_size_mb(path: Path) -> float:
    return path.stat().st_size / (1024 * 1024)


# ============ HANDLERLAR ============
@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "👋 Salom!\n\n"
        "Menga Instagram Reels, Post yoki IGTV havolasini yuboring — "
        "men videoni yuklab, shu yerga tashlab beraman.\n\n"
        "Masalan:\n"
        "https://www.instagram.com/reel/XXXXXXXXXXX/"
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "ℹ️ Foydalanish:\n"
        "1. Instagram'dan video havolasini nusxalang\n"
        "2. Shu botga yuboring\n"
        "3. Video avtomatik yuklab beriladi\n\n"
        f"⚠️ Eslatma: {MAX_FILE_SIZE_MB}MB dan katta videolarni Telegram Bot API orqali yuborib bo'lmaydi."
    )


@dp.message(F.text.regexp(INSTAGRAM_URL_PATTERN))
async def handle_instagram_link(message: Message):
    match = INSTAGRAM_URL_PATTERN.search(message.text)
    url = match.group(1)

    status_msg = await message.answer("⏳ Video yuklanmoqda, biroz kuting...")

    file_path = await download_instagram_media(url)

    if not file_path or not file_path.exists():
        await status_msg.edit_text(
            "❌ Videoni yuklab bo'lmadi.\n"
            "Sabablari: post yopiq (private), havola noto'g'ri, "
            "yoki Instagram vaqtincha bloklagan bo'lishi mumkin."
        )
        return

    size_mb = get_file_size_mb(file_path)
    if size_mb > MAX_FILE_SIZE_MB:
        await status_msg.edit_text(
            f"❌ Video hajmi {size_mb:.1f}MB — bu {MAX_FILE_SIZE_MB}MB limitidan katta, "
            "yubora olmayman."
        )
        file_path.unlink(missing_ok=True)
        return

    try:
        await status_msg.edit_text("📤 Yuborilmoqda...")
        video = FSInputFile(file_path)
        await message.answer_video(video, caption="✅ Mana videongiz!")
        await status_msg.delete()
    except TelegramEntityTooLarge:
        await status_msg.edit_text("❌ Fayl hajmi juda katta, yuborib bo'lmadi.")
    except Exception as e:
        logger.error(f"Yuborishda xato: {e}")
        await status_msg.edit_text("❌ Video yuborishda xatolik yuz berdi.")
    finally:
        file_path.unlink(missing_ok=True)


@dp.message(F.text)
async def handle_other_text(message: Message):
    await message.answer(
        "🔗 Menga to'g'ridan-to'g'ri Instagram video havolasini yuboring.\n"
        "Masalan: https://www.instagram.com/reel/XXXXXXXXXXX/"
    )


# ============ ISHGA TUSHIRISH ============
async def main():
    logger.info("Bot ishga tushdi...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
