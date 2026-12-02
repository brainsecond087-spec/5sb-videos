"""Jetkassa çıxarış sorğu botu."""

import json
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path

import telebot
from telebot.apihelper import ApiTelegramException
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

BASE_DIR = Path(__file__).resolve().parent


def load_env_file(path):
    """.env faylını oxuyur (əlavə kitabxana lazım deyil). Mövcud dəyişənləri əzmir."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file(BASE_DIR / ".env")

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
DB_PATH = os.environ.get("DB_PATH", str(BASE_DIR / "bot.db"))

if not BOT_TOKEN or BOT_TOKEN == "TOKEN_BURAYA":
    raise SystemExit("BOT_TOKEN təyin edilməyib. .env faylını yoxlayın.")
if not ADMIN_ID:
    raise SystemExit("ADMIN_ID təyin edilməyib. .env faylını yoxlayın.")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("jetkassa")

bot = telebot.TeleBot(BOT_TOKEN)

# ---------------------------------------------------------------- Mətnlər

WELCOME_MSG = (
    "Salam! Jetkassa çıxarış xidmətinə xoş gəlmisiniz\n\n"
    "Hesabınızdan pul çıxarmaq üçün 3 məlumatı ardıcıl göndərin.\n\n"
    "Operatorla birbaşa danışmaq üçün «operator» yazın.\n"
    "Sorğunu ləğv etmək üçün /cancel yazın.\n\n"
    "1️⃣ Çıxarış kodunu yazın:"
)
STEP1 = "2️⃣ 1xbet ID nömrənizi yazın (yalnız rəqəm):"
STEP2 = "3️⃣ Kartın nömrəsini yazın (16 rəqəm):"

# ---------------------------------------------------------------- Baza

_db_lock = threading.Lock()
_db = sqlite3.connect(DB_PATH, check_same_thread=False)
_db.row_factory = sqlite3.Row


def db_init():
    with _db_lock, _db:
        _db.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                chat_id INTEGER PRIMARY KEY,
                step INTEGER NOT NULL,
                answers TEXT NOT NULL
            )"""
        )
        _db.execute(
            """CREATE TABLE IF NOT EXISTS requests (
                rid TEXT PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                first_name TEXT,
                last_name TEXT,
                username TEXT,
                code TEXT,
                xbet_id TEXT,
                card TEXT,
                status TEXT NOT NULL DEFAULT 'new',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )"""
        )


def db_exec(sql, params=()):
    with _db_lock, _db:
        return _db.execute(sql, params)


def db_one(sql, params=()):
    with _db_lock:
        return _db.execute(sql, params).fetchone()


def db_all(sql, params=()):
    with _db_lock:
        return _db.execute(sql, params).fetchall()


def get_session(chat_id):
    row = db_one("SELECT step, answers FROM sessions WHERE chat_id = ?", (chat_id,))
    if not row:
        return None
    return {"step": row["step"], "answers": json.loads(row["answers"])}


def save_session(chat_id, step, answers):
    db_exec(
        "INSERT OR REPLACE INTO sessions (chat_id, step, answers) VALUES (?, ?, ?)",
        (chat_id, step, json.dumps(answers)),
    )


def delete_session(chat_id):
    db_exec("DELETE FROM sessions WHERE chat_id = ?", (chat_id,))


def get_request(rid):
    return db_one("SELECT * FROM requests WHERE rid = ?", (rid,))


def set_status(rid, status):
    db_exec(
        "UPDATE requests SET status = ?, updated_at = ? WHERE rid = ?",
        (status, int(time.time()), rid),
    )


# ---------------------------------------------------------------- Köməkçilər


def safe_send(chat_id, text, **kwargs):
    """Mesaj göndərir; istifadəçi botu bloklayıbsa və s. botu çökdürmür."""
    try:
        return bot.send_message(chat_id, text, **kwargs)
    except ApiTelegramException as e:
        log.warning("Mesaj göndərilmədi (chat_id=%s): %s", chat_id, e)
    except Exception:
        log.exception("Mesaj göndərilərkən gözlənilməz xəta (chat_id=%s)", chat_id)
    return None


def safe_answer(call, text):
    try:
        bot.answer_callback_query(call.id, text)
    except Exception as e:
        log.warning("Callback cavablanmadı: %s", e)


def user_label(u):
    name = ((u.first_name or "") + " " + (u.last_name or "")).strip()
    return name or "-"


def is_admin(user_id):
    return user_id == ADMIN_ID


