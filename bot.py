import asyncio, json, os, re, sqlite3
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile, ErrorEvent

TOKEN=os.getenv('BOT_TOKEN') or os.getenv('TELEGRAM_BOT_TOKEN') or os.getenv('TELEGRAM_TOKEN') or os.getenv('TOKEN')
if not TOKEN: raise RuntimeError('BOT_TOKEN topilmadi. Hosting Secrets bo‘limini tekshiring.')
SUPERADMIN_ID=5676262317
DB_PATH='/data/staylux.db' if os.path.isdir('/data') else 'staylux.db'
DEFAULT_PURPOSES='["stay"]'
bot=Bot(TOKEN); dp=Dispatcher(storage=MemoryStorage())

class Registration(StatesGroup): full_name=State(); phone=State(); purpose=State()
class ApartmentForm(StatesGroup): title=State(); property_type=State(); region=State(); district=State(); place=State(); address=State(); rooms=State(); area=State(); floor=State(); price=State(); description=State(); p_stay=State(); p_shoot=State(); p_wedding=State(); p_birthday=State(); p_family=State(); p_seminar=State(); zags=State(); foreign=State(); deposit=State(); deposit_amount=State(); deposit_currency=State(); map_url=State(); map_visibility=State(); photos=State()
class BookingForm(StatesGroup): purpose=State(); date=State(); duration=State(); guests=State(); zags=State(); composition=State(); citizenship=State(); country=State(); details=State(); confirm=State(); passport=State()
class CommentForm(StatesGroup): text=State()


def conn():
 c=sqlite3.connect(DB_PATH); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def now(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def cols(c,t): return {x[1] for x in c.execute(f'PRAGMA table_info({t})')}
def addcol(c,t,n,d):
 if n not in cols(c,t): c.execute(f'ALTER TABLE {t} ADD COLUMN {n} {d}')
def init_db():
 c=conn(); c.executescript('''
 CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, language TEXT DEFAULT 'uz', full_name TEXT DEFAULT '', phone TEXT DEFAULT '', role TEXT DEFAULT 'client', status TEXT DEFAULT 'active', created_at TEXT DEFAULT '');
 CREATE TABLE IF NOT EXISTS staff(user_id INTEGER PRIMARY KEY, added_at TEXT DEFAULT '');
 CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,action TEXT,details TEXT,created_at TEXT);
 CREATE TABLE IF NOT EXISTS apartments(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT DEFAULT '',district TEXT DEFAULT '',address TEXT DEFAULT '',rooms TEXT DEFAULT '',area TEXT DEFAULT '',floor TEXT DEFAULT '',price TEXT DEFAULT '',description TEXT DEFAULT '',photos TEXT DEFAULT '[]',status TEXT DEFAULT 'pending',creator_id INTEGER,reviewer_id INTEGER,created_at TEXT DEFAULT '',phone_number TEXT DEFAULT '',property_type TEXT DEFAULT 'apartment',region_id INTEGER,district_id INTEGER,place_id INTEGER);
 CREATE TABLE IF NOT EXISTS partner_requests(user_id INTEGER PRIMARY KEY,full_name TEXT,phone TEXT,status TEXT DEFAULT 'pending',created_at TEXT);
 CREATE TABLE IF NOT EXISTS location_nodes(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,name TEXT NOT NULL,parent_id INTEGER,active INTEGER DEFAULT 1,created_at TEXT DEFAULT '');
 CREATE TABLE IF NOT EXISTS listing_votes(id INTEGER PRIMARY KEY AUTOINCREMENT,listing_id INTEGER NOT NULL,user_id INTEGER NOT NULL,vote INTEGER NOT NULL,created_at TEXT,UNIQUE(listing_id,user_id));
 CREATE TABLE IF NOT EXISTS listing_comments(id INTEGER PRIMARY KEY AUTOINCREMENT,listing_id INTEGER NOT NULL,user_id INTEGER NOT NULL,comment TEXT NOT NULL,status TEXT DEFAULT 'active',created_at TEXT);
 CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY AUTOINCREMENT,listing_id INTEGER NOT NULL,client_id INTEGER NOT NULL,owner_id INTEGER NOT NULL,purpose TEXT NOT NULL,booking_date TEXT NOT NULL,duration TEXT NOT NULL,guests TEXT NOT NULL,zags TEXT DEFAULT '',composition TEXT DEFAULT '',citizenship TEXT DEFAULT '',country TEXT DEFAULT '',details TEXT DEFAULT '',status TEXT DEFAULT 'new',deposit_required INTEGER DEFAULT 0,deposit_amount TEXT DEFAULT '',deposit_currency TEXT DEFAULT '',created_at TEXT NOT NULL,phone_share INTEGER DEFAULT 1);
 CREATE INDEX IF NOT EXISTS idx_apartments_status ON apartments(status);
 CREATE INDEX IF NOT EXISTS idx_apartments_creator ON apartments(creator_id);
 CREATE INDEX IF NOT EXISTS idx_comments_listing ON listing_comments(listing_id,status);
 ''')
 for n,d in {'language':"TEXT DEFAULT 'uz'",'full_name':"TEXT DEFAULT ''",'phone':"TEXT DEFAULT ''",'role':"TEXT DEFAULT 'client'",'status':"TEXT DEFAULT 'active'",'created_at':"TEXT DEFAULT ''"}.items(): addcol(c,'users',n,d)
 for n,d in {'title':"TEXT DEFAULT ''",'district':"TEXT DEFAULT ''",'address':"TEXT DEFAULT ''",'rooms':"TEXT DEFAULT ''",'area':"TEXT DEFAULT ''",'floor':"TEXT DEFAULT ''",'price':"TEXT DEFAULT ''",'description':"TEXT DEFAULT ''",'photos':"TEXT DEFAULT '[]'",'status':"TEXT DEFAULT 'pending'",'creator_id':'INTEGER','reviewer_id':'INTEGER','created_at':"TEXT DEFAULT ''",'phone_number':"TEXT DEFAULT ''",'property_type':"TEXT DEFAULT 'apartment'",'region_id':'INTEGER','district_id':'INTEGER','place_id':'INTEGER','allowed_purposes':"TEXT DEFAULT '[\"stay\"]'",'zags_required':'INTEGER DEFAULT 0','foreign_policy':"TEXT DEFAULT 'allow'",'deposit_required':'INTEGER DEFAULT 0','deposit_amount':"TEXT DEFAULT ''",'deposit_currency':"TEXT DEFAULT 'USD'",'map_url':"TEXT DEFAULT ''",'location_visibility':"TEXT DEFAULT 'approximate'",'shoot_hourly_price':"TEXT DEFAULT ''",'shoot_daily_price':"TEXT DEFAULT ''"}.items(): addcol(c,'apartments',n,d)
 for n,d in {'listing_id':'INTEGER','client_id':'INTEGER','owner_id':'INTEGER','purpose':"TEXT DEFAULT ''",'booking_date':"TEXT DEFAULT ''",'duration':"TEXT DEFAULT ''",'guests':"TEXT DEFAULT ''",'zags':"TEXT DEFAULT ''",'composition':"TEXT DEFAULT ''",'citizenship':"TEXT DEFAULT ''",'country':"TEXT DEFAULT ''",'details':"TEXT DEFAULT ''",'status':"TEXT DEFAULT 'new'",'deposit_required':'INTEGER DEFAULT 0','deposit_amount':"TEXT DEFAULT ''",'deposit_currency':"TEXT DEFAULT ''",'created_at':"TEXT DEFAULT ''",'phone_share':'INTEGER DEFAULT 1'}.items(): addcol(c,'bookings',n,d)
 c.commit(); c.close()
def log(uid,action,details=''):
 c=conn(); c.execute('INSERT INTO audit_log(user_id,action,details,created_at) VALUES(?,?,?,?)',(uid,action,details,now())); c.commit(); c.close()
def is_super(uid): return uid==SUPERADMIN_ID
def is_staff(uid):
 if is_super(uid): return True
 c=conn(); r=c.execute('SELECT 1 FROM staff WHERE user_id=?',(uid,)).fetchone(); c.close(); return bool(r)
def user_row(uid):
 c=conn(); r=c.execute('SELECT * FROM users WHERE user_id=?',(uid,)).fetchone(); c.close(); return r
def approved_partner(uid):
 c=conn(); r=c.execute("SELECT status FROM partner_requests WHERE user_id=?",(uid,)).fetchone(); c.close(); return bool(r and r['status']=='approved')
def can_add(uid): return is_staff(uid) or approved_partner(uid)
def can_manage(uid,aid):
 c=conn(); r=c.execute('SELECT creator_id FROM apartments WHERE id=?',(aid,)).fetchone(); c.close(); return bool(r and (is_super(uid) or is_staff(uid) or r['creator_id']==uid))
def main_menu(uid):
 rows=[[KeyboardButton(text='🔎 Kvartira qidirish'),KeyboardButton(text='📋 Barcha e’lonlar')]]
 if can_add(uid): rows.append([KeyboardButton(text='➕ E’lon joylash'),KeyboardButton(text='🗂 Mening e’lonlarim')])
 if is_super(uid): rows.append([KeyboardButton(text='👑 Superadmin panel')])
 return ReplyKeyboardMarkup(keyboard=rows,resize_keyboard=True)
def inline(rows): return InlineKeyboardMarkup(inline_keyboard=rows)
def locs(kind,parent=None):
 c=conn(); q='SELECT * FROM location_nodes WHERE kind=? AND active=1'; a=[kind]
 if parent is not None: q+=' AND parent_id=?'; a.append(parent)
 r=c.execute(q+' ORDER BY name',a).fetchall(); c.close(); return r
def loc_name(lid):
 if not lid: return 'Ko‘rsatilmagan'
 c=conn(); r=c.execute('SELECT name FROM location_nodes WHERE id=?',(lid,)).fetchone(); c.close(); return r['name'] if r else 'Ko‘rsatilmagan'
def loc_keyboard(items,prefix,extra=None):
 rows=[[InlineKeyboardButton(text=x['name'][:60],callback_data=f'{prefix}:{x["id"]}')] for x in items]
 if extra: rows.append([InlineKeyboardButton(text=extra[0],callback_data=extra[1])])
 return inline(rows)
def is_registered(uid):
 u=user_row(uid); return bool(u and u['full_name'] and u['phone'] and u['status']!='blocked')

@dp.message(CommandStart())
async def start(m:Message,state:FSMContext):
 await state.clear(); u=user_row(m.from_user.id)
 if not u or not u['full_name'] or not u['phone']:
  await m.answer('STAYLUX INTEL platformasiga xush kelibsiz!\nRo‘yxatdan o‘tish uchun ism-familiyangizni kiriting:'); await state.set_state(Registration.full_name); return
 if u['status']=='blocked': await m.answer('Hisobingiz cheklangan. Administratorga murojaat qiling.'); return
 await m.answer('Asosiy menyu:',reply_markup=main_menu(m.from_user.id))
@dp.message(Command('cancel'))
async def cancel(m:Message,state:FSMContext): await state.clear(); await m.answer('Amal bekor qilindi.',reply_markup=main_menu(m.from_user.id))
@dp.message(Command('backup'))
async def backup(m:Message):
 if not is_super(m.from_user.id): return
 src=conn(); dst=sqlite3.connect('backup_tmp.db'); src.backup(dst); dst.close(); src.close()
 await m.answer_document(FSInputFile('backup_tmp.db',filename=f"staylux_{datetime.now():%Y%m%d_%H%M}.db"))
 log(m.from_user.id,'backup')
@dp.message(Registration.full_name)
async def reg_name(m:Message,state:FSMContext):
 name=(m.text or '').strip()
 if len(name)<3: await m.answer('Ism-familiyangizni to‘liq kiriting.'); return
 await state.update_data(full_name=name); kb=ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text='📱 Telefon raqamni yuborish',request_contact=True)]],resize_keyboard=True,one_time_keyboard=True)
 await m.answer('Telegram profilingizdagi o‘z telefon raqamingizni ulashing:',reply_markup=kb); await state.set_state(Registration.phone)
