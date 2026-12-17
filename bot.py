
import asyncio
import os
import sqlite3
import json

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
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
dp = Dispatcher(storage=MemoryStorage())


# DATABASE

def db():
    return sqlite3.connect(DB_PATH)


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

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

        con.execute("""
            CREATE TABLE IF NOT EXISTS apartments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                district TEXT,
                address TEXT,
                rooms INTEGER,
                area REAL,
                floor TEXT,
                price REAL,
                description TEXT,
                photos TEXT,
                status TEXT DEFAULT 'pending',
                creator_id INTEGER,
                reviewer_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def log_action(actor, action, target=None, details=""):
    with db() as con:
        con.execute("""
            INSERT INTO audit_log
            (actor_id, action, target_id, details)
            VALUES (?, ?, ?, ?)
        """, (actor, action, target, details))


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


# LANGUAGES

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


# FORM STATES

class ApartmentForm(StatesGroup):
    title = State()
    district = State()
    address = State()
    rooms = State()
    area = State()
    floor = State()
    price = State()
    description = State()
    photos = State()
    edit_price = State()
    reject_reason = State()


def photos_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="✅ Rasmlarni tugatish",
            callback_data="photos:done"
        )]
    ])


def review_keyboard(apartment_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="✅ Tasdiqlash",
                callback_data=f"review:approve:{apartment_id}"
            ),
            InlineKeyboardButton(
                text="❌ Rad etish",
                callback_data=f"review:reject:{apartment_id}"
            )
        ],
        [InlineKeyboardButton(
            text="💵 Narxni tahrirlash",
            callback_data=f"review:price:{apartment_id}"
        )]
    ])


def apartment_text(row):
    return (
        f"🏢 YANGI KVARTIRA #{row[0]}\n\n"
        f"📌 Nomi: {row[1]}\n"
        f"📍 Tuman: {row[2]}\n"
        f"🏠 Manzil: {row[3]}\n"
        f"🚪 Xonalar: {row[4]}\n"
        f"📐 Maydon: {row[5]} m²\n"
        f"🏙 Qavat: {row[6]}\n"
        f"💵 Kunlik narx: {row[7]} $\n\n"
        f"📝 Tavsif: {row[8]}\n\n"
        f"👤 Kiritgan xodim ID: {row[9]}\n"
        f"⏳ Holat: TASDIQLASH KUTILMOQDA"
    )


# START AND LANGUAGE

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


# APARTMENT FORM

@dp.message(Command("addapartment"))
async def add_apartment(message: Message, state: FSMContext):
    if not is_staff(message.from_user.id):
        await message.answer("Bu bo‘lim faqat ruxsatli xodimlar uchun.")
        return

    await state.clear()
    await state.set_state(ApartmentForm.title)
    await message.answer("1/8. Kvartira nomini kiriting:")


@dp.message(ApartmentForm.title)
async def form_title(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Matn yuboring.")
        return

    await state.update_data(title=message.text)
    await state.set_state(ApartmentForm.district)
    await message.answer("2/8. Qaysi tumanda joylashgan?")


@dp.message(ApartmentForm.district)
async def form_district(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Tuman nomini matn bilan kiriting.")
        return

    await state.update_data(district=message.text)
    await state.set_state(ApartmentForm.address)
    await message.answer("3/8. To‘liq manzil yoki majmua nomi:")


@dp.message(ApartmentForm.address)
async def form_address(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Manzilni matn bilan kiriting.")
        return

    await state.update_data(address=message.text)
    await state.set_state(ApartmentForm.rooms)
    await message.answer("4/8. Xonalar sonini kiriting:")


@dp.message(ApartmentForm.rooms)
async def form_rooms(message: Message, state: FSMContext):
    if not message.text or not message.text.isdigit():
        await message.answer("Xonalar sonini raqam bilan kiriting.")
        return

    rooms = int(message.text)
    if rooms < 1 or rooms > 30:
        await message.answer("Xonalar soni 1 dan 30 gacha bo‘lishi kerak.")
        return

    await state.update_data(rooms=rooms)
    await state.set_state(ApartmentForm.area)
    await message.answer("5/8. Maydoni necha m²?")


@dp.message(ApartmentForm.area)
async def form_area(message: Message, state: FSMContext):
    try:
        area = float(message.text.replace(",", "."))
        if area <= 0 or area > 10000:
            raise ValueError
    except (ValueError, AttributeError):
        await message.answer("Maydonni to‘g‘ri kiriting. Masalan: 75")
        return

    await state.update_data(area=area)
    await state.set_state(ApartmentForm.floor)
    await message.answer("6/8. Qavatini kiriting. Masalan: 5/16")


@dp.message(ApartmentForm.floor)
async def form_floor(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Qavatni matn bilan kiriting.")
        return

    await state.update_data(floor=message.text)
    await state.set_state(ApartmentForm.price)
    await message.answer("7/8. Kunlik narxini dollarda kiriting:")


@dp.message(ApartmentForm.price)
async def form_price(message: Message, state: FSMContext):
    try:
        price = float(message.text.replace(",", "."))
        if price <= 0:
            raise ValueError
    except (ValueError, AttributeError):
        await message.answer("Narxni to‘g‘ri kiriting. Masalan: 120")
        return

    await state.update_data(price=price)
    await state.set_state(ApartmentForm.description)
    await message.answer("8/8. Kvartira haqida qo‘shimcha tavsif yozing:")


@dp.message(ApartmentForm.description)
async def form_description(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Tavsifni matn bilan yuboring.")
        return

    await state.update_data(description=message.text, photos=[])
    await state.set_state(ApartmentForm.photos)

    await message.answer(
        "Endi kvartira rasmlarini yuboring.\n"
        "Bir nechta rasm yuborishingiz mumkin.\n"
        "Kamida bitta rasm yuboring, so‘ng tugmani bosing.",
        reply_markup=photos_keyboard()
    )


@dp.message(ApartmentForm.photos, F.photo)
async def form_photos(message: Message, state: FSMContext):
    data = await state.get_data()
    photos = data.get("photos", [])

    if len(photos) >= 10:
        await message.answer("Maksimal 10 ta rasm yuborish mumkin.")
        return

    photos.append(message.photo[-1].file_id)
    await state.update_data(photos=photos)

    await message.answer(f"✅ Rasm qabul qilindi. Jami: {len(photos)} ta.")


@dp.message(ApartmentForm.photos)
async def wrong_photo(message: Message):
    await message.answer(
        "Rasm yuboring yoki «Rasmlarni tugatish» tugmasini bosing."
    )


@dp.callback_query(F.data == "photos:done")
async def finish_photos(callback: CallbackQuery, state: FSMContext):
    if not is_staff(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q.", show_alert=True)
        return

    if await state.get_state() != ApartmentForm.photos.state:
        await callback.answer("Forma faol emas.", show_alert=True)
        return

    data = await state.get_data()
    photos = data.get("photos", [])

    if not photos:
        await callback.answer("Kamida bitta rasm yuboring.", show_alert=True)
        return

    # Avval superadminga yuboramiz, keyin bazaga saqlaymiz.
    with db() as con:
        cursor = con.execute("""
            INSERT INTO apartments
            (title, district, address, rooms, area, floor,
             price, description, photos, creator_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["title"], data["district"], data["address"],
            data["rooms"], data["area"], data["floor"],
            data["price"], data["description"],
            json.dumps(photos), callback.from_user.id
        ))

        apartment_id = cursor.lastrowid

    row = (
        apartment_id,
        data["title"],
        data["district"],
        data["address"],
        data["rooms"],
        data["area"],
        data["floor"],
        data["price"],
        data["description"],
        callback.from_user.id
    )

    try:
        await bot.send_message(
            SUPERADMIN_ID,
            apartment_text(row),
            reply_markup=review_keyboard(apartment_id)
        )

        for photo_id in photos:
            await bot.send_photo(SUPERADMIN_ID, photo_id)

    except Exception:
        await callback.message.answer(
            f"E’lon #{apartment_id} bazaga saqlandi, "
            "ammo sizga yuborilmadi. Superadmin botni /start orqali ishga tushirsin."
        )
        log_action(
            callback.from_user.id,
            "apartment_delivery_failed",
            apartment_id
        )
        await state.clear()
        await callback.answer()
        return

    log_action(
        callback.from_user.id,
        "apartment_submitted",
        apartment_id,
        f"Narx: {data['price']}"
    )

    await callback.message.answer(
        f"✅ E’lon #{apartment_id} sizga tekshirish uchun yuborildi.\n"
        "Tasdiqlashni kuting."
    )

    await state.clear()
    await callback.answer("E’lon yuborildi!")


