import asyncio
import json
import os
import re
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)

TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or os.getenv("TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN topilmadi. Hosting Secrets bo'limida tokenni tekshiring.")
SUPERADMIN_ID = 5676262317
DB_PATH = "/data/staylux.db" if os.path.isdir("/data") else "staylux.db"

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

class Registration(StatesGroup):
    full_name = State()
    phone = State()
    purpose = State()

class ApartmentForm(StatesGroup):
    title = State()
    property_type = State()
    region = State()
    district = State()
    place = State()
    address = State()
    rooms = State()
    area = State()
    floor = State()
    price = State()
    description = State()
    photos = State()

class LocationForm(StatesGroup):
    kind = State()
    parent = State()
    name = State()


def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def columns(c, table):
    return {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}


def add_column(c, table, name, definition):
    if name not in columns(c, table):
        c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


def init_db():
    c = conn()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        language TEXT DEFAULT 'uz',
        full_name TEXT DEFAULT '', phone TEXT DEFAULT '',
        role TEXT DEFAULT 'client', status TEXT DEFAULT 'active',
        created_at TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS staff (
        user_id INTEGER PRIMARY KEY,
        added_at TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, action TEXT, details TEXT, created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS apartments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT DEFAULT '', district TEXT DEFAULT '', address TEXT DEFAULT '',
        rooms TEXT DEFAULT '', area TEXT DEFAULT '', floor TEXT DEFAULT '',
        price TEXT DEFAULT '', description TEXT DEFAULT '', photos TEXT DEFAULT '[]',
        status TEXT DEFAULT 'pending', creator_id INTEGER, reviewer_id INTEGER,
        created_at TEXT DEFAULT '', phone_number TEXT DEFAULT '',
        property_type TEXT DEFAULT 'apartment', region_id INTEGER,
        district_id INTEGER, place_id INTEGER
    );
    CREATE TABLE IF NOT EXISTS partner_requests (
        user_id INTEGER PRIMARY KEY, full_name TEXT, phone TEXT,
        status TEXT DEFAULT 'pending', created_at TEXT
    );
    CREATE TABLE IF NOT EXISTS location_nodes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL, name TEXT NOT NULL, parent_id INTEGER,
        active INTEGER DEFAULT 1, created_at TEXT DEFAULT ''
    );
    """)
    # Safe migrations for databases created by earlier bot versions.
    add_column(c, "staff", "added_at", "TEXT DEFAULT ''")
    for name, definition in {
        "language": "TEXT DEFAULT 'uz'", "full_name": "TEXT DEFAULT ''",
        "phone": "TEXT DEFAULT ''", "role": "TEXT DEFAULT 'client'",
        "status": "TEXT DEFAULT 'active'", "created_at": "TEXT DEFAULT ''"
    }.items():
        add_column(c, "users", name, definition)
    for name, definition in {
        "title": "TEXT DEFAULT ''", "district": "TEXT DEFAULT ''", "address": "TEXT DEFAULT ''",
        "rooms": "TEXT DEFAULT ''", "area": "TEXT DEFAULT ''", "floor": "TEXT DEFAULT ''",
        "price": "TEXT DEFAULT ''", "description": "TEXT DEFAULT ''", "photos": "TEXT DEFAULT '[]'",
        "status": "TEXT DEFAULT 'pending'", "creator_id": "INTEGER", "reviewer_id": "INTEGER",
        "created_at": "TEXT DEFAULT ''", "phone_number": "TEXT DEFAULT ''",
        "property_type": "TEXT DEFAULT 'apartment'", "region_id": "INTEGER",
        "district_id": "INTEGER", "place_id": "INTEGER"
    }.items():
        add_column(c, "apartments", name, definition)
    c.commit()
    c.close()


def log(user_id, action, details=""):
    c = conn()
    c.execute("INSERT INTO audit_log(user_id,action,details,created_at) VALUES(?,?,?,?)",
              (user_id, action, details, now()))
    c.commit(); c.close()


def is_super(uid):
    return uid == SUPERADMIN_ID


def is_staff(uid):
    if is_super(uid): return True
    c = conn(); row = c.execute("SELECT 1 FROM staff WHERE user_id=?", (uid,)).fetchone(); c.close()
    return bool(row)


def user_row(uid):
    c = conn(); r = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone(); c.close()
    return r


def approved_partner(uid):
    c = conn(); r = c.execute("SELECT status FROM partner_requests WHERE user_id=?", (uid,)).fetchone(); c.close()
    return bool(r and r["status"] == "approved")


def can_add(uid):
    return is_staff(uid) or approved_partner(uid)


def main_menu(uid):
    rows = [[KeyboardButton(text="🔎 Kvartira qidirish"), KeyboardButton(text="📋 Barcha e’lonlar")]]
    if can_add(uid): rows.append([KeyboardButton(text="➕ E’lon joylash")])
    if is_super(uid): rows.append([KeyboardButton(text="👑 Superadmin panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def inline(rows):
    return InlineKeyboardMarkup(inline_keyboard=rows)


def locs(kind, parent=None):
    c = conn()
    if parent is None:
        rs = c.execute("SELECT * FROM location_nodes WHERE kind=? AND active=1 ORDER BY name", (kind,)).fetchall()
    else:
        rs = c.execute("SELECT * FROM location_nodes WHERE kind=? AND parent_id=? AND active=1 ORDER BY name", (kind, parent)).fetchall()
    c.close(); return rs


def loc_name(lid):
    if not lid: return "Ko‘rsatilmagan"
    c = conn(); r = c.execute("SELECT name FROM location_nodes WHERE id=?", (lid,)).fetchone(); c.close()
    return r["name"] if r else "Ko‘rsatilmagan"


def loc_keyboard(items, prefix, extra=None):
    rows = [[InlineKeyboardButton(text=x["name"], callback_data=f"{prefix}:{x['id']}")] for x in items]
    if extra: rows.append([InlineKeyboardButton(text=extra[0], callback_data=extra[1])])
    return inline(rows)


@dp.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    u = user_row(m.from_user.id)
    if not u or not u["full_name"] or not u["phone"]:
        await m.answer("STAYLUX INTEL platformasiga xush kelibsiz!\nRo‘yxatdan o‘tish uchun ism-familiyangizni kiriting:")
        await state.set_state(Registration.full_name)
        return
    if u["status"] == "blocked":
        await m.answer("Hisobingiz vaqtincha cheklangan. Administrator bilan bog‘laning."); return
    await m.answer("Asosiy menyu:", reply_markup=main_menu(m.from_user.id))


@dp.message(Registration.full_name)
async def reg_name(m: Message, state: FSMContext):
    name = (m.text or "").strip()
    if len(name) < 3:
        await m.answer("Iltimos, ism-familiyangizni to‘liq kiriting."); return
    await state.update_data(full_name=name)
    kb = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]], resize_keyboard=True, one_time_keyboard=True)
    await m.answer("Telefon raqamingizni yuboring. Iltimos, Telegram profilingizdagi o‘z raqamingizni ulashing:", reply_markup=kb)
    await state.set_state(Registration.phone)


@dp.message(Registration.phone)
async def reg_phone(m: Message, state: FSMContext):
    if not m.contact or m.contact.user_id != m.from_user.id:
        await m.answer("Iltimos, pastdagi tugma orqali o‘zingizning telefon raqamingizni yuboring."); return
    data = await state.get_data(); purpose_kb = inline([
        [InlineKeyboardButton(text="🏠 Mijozman — kvartira qidiraman", callback_data="purpose:client")],
        [InlineKeyboardButton(text="🤝 Hamkorman — e’lon joylayman", callback_data="purpose:partner")]
    ])
    await state.update_data(phone=m.contact.phone_number)
    await m.answer("Platformadan qanday foydalanmoqchisiz?", reply_markup=purpose_kb)
    await state.set_state(Registration.purpose)


@dp.callback_query(F.data.startswith("purpose:"))
async def reg_purpose(q: CallbackQuery, state: FSMContext):
    purpose = q.data.split(":")[1]; data = await state.get_data()
    c = conn()
    c.execute("INSERT INTO users(user_id,full_name,phone,role,status,created_at) VALUES(?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name,phone=excluded.phone,role=excluded.role,status='active'",
              (q.from_user.id, data["full_name"], data["phone"], purpose, "active", now()))
    if purpose == "partner":
        c.execute("INSERT INTO partner_requests(user_id,full_name,phone,status,created_at) VALUES(?,?,?,'pending',?) ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name,phone=excluded.phone,status='pending',created_at=excluded.created_at",
                  (q.from_user.id, data["full_name"], data["phone"], now()))
    c.commit(); c.close(); log(q.from_user.id, "registration", purpose)
    await state.clear(); await q.message.delete()
    if purpose == "client":
        await q.message.answer("Ro‘yxatdan o‘tish yakunlandi. Endi e’lonlarni ko‘rishingiz mumkin.", reply_markup=main_menu(q.from_user.id))
    else:
        await q.message.answer("Hamkorlik arizangiz superadminga yuborildi. Tasdiqlangach e’lon joylay olasiz.", reply_markup=main_menu(q.from_user.id))
        try:
            await bot.send_message(SUPERADMIN_ID, f"🤝 Yangi hamkor arizasi\nIsm: {data['full_name']}\nTelefon: {data['phone']}\nID: {q.from_user.id}", reply_markup=inline([[InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"partner:approve:{q.from_user.id}"), InlineKeyboardButton(text="❌ Rad etish", callback_data=f"partner:reject:{q.from_user.id}")]]))
        except Exception: pass
    await q.answer()


@dp.callback_query(F.data.startswith("partner:"))
async def partner_decision(q: CallbackQuery):
    if not is_super(q.from_user.id): await q.answer("Ruxsat yo‘q", show_alert=True); return
    _, action, uid_s = q.data.split(":"); uid = int(uid_s)
    status = "approved" if action == "approve" else "rejected"
    c = conn(); c.execute("UPDATE partner_requests SET status=? WHERE user_id=?", (status, uid)); c.commit(); c.close()
    log(q.from_user.id, "partner_" + status, str(uid))
    await q.message.edit_text(q.message.text + f"\n\nNatija: {status}")
    try: await bot.send_message(uid, "Hamkorlik arizangiz tasdiqlandi. Endi e’lon joylashingiz mumkin." if status == "approved" else "Hamkorlik arizangiz rad etildi.", reply_markup=main_menu(uid))
    except Exception: pass
    await q.answer("Bajarildi")


@dp.message(F.text == "👑 Superadmin panel")
async def super_panel(m: Message):
    if not is_super(m.from_user.id): return
    await m.answer("👑 SUPERADMIN PANEL\n\n/partners — hamkor arizalari\n/locations — hududlar ro‘yxati\n/addregion Nomi — hudud qo‘shish\n/adddistrict ID Nomi — tumanni hududga qo‘shish\n/addcomplex ID Nomi — JKni tumanga qo‘shish\n/adddacha ID Nomi — dacha joyini hududga qo‘shish\n/deletelocation ID — joyni o‘chirish\n/pending — tasdiq kutayotgan e’lonlar\n/addadmin ID — xodim qo‘shish\n/admins — xodimlar\n/removeadmin ID — xodimni o‘chirish\n/logs — tarix\n/setphone E’LON_ID RAQAM")


@dp.message(Command("partners"))
async def partners_cmd(m: Message):
    if not is_super(m.from_user.id): return
    c=conn(); rows=c.execute("SELECT * FROM partner_requests WHERE status='pending' ORDER BY created_at").fetchall(); c.close()
    if not rows: await m.answer("Kutilayotgan hamkor arizalari yo‘q."); return
    for r in rows:
        await m.answer(f"Hamkor: {r['full_name']}\nTel: {r['phone']}\nID: {r['user_id']}", reply_markup=inline([[InlineKeyboardButton(text="Tasdiqlash",callback_data=f"partner:approve:{r['user_id']}"),InlineKeyboardButton(text="Rad etish",callback_data=f"partner:reject:{r['user_id']}")]]))


@dp.message(Command("addregion"))
async def add_region(m: Message):
    if not is_super(m.from_user.id): return
    name=m.text.partition(" ")[2].strip()
    if not name: await m.answer("Foydalanish: /addregion Toshkent shahri"); return
    c=conn(); cur=c.execute("INSERT INTO location_nodes(kind,name,created_at) VALUES('region',?,?)",(name,now())); c.commit(); lid=cur.lastrowid; c.close()
    log(m.from_user.id,"add_region",f"{lid}:{name}"); await m.answer(f"Hudud qo‘shildi. ID: {lid} — {name}")


async def add_child_cmd(m: Message, kind: str, usage: str, parent_kind: str):
    if not is_super(m.from_user.id): return
    parts=(m.text or "").split(maxsplit=2)
    if len(parts)<3 or not parts[1].isdigit(): await m.answer(f"Foydalanish: {usage}"); return
    pid=int(parts[1]); name=parts[2].strip(); c=conn()
    parent=c.execute("SELECT id FROM location_nodes WHERE id=? AND kind=? AND active=1",(pid,parent_kind)).fetchone()
    if not parent: c.close(); await m.answer(f"{parent_kind} ID topilmadi. /locations orqali IDni tekshiring."); return
    cur=c.execute("INSERT INTO location_nodes(kind,name,parent_id,created_at) VALUES(?,?,?,?)",(kind,name,pid,now())); c.commit(); lid=cur.lastrowid; c.close()
    log(m.from_user.id,"add_location",f"{kind}:{lid}:{name}"); await m.answer(f"Qo‘shildi. ID: {lid} — {name}")


@dp.message(Command("adddistrict"))
async def add_district(m: Message): await add_child_cmd(m,"district","/adddistrict HUDUD_ID Tuman nomi","region")
@dp.message(Command("addcomplex"))
async def add_complex(m: Message): await add_child_cmd(m,"complex","/addcomplex TUMAN_ID JK nomi","district")
@dp.message(Command("adddacha"))
async def add_dacha(m: Message): await add_child_cmd(m,"dacha","/adddacha HUDUD_ID Dacha joyi","region")


@dp.message(Command("locations"))
async def locations_cmd(m: Message):
    if not is_super(m.from_user.id): return
    c=conn(); rows=c.execute("SELECT * FROM location_nodes WHERE active=1 ORDER BY kind,parent_id,name").fetchall(); c.close()
    if not rows: await m.answer("Hududlar ro‘yxati bo‘sh. Avval /addregion bilan hudud qo‘shing."); return
    lines=[]
    for r in rows: lines.append(f"ID {r['id']} | {r['kind']} | {r['name']} | parent: {r['parent_id'] or '-'}")
    await m.answer("\n".join(lines))


@dp.message(Command("deletelocation"))
async def delete_location(m: Message):
    if not is_super(m.from_user.id): return
    p=(m.text or "").split(maxsplit=1)
    if len(p)<2 or not p[1].isdigit(): await m.answer("Foydalanish: /deletelocation ID"); return
    lid=int(p[1]); c=conn(); c.execute("UPDATE location_nodes SET active=0 WHERE id=?",(lid,)); c.commit(); changed=c.total_changes; c.close()
    if changed: log(m.from_user.id,"delete_location",str(lid)); await m.answer("Joy o‘chirildi (arxivlandi).")
    else: await m.answer("Bunday ID topilmadi.")


@dp.message(F.text == "➕ E’lon joylash")
async def add_start(m: Message, state: FSMContext):
    if not can_add(m.from_user.id): await m.answer("E’lon joylash faqat tasdiqlangan hamkorlar va xodimlar uchun."); return
    await state.clear(); await m.answer("E’lon sarlavhasini kiriting:"); await state.set_state(ApartmentForm.title)

@dp.message(ApartmentForm.title)
async def form_title(m: Message,state:FSMContext):
    await state.update_data(title=(m.text or "")[:150]);
    await m.answer("Obyekt turini tanlang:",reply_markup=inline([[InlineKeyboardButton(text="🏢 Kvartira",callback_data="ptype:apartment")],[InlineKeyboardButton(text="🏡 Dacha",callback_data="ptype:dacha")]])); await state.set_state(ApartmentForm.property_type)

@dp.callback_query(F.data.startswith("ptype:"))
async def form_type(q:CallbackQuery,state:FSMContext):
    typ=q.data.split(":")[1]; await state.update_data(property_type=typ)
    regions=locs("region")
    if not regions: await q.message.answer("Hududlar hali kiritilmagan. Superadmin /addregion orqali qo‘shishi kerak."); await q.answer(); return
    await q.message.answer("Hududni tanlang:",reply_markup=loc_keyboard(regions,"formregion")); await state.set_state(ApartmentForm.region); await q.answer()

@dp.callback_query(F.data.startswith("formregion:"))
async def form_region(q:CallbackQuery,state:FSMContext):
    rid=int(q.data.split(":")[1]); await state.update_data(region_id=rid,region_name=loc_name(rid))
    typ=(await state.get_data()).get("property_type")
    if typ=="dacha":
        items=locs("dacha",rid); prefix="formplace"
        if not items: await q.message.answer("Bu hududda dacha joylari kiritilmagan. Superadmin /adddacha orqali qo‘shsin."); await q.answer(); return
        await q.message.answer("Dacha joylashuvini tanlang:",reply_markup=loc_keyboard(items,prefix)); await state.set_state(ApartmentForm.place)
    else:
        items=locs("district",rid)
        if not items: await q.message.answer("Bu hududda tumanlar kiritilmagan. Superadmin /adddistrict orqali qo‘shsin."); await q.answer(); return
        await q.message.answer("Tumanni tanlang:",reply_markup=loc_keyboard(items,"formdistrict")); await state.set_state(ApartmentForm.district)
    await q.answer()

@dp.callback_query(F.data.startswith("formdistrict:"))
async def form_district(q:CallbackQuery,state:FSMContext):
    did=int(q.data.split(":")[1]); await state.update_data(district_id=did,district_name=loc_name(did))
    items=locs("complex",did)
    rows=[]
    for x in items: rows.append([InlineKeyboardButton(text=x["name"],callback_data=f"formplace:{x['id']}")])
    rows.append([InlineKeyboardButton(text="JK ro‘yxatda yo‘q / mustaqil uy",callback_data="formplace:0")])
    await q.message.answer("Turar joy majmuasini (JK) tanlang:",reply_markup=inline(rows)); await state.set_state(ApartmentForm.place); await q.answer()

@dp.callback_query(F.data.startswith("formplace:"))
async def form_place(q:CallbackQuery,state:FSMContext):
    pid=int(q.data.split(":")[1]); await state.update_data(place_id=pid or None,place_name=loc_name(pid) if pid else "Mustaqil uy / JK yo‘q")
    await q.message.answer("To‘liq manzilni kiriting:"); await state.set_state(ApartmentForm.address); await q.answer()

@dp.message(ApartmentForm.address)
async def form_address(m:Message,state:FSMContext):
    await state.update_data(address=(m.text or "")[:300]); await m.answer("Xonalar soni (masalan: 1, 2, 3, 4 yoki 5+). Dacha uchun - kiriting:"); await state.set_state(ApartmentForm.rooms)
@dp.message(ApartmentForm.rooms)
async def form_rooms(m:Message,state:FSMContext):
    await state.update_data(rooms=(m.text or "-")[:20]); await m.answer("Maydoni (m²). Noma’lum bo‘lsa - kiriting:"); await state.set_state(ApartmentForm.area)
@dp.message(ApartmentForm.area)
async def form_area(m:Message,state:FSMContext):
    await state.update_data(area=(m.text or "-")[:30]); await m.answer("Qavati. Dacha uchun - kiriting:"); await state.set_state(ApartmentForm.floor)
@dp.message(ApartmentForm.floor)
async def form_floor(m:Message,state:FSMContext):
    await state.update_data(floor=(m.text or "-")[:30]); await m.answer("Kunlik narxini USDda kiriting (faqat raqam):"); await state.set_state(ApartmentForm.price)
@dp.message(ApartmentForm.price)
async def form_price(m:Message,state:FSMContext):
    val=(m.text or "").replace(",",".").strip()
    if not re.fullmatch(r"\d+(\.\d{1,2})?",val): await m.answer("Narxni faqat raqamda kiriting. Masalan: 120"); return
    await state.update_data(price=val); await m.answer("Qisqa tavsif kiriting:"); await state.set_state(ApartmentForm.description)
@dp.message(ApartmentForm.description)
async def form_desc(m:Message,state:FSMContext):
    await state.update_data(description=(m.text or "")[:1500],photos=[]); await m.answer("Rasmlarni yuboring (10 tagacha). Tugatish uchun /done yuboring. Kamida bitta rasm tavsiya qilinadi."); await state.set_state(ApartmentForm.photos)
@dp.message(ApartmentForm.photos, F.photo)
async def form_photo(m:Message,state:FSMContext):
    data=await state.get_data(); photos=data.get("photos",[])
    if len(photos)>=10: await m.answer("10 ta rasm limiti to‘ldi. /done yuboring."); return
    photos.append(m.photo[-1].file_id); await state.update_data(photos=photos); await m.answer(f"Rasm saqlandi: {len(photos)}/10. Yana rasm yuboring yoki /done bosing.")
@dp.message(ApartmentForm.photos, Command("done"))
async def form_done(m:Message,state:FSMContext):
    data=await state.get_data(); u=user_row(m.from_user.id)
    if not u: await m.answer("Ro‘yxatdan o‘tish topilmadi. /start bosing."); await state.clear(); return
    c=conn(); cur=c.execute("""INSERT INTO apartments(title,district,address,rooms,area,floor,price,description,photos,status,creator_id,created_at,phone_number,property_type,region_id,district_id,place_id)
        VALUES(?,?,?,?,?,?,?,?,?,'pending',?,?,?,?,?,?,?)""",
        (data["title"],data.get("district_name",data.get("place_name","")),data["address"],data["rooms"],data["area"],data["floor"],data["price"],data["description"],json.dumps(data.get("photos",[])),m.from_user.id,now(),u["phone"],data["property_type"],data["region_id"],data.get("district_id"),data.get("place_id")))
    aid=cur.lastrowid; c.commit(); c.close(); log(m.from_user.id,"listing_submitted",str(aid)); await state.clear()
    summary=f"🆕 YANGI E’LON #{aid}\n{data['title']}\nTuri: {data['property_type']}\nHudud: {data['region_name']}\nTuman: {data.get('district_name','-')}\nJoy: {data.get('place_name','-')}\nManzil: {data['address']}\nXona: {data['rooms']} | Maydon: {data['area']} | Qavat: {data['floor']}\nNarx: ${data['price']}\nTavsif: {data['description']}\nE’lon beruvchi: {u['full_name']}\nTelefon: {u['phone']}\nTelegram ID: {m.from_user.id}"
    kb=inline([[InlineKeyboardButton(text="✅ Tasdiqlash",callback_data=f"listing:approve:{aid}"),InlineKeyboardButton(text="❌ Rad etish",callback_data=f"listing:reject:{aid}")]])
    try:
        await bot.send_message(SUPERADMIN_ID,summary,reply_markup=kb)
        for fid in data.get("photos",[]): await bot.send_photo(SUPERADMIN_ID,fid,caption=f"E’lon #{aid}")
    except Exception: pass
    await m.answer(f"E’lon #{aid} superadmin tekshiruviga yuborildi. Tasdiqlanmaguncha mijozlarga ko‘rinmaydi.",reply_markup=main_menu(m.from_user.id))

@dp.message(ApartmentForm.photos)
async def photos_other(m:Message): await m.answer("Rasm yuboring yoki tugatish uchun /done bosing.")

@dp.callback_query(F.data.startswith("listing:"))
async def listing_decision(q:CallbackQuery):
    if not is_super(q.from_user.id): await q.answer("Faqat superadmin tasdiqlashi mumkin.",show_alert=True); return
    _,action,aid_s=q.data.split(":"); aid=int(aid_s); status="approved" if action=="approve" else "rejected"
    c=conn(); row=c.execute("SELECT creator_id FROM apartments WHERE id=?",(aid,)).fetchone(); c.execute("UPDATE apartments SET status=?,reviewer_id=? WHERE id=?",(status,q.from_user.id,aid)); c.commit(); c.close()
    log(q.from_user.id,"listing_"+status,str(aid)); await q.message.edit_reply_markup(reply_markup=None)
    if row:
        try: await bot.send_message(row["creator_id"],f"E’lon #{aid} {'tasdiqlandi va qidiruvda ko‘rinadi' if status=='approved' else 'rad etildi'}.")
        except Exception: pass
    await q.answer("Bajarildi")


async def show_listings(target, filters=None):
    filters=filters or {}; where=["status='approved'"]; args=[]
    for key,col in [("region_id","region_id"),("district_id","district_id"),("place_id","place_id"),("property_type","property_type")]:
        if filters.get(key) is not None: where.append(f"{col}=?"); args.append(filters[key])
    if filters.get("rooms"):
        if filters["rooms"]=="5+": where.append("CAST(rooms AS INTEGER)>=5")
        else: where.append("rooms=?"); args.append(filters["rooms"])
    c=conn(); rows=c.execute("SELECT * FROM apartments WHERE "+" AND ".join(where)+" ORDER BY id DESC LIMIT 30",args).fetchall(); c.close()
    if not rows: await target.answer("Bu mezonlar bo‘yicha tasdiqlangan e’lon topilmadi."); return
    for r in rows:
        photos=[]
        try: photos=json.loads(r["photos"] or "[]")
        except Exception: pass
        txt=(f"🏠 {r['title']}  |  #{r['id']}\nTuri: {'Dacha' if r['property_type']=='dacha' else 'Kvartira'}\nHudud: {loc_name(r['region_id'])}\nTuman: {loc_name(r['district_id']) if r['district_id'] else '-'}\nJK / joy: {loc_name(r['place_id']) if r['place_id'] else '-'}\nManzil: {r['address']}\nXona: {r['rooms']} | Maydon: {r['area']} m² | Qavat: {r['floor']}\nNarx: ${r['price']} / kun\n{r['description']}\n\n📞 E’lon beruvchining raqami «Bron qilish» tugmasi bosilganda ochiladi.")
        kb=inline([[InlineKeyboardButton(text="📲 Bron qilish",callback_data=f"book:{r['id']}")]])
        if photos: await target.answer_photo(photos[0],caption=txt,reply_markup=kb)
        else: await target.answer(txt,reply_markup=kb)

@dp.message(F.text == "📋 Barcha e’lonlar")
async def all_listings(m:Message):
    u=user_row(m.from_user.id)
    if not u: await m.answer("Avval /start orqali ro‘yxatdan o‘ting."); return
    await show_listings(m)

@dp.message(F.text == "🔎 Kvartira qidirish")
async def search_start(m:Message):
    if not user_row(m.from_user.id): await m.answer("Avval /start orqali ro‘yxatdan o‘ting."); return
    rows=[[InlineKeyboardButton(text="Hudud bo‘yicha",callback_data="search:region")],[InlineKeyboardButton(text="Xonalar soni",callback_data="search:rooms")],[InlineKeyboardButton(text="JK bo‘yicha",callback_data="search:complex")],[InlineKeyboardButton(text="Dachalar",callback_data="search:dacha")],[InlineKeyboardButton(text="Barcha e’lonlar",callback_data="search:all")]]
    await m.answer("Qidiruv turini tanlang:",reply_markup=inline(rows))

@dp.callback_query(F.data.startswith("search:"))
async def search_callbacks(q:CallbackQuery):
    typ=q.data.split(":")[1]
    if typ=="all": await show_listings(q.message); await q.answer(); return
    if typ in ("region","dacha"):
        items=locs("region")
        prefix = "sdacharegion" if typ == "dacha" else "sregion"
        await q.message.answer("Hududni tanlang:",reply_markup=loc_keyboard(items,prefix)); await q.answer(); return
    if typ=="rooms":
        await q.message.answer("Xonalar sonini tanlang:",reply_markup=inline([[InlineKeyboardButton(text=x,callback_data=f"srooms:{x}")] for x in ["1","2","3","4","5+"]]))
    elif typ=="complex":
        await q.message.answer("Avval hududni tanlang:",reply_markup=loc_keyboard(locs("region"),"scomplexregion"))
    await q.answer()

@dp.callback_query(F.data.startswith("sregion:"))
async def search_region(q:CallbackQuery):
    rid=int(q.data.split(":")[1]); items=locs("district",rid)
    await q.message.answer("Tumanni tanlang:",reply_markup=loc_keyboard(items,"sdistrict",extra=("Hududdagi barcha e’lonlar",f"sregionall:{rid}")))
    await q.answer()

@dp.callback_query(F.data.startswith("sdacharegion:"))
async def search_dacha_region(q:CallbackQuery):
    rid=int(q.data.split(":")[1]); items=locs("dacha",rid)
    await q.message.answer("Dacha hududini tanlang:",reply_markup=loc_keyboard(items,"sdachaplace"))
    await q.answer()

@dp.callback_query(F.data.startswith("sdachaplace:"))
async def search_dacha_place(q:CallbackQuery):
    pid=int(q.data.split(":")[1]); await show_listings(q.message,{"place_id":pid,"property_type":"dacha"}); await q.answer()

@dp.callback_query(F.data.startswith("sregionall:"))
async def search_region_all(q:CallbackQuery):
    rid=int(q.data.split(":")[1]); await show_listings(q.message,{"region_id":rid}); await q.answer()

@dp.callback_query(F.data.startswith("sdistrict:"))
async def search_district(q:CallbackQuery):
    did=int(q.data.split(":")[1]); await show_listings(q.message,{"district_id":did}); await q.answer()

@dp.callback_query(F.data.startswith("scomplexregion:"))
async def search_complex_region(q:CallbackQuery):
    rid=int(q.data.split(":")[1]); districts=locs("district",rid); rows=[]
    for d in districts: rows.append([InlineKeyboardButton(text=d["name"],callback_data=f"scomplexdistrict:{d['id']}")])
    await q.message.answer("Tumanni tanlang:",reply_markup=inline(rows)); await q.answer()

@dp.callback_query(F.data.startswith("scomplexdistrict:"))
async def search_complex_district(q:CallbackQuery):
    did=int(q.data.split(":")[1]); items=locs("complex",did)
    await q.message.answer("JKni tanlang:",reply_markup=loc_keyboard(items,"splace")); await q.answer()

@dp.callback_query(F.data.startswith("splace:"))
async def search_place(q:CallbackQuery):
    pid=int(q.data.split(":")[1]); await show_listings(q.message,{"place_id":pid}); await q.answer()

@dp.callback_query(F.data.startswith("srooms:"))
async def search_rooms(q:CallbackQuery):
    rooms=q.data.split(":",1)[1]; await show_listings(q.message,{"rooms":rooms}); await q.answer()

@dp.callback_query(F.data.startswith("book:"))
async def booking_contact(q:CallbackQuery):
    aid=int(q.data.split(":")[1]); c=conn(); r=c.execute("SELECT phone_number,creator_id,status,title FROM apartments WHERE id=?",(aid,)).fetchone(); c.close()
    if not r or r["status"]!="approved": await q.answer("Bu e’lon mavjud emas.",show_alert=True); return
    if r["creator_id"]==q.from_user.id: await q.answer("O‘zingiz joylagan e’lonni bron qila olmaysiz.",show_alert=True); return
    if not r["phone_number"]: await q.answer("Bu e’lon uchun telefon raqami kiritilmagan.",show_alert=True); return
    log(q.from_user.id,"booking_contact_revealed",f"listing={aid};owner={r['creator_id']}")
    await q.message.answer(f"📲 {r['title']} e’loni bo‘yicha bog‘lanish raqami: {r['phone_number']}\nBron tafsilotlarini e’lon beruvchi bilan kelishing.")
    await q.answer("Telefon raqami ochildi")


@dp.message(Command("pending"))
async def pending(m:Message):
    if not is_super(m.from_user.id): return
    c=conn(); rows=c.execute("SELECT * FROM apartments WHERE status='pending' ORDER BY id DESC").fetchall(); c.close()
    if not rows: await m.answer("Tasdiq kutayotgan e’lonlar yo‘q."); return
    for r in rows:
        await m.answer(f"#{r['id']} {r['title']}\nNarx: ${r['price']}\nE’lon beruvchi ID: {r['creator_id']}\nTelefon: {r['phone_number']}\nHudud ID: {r['region_id']} / Tuman ID: {r['district_id']} / Joy ID: {r['place_id']}",reply_markup=inline([[InlineKeyboardButton(text="Tasdiqlash",callback_data=f"listing:approve:{r['id']}"),InlineKeyboardButton(text="Rad etish",callback_data=f"listing:reject:{r['id']}")]]))

@dp.message(Command("setphone"))
async def set_phone(m:Message):
    if not is_super(m.from_user.id): return
    p=(m.text or "").split(maxsplit=2)
    if len(p)!=3 or not p[1].isdigit(): await m.answer("Foydalanish: /setphone E’LON_ID +998901234567"); return
    c=conn(); c.execute("UPDATE apartments SET phone_number=? WHERE id=?",(p[2],int(p[1]))); c.commit(); n=c.total_changes; c.close()
    if n: log(m.from_user.id,"set_listing_phone",p[1]); await m.answer("Telefon raqami yangilandi.")
    else: await m.answer("E’lon ID topilmadi.")

@dp.message(Command("addadmin"))
async def add_admin(m:Message):
    if not is_super(m.from_user.id): return
    p=(m.text or "").split()
    if len(p)!=2 or not p[1].isdigit(): await m.answer("Foydalanish: /addadmin ID"); return
    c=conn(); c.execute("INSERT OR IGNORE INTO staff(user_id,added_at) VALUES(?,?)",(int(p[1]),now())); c.commit(); c.close(); log(m.from_user.id,"add_staff",p[1]); await m.answer("Xodim qo‘shildi.")
@dp.message(Command("admins"))
async def admins(m:Message):
    if not is_super(m.from_user.id): return
    c=conn(); rows=c.execute("SELECT user_id FROM staff ORDER BY user_id").fetchall(); c.close()
    await m.answer("\n".join(str(x["user_id"]) for x in rows) if rows else "Hozircha xodimlar yo‘q.")
@dp.message(Command("removeadmin"))
async def remove_admin(m:Message):
    if not is_super(m.from_user.id): return
    p=(m.text or "").split()
    if len(p)!=2 or not p[1].isdigit(): await m.answer("Foydalanish: /removeadmin ID"); return
    c=conn(); c.execute("DELETE FROM staff WHERE user_id=?",(int(p[1]),)); c.commit(); c.close(); log(m.from_user.id,"remove_staff",p[1]); await m.answer("Xodim o‘chirildi.")
@dp.message(Command("logs"))
async def logs(m:Message):
    if not is_super(m.from_user.id): return
    c=conn(); rows=c.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 30").fetchall(); c.close()
    await m.answer("\n".join(f"{r['created_at']} | {r['user_id']} | {r['action']} | {r['details']}" for r in rows) if rows else "Hozircha tarix bo‘sh.")

@dp.message()
async def fallback(m:Message):
    if not user_row(m.from_user.id): await m.answer("Avval /start orqali ro‘yxatdan o‘ting."); return
    await m.answer("Menyudagi tugmalardan foydalaning yoki /start bosing.",reply_markup=main_menu(m.from_user.id))

async def main():
    init_db()
    print("STAYLUX INTEL bot ishga tushdi")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
