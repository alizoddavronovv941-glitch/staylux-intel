import asyncio
import os

from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message

TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "STAYLUX INTEL ga xush kelibsiz!\n"
        "Tilni tanlang:\n"
        "🇺🇿 O‘zbekcha\n"
        "🇷🇺 Русский\n"
        "🇬🇧 English"
    )


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