@dp.message(Registration.phone)
async def reg_phone(m:Message,state:FSMContext):
 if not m.contact or m.contact.user_id!=m.from_user.id: await m.answer('Iltimos, pastdagi tugma orqali o‘zingizning raqamingizni yuboring.'); return
 await state.update_data(phone=m.contact.phone_number); await m.answer('Platformadan qanday foydalanmoqchisiz?',reply_markup=inline([[InlineKeyboardButton(text='🏠 Mijozman — kvartira qidiraman',callback_data='purpose:client')],[InlineKeyboardButton(text='🤝 Hamkorman — e’lon joylayman',callback_data='purpose:partner')]])); await state.set_state(Registration.purpose)
@dp.callback_query(F.data.startswith('purpose:'))
async def reg_purpose(q:CallbackQuery,state:FSMContext):
 data=await state.get_data()
 if not data.get('full_name') or not data.get('phone'): await q.answer('Ro‘yxatdan o‘tishni /start orqali qayta boshlang.',show_alert=True); return
 purpose=q.data.split(':',1)[1]
 if purpose not in ('client','partner'): await q.answer('Noto‘g‘ri tanlov.',show_alert=True); return
 c=conn(); c.execute('INSERT INTO users(user_id,full_name,phone,role,status,created_at) VALUES(?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name,phone=excluded.phone,role=excluded.role,status=\'active\'',(q.from_user.id,data['full_name'],data['phone'],purpose,'active',now()))
 if purpose=='partner': c.execute("INSERT INTO partner_requests(user_id,full_name,phone,status,created_at) VALUES(?,?,?,'pending',?) ON CONFLICT(user_id) DO UPDATE SET full_name=excluded.full_name,phone=excluded.phone,status='pending',created_at=excluded.created_at",(q.from_user.id,data['full_name'],data['phone'],now()))
 c.commit(); c.close(); log(q.from_user.id,'registration',purpose); await state.clear()
 try: await q.message.delete()
 except Exception: pass
 if purpose=='client': await q.message.answer('Ro‘yxatdan o‘tish yakunlandi. E’lonlarni ko‘rishingiz mumkin.',reply_markup=main_menu(q.from_user.id))
 else:
  await q.message.answer('Hamkorlik arizangiz superadminga yuborildi. Tasdiqlangach e’lon joylay olasiz.',reply_markup=main_menu(q.from_user.id))
  try: await bot.send_message(SUPERADMIN_ID,f"🤝 Yangi hamkor arizasi\nIsm: {data['full_name']}\nTelefon: {data['phone']}\nID: {q.from_user.id}",reply_markup=inline([[InlineKeyboardButton(text='✅ Tasdiqlash',callback_data=f'partner:approve:{q.from_user.id}'),InlineKeyboardButton(text='❌ Rad etish',callback_data=f'partner:reject:{q.from_user.id}')]]))
  except Exception as e: print('Partner notification error:',e)
 await q.answer()

@dp.callback_query(F.data.startswith('partner:'))
async def partner_decision(q:CallbackQuery):
 if not is_super(q.from_user.id): await q.answer('Faqat superadmin.',show_alert=True); return
 try: _,act,us=q.data.split(':'); uid=int(us)
 except Exception: await q.answer('Noto‘g‘ri so‘rov.',show_alert=True); return
 status='approved' if act=='approve' else 'rejected'; c=conn(); c.execute('UPDATE partner_requests SET status=? WHERE user_id=?',(status,uid)); c.execute('UPDATE users SET role=? WHERE user_id=?',('partner' if status=='approved' else 'client',uid)); c.commit(); c.close(); log(q.from_user.id,'partner_'+status,str(uid))
 try: await q.message.edit_text(q.message.text+f'\n\nNatija: {status}')
 except Exception: pass
 try: await bot.send_message(uid,'Hamkorlik arizangiz tasdiqlandi. Endi e’lon joylashingiz mumkin.' if status=='approved' else 'Hamkorlik arizangiz rad etildi.',reply_markup=main_menu(uid))
 except Exception: pass
 await q.answer('Bajarildi')

@dp.message(Command('addregion'))
async def add_region(m:Message):
 if not is_super(m.from_user.id): await m.answer(f'Ruxsat yo‘q. Sizning Telegram ID: {m.from_user.id}'); return
 name=(m.text or '').partition(' ')[2].strip()
 if not name: await m.answer('Foydalanish: /addregion Toshkent shahri'); return
 c=conn(); old=c.execute("SELECT id FROM location_nodes WHERE kind='region' AND lower(name)=lower(?) AND active=1",(name,)).fetchone()
 if old: c.close(); await m.answer(f'Bu hudud mavjud. ID: {old["id"]}'); return
 cur=c.execute("INSERT INTO location_nodes(kind,name,created_at) VALUES('region',?,?)",(name,now())); lid=cur.lastrowid; c.commit(); c.close(); log(m.from_user.id,'add_region',f'{lid}:{name}'); await m.answer(f'✅ Hudud qo‘shildi. ID: {lid} — {name}')
async def add_child(m,kind,usage,parent_kind):
 if not is_super(m.from_user.id): await m.answer(f'Ruxsat yo‘q. Sizning Telegram ID: {m.from_user.id}'); return
 p=(m.text or '').split(maxsplit=2)
 if len(p)<3 or not p[1].isdigit(): await m.answer('Foydalanish: '+usage); return
 pid=int(p[1]); name=p[2].strip()
 if not name: await m.answer('Nomi bo‘sh bo‘lmasin.'); return
 c=conn(); parent=c.execute('SELECT id FROM location_nodes WHERE id=? AND kind=? AND active=1',(pid,parent_kind)).fetchone()
 if not parent: c.close(); await m.answer(f'{parent_kind} ID topilmadi. /locations orqali tekshiring.'); return
 cur=c.execute('INSERT INTO location_nodes(kind,name,parent_id,created_at) VALUES(?,?,?,?)',(kind,name,pid,now())); lid=cur.lastrowid; c.commit(); c.close(); log(m.from_user.id,'add_'+kind,f'{lid}:{name}'); await m.answer(f'✅ Qo‘shildi. ID: {lid} — {name}')
@dp.message(Command('adddistrict'))
async def add_district(m): await add_child(m,'district','/adddistrict HUDUD_ID Tuman nomi','region')
@dp.message(Command('addcomplex'))
async def add_complex(m): await add_child(m,'complex','/addcomplex TUMAN_ID JK nomi','district')
@dp.message(Command('adddacha'))
async def add_dacha(m): await add_child(m,'dacha','/adddacha HUDUD_ID Dacha joyi','region')

@dp.message(Command('addcity'))
async def add_city(m):
 if not is_super(m.from_user.id): await m.answer('Ruxsat yo‘q.'); return
 p=(m.text or '').split(maxsplit=2)
 if len(p)<3 or not p[1].isdigit(): await m.answer('Foydalanish: /addcity HUDUD_ID Shahar nomi'); return
 pid=int(p[1]); name=p[2].strip(); c=conn(); par=c.execute("SELECT id FROM location_nodes WHERE id=? AND kind='region' AND active=1",(pid,)).fetchone()
 if not par: c.close(); await m.answer('Hudud ID topilmadi. /locations orqali tekshiring.'); return
 cur=c.execute("INSERT INTO location_nodes(kind,name,parent_id,created_at) VALUES('city',?,?,?)",(name,pid,now())); cid=cur.lastrowid; c.commit(); c.close(); log(m.from_user.id,'add_city',f'{cid}:{name}'); await m.answer(f'✅ Shahar qo‘shildi. ID: {cid} — {name}')
@dp.message(Command('deletecity'))
async def delete_city(m):
 if not is_super(m.from_user.id): await m.answer('Ruxsat yo‘q.'); return
 p=(m.text or '').split()
 if len(p)!=2 or not p[1].isdigit(): await m.answer('Foydalanish: /deletecity SHAHAR_ID'); return
 c=conn(); cur=c.execute("UPDATE location_nodes SET active=0 WHERE id=? AND kind='city'",(int(p[1]),)); n=cur.rowcount; c.commit(); c.close()
 if n: log(m.from_user.id,'delete_city',p[1]); await m.answer('Shahar arxivlandi.')
 else: await m.answer('Shahar ID topilmadi.')
@dp.message(Command('locations'))
async def locations(m):
 if not is_super(m.from_user.id): await m.answer('Ruxsat yo‘q.'); return
 c=conn(); rs=c.execute('SELECT * FROM location_nodes WHERE active=1 ORDER BY kind,parent_id,name').fetchall(); c.close()
 if not rs: await m.answer('Ro‘yxat bo‘sh. /addregion Toshkent shahri'); return
 await m.answer('\n'.join(f"ID {r['id']} | {r['kind']} | {r['name']} | parent: {r['parent_id'] or '-'}" for r in rs))
@dp.message(Command('deletelocation'))
async def delete_location(m):
 if not is_super(m.from_user.id): await m.answer('Ruxsat yo‘q.'); return
 p=(m.text or '').split(maxsplit=1)
 if len(p)<2 or not p[1].isdigit(): await m.answer('Foydalanish: /deletelocation ID'); return
 lid=int(p[1]); c=conn(); c.execute('UPDATE location_nodes SET active=0 WHERE id=?',(lid,)); n=c.execute('SELECT changes()').fetchone()[0]; c.commit(); c.close()
 if n: log(m.from_user.id,'delete_location',str(lid)); await m.answer('Joy arxivlandi.')
 else: await m.answer('Bunday ID topilmadi.')

