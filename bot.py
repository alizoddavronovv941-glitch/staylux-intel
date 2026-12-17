
import asyncio
import os
import sqlite3

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)

TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("Bot token topilmadi!")

SUPERADMIN_ID = 5676262317
DB_PATH = "/data/staylux.db"

bot = Bot(token=TOKEN)
dp = Dispatcher()


def db():
    return sqlite3.connect(DB_PATH)


def init_db():
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                language TEXT DEFAULT 'uz'
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS staff (
                user_id INTEGER PRIMARY KEY,
                added_by INTEGER,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                apartment_id INTEGER,
                old_price REAL,
                new_price REAL,
                changed_by INTEGER,
                changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS partner_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def get_language(user_id):
    with db() as con:
        row = con.execute(
            "SELECT language FROM users WHERE user_id=?",
            (user_id,)
        ).fetchone()
    return row[0] if row else "uz"


def set_language(user_id, lang):
    with db() as con:
        con.execute("""
            INSERT INTO users(user_id, language)
            VALUES(?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET language=excluded.language
        """, (user_id, lang))


def is_superadmin(user_id):
    return user_id == SUPERADMIN_ID


def is_staff(user_id):
    if is_superadmin(user_id):
        return True
    with db() as con:
        row = con.execute(
            "SELECT 1 FROM staff WHERE user_id=?",
            (user_id,)
        ).fetchone()
    return row is not None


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
        "soon": "Bu bo‘lim ishlab chiqilmoqda.",
        "language": "🌐 Tilni o‘zgartirish"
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
        "soon": "Этот раздел находится в разработке.",
        "language": "🌐 Изменить язык"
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
        "soon": "This section is under development.",
        "language": "🌐 Change language"
    }
}


def language_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🇺🇿 O‘zbekcha", callback_data="lang:uz")],
        [InlineKeyboardButton(
            text="🇷🇺 Русский", callback_data="lang:ru")],
        [InlineKeyboardButton(
            text="🇬🇧 English", callback_data="lang:en")]
    ])


def main_keyboard(lang):
    t = TEXTS[lang]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=t["apartments"], callback_data="menu:apartments")],
        [InlineKeyboardButton(
            text=t["booking"], callback_data="menu:booking")],
        [InlineKeyboardButton(
            text=t["rules"], callback_data="menu:rules")],
        [InlineKeyboardButton(
            text=t["partners"], callback_data="menu:partners")],
        [InlineKeyboardButton(
            text=t["search"], callback_data="menu:search")],
        [InlineKeyboardButton(
            text=t["help"], callback_data="menu:help")],
        [InlineKeyboardButton(
            text=t["language"], callback_data="change_language")]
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
    if lang not in TEXTS:
        await callback.answer("Invalid language")
        return

    set_language(callback.from_user.id, lang)
    await callback.message.edit_text(
        TEXTS[lang]["welcome"] + "\n\n" + TEXTS[lang]["menu"],
        reply_markup=main_keyboard(lang)
    )
    await callback.answer()


@dp.callback_query(F.data == "change_language")
async def change_language(callback: CallbackQuery):
    lang = get_language(callback.from_user.id)
    await callback.message.edit_text(
        TEXTS[lang]["choose"],
        reply_markup=language_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("menu:"))
async def menu_handler(callback: CallbackQuery):
    lang = get_language(callback.from_user.id)
    await callback.answer(TEXTS[lang]["soon"], show_alert=True)


@dp.message(Command("admin"))
async def admin_panel(message: Message):
    uid = message.from_user.id

    if not is_staff(uid):
        await message.answer("Sizda administrator huquqi yo‘q.")
        return

    if is_superadmin(uid):
        await message.answer(
            "👑 SUPERADMIN PANEL\n\n"
            "/addadmin ID — xodim qo‘shish\n"
            "/admins — xodimlar ro‘yxati\n"
            "/removeadmin ID — xodimni o‘chirish"
        )
    else:
        await message.answer(
            "👤 XODIM PANELI\n"
            "Sizga berilgan cheklangan huquqlar faol."
        )


@dp.message(Command("addadmin"))
async def add_admin(message: Message):
    if not is_superadmin(message.from_user.id):
        await message.answer("Bu amal faqat superadmin uchun.")
        return

    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Foydalanish: /addadmin TELEGRAM_ID")
        return

    new_id = int(parts[1])
    if new_id == SUPERADMIN_ID:
        await message.answer("Bu foydalanuvchi allaqachon superadmin.")
        return

    with db() as con:
        con.execute(
            "INSERT OR IGNORE INTO staff(user_id, added_by) VALUES(?, ?)",
            (new_id, SUPERADMIN_ID)
        )

    await message.answer(f"Xodim qo‘shildi: {new_id}")


@dp.message(Command("admins"))
async def list_admins(message: Message):
    if not is_superadmin(message.from_user.id):
        await message.answer("Bu amal faqat superadmin uchun.")
        return

    with db() as con:
        rows = con.execute(
            "SELECT user_id FROM staff ORDER BY added_at"
        ).fetchall()

    result = "👥 XODIMLAR:\n"
    result += "\n".join(str(row[0]) for row in rows)
    await message.answer(result if rows else "Hozircha xodim yo‘q.")


@dp.message(Command("removeadmin"))
async def remove_admin(message: Message):
    if not is_superadmin(message.from_user.id):
        await message.answer("Bu amal faqat superadmin uchun.")
        return

    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Foydalanish: /removeadmin TELEGRAM_ID")
        return

    target_id = int(parts[1])
    with db() as con:
        con.execute(
            "DELETE FROM staff WHERE user_id=?",
            (target_id,)
        )

    await message.answer(f"Xodim o‘chirildi: {target_id}")


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