def admin_markup(rid, noted):
    markup = InlineKeyboardMarkup()
    buttons = []
    if not noted:
        buttons.append(InlineKeyboardButton("📝 Qeydə alındı", callback_data="noted_" + rid))
    buttons.append(InlineKeyboardButton("✅ Təsdiqləndi", callback_data="confirm_" + rid))
    markup.row(*buttons)
    return markup


def format_request(r):
    return (
        "📋 Yeni çıxarış sorğusu!\n\n"
        + "👤İstifadəçi: " + ((r["first_name"] or "") + " " + (r["last_name"] or "")).strip() + "\n"
        + "🆔 Username: @" + (r["username"] or "yoxdur") + "\n"
        + "🔢 Telegram ID: " + str(r["chat_id"]) + "\n\n"
        + "1️⃣ Çıxarış kodu: " + (r["code"] or "") + "\n"
        + "2️⃣ 1xbet ID: " + (r["xbet_id"] or "") + "\n"
        + "3️⃣ Kart nömrəsi: " + (r["card"] or "")
    )


# ---------------------------------------------------------------- Əmrlər


@bot.message_handler(commands=["start"])
def start(message):
    save_session(message.chat.id, 0, [])
    safe_send(message.chat.id, WELCOME_MSG)


@bot.message_handler(commands=["cancel"])
def cancel(message):
    delete_session(message.chat.id)
    safe_send(message.chat.id, "❎ Sorğu ləğv edildi. Yeni sorğu üçün /start yazın.")


@bot.message_handler(commands=["gozleyen"], func=lambda m: is_admin(m.from_user.id))
def pending(message):
    """Admin üçün: təsdiqlənməmiş sorğuları yenidən göndərir (məs. restartdan sonra)."""
    rows = db_all(
        "SELECT * FROM requests WHERE status != 'confirmed' ORDER BY created_at"
    )
    if not rows:
        safe_send(message.chat.id, "✅ Gözləyən sorğu yoxdur.")
        return
    safe_send(message.chat.id, "⏳ Gözləyən sorğular: " + str(len(rows)))
    for r in rows:
        noted = r["status"] == "noted"
        text = format_request(r) + ("\n\n📝 QEYDƏ ALINIB" if noted else "")
        safe_send(message.chat.id, text, reply_markup=admin_markup(r["rid"], noted))


@bot.message_handler(func=lambda m: m.text and m.text.strip().lower() == "operator")
def operator_request(message):
    safe_send(message.chat.id, "⏳ Operator tezliklə sizinlə əlaqə saxlayacaq. Gözləyin...")
    safe_send(
        ADMIN_ID,
        "📞 Operator çağırışı!\n\n"
        + "İstifadəçi: " + user_label(message.from_user) + "\n"
        + "Username: @" + (message.from_user.username or "yoxdur") + "\n"
        + "ID: " + str(message.chat.id),
    )


# ---------------------------------------------------------------- Sorğu addımları


@bot.message_handler(
    content_types=["text", "photo", "sticker", "document", "voice", "video", "audio", "contact", "location"]
)
def handle_answers(message):
    chat_id = message.chat.id
    session = get_session(chat_id)

    if session is None:
        safe_send(chat_id, "Zəhmət olmasa /start yazın.")
        return

    if message.content_type != "text" or not message.text:
        safe_send(chat_id, "❌ Zəhmət olmasa məlumatı mətn şəklində yazın.")
        return

    text = message.text.strip()
    if text.startswith("/"):
        safe_send(chat_id, "❌ Naməlum əmr. Yeni sorğu üçün /start, ləğv üçün /cancel yazın.")
        return

    step = session["step"]
    answers = session["answers"]

    if step == 0:
        code = text.replace(" ", "")
        if not code.isalnum() or not (3 <= len(code) <= 32):
            safe_send(chat_id, "❌ Çıxarış kodu düzgün deyil. Yalnız hərf və rəqəm olmalıdır. Yenidən yazın:")
            return
        text = code
    elif step == 1:
        if not text.isdigit() or len(text) > 15:
            safe_send(chat_id, "❌ Yalnız rəqəm yazın. 1xbet ID nömrənizi daxil edin:")
            return
    elif step == 2:
        cleaned = text.replace(" ", "").replace("-", "")
        if not cleaned.isdigit() or len(cleaned) != 16:
            safe_send(chat_id, "❌ Kart nömrəsi 16 rəqəm olmalıdır. Yenidən yazın:")
            return
        text = cleaned

    answers.append(text)
    step += 1

    if step == 1:
        save_session(chat_id, step, answers)
        safe_send(chat_id, STEP1)
        return
    if step == 2:
        save_session(chat_id, step, answers)
        safe_send(chat_id, STEP2)
        return

    # Bütün addımlar tamamlandı
    rid = str(chat_id) + "_" + str(message.message_id)
    now = int(time.time())
    u = message.from_user
    db_exec(
        """INSERT INTO requests
           (rid, chat_id, first_name, last_name, username, code, xbet_id, card, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, ?)""",
        (rid, chat_id, u.first_name or "", u.last_name or "", u.username or "",
         answers[0], answers[1], answers[2], now, now),
    )
    delete_session(chat_id)

    sent = safe_send(ADMIN_ID, format_request(get_request(rid)), reply_markup=admin_markup(rid, False))
    if sent is None:
        log.error("Sorğu %s adminə çatdırılmadı. Admin botu /start etməlidir.", rid)

    safe_send(
        chat_id,
        "✅ Məlumatlarınız qəbul edildi!\n\n"
        "Sorğunuz yoxlanılır. Tezliklə nəticə bildiriləcək.\n\n"
        "Yeni sorğu üçün /start yazın.",
    )