@dp.message(F.text=='👑 Superadmin panel')
async def super_panel(m):
 if not is_super(m.from_user.id): return
 await m.answer('👑 SUPERADMIN PANEL\n/partners — kutilayotgan arizalar\n/partnersall — barcha hamkorlar va statistikasi\n/partner ID — hamkor profili\n/locations — hududlar\n/addregion NOMI\n/adddistrict HUDUD_ID TUMAN\n/addcomplex TUMAN_ID JK\n/addcity HUDUD_ID SHAHAR\n/deletecity SHAHAR_ID\n/adddacha HUDUD_ID JOY\n/deletelocation ID\n/pending — kutilayotgan e’lonlar\n/alllistings — barcha e’lonlar\n/setprice ID NARX — narxni o‘zgartirish\n/comments va /deletecomment ID\n/addadmin ID | /admins | /removeadmin ID\n/logs | /setphone E’LON_ID RAQAM\n/backup — baza nusxasi')
@dp.message(Command('partners'))
async def partners(m):
 if not is_super(m.from_user.id): return
 c=conn(); rs=c.execute("SELECT * FROM partner_requests WHERE status='pending' ORDER BY created_at").fetchall(); c.close()
 if not rs: await m.answer('Kutilayotgan hamkor arizalari yo‘q.'); return
 for r in rs: await m.answer(f"Hamkor: {r['full_name']}\nTel: {r['phone']}\nID: {r['user_id']}\nSana: {r['created_at']}",reply_markup=inline([[InlineKeyboardButton(text='Tasdiqlash',callback_data=f"partner:approve:{r['user_id']}"),InlineKeyboardButton(text='Rad etish',callback_data=f"partner:reject:{r['user_id']}")]]))
@dp.message(Command('partnersall'))
async def partners_all(m):
 if not is_super(m.from_user.id): return
 c=conn(); rs=c.execute('''SELECT u.user_id,u.full_name,u.phone,u.created_at,p.status,COUNT(a.id) total, SUM(CASE WHEN a.status='approved' THEN 1 ELSE 0 END) approved, SUM(CASE WHEN a.status='pending' THEN 1 ELSE 0 END) pending, MAX(a.created_at) last_listing FROM partner_requests p JOIN users u ON u.user_id=p.user_id LEFT JOIN apartments a ON a.creator_id=u.user_id GROUP BY u.user_id ORDER BY last_listing DESC''').fetchall(); c.close()
 if not rs: await m.answer('Hamkorlar topilmadi.'); return
 for r in rs:
  text=f"🤝 {r['full_name']}\nTel: {r['phone']}\nID: {r['user_id']}\nHolat: {r['status']}\nJami e’lon: {r['total'] or 0}\nTasdiqlangan: {r['approved'] or 0}\nKutilmoqda: {r['pending'] or 0}\nRo‘yxatdan: {r['created_at']}\nOxirgi e’lon: {r['last_listing'] or 'Hali e’lon yo‘q'}"
  await m.answer(text,reply_markup=inline([[InlineKeyboardButton(text='📂 E’lonlarini ko‘rish',callback_data=f"partnerlist:{r['user_id']}")]]))
@dp.message(Command('partner'))
async def partner_profile(m):
 if not is_super(m.from_user.id): return
 p=(m.text or '').split()
 if len(p)!=2 or not p[1].isdigit(): await m.answer('Foydalanish: /partner TELEGRAM_ID'); return
 uid=int(p[1]); c=conn(); r=c.execute('''SELECT u.*,p.status partner_status,COUNT(a.id) total,SUM(CASE WHEN a.status='approved' THEN 1 ELSE 0 END) approved,SUM(CASE WHEN a.status='pending' THEN 1 ELSE 0 END) pending,SUM(CASE WHEN a.status='rejected' THEN 1 ELSE 0 END) rejected,MAX(a.created_at) last_listing FROM users u LEFT JOIN partner_requests p ON p.user_id=u.user_id LEFT JOIN apartments a ON a.creator_id=u.user_id WHERE u.user_id=? GROUP BY u.user_id''',(uid,)).fetchone(); c.close()
 if not r: await m.answer('Hamkor topilmadi.'); return
 await m.answer(f"👤 {r['full_name']}\nTel: {r['phone']}\nID: {uid}\nHamkorlik: {r['partner_status']}\nRo‘yxatdan: {r['created_at']}\nJami: {r['total'] or 0}\nTasdiqlangan: {r['approved'] or 0}\nKutilmoqda: {r['pending'] or 0}\nRad etilgan: {r['rejected'] or 0}\nOxirgi e’lon: {r['last_listing'] or '-'}",reply_markup=inline([[InlineKeyboardButton(text='E’lonlarini ko‘rish',callback_data=f'partnerlist:{uid}')]]))
@dp.callback_query(F.data.startswith('partnerlist:'))
async def partner_list(q):
 if not is_super(q.from_user.id): await q.answer('Ruxsat yo‘q.',show_alert=True); return
 uid=int(q.data.split(':')[1]); c=conn(); rs=c.execute('SELECT id,title,status,price,created_at FROM apartments WHERE creator_id=? ORDER BY id DESC LIMIT 30',(uid,)).fetchall(); c.close()
 if not rs: await q.message.answer('Bu hamkor hali e’lon joylamagan.')
 for r in rs: await q.message.answer(f"#{r['id']} {r['title']}\nHolat: {r['status']}\nNarx: ${r['price']}\nSana: {r['created_at']}",reply_markup=listing_manage_kb(r['id'],True))
 await q.answer()

@dp.message(F.text=='➕ E’lon joylash')
async def add_start(m,state):
 if not is_registered(m.from_user.id): await m.answer('Avval /start orqali ro‘yxatdan o‘ting.'); return
 if not can_add(m.from_user.id): await m.answer('E’lon joylash faqat tasdiqlangan hamkorlar va xodimlar uchun.'); return
 await state.clear(); await m.answer('E’lon sarlavhasini kiriting:'); await state.set_state(ApartmentForm.title)
@dp.message(ApartmentForm.title)
async def form_title(m,state):
 await state.update_data(title=(m.text or '')[:150]); await m.answer('Obyekt turini tanlang:',reply_markup=inline([[InlineKeyboardButton(text='🏢 Kvartira',callback_data='ptype:apartment')],[InlineKeyboardButton(text='🏡 Dacha',callback_data='ptype:dacha')]])); await state.set_state(ApartmentForm.property_type)
@dp.callback_query(F.data.startswith('ptype:'))
async def form_type(q,state):
 typ=q.data.split(':')[1]; await state.update_data(property_type=typ); rs=locs('region')
 if not rs: await q.message.answer('Hududlar kiritilmagan. Superadmin /addregion Toshkent shahri buyrug‘ini yuborsin.'); await q.answer(); return
 await q.message.answer('Hududni tanlang:',reply_markup=loc_keyboard(rs,'formregion')); await state.set_state(ApartmentForm.region); await q.answer()
@dp.callback_query(F.data.startswith('formregion:'))
async def form_region(q,state):
 rid=int(q.data.split(':')[1]); await state.update_data(region_id=rid,region_name=loc_name(rid)); d=await state.get_data()
 if d.get('property_type')=='dacha':
  rs=locs('dacha',rid)
  if not rs: await q.message.answer('Bu hududda dacha joylari yo‘q. Superadmin /adddacha HUDUD_ID JOY_NOMI orqali qo‘shsin.'); await q.answer(); return
  await q.message.answer('Dacha joyini tanlang:',reply_markup=loc_keyboard(rs,'formplace')); await state.set_state(ApartmentForm.place)
 else:
  rs=locs('district',rid)+locs('city',rid)
  if not rs: await q.message.answer('Bu hududda tumanlar kiritilmagan.'); await q.answer(); return
  await q.message.answer('Tumanni tanlang:',reply_markup=loc_keyboard(rs,'formdistrict')); await state.set_state(ApartmentForm.district)
 await q.answer()
@dp.callback_query(F.data.startswith('formdistrict:'))
async def form_district(q,state):
 did=int(q.data.split(':')[1]); await state.update_data(district_id=did,district_name=loc_name(did)); rs=locs('complex',did); rows=[[InlineKeyboardButton(text=x['name'][:60],callback_data=f"formplace:{x['id']}")] for x in rs]; rows.append([InlineKeyboardButton(text='JK ro‘yxatda yo‘q / mustaqil uy',callback_data='formplace:0')]); await q.message.answer('JKni tanlang:',reply_markup=inline(rows)); await state.set_state(ApartmentForm.place); await q.answer()
@dp.callback_query(F.data.startswith('formplace:'))
async def form_place(q,state):
 pid=int(q.data.split(':')[1]); await state.update_data(place_id=pid or None,place_name=loc_name(pid) if pid else 'Mustaqil uy / JK yo‘q'); await q.message.answer('To‘liq manzilni kiriting:'); await state.set_state(ApartmentForm.address); await q.answer()
@dp.message(ApartmentForm.address)
async def form_address(m,state): await state.update_data(address=(m.text or '')[:300]); await m.answer('Xonalar soni (1, 2, 3, 4, 5+). Dacha uchun - kiriting:'); await state.set_state(ApartmentForm.rooms)
@dp.message(ApartmentForm.rooms)
async def form_rooms(m,state): await state.update_data(rooms=(m.text or '-')[:20]); await m.answer('Maydoni (m²). Noma’lum bo‘lsa - kiriting:'); await state.set_state(ApartmentForm.area)
@dp.message(ApartmentForm.area)
async def form_area(m,state): await state.update_data(area=(m.text or '-')[:30]); await m.answer('Qavati. Dacha uchun - kiriting:'); await state.set_state(ApartmentForm.floor)
@dp.message(ApartmentForm.floor)
async def form_floor(m,state): await state.update_data(floor=(m.text or '-')[:30]); await m.answer('Kunlik narxini USDda kiriting (faqat raqam):'); await state.set_state(ApartmentForm.price)
@dp.message(ApartmentForm.price)
async def form_price(m,state):
 v=(m.text or '').replace(',','.').strip()
 if not re.fullmatch(r'\d+(\.\d{1,2})?',v): await m.answer('Narxni raqamda kiriting. Masalan: 120'); return
 await state.update_data(price=v); await m.answer('Qisqa tavsif kiriting:'); await state.set_state(ApartmentForm.description)
@dp.message(ApartmentForm.description)
async def form_desc(m,state):
 await state.update_data(description=(m.text or '')[:1500],photos=[],allowed_purposes=[])
 await m.answer('Uyingiz yashash uchun beriladimi?',reply_markup=inline([[InlineKeyboardButton(text='Ha',callback_data='cfg:stay:1'),InlineKeyboardButton(text='Yo‘q',callback_data='cfg:stay:0')]])); await state.set_state(ApartmentForm.p_stay)
@dp.callback_query(F.data.startswith('cfg:stay:'))
async def cfg_stay(q,state):
 d=await state.get_data(); a=d.get('allowed_purposes',[])
 if q.data.endswith(':1'): a.append('stay')
 await state.update_data(allowed_purposes=a); await q.message.answer('Syomka / fotosessiyaga ruxsat berasizmi?',reply_markup=inline([[InlineKeyboardButton(text='Ha',callback_data='cfg:shoot:1'),InlineKeyboardButton(text='Yo‘q',callback_data='cfg:shoot:0')]])); await state.set_state(ApartmentForm.p_shoot); await q.answer()