# SUPERADMIN REVIEW

@dp.callback_query(F.data.startswith("review:"))
async def review_apartment(callback: CallbackQuery, state: FSMContext):
    if not is_superadmin(callback.from_user.id):
        await callback.answer("Faqat superadmin uchun.", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1]
    apartment_id = int(parts[2])

    with db() as con:
        row = con.execute(
            "SELECT status, price FROM apartments WHERE id=?",
            (apartment_id,)
        ).fetchone()

    if not row:
        await callback.answer("E’lon topilmadi.", show_alert=True)
        return

    if row[0] != "pending":
        await callback.answer("Bu e’lon avval ko‘rib chiqilgan.", show_alert=True)
        return

    if action == "approve":
        with db() as con:
            con.execute("""
                UPDATE apartments
                SET status='approved', reviewer_id=?
                WHERE id=? AND status='pending'
            """, (SUPERADMIN_ID, apartment_id))

        log_action(SUPERADMIN_ID, "apartment_approved", apartment_id)

        await callback.message.reply(
            f"✅ E’lon #{apartment_id} tasdiqlandi va qidiruvga chiqarildi."
        )
        await callback.answer("Tasdiqlandi!")

    elif action == "reject":
        await state.clear()
        await state.update_data(apartment_id=apartment_id)
        await state.set_state(ApartmentForm.reject_reason)

        await callback.message.answer(
            f"#{apartment_id} e’lonni rad etish sababini yozing:"
        )
        await callback.answer()

    elif action == "price":
        await state.clear()
        await state.update_data(apartment_id=apartment_id)
        await state.set_state(ApartmentForm.edit_price)

        await callback.message.answer(
            f"#{apartment_id} e’lon uchun yangi narxni dollarda kiriting:"
        )
        await callback.answer()


