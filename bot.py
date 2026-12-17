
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
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id INTEGER,
                action TEXT,
                target_id INTEGER,
                details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def log_action(actor, action, target=None, details=""):
    with db() as con:
        con.execute("""
            INSERT INTO audit_log(actor_id, action, target_id, details)
            VALUES (?, ?, ?, ?)
        """, (actor, action, target, details))


def is_superadmin(user_id):
    return user_id == SUPERADMIN_ID


def is_staff(user_id):
    if is_superadmin(user_id):
        return True
    with db() as con:
        result = con.execute(
            "SELECT 1 FROM staff WHERE user_id=?",
            (user_id,)
        ).fetchone()
    return result is not None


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
            VALUES (?, ?)
            ON CONFLICT(user_id)
            DO UPDATE SET language=excluded.language
        """, (user_id, lang))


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
        [InlineKeyboardButton(text="🇺🇿 O‘zbekcha", callback_data="lang:uz")],
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")]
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
        [InlineKeyboardButton(text=t["language"], callback_data="change_language")]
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
        await callback.answer("Til topilmadi.")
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

    if is_superadmin(uid):
        await message.answer(
            "👑 SUPERADMIN PANEL\n\n"
            "/addadmin ID — xodim qo‘shish\n"
            "/admins — xodimlar ro‘yxati\n"
            "/removeadmin ID — xodimni o‘chirish\n"
            "/logs — boshqaruv tarixi"
        )
        return

    if is_staff(uid):
        log_action(uid, "staff_opened_panel")
        await message.answer(
            "👤 XODIM PANELI\n\n"
            "Sizga ruxsat berilgan bo‘limlar:\n"
            "🏢 Kvartiralar bilan ishlash\n"
            "📅 Bronlar bilan ishlash\n"
            "👥 Mijozlar bilan ishlash\n\n"
            "Bu bo‘limlar keyingi bosqichda ulanadi.\n"
            "Hozircha hujjatlarni ko‘rish va boshqarish ochilmagan."
        )
        return

    await message.answer("Sizda administrator huquqi yo‘q.")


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
        exists = con.execute(
            "SELECT 1 FROM staff WHERE user_id=?",
            (new_id,)
        ).fetchone()

        if exists:
            await message.answer("Bu xodim allaqachon ro‘yxatda.")
            return

        con.execute(
            "INSERT INTO staff(user_id, added_by) VALUES (?, ?)",
            (new_id, SUPERADMIN_ID)
        )

    log_action(
        SUPERADMIN_ID, "staff_added", new_id,
        "Superadmin xodim qo‘shdi"
    )
    await message.answer(f"✅ Xodim qo‘shildi.\nTelegram ID: {new_id}")


@dp.message(Command("admins"))
async def list_admins(message: Message):
    if not is_superadmin(message.from_user.id):
        await message.answer("Bu amal faqat superadmin uchun.")
        return

    with db() as con:
        rows = con.execute(
            "SELECT user_id, added_at FROM staff ORDER BY added_at"
        ).fetchall()

    if not rows:
        await message.answer("Hozircha xodimlar yo‘q.")
        return

    result = "👥 XODIMLAR RO‘YXATI:\n\n"
    for user_id, added_at in rows:
        result += f"ID: {user_id}\nQo‘shilgan: {added_at}\n\n"

    await message.answer(result)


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

    if target_id == SUPERADMIN_ID:
        await message.answer("Superadminni bu buyruq bilan o‘chirib bo‘lmaydi.")
        return

    with db() as con:
        cursor = con.execute(
            "DELETE FROM staff WHERE user_id=?",
            (target_id,)
        )

    if cursor.rowcount == 0:
        await message.answer("Bunday xodim topilmadi.")
        return

    log_action(
        SUPERADMIN_ID, "staff_removed", target_id,
        "Superadmin xodimni o‘chirdi"
    )
    await message.answer(f"✅ Xodim o‘chirildi: {target_id}")


@dp.message(Command("logs"))
async def show_logs(message: Message):
    if not is_superadmin(message.from_user.id):
        await message.answer("Bu amal faqat superadmin uchun.")
        return

    with db() as con:
        rows = con.execute("""
            SELECT actor_id, action, target_id, created_at
            FROM audit_log
            ORDER BY id DESC
            LIMIT 15
        """).fetchall()

    if not rows:
        await message.answer("Hozircha tarix bo‘sh.")
        return

    result = "📋 OXIRGI BOSHQARUV AMALLARI:\n\n"
    for actor, action, target, created in rows:
        result += (
            f"Amal: {action}\n"
            f"Bajargan ID: {actor}\n"
            f"Nishon ID: {target or '-'}\n"
            f"Sana: {created}\n\n"
        )

    await message.answer(result)


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