# ---------------------------------------------------------------- Admin düymələri


@bot.callback_query_handler(func=lambda call: call.data.startswith("noted_"))
def handle_noted(call):
    if not is_admin(call.from_user.id):
        safe_answer(call, "⛔ İcazə yoxdur.")
        return
    rid = call.data[len("noted_"):]
    r = get_request(rid)
    if not r:
        safe_answer(call, "⚠️ Sorğu tapılmadı.")
        return
    if r["status"] == "confirmed":
        safe_answer(call, "Bu sorğu artıq təsdiqlənib.")
        return

    set_status(rid, "noted")
    safe_send(r["chat_id"], "📝 Sorğunuz qeydə alındı. Tezliklə icra ediləcək.")
    try:
        bot.edit_message_reply_markup(
            call.message.chat.id, call.message.message_id, reply_markup=admin_markup(rid, True)
        )
    except ApiTelegramException as e:
        log.warning("Düymələr yenilənmədi: %s", e)
    safe_answer(call, "📝 Qeydə alındı!")


@bot.callback_query_handler(func=lambda call: call.data.startswith("confirm_"))
def handle_confirm(call):
    if not is_admin(call.from_user.id):
        safe_answer(call, "⛔ İcazə yoxdur.")
        return
    rid = call.data[len("confirm_"):]
    r = get_request(rid)
    if not r:
        safe_answer(call, "⚠️ Sorğu tapılmadı.")
        return
    if r["status"] == "confirmed":
        safe_answer(call, "Bu sorğu artıq təsdiqlənib.")
        return

    last4 = (r["card"] or "")[-4:]
    set_status(rid, "confirmed")
    # Təsdiqdən sonra tam kart nömrəsini bazada saxlamırıq
    db_exec("UPDATE requests SET card = ? WHERE rid = ?", ("************" + last4, rid))

    delivered = safe_send(
        r["chat_id"],
        "🎉 Vəsaitiniz uğurla köçürüldü!\n\n"
        + "💳 Kart: **** **** **** " + last4 + "\n\n"
        + "Bizi seçdiyiniz üçün təşəkkür edirik! 🙏\n"
        + "Yeni sorğu üçün /start yazın.",
    )

    note = "\n\n✅ TƏSDİQLƏNDİ"
    if delivered is None:
        note += "\n⚠️ Müştəriyə bildiriş çatmadı (botu bloklamış ola bilər)."
    try:
        bot.edit_message_text(
            (call.message.text or "") + note,
            call.message.chat.id,
            call.message.message_id,
            reply_markup=None,
        )
    except ApiTelegramException as e:
        log.warning("Admin mesajı yenilənmədi: %s", e)

    safe_answer(
        call,
        "✅ Təsdiqləndi! Müştəriyə bildiriş göndərildi."
        if delivered else "✅ Təsdiqləndi, amma müştəriyə bildiriş çatmadı.",
    )


# ---------------------------------------------------------------- İşə salma

if __name__ == "__main__":
    db_init()
    log.info("Bot işə düşdü...")
    bot.infinity_polling(timeout=30, long_polling_timeout=30, logger_level=logging.WARNING)