@dp.message(ApartmentForm.reject_reason)
async def reject_reason(message: Message, state: FSMContext):
    if not is_superadmin(message.from_user.id):
        await state.clear()
        return

    if not message.text:
        await message.answer("Rad etish sababini matn bilan yozing.")
        return

    data = await state.get_data()
    apartment_id = data["apartment_id"]

    with db() as con:
        cursor = con.execute("""
            UPDATE apartments
            SET status='rejected', reviewer_id=?
            WHERE id=? AND status='pending'
        """, (SUPERADMIN_ID, apartment_id))

    if cursor.rowcount == 0:
        await message.answer("E’lon topilmadi yoki avval ko‘rib chiqilgan.")
        await state.clear()
        return

    log_action(
        SUPERADMIN_ID,
        "apartment_rejected",
        apartment_id,
        message.text
    )

    await message.answer(
        f"❌ E’lon #{apartment_id} rad etildi.\nSabab: {message.text}"
    )
    await state.clear()


@dp.message(ApartmentForm.edit_price)
async def edit_apartment_price(message: Message, state: FSMContext):
    if not is_superadmin(message.from_user.id):
        await state.clear()
        return

    try:
        new_price = float(message.text.replace(",", "."))
        if new_price <= 0:
            raise ValueError
    except (ValueError, AttributeError):
        await message.answer("Narxni to‘g‘ri kiriting. Masalan: 150")
        return

    data = await state.get_data()
    apartment_id = data["apartment_id"]

    with db() as con:
        row = con.execute(
            "SELECT price, status FROM apartments WHERE id=?",
            (apartment_id,)
        ).fetchone()

        if not row or row[1] != "pending":
            await message.answer("E’lon topilmadi yoki ko‘rib chiqilgan.")
            await state.clear()
            return

        old_price = row[0]
        con.execute(
            "UPDATE apartments SET price=? WHERE id=?",
            (new_price, apartment_id)
        )

    log_action(
        SUPERADMIN_ID,
        "apartment_price_changed",
        apartment_id,
        f"Eski narx: {old_price}; yangi narx: {new_price}"
    )

    await message.answer(
        f"✅ Narx yangilandi: {old_price}$ → {new_price}$.\n"
        "E’lon xabaridagi tasdiqlash tugmasidan foydalanishingiz mumkin."
    )
    await state.clear()


# PUBLIC APARTMENT SEARCH

@dp.callback_query(F.data == "menu:apartments")
async def public_apartments(callback: CallbackQuery):
    with db() as con:
        rows = con.execute("""
            SELECT id, title, district, address, rooms, area,
                   floor, price, description, photos
            FROM apartments
            WHERE status='approved'
            ORDER BY id DESC
            LIMIT 20
        """).fetchall()

    if not rows:
        await callback.answer(
            "Hozircha tasdiqlangan kvartiralar yo‘q.",
            show_alert=True
        )
        return

    await callback.answer()
    await callback.message.answer("🏢 TASDIQLANGAN KVARTIRALAR:")

    for row in rows:
        caption = (
            f"🏢 {row[1]}\n"
            f"📍 {row[2]} — {row[3]}\n"
            f"🚪 Xonalar: {row[4]}\n"
            f"📐 Maydon: {row[5]} m²\n"
            f"🏙 Qavat: {row[6]}\n"
            f"💵 Kunlik narx: {row[7]} $\n\n"
            f"📝 {row[8]}\n"
            f"🆔 E’lon: #{row[0]}"
        )

        photos = json.loads(row[9] or "[]")

        if photos:
            await callback.message.answer_photo(
                photos[0],
                caption=caption[:1024]
            )
            if len(caption) > 1024:
                await callback.message.answer(caption[1024:])
        else:
            await callback.message.answer(caption)