@dp.callback_query(F.data.startswith('cfg:shoot:'))
async def cfg_shoot(q,state):
 d=await state.get_data(); a=d.get('allowed_purposes',[])
 if q.data.endswith(':1'): a.append('shoot')
 await state.update_data(allowed_purposes=a); await q.message.answer('To‘y / nikoh marosimiga ruxsat berasizmi?',reply_markup=inline([[InlineKeyboardButton(text='Ha',callback_data='cfg:wedding:1'),InlineKeyboardButton(text='Yo‘q',callback_data='cfg:wedding:0')]])); await state.set_state(ApartmentForm.p_wedding); await q.answer()
@dp.callback_query(F.data.startswith('cfg:wedding:'))
async def cfg_wedding(q,state):
 d=await state.get_data(); a=d.get('allowed_purposes',[])
 if q.data.endswith(':1'): a.append('wedding')
 await state.update_data(allowed_purposes=a); await q.message.answer('Tug‘ilgan kun / bayramga ruxsat berasizmi?',reply_markup=inline([[InlineKeyboardButton(text='Ha',callback_data='cfg:birthday:1'),InlineKeyboardButton(text='Yo‘q',callback_data='cfg:birthday:0')]])); await state.set_state(ApartmentForm.p_birthday); await q.answer()
@dp.callback_query(F.data.startswith('cfg:birthday:'))
async def cfg_birthday(q,state):
 d=await state.get_data(); a=d.get('allowed_purposes',[])
 if q.data.endswith(':1'): a.append('birthday')
 await state.update_data(allowed_purposes=a); await q.message.answer('Oilaviy tadbir / mehmondorchilikka ruxsat berasizmi?',reply_markup=inline([[InlineKeyboardButton(text='Ha',callback_data='cfg:family:1'),InlineKeyboardButton(text='Yo‘q',callback_data='cfg:family:0')]])); await state.set_state(ApartmentForm.p_family); await q.answer()
@dp.callback_query(F.data.startswith('cfg:family:'))
async def cfg_family(q,state):
 d=await state.get_data(); a=d.get('allowed_purposes',[])
 if q.data.endswith(':1'): a.append('family')
 await state.update_data(allowed_purposes=a); await q.message.answer('Seminar / biznes uchrashuviga ruxsat berasizmi?',reply_markup=inline([[InlineKeyboardButton(text='Ha',callback_data='cfg:seminar:1'),InlineKeyboardButton(text='Yo‘q',callback_data='cfg:seminar:0')]])); await state.set_state(ApartmentForm.p_seminar); await q.answer()
@dp.callback_query(F.data.startswith('cfg:seminar:'))
async def cfg_seminar(q,state):
 d=await state.get_data(); a=d.get('allowed_purposes',[])
 if q.data.endswith(':1'): a.append('seminar')
 if not a: await q.answer('Kamida bitta ijara maqsadini tanlang.',show_alert=True); return
 await state.update_data(allowed_purposes=a); await q.message.answer('Yashash uchun ZAGS guvohnomasi majburiymi?',reply_markup=inline([[InlineKeyboardButton(text='Majburiy',callback_data='cfg:zags:1'),InlineKeyboardButton(text='Talab qilinmaydi',callback_data='cfg:zags:0')]])); await state.set_state(ApartmentForm.zags); await q.answer()
@dp.callback_query(F.data.startswith('cfg:zags:'))
async def cfg_zags(q,state):
 await state.update_data(zags_required=int(q.data.endswith(':1'))); await q.message.answer('Chet el fuqarolarini qabul qilasizmi?',reply_markup=inline([[InlineKeyboardButton(text='Qabul qilaman',callback_data='cfg:foreign:allow')],[InlineKeyboardButton(text='Oldindan kelishuv bilan',callback_data='cfg:foreign:agree')],[InlineKeyboardButton(text='Qabul qilmayman',callback_data='cfg:foreign:no')]])); await state.set_state(ApartmentForm.foreign); await q.answer()
@dp.callback_query(F.data.startswith('cfg:foreign:'))
async def cfg_foreign(q,state):
 await state.update_data(foreign_policy=q.data.split(':')[-1]); await q.message.answer('Bron uchun depozit talab qilasizmi?',reply_markup=inline([[InlineKeyboardButton(text='Ha',callback_data='cfg:deposit:1'),InlineKeyboardButton(text='Yo‘q',callback_data='cfg:deposit:0')]])); await state.set_state(ApartmentForm.deposit); await q.answer()
@dp.callback_query(F.data.startswith('cfg:deposit:'))
async def cfg_deposit(q,state):
 yes=q.data.endswith(':1'); await state.update_data(deposit_required=int(yes))
 if yes: await q.message.answer('Depozit miqdorini kiriting (faqat raqam):'); await state.set_state(ApartmentForm.deposit_amount)
 else: await state.update_data(deposit_amount='',deposit_currency='USD'); await q.message.answer('Google Maps / Yandex Maps havolasini yuboring yoki - yozing. Taxminiy lokatsiya tanlasangiz, uy eshigining aniq nuqtasini emas, yaqin mo‘ljalni yuboring:'); await state.set_state(ApartmentForm.map_url)
 await q.answer()
@dp.message(ApartmentForm.deposit_amount)
async def cfg_deposit_amount(m,state):
 v=(m.text or '').replace(',','.').strip()
 if not re.fullmatch(r'\d+(\.\d{1,2})?',v) or float(v)<=0: await m.answer('Depozitni musbat raqamda kiriting.'); return
 await state.update_data(deposit_amount=v); await m.answer('Depozit valyutasini tanlang:',reply_markup=inline([[InlineKeyboardButton(text='USD',callback_data='cfg:currency:USD'),InlineKeyboardButton(text='UZS',callback_data='cfg:currency:UZS')]])); await state.set_state(ApartmentForm.deposit_currency)
@dp.callback_query(F.data.startswith('cfg:currency:'))
async def cfg_currency(q,state):
 await state.update_data(deposit_currency=q.data.split(':')[-1]); await q.message.answer('Google Maps / Yandex Maps havolasini yuboring yoki - yozing. Taxminiy lokatsiya tanlasangiz, uy eshigining aniq nuqtasini emas, yaqin mo‘ljalni yuboring:'); await state.set_state(ApartmentForm.map_url); await q.answer()
@dp.message(ApartmentForm.map_url)
async def cfg_map_url(m,state):
 url=(m.text or '').strip()
 if url!='-' and not re.match(r'https?://',url): await m.answer('Havola https:// bilan boshlansin yoki - yuboring.'); return
 await state.update_data(map_url='' if url=='-' else url); await m.answer('Aniq lokatsiya qachon ko‘rinsin?',reply_markup=inline([[InlineKeyboardButton(text='Taxminiy lokatsiya hammaga ko‘rinsin',callback_data='cfg:visibility:approximate')],[InlineKeyboardButton(text='Aniq lokatsiya faqat bron tasdiqlangach',callback_data='cfg:visibility:exact')]])); await state.set_state(ApartmentForm.map_visibility)
@dp.callback_query(F.data.startswith('cfg:visibility:'))
async def cfg_visibility(q,state):
 await state.update_data(location_visibility=q.data.split(':')[-1]); await q.message.answer('Rasmlarni yuboring (10 tagacha). Tugatish uchun /done yuboring.'); await state.set_state(ApartmentForm.photos); await q.answer()
@dp.message(ApartmentForm.photos,F.photo)
async def form_photo(m,state):
 d=await state.get_data(); ps=d.get('photos',[])
 if len(ps)>=10: await m.answer('10 ta rasm limiti. /done yuboring.'); return
 ps.append(m.photo[-1].file_id); await state.update_data(photos=ps); await m.answer(f'Rasm saqlandi: {len(ps)}/10. Yana yuboring yoki /done.')
