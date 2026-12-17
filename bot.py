
import asyncio
import os

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)

TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN:
    raise RuntimeError("Bot token topilmadi!")

bot = Bot(token=TOKEN)
dp = Dispatcher()

user_languages = {}

TEXTS = {
    "uz": {
        "welcome": "STAYLUX INTEL ga xush kelibsiz!",
        "choose": "Tilni tanlang:",
        "menu": "Asosiy menyu:",
        "apartments": "🏢 Kvartiralarni qidirish",
        "booking": "📅 Bron qilish",
        "rules": "📋 Ijara qoidalari",
        "partners": "🤝 Hamkorlar",
        "search": "🔎 Ochiq manbalardan qidiruv",
        "help": "☎️ Yordam va aloqa",
        "soon": "Bu bo‘lim ishlab chiqilmoqda."
    },
    "ru": {
        "welcome": "Добро пожаловать в STAYLUX INTEL!",
        "choose": "Выберите язык:",
        "menu": "Главное меню:",
        "apartments": "🏢 Поиск квартир",
        "booking": "📅 Бронирование",
        "rules": "📋 Правила аренды",
        "partners": "🤝 Партнёры",
        "search": "🔎 Поиск по открытым источникам",
        "help": "☎️ Помощь и контакты",
        "soon": "Этот раздел находится в разработке."
    },
    "en": {
        "welcome": "Welcome to STAYLUX INTEL!",
        "choose": "Choose your language:",
        "menu": "Main menu:",
        "apartments": "🏢 Find apartments",
        "booking": "📅 Booking",
        "rules": "📋 Rental rules",
        "partners": "🤝 Partners",
        "search": "🔎 Open-source search",
        "help": "☎️ Help and contacts",
        "soon": "This section is under development."
    }
}


def language_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🇺🇿 O‘zbekcha", callback_data="lang:uz")
        ],
        [
            InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru")
        ],
        [
            InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")
        ]
    ])


def main_keyboard(lang):
    t = TEXTS[lang]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["apartments"], callback_data="menu:apartments")],
        [InlineKeyboardButton(text=t["booking"], callback_data="menu:booking")],
        [InlineKeyboardButton(text=t["rules"], callback_data="menu:rules")],
        [InlineKeyboardButton(text=t["partners"], callback_data="menu:partners")],
        [InlineKeyboardButton(text=t["search"], callback_data="menu:search")],
        [InlineKeyboardButton(text=t["help"], callback_data="menu:help")],
        [InlineKeyboardButton(text="🌐 Change language", callback_data="change_language")]
    ])


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        TEXTS["uz"]["welcome"] + "\n\n" + TEXTS["uz"]["choose"],
        reply_markup=language_keyboard()
    )


@dp.callback_query(F.data.startswith("lang:"))
async def choose_language(callback: CallbackQuery):
    lang = callback.data.split(":")[1]
    user_languages[callback.from_user.id] = lang

    await callback.message.edit_text(
        TEXTS[lang]["welcome"] + "\n\n" + TEXTS[lang]["menu"],
        reply_markup=main_keyboard(lang)
    )
    await callback.answer()


@dp.callback_query(F.data == "change_language")
async def change_language(callback: CallbackQuery):
    await callback.message.edit_text(
        "🌐 " + TEXTS["uz"]["choose"],
        reply_markup=language_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("menu:"))
async def menu_handler(callback: CallbackQuery):
    lang = user_languages.get(callback.from_user.id, "uz")
    await callback.answer(TEXTS[lang]["soon"], show_alert=True)


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