@dp.callback_query(F.data.startswith("menu:"))
async def other_menu_handler(callback: CallbackQuery):
    lang = get_language(callback.from_user.id)
    await callback.answer(TEXTS[lang]["soon"], show_alert=True)


# ADMIN PANEL

@dp.message(Command("admin"))
async def admin_panel(message: Message):
    uid = message.from_user.id

    if is_superadmin(uid):
        await message.answer(
            "👑 SUPERADMIN PANEL\n\n"
            "/addadmin ID — xodim qo‘shish\n"
            "/admins — xodimlar ro‘yxati\n"
            "/removeadmin ID — xodimni o‘chirish\n"
            "/logs — boshqaruv tarixi\n"
            "/pending — tasdiqlanmagan e’lonlar"
        )
        return

    if is_staff(uid):
        log_action(uid, "staff_opened_panel")
        await message.answer(
            "👤 XODIM PANELI\n\n"
            "/addapartment — yangi kvartira qo‘shish\n"
            "/setprice ID NARX — tasdiqlangan e’lon narxini o‘zgartirish"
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

    log_action(SUPERADMIN_ID, "staff_added", new_id)
    await message.answer(f"✅ Xodim qo‘shildi: {new_id}")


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
        await message.answer("Superadminni o‘chirib bo‘lmaydi.")
        return

    with db() as con:
        cursor = con.execute(
            "DELETE FROM staff WHERE user_id=?",
            (target_id,)
        )

    if cursor.rowcount == 0:
        await message.answer("Bunday xodim topilmadi.")
        return

    log_action(SUPERADMIN_ID, "staff_removed", target_id)
    await message.answer(f"✅ Xodim o‘chirildi: {target_id}")


@dp.message(Command("setprice"))
async def staff_set_price(message: Message):
    if not is_staff(message.from_user.id):
        await message.answer("Sizda ruxsat yo‘q.")
        return

    parts = (message.text or "").split()

    if len(parts) != 3:
        await message.answer("Foydalanish: /setprice ID NARX")
        return

    try:
        apartment_id = int(parts[1])
        new_price = float(parts[2].replace(",", "."))
        if new_price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("ID va narxni to‘g‘ri kiriting.")
        return

    with db() as con:
        row = con.execute(
            "SELECT price, status FROM apartments WHERE id=?",
            (apartment_id,)
        ).fetchone()

        if not row or row[1] != "approved":
            await message.answer("Tasdiqlangan e’lon topilmadi.")
            return

        old_price = row[0]

        con.execute(
            "UPDATE apartments SET price=? WHERE id=?",
            (new_price, apartment_id)
        )

    log_action(
        message.from_user.id,
        "apartment_price_changed",
        apartment_id,
        f"Eski narx: {old_price}; yangi narx: {new_price}"
    )

    await message.answer(
        f"✅ Narx o‘zgartirildi: {old_price}$ → {new_price}$"
    )


@dp.message(Command("pending"))
async def pending_apartments(message: Message):
    if not is_superadmin(message.from_user.id):
        await message.answer("Bu amal faqat superadmin uchun.")
        return

    with db() as con:
        rows = con.execute("""
            SELECT id, title, price, creator_id, created_at
            FROM apartments
            WHERE status='pending'
            ORDER BY id DESC
        """).fetchall()

    if not rows:
        await message.answer("Tasdiqlash kutilayotgan e’lonlar yo‘q.")
        return

    result = "⏳ TASDIQLASH KUTILAYOTGAN E’LONLAR:\n\n"

    for row in rows:
        result += (
            f"#{row[0]} — {row[1]}\n"
            f"Narx: {row[2]} $\n"
            f"Xodim ID: {row[3]}\n"
            f"Sana: {row[4]}\n\n"
        )

    await message.answer(result)


@dp.message(Command("logs"))
async def show_logs(message: Message):
    if not is_superadmin(message.from_user.id):
        await message.answer("Bu amal faqat superadmin uchun.")
        return

    with db() as con:
        rows = con.execute("""
            SELECT actor_id, action, target_id, details, created_at
            FROM audit_log
            ORDER BY id DESC
            LIMIT 15
        """).fetchall()

    if not rows:
        await message.answer("Hozircha tarix bo‘sh.")
        return

    result = "📋 OXIRGI BOSHQARUV AMALLARI:\n\n"

    for actor, action, target, details, created in rows:
        result += (
            f"Amal: {action}\n"
            f"Bajargan ID: {actor}\n"
            f"Nishon ID: {target or '-'}\n"
            f"Tafsilot: {details or '-'}\n"
            f"Sana: {created}\n\n"
        )

    await message.answer(result)


# RUN

async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