@dp.message(ApartmentForm.photos,Command('done'))
async def form_done(m,state):
 d=await state.get_data(); u=user_row(m.from_user.id)
 if not u or not can_add(m.from_user.id): await m.answer('Ruxsat yoki ro‘yxatdan o‘tish topilmadi.'); await state.clear(); return
 c=conn(); cur=c.execute('''INSERT INTO apartments(title,district,address,rooms,area,floor,price,description,photos,status,creator_id,created_at,phone_number,property_type,region_id,district_id,place_id,allowed_purposes,zags_required,foreign_policy,deposit_required,deposit_amount,deposit_currency,map_url,location_visibility) VALUES(?,?,?,?,?,?,?,?,?,'pending',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(d['title'],d.get('district_name',d.get('place_name','')),d['address'],d['rooms'],d['area'],d['floor'],d['price'],d['description'],json.dumps(d.get('photos',[])),m.from_user.id,now(),u['phone'],d['property_type'],d['region_id'],d.get('district_id'),d.get('place_id'),json.dumps(d.get('allowed_purposes',['stay'])),d.get('zags_required',0),d.get('foreign_policy','allow'),d.get('deposit_required',0),d.get('deposit_amount',''),d.get('deposit_currency','USD'),d.get('map_url',''),d.get('location_visibility','approximate'))); aid=cur.lastrowid; c.commit(); c.close(); log(m.from_user.id,'listing_submitted',str(aid)); await state.clear()
 summary=f"🆕 YANGI E’LON #{aid}\n{d['title']}\nTuri: {d['property_type']}\nHudud: {d['region_name']}\nTuman: {d.get('district_name','-')}\nJoy: {d.get('place_name','-')}\nManzil: {d['address']}\nXona: {d['rooms']} | Maydon: {d['area']} | Qavat: {d['floor']}\nNarx: ${d['price']}\nRuxsat etilgan maqsadlar: {', '.join(d.get('allowed_purposes',[]))}\nZAGS majburiy: {'Ha' if d.get('zags_required') else 'Yo‘q'}\nChet el fuqarolari: {d.get('foreign_policy')}\nDepozit: {'Ha '+d.get('deposit_amount','')+' '+d.get('deposit_currency','') if d.get('deposit_required') else 'Yo‘q'}\nXarita: {d.get('map_url') or '-'} | Lokatsiya: {d.get('location_visibility')}\nTavsif: {d['description']}\nE’lon beruvchi: {u['full_name']}\nTelefon: {u['phone']}\nTelegram ID: {m.from_user.id}"
 try:
  await bot.send_message(SUPERADMIN_ID,summary,reply_markup=inline([[InlineKeyboardButton(text='✅ Tasdiqlash',callback_data=f'listing:approve:{aid}'),InlineKeyboardButton(text='❌ Rad etish',callback_data=f'listing:reject:{aid}')]]))
  for fid in d.get('photos',[]): await bot.send_photo(SUPERADMIN_ID,fid,caption=f'E’lon #{aid}')
 except Exception as e: print('Admin listing notify error:',e)
 await m.answer(f'E’lon #{aid} tekshiruvga yuborildi.',reply_markup=main_menu(m.from_user.id))
@dp.message(ApartmentForm.photos)
async def photos_other(m): await m.answer('Rasm yuboring yoki /done bosing.')

@dp.callback_query(F.data.startswith('listing:'))
async def listing_decision(q):
 if not is_super(q.from_user.id): await q.answer('Faqat superadmin tasdiqlashi mumkin.',show_alert=True); return
 try: _,act,ss=q.data.split(':'); aid=int(ss)
 except Exception: await q.answer('Noto‘g‘ri so‘rov.',show_alert=True); return
 status='approved' if act=='approve' else 'rejected'; c=conn(); r=c.execute('SELECT creator_id FROM apartments WHERE id=?',(aid,)).fetchone()
 if not r: c.close(); await q.answer('E’lon topilmadi.',show_alert=True); return
 c.execute('UPDATE apartments SET status=?,reviewer_id=? WHERE id=?',(status,q.from_user.id,aid)); c.commit(); c.close(); log(q.from_user.id,'listing_'+status,str(aid))
 try: await q.message.edit_reply_markup(reply_markup=None)
 except Exception: pass
 try: await bot.send_message(r['creator_id'],f"E’lon #{aid} {'tasdiqlandi' if status=='approved' else 'rad etildi'}.")
 except Exception: pass
 await q.answer('Bajarildi')

def listing_manage_kb(aid,admin=False):
 rows=[[InlineKeyboardButton(text='👍',callback_data=f'vote:1:{aid}'),InlineKeyboardButton(text='👎',callback_data=f'vote:-1:{aid}'),InlineKeyboardButton(text='💬 Izohlar',callback_data=f'comments:{aid}')],[InlineKeyboardButton(text='📲 Bron qilish',callback_data=f'book:{aid}')]]
 if admin: rows.append([InlineKeyboardButton(text='🗑 O‘chirish',callback_data=f'del_listing:{aid}')])
 return inline(rows)
async def show_listings(target,filters=None,owner_id=None,manage=False):
 filters=filters or {}; where=["status='approved'"]; args=[]
 if owner_id is not None: where.append('creator_id=?'); args.append(owner_id); where.remove("status='approved'"); where.append('status IN (\'pending\',\'approved\',\'rejected\')')
 for k in ('region_id','district_id','place_id','property_type'):
  if filters.get(k) is not None: where.append(k+'=?'); args.append(filters[k])
 if filters.get('rooms'):
  if filters['rooms']=='5+': where.append("CAST(rooms AS INTEGER)>=5")
  else: where.append('rooms=?'); args.append(filters['rooms'])
 c=conn(); rs=c.execute('SELECT * FROM apartments WHERE '+' AND '.join(where)+' ORDER BY id DESC LIMIT 30',args).fetchall(); c.close()
 if not rs: await target.answer('Bu mezonlar bo‘yicha e’lon topilmadi.'); return
 for r in rs:
  try: ps=json.loads(r['photos'] or '[]')
  except Exception: ps=[]
  c=conn(); counts=c.execute('SELECT SUM(CASE WHEN vote=1 THEN 1 ELSE 0 END) likes,SUM(CASE WHEN vote=-1 THEN 1 ELSE 0 END) dislikes FROM listing_votes WHERE listing_id=?',(r['id'],)).fetchone(); cm=c.execute("SELECT COUNT(*) n FROM listing_comments WHERE listing_id=? AND status='active'",(r['id'],)).fetchone()['n']; c.close()
  txt=f"🏠 {r['title']} | #{r['id']}\nHolat: {r['status']}\nTuri: {'Dacha' if r['property_type']=='dacha' else 'Kvartira'}\nHudud: {loc_name(r['region_id'])}\nTuman: {loc_name(r['district_id']) if r['district_id'] else '-'}\nJK/joy: {loc_name(r['place_id']) if r['place_id'] else '-'}\nManzil: {'Aniq manzil bron tasdiqlangandan keyin yuboriladi' if r['location_visibility']=='exact' else r['address']}\nXona: {r['rooms']} | Maydon: {r['area']} m² | Qavat: {r['floor']}\nNarx: ${r['price']} / kun\n{r['description']}\n\n👍 {counts['likes'] or 0}  👎 {counts['dislikes'] or 0}  💬 {cm}\nBron maqsadlari: {', '.join({'stay':'Yashash','shoot':'Syomka','wedding':'To‘y','birthday':'Tug‘ilgan kun','family':'Oilaviy tadbir','seminar':'Seminar'}.get(x,x) for x in json.loads(r['allowed_purposes'] or DEFAULT_PURPOSES))}\nJoylashuv: {'aniq manzil bron tasdiqlangandan keyin yuboriladi' if r['location_visibility']=='exact' else 'taxminiy joylashuv'}\nXarita: {r['map_url'] if r['location_visibility']=='approximate' and r['map_url'] else 'Bron tasdiqlangach beriladi' if r['location_visibility']=='exact' else '-'}\nTelefon raqamlari bron savollaridan keyin shartlarga qarab ochiladi."
  admin=manage and (is_super(target.from_user.id) or is_staff(target.from_user.id))
  kb=listing_manage_kb(r['id'],admin)
  if ps: await target.answer_photo(ps[0],caption=txt,reply_markup=kb)
  else: await target.answer(txt,reply_markup=kb)
@dp.message(F.text=='📋 Barcha e’lonlar')
async def all_listings(m):
 if not is_registered(m.from_user.id): await m.answer('Avval /start orqali ro‘yxatdan o‘ting.'); return
 await show_listings(m)
@dp.message(F.text=='🗂 Mening e’lonlarim')
async def my_listings(m):
 if not is_registered(m.from_user.id): await m.answer('Avval /start.'); return
 c=conn(); rs=c.execute('SELECT id,title,status,price,created_at FROM apartments WHERE creator_id=? ORDER BY id DESC LIMIT 30',(m.from_user.id,)).fetchall(); c.close()
 if not rs: await m.answer('Hali e’lon joylamagansiz.'); return
 for r in rs: c2=conn(); v=c2.execute('SELECT SUM(CASE WHEN vote=1 THEN 1 ELSE 0 END) likes,SUM(CASE WHEN vote=-1 THEN 1 ELSE 0 END) dislikes FROM listing_votes WHERE listing_id=?',(r['id'],)).fetchone(); cm=c2.execute("SELECT COUNT(*) n FROM listing_comments WHERE listing_id=? AND status='active'",(r['id'],)).fetchone()['n']; c2.close(); await m.answer(f"#{r['id']} {r['title']}\nHolat: {r['status']}\nNarx: ${r['price']}\nSana: {r['created_at']}\n👍 {v['likes'] or 0} | 👎 {v['dislikes'] or 0} | 💬 {cm}",reply_markup=inline([[InlineKeyboardButton(text='Ko‘rish va boshqarish',callback_data=f'mylisting:{r["id"]}')],[InlineKeyboardButton(text='💲 Narxni o‘zgartirish',callback_data=f'mypricehelp:{r["id"]}')]]))
@dp.callback_query(F.data.startswith('mylisting:'))
async def mylisting(q):
 aid=int(q.data.split(':')[1]);
 if not can_manage(q.from_user.id,aid): await q.answer('Bu e’lon sizga tegishli emas.',show_alert=True); return
 c=conn(); r=c.execute('SELECT * FROM apartments WHERE id=?',(aid,)).fetchone(); c.close()
 if not r: await q.answer('Topilmadi.',show_alert=True); return
 await q.message.answer(f"#{aid} {r['title']}\nHolat: {r['status']}\nNarx: ${r['price']}\nManzil: {r['address']}",reply_markup=inline([[InlineKeyboardButton(text='🗑 E’lonni o‘chirish',callback_data=f'del_listing:{aid}')]])); await q.answer()
@dp.callback_query(F.data.startswith('del_listing:'))
async def delete_listing(q):
 aid=int(q.data.split(':')[1])
 if not can_manage(q.from_user.id,aid): await q.answer('Bu e’lonni boshqarishga ruxsatingiz yo‘q.',show_alert=True); return
 c=conn(); r=c.execute('SELECT title FROM apartments WHERE id=?',(aid,)).fetchone(); c.execute("UPDATE apartments SET status='deleted' WHERE id=?",(aid,)); c.commit(); c.close(); log(q.from_user.id,'listing_deleted',str(aid))
 try: await q.message.edit_text(f'E’lon #{aid} arxivlandi.')
 except Exception: await q.message.answer(f'E’lon #{aid} arxivlandi.')
 await q.answer('Bajarildi')


@dp.callback_query(F.data.startswith('mypricehelp:'))
async def my_price_help(q):
 aid=int(q.data.split(':')[1])
 if not can_manage(q.from_user.id,aid): await q.answer('Bu e’lon sizga tegishli emas.',show_alert=True); return
 await q.message.answer(f'Narxni o‘zgartirish uchun yuboring: /myprice {aid} YANGI_NARX')
 await q.answer()
@dp.message(Command('myprice'))
async def my_price(m):
 p=(m.text or '').split()
 if len(p)!=3 or not p[1].isdigit() or not re.fullmatch(r'\d+(\.\d{1,2})?',p[2]): await m.answer('Foydalanish: /myprice E’LON_ID YANGI_NARX'); return
 aid=int(p[1])
 if not can_manage(m.from_user.id,aid): await m.answer('Bu e’lonni boshqarishga ruxsatingiz yo‘q.'); return
 c=conn(); r=c.execute('SELECT price FROM apartments WHERE id=?',(aid,)).fetchone(); old=r['price'] if r else None; c.execute('UPDATE apartments SET price=?,status=CASE WHEN status=\'approved\' THEN status ELSE status END WHERE id=?',(p[2],aid)); c.commit(); c.close(); log(m.from_user.id,'listing_price_changed',f'{aid}:{old}->{p[2]}'); await m.answer(f'E’lon #{aid} narxi ${p[2]} ga o‘zgartirildi.')
@dp.message(Command('setprice'))
async def admin_set_price(m):
 if not is_super(m.from_user.id): await m.answer('Faqat superadmin.'); return
 p=(m.text or '').split()
 if len(p)!=3 or not p[1].isdigit() or not re.fullmatch(r'\d+(\.\d{1,2})?',p[2]): await m.answer('Foydalanish: /setprice E’LON_ID YANGI_NARX'); return
 aid=int(p[1]); c=conn(); r=c.execute('SELECT price FROM apartments WHERE id=?',(aid,)).fetchone()
 if not r: c.close(); await m.answer('E’lon topilmadi.'); return
 old=r['price']; c.execute('UPDATE apartments SET price=? WHERE id=?',(p[2],aid)); c.commit(); c.close(); log(m.from_user.id,'admin_price_changed',f'{aid}:{old}->{p[2]}'); await m.answer(f'E’lon #{aid}: ${old} → ${p[2]}')
@dp.message(Command('deletecomment'))
async def delete_comment(m):
 if not is_super(m.from_user.id): await m.answer('Faqat superadmin izohni o‘chira oladi.'); return
 p=(m.text or '').split()
 if len(p)!=2 or not p[1].isdigit(): await m.answer('Foydalanish: /deletecomment IZOH_ID'); return
 cid=int(p[1]); c=conn(); c.execute("UPDATE listing_comments SET status='deleted' WHERE id=?",(cid,)); n=c.execute('SELECT changes()').fetchone()[0]; c.commit(); c.close()
 if n: log(m.from_user.id,'comment_deleted',str(cid)); await m.answer('Izoh o‘chirildi.')
 else: await m.answer('Izoh ID topilmadi.')
@dp.message(Command('comments'))
async def admin_comments(m):
 if not is_super(m.from_user.id): return
 c=conn(); rs=c.execute("SELECT c.id,c.listing_id,c.comment,c.created_at,u.full_name FROM listing_comments c LEFT JOIN users u ON u.user_id=c.user_id WHERE c.status='active' ORDER BY c.id DESC LIMIT 20").fetchall(); c.close()
 if not rs: await m.answer('Faol izohlar yo‘q.'); return
 for r in rs: await m.answer(f"Izoh ID: {r['id']} | E’lon: #{r['listing_id']}\n{r['full_name'] or 'Foydalanuvchi'} | {r['created_at']}\n{r['comment']}\nO‘chirish: /deletecomment {r['id']}")

@dp.callback_query(F.data.startswith('vote:'))
async def vote(q):
 if not is_registered(q.from_user.id): await q.answer('Avval ro‘yxatdan o‘ting.',show_alert=True); return
 try: _,v,aid_s=q.data.split(':'); val=int(v); aid=int(aid_s)
 except Exception: await q.answer('Noto‘g‘ri so‘rov.',show_alert=True); return
 if val not in (-1,1): await q.answer('Noto‘g‘ri ovoz.',show_alert=True); return
 c=conn(); listing=c.execute("SELECT status FROM apartments WHERE id=?",(aid,)).fetchone()
 if not listing or listing['status']!='approved': c.close(); await q.answer('E’lon topilmadi.',show_alert=True); return
 old=c.execute('SELECT vote FROM listing_votes WHERE listing_id=? AND user_id=?',(aid,q.from_user.id)).fetchone()
 if old and old['vote']==val: c.execute('DELETE FROM listing_votes WHERE listing_id=? AND user_id=?',(aid,q.from_user.id)); msg='Ovozingiz bekor qilindi.'
 else: c.execute('INSERT INTO listing_votes(listing_id,user_id,vote,created_at) VALUES(?,?,?,?) ON CONFLICT(listing_id,user_id) DO UPDATE SET vote=excluded.vote,created_at=excluded.created_at',(aid,q.from_user.id,val,now())); msg='Ovozingiz saqlandi.'
 c.commit(); counts=c.execute('SELECT SUM(CASE WHEN vote=1 THEN 1 ELSE 0 END) likes,SUM(CASE WHEN vote=-1 THEN 1 ELSE 0 END) dislikes FROM listing_votes WHERE listing_id=?',(aid,)).fetchone(); c.close(); log(q.from_user.id,'listing_vote',f'{aid}:{val}')
 # Update the visible counters in the listing card when possible.
 try:
  current=q.message.caption or q.message.text or ''
  updated=re.sub(r'👍 \d+  👎 \d+',f"👍 {counts['likes'] or 0}  👎 {counts['dislikes'] or 0}",current)
  if q.message.photo: await q.message.edit_caption(caption=updated,reply_markup=q.message.reply_markup)
  elif q.message.text: await q.message.edit_text(updated,reply_markup=q.message.reply_markup)
 except Exception as e: print('Vote card update error:',e)
 await q.answer(f"{msg} 👍 {counts['likes'] or 0} | 👎 {counts['dislikes'] or 0}")
@dp.callback_query(F.data.startswith('comments:'))
async def comments_open(q,state):
 aid=int(q.data.split(':')[1]); c=conn(); listing=c.execute("SELECT id FROM apartments WHERE id=? AND status='approved'",(aid,)).fetchone(); rs=c.execute("SELECT c.comment,c.created_at,u.full_name FROM listing_comments c LEFT JOIN users u ON u.user_id=c.user_id WHERE c.listing_id=? AND c.status='active' ORDER BY c.id DESC LIMIT 10",(aid,)).fetchall(); c.close()
 if not listing: await q.answer('E’lon topilmadi.',show_alert=True); return
 if rs:
  text='💬 Oxirgi izohlar:\n\n'+'\n\n'.join(f"{x['full_name'] or 'Foydalanuvchi'} ({x['created_at']}):\n{x['comment']}" for x in rs)
 else: text='Hozircha izohlar yo‘q.'
 await q.message.answer(text,reply_markup=inline([[InlineKeyboardButton(text='✍️ Izoh yozish',callback_data=f'commentwrite:{aid}')]])); await q.answer()
@dp.callback_query(F.data.startswith('commentwrite:'))
async def comment_write_start(q,state):
 if not is_registered(q.from_user.id): await q.answer('Avval ro‘yxatdan o‘ting.',show_alert=True); return
 aid=int(q.data.split(':')[1]); await state.update_data(comment_listing_id=aid); await state.set_state(CommentForm.text); await q.message.answer('Izohingizni yozing (2–700 belgi). Bekor qilish: /cancel'); await q.answer()
@dp.message(CommentForm.text)
async def comment_save(m,state):
 txt=(m.text or '').strip(); d=await state.get_data(); aid=d.get('comment_listing_id')
 if not aid or len(txt)<2 or len(txt)>700: await m.answer('Izoh 2–700 belgi bo‘lishi kerak. Qayta yozing yoki /cancel.'); return
 c=conn(); r=c.execute("SELECT id FROM apartments WHERE id=? AND status='approved'",(aid,)).fetchone()
 if not r: c.close(); await state.clear(); await m.answer('E’lon endi mavjud emas.'); return
 cur=c.execute("INSERT INTO listing_comments(listing_id,user_id,comment,status,created_at) VALUES(?,?,?,'active',?)",(aid,m.from_user.id,txt,now())); cid=cur.lastrowid; c.commit(); c.close(); log(m.from_user.id,'listing_comment',f'{aid}:{cid}'); await state.clear(); await m.answer('✅ Izohingiz joylandi.',reply_markup=main_menu(m.from_user.id))

@dp.message(F.text=='🔎 Kvartira qidirish')
async def search_start(m):
 if not is_registered(m.from_user.id): await m.answer('Avval /start orqali ro‘yxatdan o‘ting.'); return
 await m.answer('Qidiruv turini tanlang:',reply_markup=inline([[InlineKeyboardButton(text='Hudud bo‘yicha',callback_data='search:region')],[InlineKeyboardButton(text='Xonalar soni',callback_data='search:rooms')],[InlineKeyboardButton(text='JK bo‘yicha',callback_data='search:complex')],[InlineKeyboardButton(text='Dachalar',callback_data='search:dacha')],[InlineKeyboardButton(text='Barcha e’lonlar',callback_data='search:all')]]))
@dp.callback_query(F.data.startswith('search:'))
async def search_callbacks(q):
 t=q.data.split(':')[1]
 if t=='all': await show_listings(q.message); await q.answer(); return
 if t in ('region','dacha'):
  await q.message.answer('Hududni tanlang:',reply_markup=loc_keyboard(locs('region'),'sdacharegion' if t=='dacha' else 'sregion'))
 elif t=='rooms': await q.message.answer('Xonalar sonini tanlang:',reply_markup=inline([[InlineKeyboardButton(text=x,callback_data=f'srooms:{x}')] for x in ['1','2','3','4','5+']]))
 elif t=='complex': await q.message.answer('Hududni tanlang:',reply_markup=loc_keyboard(locs('region'),'scomplexregion'))
 await q.answer()
@dp.callback_query(F.data.startswith('sregion:'))
async def search_region(q):
 rid=int(q.data.split(':')[1]); await q.message.answer('Tuman yoki shaharni tanlang:',reply_markup=loc_keyboard(locs('district',rid)+locs('city',rid),'sdistrict',extra=('Hududdagi barcha e’lonlar',f'sregionall:{rid}'))); await q.answer()
@dp.callback_query(F.data.startswith('sregionall:'))
async def search_region_all(q): await show_listings(q.message,{'region_id':int(q.data.split(':')[1])}); await q.answer()
@dp.callback_query(F.data.startswith('sdistrict:'))
async def search_district(q): await show_listings(q.message,{'district_id':int(q.data.split(':')[1])}); await q.answer()
@dp.callback_query(F.data.startswith('sdacharegion:'))
async def search_dacha_region(q):
 rid=int(q.data.split(':')[1]); await q.message.answer('Dacha joyini tanlang:',reply_markup=loc_keyboard(locs('dacha',rid),'sdachaplace')); await q.answer()
@dp.callback_query(F.data.startswith('sdachaplace:'))
async def search_dacha_place(q): await show_listings(q.message,{'place_id':int(q.data.split(':')[1]),'property_type':'dacha'}); await q.answer()
@dp.callback_query(F.data.startswith('scomplexregion:'))
async def search_complex_region(q):
 rid=int(q.data.split(':')[1]); await q.message.answer('Tumanni tanlang:',reply_markup=loc_keyboard(locs('district',rid),'scomplexdistrict')); await q.answer()
@dp.callback_query(F.data.startswith('scomplexdistrict:'))
async def search_complex_district(q):
 did=int(q.data.split(':')[1]); await q.message.answer('JKni tanlang:',reply_markup=loc_keyboard(locs('complex',did),'splace')); await q.answer()
@dp.callback_query(F.data.startswith('splace:'))
async def search_place(q): await show_listings(q.message,{'place_id':int(q.data.split(':')[1])}); await q.answer()
@dp.callback_query(F.data.startswith('srooms:'))
async def search_rooms(q): await show_listings(q.message,{'rooms':q.data.split(':',1)[1]}); await q.answer()

PURPOSE_LABELS={'stay':'Yashash uchun','shoot':'Syomka / fotosessiya','wedding':'To‘y / nikoh marosimi','birthday':'Tug‘ilgan kun / bayram','family':'Oilaviy tadbir / mehmondorchilik','seminar':'Seminar / biznes uchrashuv'}
def get_listing(aid):
 c=conn(); r=c.execute('SELECT * FROM apartments WHERE id=?',(aid,)).fetchone(); c.close(); return r
async def booking_ask_purpose(target,state,aid):
 r=get_listing(aid)
 try: allowed=json.loads(r['allowed_purposes'] or DEFAULT_PURPOSES)
 except Exception: allowed=['stay']
 rows=[[InlineKeyboardButton(text=PURPOSE_LABELS[x],callback_data=f'bookpurpose:{aid}:{x}')] for x in allowed if x in PURPOSE_LABELS]
 if not rows: await target.answer('Bu e’londa bron maqsadlari belgilanmagan. Hamkor bilan bog‘laning.'); return
 await target.answer('Uy sizga nima maqsadda kerak?',reply_markup=inline(rows)); await state.set_state(BookingForm.purpose)
@dp.callback_query(F.data.startswith('book:'))
async def booking_start(q,state):
 if not is_registered(q.from_user.id): await q.answer('Avval ro‘yxatdan o‘ting.',show_alert=True); return
 try: aid=int(q.data.split(':')[1])
 except: await q.answer('E’lon ID noto‘g‘ri.',show_alert=True); return
 r=get_listing(aid)
 if not r or r['status']!='approved': await q.answer('Bu e’lon mavjud emas.',show_alert=True); return
 if r['creator_id']==q.from_user.id: await q.answer('O‘zingizning e’loningizni bron qila olmaysiz.',show_alert=True); return
 await state.clear(); await state.update_data(listing_id=aid,answers_count=0)
 await booking_ask_purpose(q.message,state,aid); await q.answer()
@dp.callback_query(F.data.startswith('bookpurpose:'))
async def booking_purpose(q,state):
 try: _,aid_s,purpose=q.data.split(':'); aid=int(aid_s)
 except: await q.answer('Noto‘g‘ri tanlov.',show_alert=True); return
 r=get_listing(aid)
 if not r or r['status']!='approved': await q.answer('E’lon topilmadi.',show_alert=True); return
 await state.update_data(purpose=purpose,answers_count=1)
 if purpose=='stay' and int(r['zags_required'] or 0)==1: await q.message.answer('⚠️ Muhim: ushbu uy faqat ZAGS (nikoh guvohnomasi) mavjud bo‘lgan mijozlarga ijaraga beriladi.')
 await q.message.answer('Qaysi sana kerak? YYYY-MM-DD formatida kiriting. Masalan: 2026-12-25'); await state.set_state(BookingForm.date); await q.answer()
@dp.message(BookingForm.date)
async def booking_date(m,state):
 v=(m.text or '').strip()
 try: datetime.strptime(v,'%Y-%m-%d')
 except ValueError: await m.answer('Sanani YYYY-MM-DD formatida kiriting.'); return
 await state.update_data(booking_date=v,answers_count=2)
 d=await state.get_data(); r=get_listing(d['listing_id'])
 prompt='Necha soat yoki necha kun kerak? Boshlanish va tugash vaqtini ham yozing.' if d['purpose']!='stay' else 'Necha kun qolmoqchisiz? Kelish vaqtingizni ham yozing.'
 await m.answer(prompt); await state.set_state(BookingForm.duration)
@dp.message(BookingForm.duration)
async def booking_duration(m,state):
 v=(m.text or '').strip()
 if len(v)<2 or len(v)>150: await m.answer('Muddat va vaqtni aniqroq yozing.'); return
 await state.update_data(duration=v); await m.answer('Jami necha kishi keladi?'); await state.set_state(BookingForm.guests)
@dp.message(BookingForm.guests)
async def booking_guests(m,state):
 v=(m.text or '').strip()
 if not re.fullmatch(r'\d{1,3}',v) or int(v)<1: await m.answer('Odamlar sonini raqamda kiriting.'); return
 await state.update_data(guests=v); d=await state.get_data()
 if d['purpose']=='stay':
  r=get_listing(d['listing_id'])
  await m.answer('ZAGS (nikoh guvohnomasi) bormi?',reply_markup=inline([[InlineKeyboardButton(text='HA',callback_data='bookzags:yes')],[InlineKeyboardButton(text='YO‘Q',callback_data='bookzags:no')]])); await state.set_state(BookingForm.zags)
 else:
  await m.answer('Tadbir/syomkada qatnashuvchilar kimlar va qanday tarkibda?'); await state.set_state(BookingForm.composition)
@dp.callback_query(F.data.startswith('bookzags:'))
async def booking_zags(q,state):
 val=q.data.split(':')[1]
 await state.update_data(zags=val); d=await state.get_data(); r=get_listing(d['listing_id'])
 if val=='no' and r['zags_required']:
  await q.message.answer('⚠️ Ushbu uy faqat ZAGS guvohnomasi bilan ijaraga beriladi. Sizning qiziqish bildirganingiz hamkorga yuboriladi, lekin hamkorning raqami sizga ochilmaydi.')
 await q.message.answer('Necha nafar katta va necha nafar bola? Kimlar bo‘lib kelasiz?'); await state.set_state(BookingForm.composition); await q.answer()
@dp.message(BookingForm.composition)
async def booking_composition(m,state):
 v=(m.text or '').strip()
 if len(v)<2 or len(v)>300: await m.answer('Tarkibni qisqacha yozing.'); return
 await state.update_data(composition=v); await m.answer('Fuqaroligingiz: O‘zbekiston yoki chet el fuqarosi?',reply_markup=inline([[InlineKeyboardButton(text='O‘zbekiston',callback_data='bookcit:uz')],[InlineKeyboardButton(text='Chet el fuqarosi',callback_data='bookcit:foreign')]])); await state.set_state(BookingForm.citizenship)
@dp.callback_query(F.data.startswith('bookcit:'))
async def booking_citizenship(q,state):
 v=q.data.split(':')[1]; d=await state.get_data(); r=get_listing(d.get('listing_id'))
 if not r: await state.clear(); await q.answer('E’lon topilmadi.',show_alert=True); return
 await state.update_data(citizenship=v)
 if v=='foreign':
  if r['foreign_policy']=='no':
   await state.clear(); await q.message.answer('Afsuski, hamkor bu uyga chet el fuqarolarini qabul qilmaydi.'); await q.answer(); return
  if r['foreign_policy']=='agree': await q.message.answer('ℹ️ Hamkor chet el fuqarolarini faqat oldindan kelishuv bilan qabul qiladi. So‘rovingiz hamkorga yuboriladi.')
  await q.message.answer('Qaysi davlat fuqarosisiz?'); await state.set_state(BookingForm.country)
 else: await state.update_data(country=''); await q.message.answer('Qo‘shimcha izoh bo‘lsa yozing, bo‘lmasa - yuboring.'); await state.set_state(BookingForm.details)
 await q.answer()
@dp.message(BookingForm.country)
async def booking_country(m,state):
 v=(m.text or '').strip()
 if len(v)<2 or len(v)>80: await m.answer('Davlat nomini kiriting.'); return
 await state.update_data(country=v); await m.answer('Qo‘shimcha izoh bo‘lsa yozing, bo‘lmasa - yuboring.'); await state.set_state(BookingForm.details)
@dp.message(BookingForm.details)
async def booking_finish(m,state):
 d=await state.get_data(); details=(m.text or '').strip()
 if len(details)>500: await m.answer('Izoh 500 belgidan oshmasin.'); return
 aid=d['listing_id']; r=get_listing(aid)
 if not r or r['status']!='approved': await state.clear(); await m.answer('E’lon topilmadi.'); return
 if d.get('citizenship')=='foreign' and r['foreign_policy']=='no':
  await m.answer('Afsuski, hamkor ushbu uyga chet el fuqarolarini qabul qilmaydi. So‘rovingiz yuborilmadi.'); log(m.from_user.id,'booking_blocked_foreign',str(aid)); await state.clear(); return
 await state.update_data(details=details)
 deposit=int(r['deposit_required'] or 0); amount=r['deposit_amount'] or ''; currency=r['deposit_currency'] or 'USD'
 dep=f"{amount} {currency}" if deposit else 'Talab qilinmaydi'
 await m.answer(f"📋 So‘rovingizni tasdiqlang.\nE’lon: {r['title']}\nMaqsad: {PURPOSE_LABELS.get(d['purpose'],d['purpose'])}\nSana: {d['booking_date']}\nMuddat: {d['duration']}\nOdamlar: {d['guests']}\nDepozit: {dep}\n\nTasdiqlaysizmi?",reply_markup=inline([[InlineKeyboardButton(text='✅ So‘rovni yuborish',callback_data='booksubmit:yes'),InlineKeyboardButton(text='❌ Bekor qilish',callback_data='booksubmit:no')]]))
 await state.set_state(BookingForm.confirm)
@dp.callback_query(F.data.startswith('booksubmit:'))
async def booking_submit(q,state):
 log(q.from_user.id,'booksubmit_pressed',q.data)
 if q.data.endswith(':no'):
  await state.clear(); await q.answer('Bekor qilindi'); await q.message.answer('Bron so‘rovi bekor qilindi.'); return
 await q.answer('⏳ So‘rov yuborilmoqda...')
 try: await q.message.edit_reply_markup(reply_markup=None)
 except Exception: pass
 try:
  d=await state.get_data(); aid=d.get('listing_id')
  if not aid or not d.get('purpose') or not d.get('booking_date'):
   await state.clear(); await q.message.answer('⚠️ Anketa ma’lumotlari topilmadi (bot qayta ishga tushgan bo‘lishi mumkin). Bronni boshidan boshlang.'); return
  r=get_listing(aid); client=user_row(q.from_user.id)
  if not r or r['status']!='approved' or not client:
   await state.clear(); await q.message.answer('E’lon yoki mijoz topilmadi.'); return
  zags=d.get('zags',''); zags_mismatch=(d.get('purpose')=='stay' and int(r['zags_required'] or 0)==1 and zags!='yes')
  deposit=int(r['deposit_required'] or 0); amount=r['deposit_amount'] or ''; currency=r['deposit_currency'] or 'USD'
  c=conn(); cur=c.execute("INSERT INTO bookings(listing_id,client_id,owner_id,purpose,booking_date,duration,guests,zags,composition,citizenship,country,details,status,deposit_required,deposit_amount,deposit_currency,created_at,phone_share) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(aid,q.from_user.id,r['creator_id'],d['purpose'],d['booking_date'],d.get('duration',''),d.get('guests',''),zags,d.get('composition',''),d.get('citizenship',''),d.get('country',''),d.get('details',''),'new',deposit,amount,currency,now(),0 if zags_mismatch else 1)); bid=cur.lastrowid; c.commit(); c.close()
  log(q.from_user.id,'booking_request',f'id={bid};listing={aid};purpose={d["purpose"]};zags={zags}')
  username=f"@{q.from_user.username}" if q.from_user.username else 'username yo‘q'
  profile=f'<a href="tg://user?id={q.from_user.id}">Telegram profili</a>'
  deptext=f"{amount} {currency}" if deposit else 'Talab qilinmaydi'
  msg=(f"📩 YANGI QIZIQISH / BRON SO‘ROVI #{bid}\nE’lon: #{aid} {r['title']}\nMaqsad: {PURPOSE_LABELS.get(d['purpose'],d['purpose'])}\nSana: {d['booking_date']}\nMuddat/vaqt: {d.get('duration','-')}\nOdamlar: {d.get('guests','-')}\nTarkib: {d.get('composition','-')}\nZAGS: {'BOR' if zags=='yes' else 'YO‘Q' if zags=='no' else '-'}\nHamkor ZAGS talabi: {'majburiy' if r['zags_required'] else 'talab qilinmaydi'}\nChet el fuqarolari siyosati: {r['foreign_policy']}\nFuqarolik: {d.get('citizenship','-')} {d.get('country','')}\nIzoh: {d.get('details','-')}\nMijoz: {client['full_name']}\nTelefon: {client['phone']}\nTelegram: {username} | ID: {q.from_user.id} | @@PROFILE@@\nDepozit: {deptext}\nVaqt: {now()}")
  msg=msg.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('@@PROFILE@@',profile)
  kb=inline([[InlineKeyboardButton(text='✅ Tasdiqlash',callback_data=f'bookingdecision:approve:{bid}'),InlineKeyboardButton(text='❌ Rad etish',callback_data=f'bookingdecision:reject:{bid}')]])
  for recipient in dict.fromkeys([r['creator_id'],SUPERADMIN_ID]):
   try: await bot.send_message(recipient,msg,parse_mode='HTML',reply_markup=kb)
   except Exception as e:
    print('Booking notification error:',recipient,e)
    try: await bot.send_message(SUPERADMIN_ID,f'⚠️ Bron #{bid} xabari {recipient} ga yetmadi: {str(e)[:200]}')
    except Exception: pass
  if zags_mismatch:
   await q.message.answer('✅ Qiziqishingiz hamkorga yuborildi. ZAGS talabiga mos kelmagani sababli hamkorning raqami sizga ko‘rsatilmaydi. Hamkor siz bilan bog‘lanishi mumkin.')
  else:
   owner=user_row(r['creator_id']); owner_phone=(owner['phone'] if owner else '') or r['phone_number'] or ''
   await q.message.answer(f"✅ So‘rovingiz #{bid} yuborildi.\nHamkor raqami: {owner_phone or 'Hozircha mavjud emas'}\nDepozit: {deptext}")
  await state.clear()
 except Exception as e:
  print('BOOKING SUBMIT ERROR:',repr(e))
  await q.message.answer('❌ So‘rovni yuborishda xato bo‘ldi. Iltimos, keyinroq urinib ko‘ring.')
  try: await bot.send_message(SUPERADMIN_ID,f'⚠️ Bron xatosi: {type(e).__name__}: {str(e)[:300]}')
  except Exception: pass
@dp.callback_query(F.data.startswith('bookingdecision:'))
async def booking_decision(q,state):
 try: _,action,bid_s=q.data.split(':'); bid=int(bid_s)
 except: await q.answer('Noto‘g‘ri so‘rov.',show_alert=True); return
 c=conn(); b=c.execute('SELECT * FROM bookings WHERE id=?',(bid,)).fetchone()
 if not b: c.close(); await q.answer('Bron so‘rovi topilmadi.',show_alert=True); return
 if q.from_user.id not in (b['owner_id'],SUPERADMIN_ID): c.close(); await q.answer('Faqat e’lon hamkori yoki superadmin.',show_alert=True); return
 if b['status']!='new': c.close(); await q.answer('Bu so‘rov allaqachon ko‘rib chiqilgan.',show_alert=True); return
 status='approved' if action=='approve' else 'rejected'
 cur=c.execute("UPDATE bookings SET status=? WHERE id=? AND status='new'",(status,bid)); ok=cur.rowcount; c.commit(); c.close()
 if not ok: await q.answer('Bu so‘rov allaqachon ko‘rib chiqilgan.',show_alert=True); return
 log(q.from_user.id,'booking_'+status,str(bid))
 listing=get_listing(b['listing_id'])
 if status=='rejected':
  try: await bot.send_message(b['client_id'],f'❌ #{bid} so‘rovingiz hamkor tomonidan rad etildi.')
  except Exception: pass
  await q.message.edit_reply_markup(reply_markup=None); await q.answer('Rad etildi'); return
 owner=user_row(b['owner_id']); owner_phone=(owner['phone'] if owner else '') or (listing['phone_number'] if listing else '')
 text=f'✅ #{bid} so‘rovingiz tasdiqlandi.'
 if b['phone_share']: text+=f"\nHamkor telefoni: {owner_phone or 'Mavjud emas'}"
 if listing and listing['location_visibility']=='exact' and listing['map_url']: text+=f"\nAniq lokatsiya: {listing['map_url']}"
 text+='\nPasport ma’lumotlari / hujjatlarini yuborishingiz mumkin. Buyruq: /passport '+str(bid)
 try: await bot.send_message(b['client_id'],text)
 except Exception: pass
 await q.message.edit_reply_markup(reply_markup=None); await q.answer('Bron tasdiqlandi')


@dp.message(Command('passport'))
async def passport_start(m,state):
 p=(m.text or '').split()
 if len(p)!=2 or not p[1].isdigit(): await m.answer('Foydalanish: /passport BRON_ID'); return
 bid=int(p[1]); c=conn(); b=c.execute("SELECT id FROM bookings WHERE id=? AND client_id=? AND status='approved'",(bid,m.from_user.id)).fetchone(); c.close()
 if not b: await m.answer('Faqat tasdiqlangan bron uchun hujjat yuborish mumkin.'); return
 await state.update_data(passport_booking_id=bid); await state.set_state(BookingForm.passport); await m.answer('Pasport rasmini yoki faylini yuboring. Telegramda qabul qiluvchi hujjatni saqlashi yoki skrinshot olishi mumkin.')
@dp.message(BookingForm.passport,F.photo)
async def passport_photo(m,state): await passport_forward(m,state)
@dp.message(BookingForm.passport,F.document)
async def passport_document(m,state): await passport_forward(m,state)
async def passport_forward(m,state):
 d=await state.get_data(); bid=d.get('passport_booking_id'); c=conn(); b=c.execute("SELECT * FROM bookings WHERE id=? AND client_id=? AND status='approved'",(bid,m.from_user.id)).fetchone(); c.close()
 if not b: await m.answer('Tasdiqlangan bron topilmadi.'); await state.clear(); return
 for recipient in dict.fromkeys([b['owner_id'],SUPERADMIN_ID]):
  try: await bot.forward_message(recipient,m.chat.id,m.message_id)
  except Exception as e: print('Passport forward error:',e)
 await m.answer('Hujjat hamkor va superadminga yuborildi. Telegramda qabul qiluvchi uni saqlashi yoki skrinshot olishi mumkin.'); await state.clear()
@dp.message(Command('pending'))
async def pending(m):
 if not is_super(m.from_user.id): return
 c=conn(); rs=c.execute("SELECT * FROM apartments WHERE status='pending' ORDER BY id DESC").fetchall(); c.close()
 if not rs: await m.answer('Kutilayotgan e’lonlar yo‘q.'); return
 for r in rs: await m.answer(f"#{r['id']} {r['title']}\nNarx: ${r['price']}\nBeruvchi ID: {r['creator_id']}\nTel: {r['phone_number']}\nSana: {r['created_at']}",reply_markup=inline([[InlineKeyboardButton(text='Tasdiqlash',callback_data=f"listing:approve:{r['id']}"),InlineKeyboardButton(text='Rad etish',callback_data=f"listing:reject:{r['id']}")]]))
@dp.message(Command('alllistings'))
async def all_admin_listings(m):
 if not is_super(m.from_user.id): return
 c=conn(); rs=c.execute('SELECT id,title,status,price,creator_id,created_at FROM apartments ORDER BY id DESC LIMIT 30').fetchall(); c.close()
 if not rs: await m.answer('E’lonlar yo‘q.'); return
 for r in rs: await m.answer(f"#{r['id']} {r['title']}\nHolat: {r['status']}\nNarx: ${r['price']}\nBeruvchi: {r['creator_id']}\nSana: {r['created_at']}",reply_markup=inline([[InlineKeyboardButton(text='O‘chirish/arxivlash',callback_data=f"del_listing:{r['id']}")]]))
@dp.message(Command('setphone'))
async def set_phone(m):
 if not is_super(m.from_user.id): return
 p=(m.text or '').split(maxsplit=2)
 if len(p)!=3 or not p[1].isdigit(): await m.answer('Foydalanish: /setphone E’LON_ID +998901234567'); return
 c=conn(); c.execute('UPDATE apartments SET phone_number=? WHERE id=?',(p[2],int(p[1]))); n=c.execute('SELECT changes()').fetchone()[0]; c.commit(); c.close()
 if n: log(m.from_user.id,'set_listing_phone',p[1]); await m.answer('Telefon yangilandi.')
 else: await m.answer('E’lon ID topilmadi.')
@dp.message(Command('addadmin'))
async def add_admin(m):
 if not is_super(m.from_user.id): return
 p=(m.text or '').split()
 if len(p)!=2 or not p[1].isdigit(): await m.answer('Foydalanish: /addadmin ID'); return
 c=conn(); c.execute('INSERT OR IGNORE INTO staff(user_id,added_at) VALUES(?,?)',(int(p[1]),now())); c.commit(); c.close(); log(m.from_user.id,'add_staff',p[1]); await m.answer('Xodim qo‘shildi.')
@dp.message(Command('admins'))
async def admins(m):
 if not is_super(m.from_user.id): return
 c=conn(); rs=c.execute('SELECT user_id FROM staff ORDER BY user_id').fetchall(); c.close(); await m.answer('\n'.join(str(x['user_id']) for x in rs) if rs else 'Hozircha xodimlar yo‘q.')
@dp.message(Command('removeadmin'))
async def remove_admin(m):
 if not is_super(m.from_user.id): return
 p=(m.text or '').split()
 if len(p)!=2 or not p[1].isdigit(): await m.answer('Foydalanish: /removeadmin ID'); return
 c=conn(); c.execute('DELETE FROM staff WHERE user_id=?',(int(p[1]),)); c.commit(); c.close(); log(m.from_user.id,'remove_staff',p[1]); await m.answer('Xodim o‘chirildi.')
@dp.message(Command('logs'))
async def logs(m):
 if not is_super(m.from_user.id): return
 c=conn(); rs=c.execute('SELECT * FROM audit_log ORDER BY id DESC LIMIT 20').fetchall(); c.close()
 if not rs: await m.answer('Tarix bo‘sh.'); return
 text='\n'.join(f"{r['created_at']} | {r['user_id']} | {r['action']} | {str(r['details'] or '')[:60]}" for r in rs)
 for i in range(0,len(text),3500): await m.answer(text[i:i+3500])
@dp.errors()
async def on_error(event: ErrorEvent):
 print('HANDLER ERROR:',repr(event.exception))
 try: await bot.send_message(SUPERADMIN_ID,f'⚠️ Bot xatosi: {type(event.exception).__name__}: {str(event.exception)[:300]}')
 except Exception: pass
 return True
@dp.message()
async def fallback(m):
 if not is_registered(m.from_user.id): await m.answer('Avval /start orqali ro‘yxatdan o‘ting.'); return
 await m.answer('Menyudagi tugmalardan foydalaning yoki /start bosing.',reply_markup=main_menu(m.from_user.id))

async def main():
 init_db(); print('STAYLUX INTEL bot ishga tushdi'); await dp.start_polling(bot)
if __name__=='__main__': asyncio.run(main())
