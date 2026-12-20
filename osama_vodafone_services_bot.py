"""
بوت خدمات Vodafone بجلسة دخول موحدة ونظام صلاحيات للمستخدمين بموافقة المدير.
"""
import io
import json
import logging
import os
import random
import string
import requests
import calendar
from zoneinfo import ZoneInfo
from datetime import datetime, date
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import ( Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters,)
from dotenv import load_dotenv

import re
import asyncio
import sqlite3
import html
import base64

def is_valid_phone(phone: str) -> bool:
    """رقم مصري: 11 رقم يبدأ بـ 010 أو 011 أو 012 أو 015"""
    return bool(re.fullmatch(r"01[0125]\d{8}", phone))


async def verify_vodafone_login(phone: str, password: str) -> dict:
    """Use the existing synchronous Vodafone login helper without blocking the event loop."""
    return await asyncio.to_thread(_vodafone_login_sync, phone, password)

load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ================= الإعدادات =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_TELEGRAM_ID = os.getenv("ADMIN_TELEGRAM_ID", "").strip()
try:
    ADMIN_ID = int(ADMIN_TELEGRAM_ID) if ADMIN_TELEGRAM_ID else None
except ValueError:
    ADMIN_ID = None
TRADER_NAME = "أسامة مكي"
CONTACT_PHONE = "01156442997"
WHATSAPP = "01156442997"


# ==================== توليد قيم عشوائية ====================
def generate_nonce(length=13):
    return ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(length))

def generate_device_id(length=16):
    return ''.join(random.choice('0123456789abcdef') for _ in range(length))

# Vodafone Login
VODAFONE_LOGIN_URL = "https://mobile.vodafone.com.eg/auth/realms/vf-realm/protocol/openid-connect/token"
VODAFONE_CLIENT_ID = os.getenv("VODAFONE_CLIENT_ID", "ana-vodafone-app").strip() or "ana-vodafone-app"
VODAFONE_CLIENT_SECRET = os.getenv("VODAFONE_CLIENT_SECRET", "").strip()
CALLAPP_TK = os.getenv("CALLAPP_TK", "").strip()
CALLAPP_CVC = os.getenv("CALLAPP_CVC", "").strip()
DEVELOPER_TELEGRAM_USERNAME = os.getenv("DEVELOPER_TELEGRAM_USERNAME", "").strip().lstrip("@")
if DEVELOPER_TELEGRAM_USERNAME.upper() in {"YOUR_TELEGRAM_USERNAME_HERE", "PUT_YOUR_TELEGRAM_USERNAME_HERE", "CHANGE_ME"}:
    DEVELOPER_TELEGRAM_USERNAME = ""
DEVELOPER_URL = (
    "https://t.me/" + DEVELOPER_TELEGRAM_USERNAME
    if re.fullmatch(r"[A-Za-z0-9_]{5,32}", DEVELOPER_TELEGRAM_USERNAME)
    else ""
)

# التحقق من صحة رقم الهاتف المصري
PHONE_REGEX = re.compile(r"^01[0125]\d{8}$")

# ================= أزرار القوائم والخدمات =================
BTN_LOGIN = "🔐 تسجيل الدخول"
BTN_CONTACT = "📩 تواصل مع المطور"
BTN_MONEYBACK = "MoneyBack 💸"
BTN_SYSTEMS = "🔄 تحويل الأنظمة"
BTN_EXTRA_SERVICES = "خدمات إضافية"
BTN_INTERNET = "🌐 باقات الإنترنت"
BTN_ROLLOVER = "⏰ تزويد يومين"
BTN_365 = "🎪 عروض 365"
BTN_RIHA = "🌟 عروض ريح بالك"
BTN_MY_SERVICES = "🧰 خدماتي"
BTN_MORE_SERVICES = "🗂️ خدمات أخرى"
BTN_FLEX_DISCOUNT = "💳 خصم فليكس"
BTN_FAMILY = "👨‍👩‍👧‍👦 أتحكم في عائلتي"
BTN_LOGOUT = "🚪 تسجيل خروج"
BTN_REQUEST_ACCESS = "📝 طلب تفعيل البوت"
BTN_ADMIN_PANEL = "🛠️ إدارة المستخدمين"

# ================= التحقق من Vodafone =================

VODAFONE_TOKEN_URL = "https://mobile.vodafone.com.eg/auth/realms/vf-realm/protocol/openid-connect/token"


def _vodafone_login_sync(phone_number: str, password: str) -> dict:
    payload = {
        "grant_type": "password",
        "username": phone_number,
        "password": password,
        "client_secret": VODAFONE_CLIENT_SECRET,
        "client_id": VODAFONE_CLIENT_ID,
    }

    headers = {
        'User-Agent': 'okhttp/4.12.0',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Encoding': 'gzip',
        'silentLogin': 'true',
        'x-agent-operatingsystem': '15',
        'clientId': 'AnaVodafoneAndroid',
        'Accept-Language': 'ar',
        'x-agent-device': 'Samsung SM-S918B',
        'x-agent-version': '2025.12.2',
        'x-agent-build': '1080',
        'digitalId': generate_nonce(13),
        'device-id': generate_device_id(16),
        'Content-Type': 'application/x-www-form-urlencoded',
    }

    try:
        response = requests.post(VODAFONE_TOKEN_URL, data=payload, headers=headers, timeout=30)
        log.info("Vodafone login status: %s", response.status_code)

        if response.status_code == 200:
            tokens = response.json()
            return {"success": True, "token": tokens.get("access_token"), "expires_in": tokens.get("expires_in")}

        if response.status_code == 403:
            return {"success": False, "reason": "blocked", "status_code": 403,
                    "message": "فودافون رفضت الطلب من السيرفر (403)"}

        try:
            err = response.json()
            error_msg = err.get("error_description", err.get("error", "الرقم أو كلمة السر غير صحيحة"))
        except Exception:
            error_msg = "الرقم أو كلمة السر غير صحيحة"

        return {"success": False, "reason": "invalid_credentials",
                "message": error_msg, "status_code": response.status_code}

    except requests.exceptions.ConnectionError:
        return {"success": False, "reason": "network_error", "message": "خطأ في الاتصال بالإنترنت"}
    except Exception as e:
        return {"success": False, "reason": "unknown", "message": f"حدث خطأ: {str(e)}"}
    

def change_password_api(phone, current_password, new_password, token):
    """تغيير كلمة المرور عبر API فودافون"""
    url = "https://mobile.vodafone.com.eg/services/dxl/sam/serviceAccountManagement/v1/serviceAccount"
    payload = {
        "customerAccount": {
            "authentication": {
                "newPassword": new_password,
                "password": current_password
            }
        },
        "resources": [{"IDs": [{"value": phone}], "resourceType": "MSISDN"}],
        "@type": "userPrefsUpdate"
    }
    headers = {
        'User-Agent': "okhttp/4.12.0",
        'Connection': "Keep-Alive",
        'Accept': "application/json",
        'Accept-Encoding': "gzip",
        'Authorization': f"Bearer {token}",
        'api-version': "v2",
        'device-id': "70d3004b2bd92694",
        'x-agent-operatingsystem': "11",
        'clientId': "AnaVodafoneAndroid",
        'x-agent-device': "OPPO oppo6779",
        'x-agent-version': "2025.12.1",
        'x-agent-build': "1075",
        'msisdn': phone,
        'Accept-Language': "ar",
        'Content-Type': "application/json; charset=UTF-8"
    }
    try:
        response = requests.patch(url, data=json.dumps(payload), headers=headers, timeout=30)
        if response.status_code == 200:
            return {"success": True, "message": "✅ تم تغيير كلمة المرور بنجاح!"}
        return {"success": False, "message": f"❌ فشل تغيير كلمة المرور: {response.status_code}"}
    except Exception as e:
        return {"success": False, "message": f"❌ حدث خطأ: {str(e)}"}

async def verify_vodafone_login(phone_number: str, password: str) -> dict:
    """التحقق من بيانات الدخول على Vodafone API من غير ما يوقف البوت."""
    return await asyncio.to_thread(_vodafone_login_sync, phone_number, password)

# ================= إدارة صلاحيات المستخدمين =================
ACCESS_DB_PATH = os.getenv("ACCESS_DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_access.sqlite3"))


def _access_db():
    conn = sqlite3.connect(ACCESS_DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_access_db():
    with _access_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bot_users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                status TEXT NOT NULL DEFAULT 'new'
                    CHECK(status IN ('new','pending','approved','blocked','rejected')),
                requested_at TEXT,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_bot_users_status ON bot_users(status)")


def touch_user(user):
    if not user:
        return
    now = datetime.now().isoformat(timespec="seconds")
    with _access_db() as conn:
        conn.execute("""
            INSERT INTO bot_users(user_id, username, first_name, status, updated_at)
            VALUES(?, ?, ?, 'new', ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,
                first_name=excluded.first_name,
                updated_at=excluded.updated_at
        """, (int(user.id), user.username, user.first_name, now))


def get_access_status(user_id: int) -> str:
    if user_id is None:
        return "new"
    if int(user_id) == int(ADMIN_ID):
        return "approved"
    with _access_db() as conn:
        row = conn.execute("SELECT status FROM bot_users WHERE user_id=?", (int(user_id),)).fetchone()
    return row["status"] if row else "new"


def set_access_status(user_id: int, status: str):
    if status not in {"new", "pending", "approved", "blocked", "rejected"}:
        raise ValueError("حالة صلاحية غير معروفة")
    now = datetime.now().isoformat(timespec="seconds")
    with _access_db() as conn:
        conn.execute("""
            INSERT INTO bot_users(user_id, status, updated_at)
            VALUES(?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET status=excluded.status, updated_at=excluded.updated_at
        """, (int(user_id), status, now))


def request_access(user):
    touch_user(user)
    now = datetime.now().isoformat(timespec="seconds")
    with _access_db() as conn:
        row = conn.execute("SELECT status FROM bot_users WHERE user_id=?", (int(user.id),)).fetchone()
        previous = row["status"] if row else "new"
        if previous in {"new", "rejected"}:
            conn.execute("""
                UPDATE bot_users SET status='pending', requested_at=?, updated_at=?,
                    username=?, first_name=? WHERE user_id=?
            """, (now, now, user.username, user.first_name, int(user.id)))
            return "submitted"
        return previous



def get_access_counts():
    with _access_db() as conn:
        rows = conn.execute("SELECT status, COUNT(*) AS n FROM bot_users GROUP BY status").fetchall()
    counts = {r["status"]: r["n"] for r in rows}
    return counts


def list_access_users(status: str, limit: int = 20):
    with _access_db() as conn:
        return conn.execute("""
            SELECT user_id, username, first_name, status, requested_at
            FROM bot_users WHERE status=? ORDER BY updated_at DESC LIMIT ?
        """, (status, limit)).fetchall()


def access_admin_kb():
    counts = get_access_counts()
    pending = counts.get("pending", 0)
    approved = counts.get("approved", 0)
    blocked = counts.get("blocked", 0)
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"⏳ طلبات التفعيل ({pending})", callback_data="access:list:pending")],
        [InlineKeyboardButton(f"✅ المستخدمون المفعّلون ({approved})", callback_data="access:list:approved")],
        [InlineKeyboardButton(f"🚫 المستخدمون الموقوفون ({blocked})", callback_data="access:list:blocked")],
        [InlineKeyboardButton("🔄 تحديث", callback_data="access:home")],
    ])


def access_users_kb(status: str):
    rows = []
    for row in list_access_users(status):
        uid = int(row["user_id"])
        label = row["first_name"] or row["username"] or str(uid)
        rows.append([InlineKeyboardButton(f"{label} • {uid}", callback_data=f"access:user:{uid}")])
    rows.append([InlineKeyboardButton("⬅️ لوحة التحكم", callback_data="access:home")])
    return InlineKeyboardMarkup(rows)


def access_user_kb(user_id: int, status: str):
    rows = []
    if status in {"new", "pending", "rejected"}:
        rows.append([InlineKeyboardButton("✅ قبول وتفعيل", callback_data=f"access:approve:{user_id}")])
        rows.append([InlineKeyboardButton("❌ رفض الطلب", callback_data=f"access:reject:{user_id}")])
    elif status == "approved":
        rows.append([InlineKeyboardButton("🚫 إيقاف المستخدم", callback_data=f"access:block:{user_id}")])
    elif status == "blocked":
        rows.append([InlineKeyboardButton("♻️ إعادة تفعيل المستخدم", callback_data=f"access:enable:{user_id}")])
    rows.append([InlineKeyboardButton("⬅️ رجوع", callback_data="access:home")])
    return InlineKeyboardMarkup(rows)


async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != ADMIN_ID:
        if update.message:
            await update.message.reply_text("⛔ الأمر ده خاص بالمطور فقط.")
        return
    await update.effective_message.reply_text(
        "🛠️ *إدارة صلاحيات المستخدمين*\n\nاختار القسم المطلوب:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=access_admin_kb(),
    )


async def handle_access_admin_callback(q, context, data: str):
    if q.from_user.id != ADMIN_ID:
        return await q.answer("لوحة التحكم للمطور فقط.", show_alert=True)
    await q.answer()

    if data == "access:home":
        return await q.edit_message_text(
            "🛠️ *إدارة صلاحيات المستخدمين*\n\nاختار القسم المطلوب:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=access_admin_kb(),
        )

    if data.startswith("access:list:"):
        status = data.split(":", 2)[2]
        if status not in {"pending", "approved", "blocked"}:
            return await q.edit_message_text("قسم غير صالح.")
        labels = {"pending": "طلبات التفعيل", "approved": "المستخدمون المفعّلون", "blocked": "المستخدمون الموقوفون"}
        return await q.edit_message_text(
            f"{labels[status]}:", reply_markup=access_users_kb(status)
        )

    if data.startswith("access:user:"):
        uid = int(data.split(":")[2])
        with _access_db() as conn:
            row = conn.execute("SELECT * FROM bot_users WHERE user_id=?", (uid,)).fetchone()
        if not row:
            return await q.edit_message_text("المستخدم غير موجود.")
        username = f"@{row['username']}" if row["username"] else "غير محدد"
        status = row["status"]
        return await q.edit_message_text(
            f"👤 بيانات المستخدم\n\n🆔 ID: {uid}\n👤 Username: {username}\n"
            f"الاسم: {row['first_name'] or 'غير متاح'}\nالحالة: {status}",
            reply_markup=access_user_kb(uid, status),
        )

    if data.startswith(("access:approve:", "access:reject:", "access:block:", "access:enable:")):
        action, uid_text = data.rsplit(":", 1)
        uid = int(uid_text)
        new_status = {
            "access:approve": "approved",
            "access:reject": "rejected",
            "access:block": "blocked",
            "access:enable": "approved",
        }[action]
        set_access_status(uid, new_status)
        if new_status in {"rejected", "blocked"}:
            try:
                target_data = context.application.user_data.get(uid)
                if target_data is not None:
                    target_data.clear()
            except Exception as exc:
                log.warning("Could not clear user context for %s: %s", uid, exc)
        notify = {
            "approved": "✅ تم تفعيل حسابك. ابعت /start وابدأ تسجيل الدخول.",
            "rejected": "❌ تم رفض طلب تفعيل البوت.",
            "blocked": "🚫 تم إيقاف صلاحية حسابك بواسطة الإدارة.",
        }[new_status]
        try:
            await context.bot.send_message(chat_id=uid, text=notify)
        except Exception as exc:
            log.warning("Could not notify user %s: %s", uid, exc)
        return await q.edit_message_text(
            f"✅ تم تحديث حالة المستخدم `{uid}` إلى `{new_status}`.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ لوحة التحكم", callback_data="access:home")]]),
        )

    return await q.edit_message_text("أمر غير معروف.")


# ================= الحماية =================

def only_admin(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *a, **kw):
        user_id = update.effective_user.id if update.effective_user else None
        if user_id != ADMIN_ID:
            if update.message:
                await update.message.reply_text("البوت ده خاص، معلش 🙏")
            return
        return await func(update, context, *a, **kw)
    return wrapper


# ================= القوائم =================
def main_menu_kb(show_admin: bool = False):
    """لوحة المستخدم المفعل، مع إضافة لوحة الإدارة للمالك فقط."""
    rows = [
        [KeyboardButton(BTN_LOGIN)],
        [KeyboardButton(BTN_EXTRA_SERVICES)],
        [KeyboardButton(BTN_CONTACT)],
    ]
    if show_admin:
        rows.append([KeyboardButton(BTN_ADMIN_PANEL)])
    return ReplyKeyboardMarkup(
        rows,
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="اخوك مصطفي بيقولك دوس علي اي زرار تحت",
    )


def public_menu_kb():
    """القائمة التي تظهر للزائر قبل الموافقة على حسابه."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(BTN_REQUEST_ACCESS)], [KeyboardButton(BTN_CONTACT)]],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="اطلب تفعيل البوت أولاً",
    )


def services_menu_kb():
    """القائمة الرئيسية للخدمات بعد تسجيل الدخول الموحد."""
    rows = [
        [KeyboardButton(BTN_SYSTEMS)],
        [KeyboardButton(BTN_INTERNET)],
        [KeyboardButton(BTN_ROLLOVER), KeyboardButton(BTN_365)],
        [KeyboardButton(BTN_RIHA)],
        [KeyboardButton(BTN_MY_SERVICES)],
        [KeyboardButton(BTN_EXTRA_SERVICES)],
        [KeyboardButton(BTN_MORE_SERVICES)],
        [KeyboardButton(BTN_LOGOUT)],
    ]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def more_services_menu_kb():
    """يحافظ على أدوات البوت القديمة التي لم تدخل في التقسيم الجديد."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(BTN_MONEYBACK)], [KeyboardButton(BTN_FLEX_DISCOUNT)],
         [KeyboardButton(BTN_FAMILY)], [KeyboardButton("⬅️ رجوع للقائمة الرئيسية")]],
        resize_keyboard=True, is_persistent=True,
    )


def clear_flow_state(context):
    """يمسح حالات العمليات الجارية مع الاحتفاظ بجلسة Vodafone المشتركة."""
    session = context.user_data.get("vodafone_session")
    context.user_data.clear()
    if session:
        context.user_data["vodafone_session"] = session


def get_shared_session(context):
    session = context.user_data.get("vodafone_session")
    if not session or not session.get("token") or not session.get("phone"):
        return None

    expires_at = session.get("expires_at")
    if expires_at:
        try:
            if datetime.now().timestamp() >= float(expires_at):
                context.user_data.pop("vodafone_session", None)
                return None
        except (TypeError, ValueError):
            pass
    return session


async def show_main_menu_callback(q, context):
    clear_flow_state(context)
    await q.edit_message_text("القائمة الرئيسية 👇")
    if get_shared_session(context):
        return await q.message.reply_text("اختار الخدمة اللي محتاجها 👇", reply_markup=services_menu_kb())
    return await q.message.reply_text("اختار من القائمة 👇", reply_markup=main_menu_kb())


async def unified_auth_text_step(update, context) -> bool:
    """استقبال بيانات تسجيل الدخول الموحد وحفظ access token للاستخدام المشترك."""
    step = context.user_data.get("auth_step")
    if not step:
        return False

    text = (update.message.text or "").strip()

    if step == "phone":
        phone = re.sub(r"[\s\-]", "", text)
        if not is_valid_phone(phone):
            await update.message.reply_text("❌ الرقم غير صحيح. ابعت رقم Vodafone مكوّن من 11 رقم:")
            return True
        context.user_data["auth_phone"] = phone
        context.user_data["auth_step"] = "password"
        await update.message.reply_text("🔑 ابعت باسورد حساب Vodafone:")
        return True

    if step == "password":
        phone = context.user_data.get("auth_phone")
        context.user_data.pop("auth_phone", None)
        context.user_data.pop("auth_step", None)

        try:
            await update.message.delete()
        except Exception:
            pass

        msg = await update.effective_chat.send_message("⏳ جاري التحقق من بيانات Vodafone")
        auth_result = await asyncio.to_thread(_vodafone_login_sync, phone, text)
        if not auth_result.get("success") or not auth_result.get("token"):
            context.user_data["auth_step"] = "phone"
            await msg.edit_text(
                "❌ تسجيل الدخول لم ينجح.\n"
                f"السبب: {auth_result.get('message', 'تأكد من الرقم والباسورد')}\n\n"
                "ابعت رقم Vodafone مرة تانية للمحاولة:"
            )
            return True

        expires_in = auth_result.get("expires_in")
        try:
            expires_at = datetime.now().timestamp() + int(expires_in) if expires_in else None
        except (TypeError, ValueError):
            expires_at = None

        context.user_data["vodafone_session"] = {
            "phone": phone,
            "token": auth_result["token"],
            "expires_in": expires_in,
            "expires_at": expires_at,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
        # جلب ملخص الحساب تلقائياً بعد نجاح تسجيل الدخول، باستخدام نفس الجلسة الموحدة.
        dashboard = await asyncio.to_thread(
            get_login_dashboard_data, phone, auth_result["token"]
        )
        telegram_user = update.effective_user
        # الاسم الظاهر في حساب تيليجرام، وليس الـ username.
        telegram_name = ""
        if telegram_user:
            telegram_name = (getattr(telegram_user, "first_name", None) or "").strip()
            if not telegram_name:
                telegram_name = (getattr(telegram_user, "full_name", None) or "").strip()
        dashboard_text = format_login_dashboard(phone, telegram_name or "صديقي", dashboard)
        await msg.edit_text(dashboard_text, parse_mode=ParseMode.HTML)
        await update.effective_chat.send_message(
            "⭐ اختار الخدمة اللي تريدها من القائمة أدناه:",
            reply_markup=services_menu_kb()
        )
        return True

    return False


# ================= خدمات إضافية مستخرجة من ملفات الخدمات =================
FLEX_OLD_2021_PLANS = [
    {"name": "فليكس 40", "id": "Flex_2021_511"},
    {"name": "فليكس 60", "id": "Flex_2021_513"},
    {"name": "فليكس 90", "id": "Flex_2021_515"},
    {"name": "فليكس 130", "id": "Flex_2021_517"},
    {"name": "فليكس 260", "id": "Flex_2021_523"},
]


def extra_services_kb():
    """خدمات إضافية فقط: تعريف المتصل وإدارة الرسائل المزعجة."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔎 تروكولر", callback_data="svc:truecaller")],
        [InlineKeyboardButton("📨 إدارة الرسائل المزعجة", callback_data="svc:spam")],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="svc:back")],
    ])


def internet_services_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🌐 باقات Plus", callback_data="svc:internet:plus")],
        [InlineKeyboardButton("🚀 باقات إكستريم", callback_data="svc:internet:extreme")],
        [InlineKeyboardButton("📅 عرض النت للشهر الثاني", callback_data="svc:next")],
        [InlineKeyboardButton("📊 حالة الإنترنت الحالية", callback_data="svc:internet")],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="svc:back")],
    ])


def my_services_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 معلومات الخط", callback_data="svc:line"), InlineKeyboardButton("📞 سجل المكالمات", callback_data="svc:calls")],
        [InlineKeyboardButton("🚫 إيقاف الخط", callback_data="svc:stop"), InlineKeyboardButton("📊 تقرير الخط", callback_data="svc:report")],
        [InlineKeyboardButton("💳 فحص كاش", callback_data="svc:cash"), InlineKeyboardButton("💰 الرصيد المستحق", callback_data="svc:due")],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="svc:back")],
    ])


def _extra_headers(phone: str, token: str, **extra):
    headers = {
        "User-Agent": "okhttp/4.12.0",
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "Authorization": f"Bearer {str(token).removeprefix('Bearer ').strip()}",
        "api-version": "v2",
        "clientId": "AnaVodafoneAndroid",
        "x-agent-operatingsystem": "15",
        "x-agent-device": "Samsung SM-S918B",
        "x-agent-version": "2025.12.2",
        "x-agent-build": "1080",
        "device-id": generate_device_id(16),
        "msisdn": phone,
        "Accept-Language": "ar",
    }
    headers.update(extra)
    return headers


def _extra_flex_old_activate(phone: str, token: str, service_id: str) -> dict:
    """تفعيل فليكس 2021 بنفس صيغة الطلب الموجودة في الكود.

    نستخدم Token الجلسة الموحدة الحالية بدل إعادة تسجيل الدخول مرة ثانية.
    """
    url = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
    payload = {
        "channel": {"name": "MobileApp"},
        "orderItem": [{
            "action": "add",
            "product": {
                "characteristic": [
                    {"name": "LangId", "value": "en"},
                    {"name": "ExecutionType", "value": "Sync"},
                ],
                "id": service_id,
                "relatedParty": [{"id": phone, "name": "MSISDN", "role": "Subscriber"}],
            },
        }],
        # مهم: الطلب يستخدم AllInOneOffer وليس FreeAppOptin.
        "@type": "AllInOneOffer",
    }
    headers = {
        "User-Agent": "okhttp/4.12.0",
        "Connection": "Keep-Alive",
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "Authorization": f"Bearer {str(token).removeprefix('Bearer ').strip()}",
        "api-version": "v2",
        "device-id": "ba4068643748bc78",
        "x-agent-operatingsystem": "15",
        "clientId": "AnaVodafoneAndroid",
        "x-agent-device": "HONOR ALI-NX1",
        "x-agent-version": "2025.11.1.1",
        "x-agent-build": "1064",
        "msisdn": phone,
        "Accept-Language": "ar",
        "Content-Type": "application/json; charset=UTF-8",
    }
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=40)
        try:
            data = response.json()
        except Exception:
            data = {"code": str(response.status_code), "reason": response.text[:200]}

        # نفس معيار النجاح الموجود في التنفيذ الحالي.
        if isinstance(data, dict):
            if str(data.get("code", "")) == "2255":
                return {
                    "success": True,
                    "message": "✅ تم إرسال طلب فليكس 2021 بنجاح. برجاء شحن الرصيد إذا ظهرت فترة السماح.",
                    "data": data,
                    "status_code": response.status_code,
                }
            if response.status_code in (200, 201, 202):
                return {
                    "success": True,
                    "message": "✅ تم إرسال طلب تفعيل باقة فليكس 2021 بنجاح.",
                    "data": data,
                    "status_code": response.status_code,
                }

        reason = data.get("reason", "لا توجد تفاصيل") if isinstance(data, dict) else str(data)
        code = data.get("code", "غير معروف") if isinstance(data, dict) else "غير معروف"
        return {
            "success": False,
            "message": f"❌ فشل التفعيل (HTTP {response.status_code}) - كود: {code} - {reason}",
            "data": data,
            "status_code": response.status_code,
        }
    except requests.exceptions.Timeout:
        return {"success": False, "message": "❌ انتهت مهلة الاتصال أثناء طلب تفعيل فليكس 2021."}
    except Exception as exc:
        return {"success": False, "message": f"❌ خطأ في الاتصال أثناء تفعيل فليكس 2021: {exc}"}


def _extra_rollover(phone: str, token: str) -> dict:
    """تفعيل FLEX_ROLLOVER بطلب AllInOneOffer."""
    url = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
    payload = {
        "channel": {"name": "MobileApp"},
        "orderItem": [{
            "action": "add",
            "product": {
                "characteristic": [
                    {"name": "LangId", "value": "en"},
                    {"name": "ExecutionType", "value": "Sync"},
                ],
                "id": "FLEX_ROLLOVER",
                "relatedParty": [{"id": phone, "name": "MSISDN", "role": "Subscriber"}],
            },
        }],
        "@type": "AllInOneOffer",
    }
    headers = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive",
            "device-id": "ba4068643748bc78",
            "x-agent-operatingsystem": "15",
            "x-agent-device": "HONOR ALI-NX1",
            "x-agent-version": "2025.11.1.1",
            "x-agent-build": "1064",
            "Content-Type": "application/json; charset=UTF-8",
        },
    )
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=40)
        try:
            data = response.json()
        except ValueError:
            data = {"code": "", "reason": response.text[:250]}
        if isinstance(data, dict) and str(data.get("code", "")) == "2255":
            return {"success": True, "message": "✅ تم إرسال الطلب، برجاء شحن الرصيد إذا كنت في فترة السماح.", "data": data, "status_code": response.status_code}
        if response.status_code in (200, 201, 202):
            return {"success": True, "message": "✅ تم إرسال طلب تزويد اليومين.", "data": data, "status_code": response.status_code}
        reason = data.get("reason", "لا توجد تفاصيل") if isinstance(data, dict) else str(data)
        code = data.get("code", "غير معروف") if isinstance(data, dict) else "غير معروف"
        return {"success": False, "message": f"❌ فشل تزويد اليومين (HTTP {response.status_code}) - كود: {code} - {reason}", "data": data, "status_code": response.status_code}
    except requests.exceptions.Timeout:
        return {"success": False, "message": "❌ انتهت مهلة الاتصال أثناء طلب تزويد اليومين."}
    except requests.RequestException as exc:
        return {"success": False, "message": f"❌ خطأ اتصال أثناء تزويد اليومين: {exc}"}


def activate_rollover(phone: str, token: str):
    """Compatibility adapter for the existing rollover implementation."""
    result = _extra_rollover(phone, token)
    if isinstance(result, dict):
        return result.get("message") or result.get("reason") or "نتيجة تزويد اليومين غير متاحة."
    return result


def _extra_internet_report(phone: str, token: str):
    """جلب تقرير خدمات الإنترنت من PIM باستخدام جلسة Vodafone الحالية."""
    url = "https://mobile.vodafone.com.eg/services/dxl/pim/product"
    params = {"relatedParty.id": phone, "place.@referredType": "Local", "@type": "MIProfile"}
    headers = {
        "User-Agent": "okhttp/4.12.0",
        "Connection": "Keep-Alive",
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "api-host": "ProductInventoryManagementHost",
        "useCase": "ADSL",
        "Authorization": f"Bearer {token.replace('Bearer ', '').strip()}",
        "api-version": "v2",
        "device-id": "060372c24b51d07a",
        "x-agent-operatingsystem": "15",
        "clientId": "AnaVodafoneAndroid",
        "x-agent-device": "Realme RMX3871",
        "x-agent-version": "2025.12.2",
        "x-agent-build": "1080",
        "msisdn": phone,
        "Content-Type": "application/json",
        "Accept-Language": "ar",
    }
    try:
        r = requests.get(url, params=params, headers=headers, timeout=30)
        if r.status_code != 200:
            return None, f"فودافون رفضت الطلب (HTTP {r.status_code})."
        data = r.json()
        if not isinstance(data, list):
            data = [data] if isinstance(data, dict) else []
        out = ["📊 تقرير باقات وخدمات الإنترنت", "━━━━━━━━━━━━━━━━━━"]
        found = False
        for item in data:
            if not isinstance(item, dict):
                continue
            name = (item.get("productSpecification") or {}).get("name") or item.get("description") or "خدمة إنترنت"
            desc = item.get("description") or ""
            terms = item.get("productTerm") or []
            for term in terms:
                quota = term.get("quota") if isinstance(term, dict) else None
                if isinstance(quota, dict):
                    total = float(quota.get("total") or 0)
                    used = float(quota.get("consumed") or 0)
                    unit = quota.get("units") or ""
                    out.append(f"\n🔹 {name}\n{desc}\nالمتبقي: {max(total-used,0):g} {unit}\nالإجمالي: {total:g} {unit}\nالمستهلك: {used:g} {unit}")
                    found = True
            if not terms:
                for char in (item.get("characteristic") or []):
                    if isinstance(char, dict) and char.get("name") == "QUOTA" and char.get("value"):
                        out.append(f"\n🔹 {name}\nالباقة: {char['value']}")
                        found = True
        if not found:
            out.append("لا توجد بيانات استهلاك متاحة لهذا الخط.")
        return data, "\n".join(out)
    except Exception as exc:
        return None, f"تعذر جلب الباقات: {exc}"

def _get_internet_eligible_packages(token: str, phone: str):
    """جلب باقات Plus/إكستريم المتاحة باستخدام جلسة Vodafone الموحدة."""
    url = "https://mobile.vodafone.com.eg/services/dxl/epo/eligibleProductOffering"
    params = {"customerAccountId": phone, "type": "MIProducts"}
    headers = _extra_headers(
        phone, token,
        **{"x-agent-operatingsystem": "13", "x-agent-device": "Samsung SM-A515F",
           "x-agent-version": "2025.11.1", "x-agent-build": "1063",
           "device-id": "7be546fe335911d2", "Content-Type": "application/json"},
    )
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        if response.status_code == 200:
            return response.json(), None
        return None, f"فشل جلب الباقات (HTTP {response.status_code})."
    except Exception as exc:
        return None, str(exc)


def _parse_internet_eligible_packages(data, category: str):
    """استخراج باقات Plus أو Extreme من eligibleProductOffering."""
    if not data:
        return []
    if isinstance(data, dict):
        data = [data]
    packages = []
    category_lower = category.lower()
    for item in data:
        if not isinstance(item, dict):
            continue
        parts = item.get("parts") or {}
        offerings = parts.get("productOffering") or []
        if isinstance(offerings, dict):
            offerings = [offerings]
        for offering in offerings:
            if not isinstance(offering, dict):
                continue
            name = str(offering.get("name") or "")
            name_lower = name.lower()
            if category_lower == "plus":
                is_match = ("بلص" in name or "plus" in name_lower)
            else:
                is_match = ("إكستريم" in name or "اكستريم" in name or "extreme" in name_lower)
            if not is_match:
                continue

            product_id = ""
            enc_product_id = ""
            for id_item in (offering.get("id") or []):
                scheme = str(id_item.get("schemeName") or "").lower()
                if scheme in ("commercialid", "productid") and not product_id:
                    product_id = str(id_item.get("value") or "")
                elif scheme == "encproductid":
                    enc_product_id = str(id_item.get("value") or "")

            price_value = 0.0
            for price_item in (offering.get("price") or []):
                raw_price = price_item.get("originalPrice")
                if isinstance(raw_price, dict):
                    raw_price = raw_price.get("value")
                if raw_price is None:
                    raw_price = (price_item.get("priceValue") or {}).get("taxIncludedAmount", {}).get("value")
                if raw_price is not None:
                    try:
                        price_value = float(str(raw_price).replace(",", ""))
                        break
                    except (TypeError, ValueError):
                        pass

            quota = "غير معروف"
            duration = "غير معروف"
            characteristics = ((offering.get("specification") or {}).get("characteristicsValue") or [])
            for char in characteristics:
                char_name = str(char.get("characteristicName") or char.get("name") or "").upper()
                if char_name == "QUOTA":
                    quota = f"{char.get('value', '')} {char.get('type') or char.get('unit') or 'MB'}".strip()
                elif char_name == "DURATION":
                    duration = str(char.get("value") or "غير معروف")

            if product_id and enc_product_id and price_value > 0:
                packages.append({
                    "name": name, "id": product_id, "encProductId": enc_product_id,
                    "price": price_value, "quota": quota, "duration": duration,
                })
    return packages


def _activate_internet_eligible_package(token: str, phone: str, package: dict):
    """إرسال طلب تفعيل Plus/Extreme بعد تأكيد المستخدم."""
    headers = _extra_headers(
        phone, token,
        **{"x-agent-operatingsystem": "13", "x-agent-device": "Samsung SM-A515F",
           "x-agent-version": "2025.11.1", "x-agent-build": "1063",
           "device-id": "7be546fe335911d2", "Content-Type": "application/json"},
    )
    payload = {
        "channel": {"name": "MobileApp"},
        "orderItem": [{
            "action": "add",
            "product": {
                "characteristic": [
                    {"name": "LangId", "value": "ar"},
                    {"name": "ExecutionType", "value": "Sync"},
                    {"name": "DropAddons", "value": "False"},
                    {"name": "OneStepMigrationFlag", "value": "Y"},
                    {"name": "Journey", "value": "MI_ELigibility"},
                ],
                "encProductId": package["encProductId"],
                "id": package["id"],
                "relatedParty": [{"id": phone, "name": "MSISDN", "role": "Subscriber"}],
                "@type": "MI",
            },
            "eCode": 0,
        }],
        "@type": "MIProfile",
    }
    try:
        response = requests.post(
            "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder",
            headers=headers, json=payload, timeout=30,
        )
        if response.status_code in (200, 201, 202):
            return {"success": True, "message": f"تم تفعيل {package['name']} بنجاح."}
        return {"success": False, "message": f"فشل التفعيل (HTTP {response.status_code})."}
    except Exception as exc:
        return {"success": False, "message": f"خطأ أثناء التفعيل: {exc}"}


def _extra_line_info(phone: str, token: str):
    """قراءة بيانات الخط من serviceAccount userProfile كما في ملف الخدمات المرجعي."""
    url = "https://mobile.vodafone.com.eg/services/dxl/sam/serviceAccountManagement/v1/serviceAccount"
    raw_url = (
        f"{url}?@type=userProfile&$.resources[?(@resourceType=='MSISDN')]"
        f".IDs[0].value={phone}"
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36",
        "Accept": "application/json",
        "Authorization": f"Bearer {str(token).removeprefix('Bearer ').strip()}",
        "msisdn": phone,
        "clientId": "WebsiteConsumer",
    }
    try:
        response = requests.get(raw_url, headers=headers, timeout=30)
        if response.status_code != 200:
            return None, f"HTTP {response.status_code}: {response.text[:160]}"
        data = response.json()
        row = data[0] if isinstance(data, list) and data else (data if isinstance(data, dict) else {})
        if not row:
            return None, "استجابة معلومات الخط فارغة."
        contacts = row.get("contact") or []
        contact = contacts[0] if isinstance(contacts, list) and contacts else {}
        mediums = contact.get("contactMedium") or []
        medium = mediums[0] if isinstance(mediums, list) and mediums else {}
        subscriptions = row.get("subscriptions") or []
        system = next((x.get("name") for x in subscriptions if isinstance(x, dict) and x.get("productType") == "ServiceClass"), "غير محدد")
        full_name = " ".join(filter(None, [contact.get("contactFirstName", ""), contact.get("contactLastName", "")])).strip()
        return {
            "name": full_name or "غير متاح",
            "system": system,
            "city": medium.get("city") or contact.get("city") or "غير متاح",
        }, None
    except requests.RequestException as exc:
        return None, f"تعذر الاتصال بخدمة معلومات الخط: {exc}"
    except (ValueError, TypeError, KeyError) as exc:
        return None, f"استجابة معلومات الخط غير مفهومة: {exc}"


def _extra_call_history(phone: str, token: str, days: int = 30):
    """جلب سجل المكالمات من UsageManagementHost مع query parameters المرجعية."""
    end_ts = int(datetime.now().timestamp() * 1000)
    start_ts = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
    url = "https://mobile.vodafone.com.eg/services/dxl/usagemng/usage"
    params = {
        "relatedParty.id": phone,
        "@type": "ConsumptionDetails",
        "$.type[0]": "Voice",
        "usageSpecification.id": "National",
        "$.type[1]": "VideoCall",
        "validFor.startDateTime": start_ts,
        "validFor.endDateTime": end_ts,
    }
    headers = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive",
            "api-host": "UsageManagementHost",
            "device-id": "b26ba335813fad21",
            "x-agent-operatingsystem": "15",
            "x-agent-device": "Samsung SM-A165F",
            "x-agent-version": "2025.12.2",
            "x-agent-build": "1080",
            "Content-Type": "application/json",
        },
    )
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        if response.status_code != 200:
            return None, f"فشل جلب السجل (HTTP {response.status_code}): {response.text[:160]}"
        raw = response.json()
        if not isinstance(raw, list):
            return [], None
        calls = []
        for item in raw:
            if not isinstance(item, dict) or item.get("type") not in ("CALL", "VideoCall"):
                continue
            number = duration = direction = ""
            for char in item.get("usageCharacteristic", []) or []:
                if not isinstance(char, dict):
                    continue
                if char.get("name") == "dialedNumber":
                    number = char.get("value", "")
                elif char.get("name") == "quantity":
                    duration = char.get("value", "")
                elif char.get("name") == "usageType":
                    direction = "📤 صادر" if "Outgoing" in str(char.get("value", "")) else "📥 وارد"
            try:
                seconds = int(float(duration))
                duration_text = f"{seconds // 60}د {seconds % 60}ث"
            except (TypeError, ValueError):
                duration_text = "—"
            date_value = str(item.get("date", ""))
            try:
                date_text = datetime.strptime(date_value[:19], "%Y-%m-%dT%H:%M:%S").strftime("%Y-%m-%d %H:%M")
            except ValueError:
                date_text = date_value[:16]
            calls.append({"number": number or "غير معروف", "duration": duration_text, "dir": direction or "📞", "date": date_text})
        calls.sort(key=lambda entry: entry["date"], reverse=True)
        return calls, None
    except requests.RequestException as exc:
        return None, f"تعذر الاتصال بسجل المكالمات: {exc}"
    except (ValueError, TypeError) as exc:
        return None, f"استجابة سجل المكالمات غير مفهومة: {exc}"


def _extra_due_balance(phone: str, token: str):
    """تقدير الرسوم اعتماداً على AllInOne وFlexProfile."""
    base = "https://mobile.vodafone.com.eg/services/dxl/pim/product"
    common = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive",
            "api-host": "ProductInventoryManagementHost",
            "device-id": "b26ba335813fad21",
            "x-agent-operatingsystem": "15",
            "x-agent-device": "Samsung SM-A165F",
            "x-agent-version": "2025.12.2",
            "x-agent-build": "1080",
            "Content-Type": "application/json",
        },
    )
    try:
        r1 = requests.get(base, params={"relatedParty.id": phone, "@type": "AllInOne", "relatedParty.name": "SubscriptionManagement"}, headers={**common, "useCase": "AllInOne"}, timeout=30)
        r2 = requests.get(base, params={"relatedParty.id": phone, "@type": "FlexProfile"}, headers={**common, "useCase": "FlexProfile"}, timeout=30)
        if r1.status_code != 200 or r2.status_code != 200:
            return None, f"فشل الاستعلام (HTTP {r1.status_code}/{r2.status_code})."
        all_data, flex_data = r1.json(), r2.json()
        if isinstance(all_data, dict): all_data = [all_data]
        if isinstance(flex_data, dict): flex_data = [flex_data]
        if not isinstance(all_data, list): all_data = []
        if not isinstance(flex_data, list): flex_data = []
        bundle_name, bundle_price = "غير متاح", 0.0
        for product in all_data + flex_data:
            if not isinstance(product, dict): continue
            pid = str(product.get("id", ""))
            if not (("Flex_" in pid and "2021" in pid) or "RX_Flex" in pid): continue
            for price in product.get("productPrice") or []:
                if not isinstance(price, dict): continue
                desc = price.get("description") or (product.get("productSpecification") or {}).get("name") or "باقة فليكس"
                try:
                    value = float(price["price"]["taxIncludedAmount"]["value"]) / 100
                except (KeyError, TypeError, ValueError):
                    continue
                if "260" in str(desc) and value < 100: value = 260
                elif "100" in str(desc) and value < 50: value = 100
                elif "40" in str(desc) and value < 10: value = 40
                bundle_name, bundle_price = str(desc), value
                break
            if bundle_price: break
        if not bundle_price:
            return None, "لا توجد باقة فليكس فعالة يمكن حساب تكلفتها."
        fees = {"ضريبة الدمغة": 0.0, "خدمة سلفني شكرا": 0.0, "خدمات شكرا": 0.0, "رسوم عروض الشحن": 0.0, "رسوم ACP": 0.0}
        for product in all_data:
            if not isinstance(product, dict): continue
            pid = str(product.get("id", ""))
            if "Flex_" in pid or "RX_Flex" in pid or "Plus_" in pid: continue
            price_value = 0.0
            for price in product.get("productPrice") or []:
                try:
                    price_value = float(price["price"]["taxIncludedAmount"]["value"]) / 100
                    break
                except (KeyError, TypeError, ValueError):
                    continue
            if "StampTax" in pid: fees["ضريبة الدمغة"] = price_value
            elif "RxFees" in pid or "Salefny" in pid: fees["خدمة سلفني شكرا"] = price_value
            elif "Shokran" in pid: fees["خدمات شكرا"] = price_value
            elif "RechargeFees" in pid: fees["رسوم عروض الشحن"] = price_value
            elif "ACP" in pid: fees["رسوم ACP"] = price_value
        total_fees = sum(fees.values())
        net = bundle_price + total_fees
        expected = net * 1.428
        lines = ["💰 الرصيد المستحق / التكلفة التقديرية", f"الباقة: {bundle_name}", f"سعر الباقة: {bundle_price:.2f} جنيه", "الرسوم الإضافية:"]
        lines.extend(f"• {name}: {value:.2f} جنيه" for name, value in fees.items() if value > 0)
        if total_fees == 0: lines.append("• لا توجد رسوم إضافية مسجلة")
        lines.extend([f"إجمالي الرسوم: {total_fees:.2f} جنيه", f"الصافي: {net:.2f} جنيه", f"المطلوب دفعه التقديري: {expected:.1f} جنيه", "\nهذا تقدير مبني على رد API، وليس كشف حساب رسمي."])
        return lines, None
    except requests.RequestException as exc:
        return None, f"تعذر الاتصال ببيانات الرصيد: {exc}"
    except (ValueError, TypeError, KeyError) as exc:
        return None, f"تعذر تحليل بيانات الرصيد: {exc}"


def _extra_line_report(phone: str, token: str):
    info = get_login_dashboard_data(phone, token)
    return ("📊 تقرير الخط\n━━━━━━━━━━━━━━━━━━\n"
        f"📱 الرقم: {phone}\n📡 النظام: {info.get('service_class','غير متاح')}\n"
        f"💰 الرصيد: {info.get('current_balance','غير متاح')}\n"
        f"🎁 الفليكسات المتبقية: {info.get('remaining_flex','غير متاح')}\n"
        f"🔥 الفليكسات المستهلكة: {info.get('consumed_flex','غير متاح')}\n"
        f"⚡ حد الفليكس: {info.get('limit_flex','غير متاح')}\n"
        f"📅 التجديد: {info.get('renewal_date','غير متاح')}\n"
        f"💸 MoneyBack: {info.get('moneyback_balance','غير متاح')}")


def _extra_get_365(phone: str, token: str):
    """جلب عروض 365 من Promo/offerstab باستخدام ملف الجهاز المرجعي الحالي."""
    url = "https://mobile.vodafone.com.eg/services/dxl/promo/promotion"
    params = {"@type": "Promo", "$.context.type": "offerstab"}
    headers = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive",
            "channel": "MOBILE",
            "useCase": "Promo",
            "device-id": "b26ba335813fad21",
            "x-agent-operatingsystem": "15",
            "x-agent-device": "Samsung SM-A165F",
            "x-agent-version": "2025.12.2",
            "x-agent-build": "1080",
            "Content-Type": "application/json",
        },
    )
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        if response.status_code != 200:
            return None, f"فشل جلب عروض 365 (HTTP {response.status_code}): {response.text[:160]}"
        data = response.json()
        if isinstance(data, dict):
            data = data.get("offers") or data.get("promotions") or data.get("data") or []
        offers = []
        for item in data if isinstance(data, list) else []:
            if not isinstance(item, dict): continue
            pattern = item.get("pattern") or []
            price = 0
            if pattern and isinstance(pattern[0], dict):
                price_data = pattern[0].get("price") or {}
                price = price_data.get("value", 0) if isinstance(price_data, dict) else 0
            offers.append({
                "description": item.get("description", "عرض بدون وصف"),
                "id": item.get("id"),
                "price": price,
                "expiry_date": (item.get("validFor") or {}).get("endDateTime", "غير محدد"),
                "raw": item,
            })
        return offers, None
    except requests.RequestException as exc:
        return None, f"تعذر الاتصال بعروض 365: {exc}"
    except (ValueError, TypeError) as exc:
        return None, f"استجابة عروض 365 غير مفهومة: {exc}"


def _extra_activate_365(phone: str, token: str, offer_id: str):
    """تفعيل عرض 365 بطلب Promo/offerstabV2."""
    if not offer_id:
        return False, "معرّف العرض غير متوفر."
    url = f"https://mobile.vodafone.com.eg/services/dxl/promo/promotion/{offer_id}"
    payload = {
        "channel": {"id": "0"},
        "characteristics": [{"name": "Param6", "value": "0"}],
        "context": {"type": "offerstabV2"},
        "@type": "Promo",
    }
    headers = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive",
            "channel": "MOBILE",
            "useCase": "Promo",
            "device-id": "b26ba335813fad21",
            "x-agent-operatingsystem": "15",
            "x-agent-device": "Samsung SM-A165F",
            "x-agent-version": "2025.12.2",
            "x-agent-build": "1080",
            "Content-Type": "application/json; charset=UTF-8",
        },
    )
    try:
        response = requests.patch(url, json=payload, headers=headers, timeout=30)
        if response.status_code in (200, 201, 204):
            return True, f"تم إرسال طلب التفعيل (HTTP {response.status_code})."
        try: data = response.json()
        except ValueError: data = {}
        if isinstance(data, dict) and str(data.get("code", "")) == "1008":
            return True, "تم قبول طلب التفعيل (كود 1008)."
        reason = data.get("reason", response.text[:160]) if isinstance(data, dict) else response.text[:160]
        return False, f"HTTP {response.status_code}: {reason}"
    except requests.RequestException as exc:
        return False, f"تعذر الاتصال أثناء تفعيل 365: {exc}"


def _extra_get_riha(phone: str, token: str):
    """جلب أهلية عروض ريح بالك وفق طلب MIPTopOffers."""
    url = "https://mobile.vodafone.com.eg/mobile-app-upgrade/promo/unifiedEligiblityPromo"
    payload = {
        "channelId": 1, "crplan": "prepaid", "ctId": 1470.0,
        "inquireCurrentGifts": 0, "inquireEligibleGifts": 0, "inquireHistoryGifts": 0,
        "inquiryCustomerInfo": 0, "language": "ar", "operationId": 0,
        "param1": 0, "param11": 0, "param12": 0, "param13": 0, "param14": 0,
        "param2": 0, "param4": 0, "serviceType": "MIPTopOffers", "triggerId": 0, "wlistId": 0,
    }
    headers = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive",
            "device-id": "81bfbfaa09602859",
            "x-agent-operatingsystem": "16",
            "x-agent-device": "HONOR DNY-NX9",
            "x-agent-version": "2025.11.1",
            "x-agent-build": "1063",
            "buildNumber": "1063",
            "operatingSystem": "10.0.0.165C185E3R2P2",
            "platform": "Android",
            "deviceType": "HNDNYX",
            "Content-Type": "application/json; charset=UTF-8",
        },
    )
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        if response.status_code != 200:
            return None, f"فشل جلب عروض ريح بالك (HTTP {response.status_code}): {response.text[:160]}"
        data = response.json()
        def deep_find(obj, depth=0):
            if depth > 7 or not isinstance(obj, (dict, list)): return []
            if isinstance(obj, list):
                if obj and isinstance(obj[0], dict) and any(k in obj[0] for k in ("giftName", "offerName", "giftId", "offerId", "giftFees")):
                    return obj
                for child in obj:
                    found = deep_find(child, depth + 1)
                    if found: return found
            elif isinstance(obj, dict):
                for key in ("gifts", "offers", "items", "promotions", "promos", "offerList", "giftList", "topOffers", "eligibleOffers"):
                    if isinstance(obj.get(key), list) and obj[key]: return obj[key]
                for child in obj.values():
                    found = deep_find(child, depth + 1)
                    if found: return found
            return []
        offers = data.get("gifts") if isinstance(data, dict) else None
        if not isinstance(offers, list) and isinstance(data, dict): offers = data.get("offers")
        if not isinstance(offers, list): offers = deep_find(data)
        return (offers or []), None
    except requests.RequestException as exc:
        return None, f"تعذر الاتصال بعروض ريح بالك: {exc}"
    except (ValueError, TypeError) as exc:
        return None, f"استجابة ريح بالك غير مفهومة: {exc}"


def _extra_activate_riha(phone: str, token: str, offer: dict):
    """تنفيذ تفعيل ريح بالك بصيغة InterventionTariff."""
    gift_id = offer.get("giftId", offer.get("offerId", offer.get("id")))
    fees = offer.get("giftFees", offer.get("price", offer.get("cost", offer.get("fees", "0"))))
    if isinstance(fees, dict): fees = fees.get("value", fees.get("amount", "0"))
    if not gift_id:
        return False, "العرض لا يحتوي على معرّف تفعيل واضح."
    try:
        offer_number = str(gift_id).replace("Flex_2024_", "")
        payload = {
            "channel": {"name": "MobileApp"},
            "orderItem": [{
                "action": "add",
                "id": gift_id,
                "itemPrice": [{"name": "OriginalPrice", "price": {"taxIncludedAmount": {"unit": "LE", "value": str(fees)}}}],
                "product": {
                    "characteristic": [
                        {"name": "TariffRank", "value": ""}, {"name": "TariffID", "value": offer_number},
                        {"name": "Quota", "@type": "NONE", "value": "0"}, {"name": "Validity", "@type": "MONTH", "value": "1"},
                        {"name": "MaxAdjustmentNumber", "value": "1"}, {"name": "OfferRank", "value": "1"},
                        {"name": "MigrationDesc", "value": "Top Offers Migration"}, {"name": "CohortId", "value": "11"},
                    ],
                    "productSpecification": [
                        {"id": "Upselling With Offer", "name": "Category"}, {"id": "Upon Migration", "name": "MigrationRule"},
                        {"id": "0", "name": "RatePlanType"}, {"id": "Flex Family", "name": "BundleType"},
                    ],
                    "relatedParty": [
                        {"id": phone, "name": "MSISDN", "@referredType": "prepaid", "role": "Subscriber"},
                        {"id": "1470", "name": "TariffID", "@referredType": "prepaid", "role": "TariffID"},
                    ],
                },
                "@type": "Access fees Discount", "eCode": 0,
            }],
            "@type": "InterventionTariff",
        }
        headers = _extra_headers(
            phone, token,
            **{
                "Connection": "Keep-Alive", "api-host": "ProductOrderingManagement", "useCase": "InterventionTariff",
                "device-id": "81bfbfaa09602859", "x-agent-operatingsystem": "16", "x-agent-device": "HONOR DNY-NX9",
                "x-agent-version": "2025.11.1", "x-agent-build": "1063", "buildNumber": "1063",
                "Content-Type": "application/json; charset=UTF-8",
            },
        )
        url = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        try: result = response.json()
        except ValueError: result = {}
        if isinstance(result, dict):
            code = str(result.get("code", ""))
            status = str(result.get("status", "")).upper()
            if code == "1008" or status == "SUCCESS":
                return True, f"تم قبول تفعيل العرض (HTTP {response.status_code}, code {code or status})."
        return False, f"HTTP {response.status_code}: {(result.get('reason') if isinstance(result, dict) else '') or response.text[:180]}"
    except requests.RequestException as exc:
        return False, f"تعذر الاتصال أثناء تفعيل ريح بالك: {exc}"
    except (TypeError, ValueError, KeyError) as exc:
        return False, f"تعذر تجهيز طلب ريح بالك: {exc}"


def _extra_next_month_offer(phone: str, token: str):
    """قراءة عرض MI للشهر الثاني من ملف إعدادات التطبيق الحالي."""
    url = "https://mobile.vodafone.com.eg/services/dxl/pim/product"
    params = {"relatedParty.id": phone, "@type": "AllInOne", "relatedParty.name": "SubscriptionManagement"}
    headers = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive", "api-host": "ProductInventoryManagementHost", "useCase": "AllInOne",
            "device-id": "060372c24b51d07a", "x-agent-operatingsystem": "15", "x-agent-device": "Realme RMX3871",
            "x-agent-version": "2026.2.3", "x-agent-build": "1117", "Content-Type": "application/json",
        },
    )
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        if response.status_code != 200:
            return None, f"HTTP {response.status_code}: {response.text[:160]}"
        data = response.json()
        if isinstance(data, dict): data = [data]
        for item in data if isinstance(data, list) else []:
            if not isinstance(item, dict): continue
            item_id = str(item.get("id", ""))
            if item_id != "MI_XC_CMBO_FlexActive_400" and not (item.get("@type") == "MI" and "MI_" in item_id):
                continue
            enc = (item.get("productOffering") or {}).get("encProductId")
            price = {}
            for price_item in item.get("productPrice") or []:
                if price_item.get("id") == "OPT-IN":
                    for char in price_item.get("priceCharacteristic") or []:
                        if char.get("name") in ("amountToPay", "discount", "bundleFees"):
                            price[char["name"]] = char.get("value")
            renewal = next((char.get("value") for char in item.get("characteristic") or [] if char.get("name") == "RenewalDate"), None)
            return {"id": item_id, "enc": enc, "price": price, "renewal": renewal}, None
        return None, "لا يوجد عرض MI للشهر الثاني متاح لهذا الخط حالياً."
    except requests.RequestException as exc:
        return None, f"تعذر الاتصال بعرض الشهر الثاني: {exc}"
    except (ValueError, TypeError) as exc:
        return None, f"استجابة عرض الشهر الثاني غير مفهومة: {exc}"


def _extra_activate_next_month(phone: str, token: str, offer: dict):
    """تفعيل عرض الشهر الثاني بالـ paymentMI endpoint وprofile 2026.2.3."""
    if not offer.get("enc") or not offer.get("id"):
        return False, "بيانات تفعيل العرض غير مكتملة."
    try:
        amount = (offer.get("price") or {}).get("amountToPay", 260)
        amount = float(amount)
    except (TypeError, ValueError):
        return False, "قيمة العرض غير صالحة؛ لم يتم إرسال طلب التفعيل."
    url = "https://mobile.vodafone.com.eg/services/dxl/orderor/productOrder"
    msisdn = phone if phone.startswith("2") else "2" + phone
    payload = {
        "payment": [{"characteristics": [], "@type": "balance"}],
        "productOrderItem": [{
            "characteristics": [
                {"name": "MSISDN", "@type": "receiver", "value": msisdn},
                {"name": "MSISDN", "@type": "sender", "value": msisdn},
            ],
            "itemTotalPrice": [{"price": {"taxIncludedAmount": {"unit": "EGP", "value": amount}}}],
            "product": {"id": offer["id"], "productCharacteristic": [{"@type": "token", "value": offer["enc"], "valueType": "string"}], "type": "product"},
            "@type": "product",
        }],
        "@type": "paymentMI",
    }
    headers = _extra_headers(
        phone, token,
        **{
            "Connection": "Keep-Alive", "device-id": "060372c24b51d07a", "x-agent-operatingsystem": "15",
            "x-agent-device": "Realme RMX3871", "x-agent-version": "2026.2.3", "x-agent-build": "1117",
            "Content-Type": "application/json; charset=UTF-8",
        },
    )
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        if response.status_code in (200, 201, 202):
            return True, f"تم قبول طلب عرض الشهر الثاني (HTTP {response.status_code})."
        try: data = response.json()
        except ValueError: data = {}
        reason = data.get("reason", response.text[:180]) if isinstance(data, dict) else response.text[:180]
        return False, f"HTTP {response.status_code}: {reason}"
    except requests.RequestException as exc:
        return False, f"تعذر الاتصال أثناء التفعيل: {exc}"


def _extra_truecaller(number: str):
    clean = re.sub(r"\D", "", number)
    if clean.startswith("20"): clean = "0" + clean[2:]
    if len(clean) == 10 and clean.startswith("1"): clean = "0" + clean
    if not re.fullmatch(r"01[0125]\d{8}", clean): return None, "رقم مصري غير صحيح."
    result = []
    if not CALLAPP_TK or not CALLAPP_CVC:
        result.append("CallApp: التكامل غير مهيأ بعد؛ أضف CALLAPP_TK وCALLAPP_CVC إلى ملف .env من إعداد تكامل تملكه.")
    else:
        try:
            r = requests.get(
                "https://s.callapp.com/callapp-server/csrch",
                params={
                    "cpn": f"+2{clean}",
                    "myp": "+20" + CONTACT_PHONE[1:],
                    "ibs": "0",
                    "cid": "0",
                    "tk": CALLAPP_TK,
                    "cvc": CALLAPP_CVC,
                },
                headers={"User-Agent": "Mozilla/5.0 (Linux; Android 12)", "Accept-Encoding": "gzip"},
                timeout=10,
            )
            if r.status_code == 200:
                result.append("CallApp: " + str(r.json().get("name", "غير متاح")))
        except Exception:
            pass
    try:
        r=requests.get("https://api.eyecon-app.com/app/getnames.jsp",params={"cli":f"2{clean}","lang":"en","is_callerid":"true","is_ic":"true","cv":"vc_538_vn_4.0.538_a","requestApi":"URLconnection","source":"SocialIdOptionSelectorDialog","is_search":"true"},headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; x64)","Accept":"application/json"},timeout=10)
        if r.status_code==200 and isinstance(r.json(),list): result.extend("Eyecon: "+str(x.get("name")) for x in r.json()[:3] if x.get("name"))
    except Exception: pass
    return ("\n".join(result) if result else None), None


def _extra_cash_check(phone: str, token: str, target_number: str):
    """فحص محفظة رقم الحساب نفسه فقط؛ لا يستعلم عن أرقام أشخاص آخرين."""
    clean_account = re.sub(r"\D", "", str(phone or ""))
    clean_target = re.sub(r"\D", "", str(target_number or ""))
    if clean_account.startswith("20") and len(clean_account) == 12:
        clean_account = "0" + clean_account[2:]
    if clean_target.startswith("20") and len(clean_target) == 12:
        clean_target = "0" + clean_target[2:]
    if clean_target != clean_account:
        return None, "لأمان الحسابات، فحص Vodafone Cash متاح لرقم جلسة فودافون المسجل فقط."
    url = "https://mobile.vodafone.com.eg/services/dxl/paymentmng/payment"
    params = {
        "payer.id": clean_account,
        "$.paymentMethod.relatedParty.id": clean_account,
        "$.amount.value": "1",
        "$.account.type": "Vodafone Consumer",
        "@type": "CashMandate",
    }
    headers = {
        "User-Agent": "okhttp/4.12.0", "Connection": "close", "Accept": "application/json", "Accept-Encoding": "gzip",
        "X-Request-ID": generate_nonce(20), "device-id": "5410d95ad4bb11cc", "Content-Type": "application/json",
        "api-version": "v2", "msisdn": clean_account,
        "Authorization": f"Bearer {str(token).removeprefix('Bearer ').strip()}",
        "Accept-Language": "ar", "clientId": "AnaVodafoneAndroid",
    }
    try:
        response = requests.get(url, params=params, headers=headers, timeout=20)
        if response.status_code != 200:
            return None, f"خدمة Vodafone Cash لم تقبل الاستعلام (HTTP {response.status_code}). هذا لا يثبت عدم وجود محفظة."
        data = response.json()
        entries = data if isinstance(data, list) else [data]
        for item in entries:
            if not isinstance(item, dict): continue
            payment_method = item.get("paymentMethod") or {}
            related_party = payment_method.get("relatedParty") or {}
            if related_party.get("name"):
                return True, None
        return None, "لم ترجع الخدمة معلومة مؤكدة عن المحفظة؛ لا يمكن اعتبار ذلك دليلاً على عدم وجودها."
    except requests.RequestException as exc:
        return None, f"تعذر الاتصال بخدمة Vodafone Cash: {exc}"
    except (ValueError, TypeError) as exc:
        return None, f"استجابة Vodafone Cash غير مفهومة: {exc}"


def _extra_suspend_line(phone: str, token: str, national_id: str):
    """طلب تعليق الخط بصيغة LineSuspension."""
    if not re.fullmatch(r"\d{14}", str(national_id or "")):
        return False, "الرقم القومي يجب أن يتكون من 14 رقمًا."
    url = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
    payload = {
        "@type": "LineSuspension",
        "channel": {"name": "WEBSITE"},
        "orderItem": [{
            "action": "add",
            "product": {
                "characteristic": [
                    {"name": "WorkflowName", "value": "GSMAdjustStatus"},
                    {"name": "nationalId", "value": national_id},
                    {"name": "LangId", "value": "ar"},
                ],
                "relatedParty": [{"name": "MSISDN", "id": phone, "role": "Subscriber"}],
            },
        }],
    }
    headers = {
        "User-Agent": "okhttp/4.11.0", "Connection": "Keep-Alive", "Accept": "application/json",
        "Authorization": f"Bearer {str(token).removeprefix('Bearer ').strip()}", "api-version": "v2",
        "x-agent-operatingsystem": "12", "clientId": "AnaVodafoneAndroid", "x-agent-device": "Samsung SM-M315F",
        "x-agent-version": "2024.3.3", "x-agent-build": "593", "msisdn": phone,
        "Accept-Language": "ar", "Content-Type": "application/json; charset=UTF-8",
        "Host": "mobile.vodafone.com.eg",
    }
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        if response.status_code in (200, 201, 202):
            return True, f"تم إرسال طلب تعليق الخط (HTTP {response.status_code})."
        try: data = response.json()
        except ValueError: data = {}
        reason = data.get("reason", response.text[:180]) if isinstance(data, dict) else response.text[:180]
        return False, f"HTTP {response.status_code}: {reason}"
    except requests.RequestException as exc:
        return False, f"تعذر الاتصال أثناء إيقاف الخط: {exc}"


async def extra_services_text_step(update, context) -> bool:
    flow = context.user_data.get("extra_flow")
    if not flow: return False
    text = (update.message.text or "").strip()
    if flow == "truecaller_phone":
        phone = re.sub(r"\D", "", text)
        if not re.fullmatch(r"01[0125]\d{8}", phone):
            await update.message.reply_text("❌ الرقم غير صحيح. ابعت رقم مصري 11 رقم يبدأ بـ 010 أو 011 أو 012 أو 015.")
            return True
        context.user_data.pop("extra_flow", None)
        try: await update.message.delete()
        except Exception: pass
        wait = await update.effective_chat.send_message("⏳ جاري البحث في خدمات تعريف المتصل...")
        result, err = await asyncio.to_thread(_extra_truecaller, phone)
        await wait.edit_text((f"🔎 نتيجة البحث عن {phone}\n{result}" if result else f"لم يتم العثور على اسم متاح لهذا الرقم. {err or ''}"))
        return True

    # بقية خدمات هذه المجموعة تحتاج جلسة Vodafone؛ تروكولر مستقل عنها.
    session = get_shared_session(context)
    if not session:
        context.user_data.pop("extra_flow", None)
        await update.message.reply_text("انتهت جلسة Vodafone. سجّل الدخول من جديد.")
        return True
    if flow == "cash_phone":
        phone = re.sub(r"\D", "", text)
        if not re.fullmatch(r"01[0125]\d{8}", phone):
            await update.message.reply_text("❌ الرقم غير صحيح. ابعت رقم مصري 11 رقم.")
            return True
        if phone != session.get("phone"):
            await update.message.reply_text("لأمان الحسابات، فحص Vodafone Cash متاح لرقم جلسة فودافون المسجل فقط.")
            return True
        context.user_data["extra_cash_target"] = phone
        context.user_data["extra_flow"] = "cash_consent"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ أؤكد أن الرقم يخص حسابي",callback_data="svc:cash:consent"),InlineKeyboardButton("❌ إلغاء",callback_data="svc:cancel")]])
        await update.message.reply_text(f"قبل فحص رقم جلسة فودافون نفسه {phone}، أكد أنك صاحب الحساب وتوافق على الاستعلام.",reply_markup=kb)
        return True
    if flow == "stop_national_id":
        national_id = re.sub(r"\D", "", text)
        if not re.fullmatch(r"\d{14}", national_id):
            await update.message.reply_text("❌ الرقم القومي لازم يكون 14 رقم. حاول مرة تانية.")
            return True
        try: await update.message.delete()
        except Exception: pass
        context.user_data["extra_stop_national_id"] = national_id
        context.user_data["extra_flow"] = "stop_confirm"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⚠️ تأكيد إيقاف الخط",callback_data="svc:stop:confirm"),InlineKeyboardButton("إلغاء",callback_data="svc:cancel")]])
        await update.effective_chat.send_message("⚠️ إيقاف الخط إجراء مؤثر وقد يوقف الخدمة على رقمك. تأكد أن الرقم القومي يخص مالك الخط. هل تريد المتابعة؟",reply_markup=kb)
        return True
    if flow in ("cash_consent", "stop_confirm"):
        await update.message.reply_text("استخدم أزرار التأكيد أو الإلغاء الظاهرة في الرسالة السابقة.")
        return True
    return False


async def extra_services_callback(q, context, data: str):
    session = get_shared_session(context)
    if data == "svc:back":
        context.user_data.pop("extra_flow", None)
        if session:
            await q.edit_message_text(
                "⬅️ رجعت لقائمة الخدمات.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("📋 عرض قائمة الخدمات", callback_data="menu:services")]]),
            )
        else:
            await q.edit_message_text(
                "⬅️ رجعت للقائمة الرئيسية. تروكولر والخدمات الإضافية لا تحتاج جلسة Vodafone.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="menu:main")]]),
            )
        return
    if data == "svc:internet_menu":
        return await q.edit_message_text("🌐 باقات الإنترنت\nاختار القسم:", reply_markup=internet_services_kb())
    if data == "svc:my_menu":
        return await q.edit_message_text("🧰 خدماتي\nاختار الخدمة:", reply_markup=my_services_kb())
    if data == "svc:additional_menu":
        return await q.edit_message_text("خدمات إضافية\nاختار الخدمة:", reply_markup=extra_services_kb())
    if data == "svc:cancel":
        context.user_data.pop("extra_flow",None); context.user_data.pop("extra_cash_target",None); context.user_data.pop("extra_stop_national_id",None)
        await q.edit_message_text("تم إلغاء العملية.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع للخدمات", callback_data="svc:back")]])); return
    if data == "svc:spam":
        return await q.edit_message_text(
            "📨 إدارة الرسائل المزعجة\n\nالخدمة مستقلة عن جلسة Vodafone. إرسال رسائل متكررة أو إغراق رقم برسائل غير مرغوبة غير متاح؛ ويمكن استخدام هذا القسم لأدوات آمنة مثل إرشادات الحظر والإبلاغ عن الرسائل المزعجة.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع",callback_data="svc:back")]]),
        )
    if data == "svc:truecaller":
        context.user_data["extra_flow"] = "truecaller_phone"
        return await q.edit_message_text("🔎 ابعت رقم الهاتف المصري للبحث عنه في قواعد تعريف المتصل (لا يحتاج تسجيل دخول Vodafone):")
    if not session:
        return await q.answer("جلسة Vodafone انتهت. سجّل الدخول من جديد.",show_alert=True)
    phone, token = session["phone"], session["token"]
    back = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع للخدمات",callback_data="svc:back")]])
    if data in ("svc:internet:plus", "svc:internet:extreme"):
        category = "plus" if data.endswith(":plus") else "extreme"
        pack_name = "Plus" if category == "plus" else "إكستريم"
        await q.edit_message_text(f"⏳ جاري جلب باقات {pack_name} المتاحة...")
        raw, err = await asyncio.to_thread(_get_internet_eligible_packages, token, phone)
        if raw is None:
            return await q.edit_message_text(f"تعذر جلب باقات {pack_name}: {err}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لباقات الإنترنت", callback_data="svc:internet_menu")]]))
        packages = _parse_internet_eligible_packages(raw, category)
        if not packages:
            return await q.edit_message_text(f"لا توجد باقات {pack_name} متاحة لهذا الخط حاليًا.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لباقات الإنترنت", callback_data="svc:internet_menu")]]))
        context.user_data["internet_packages"] = packages
        context.user_data["internet_package_category"] = category
        rows = []
        for idx, package in enumerate(packages):
            rows.append([InlineKeyboardButton(f"{package['name']} • {package['price']:g} جنيه", callback_data=f"svc:internet:package:{idx}")])
        rows.append([InlineKeyboardButton("⬅️ رجوع لباقات الإنترنت", callback_data="svc:internet_menu")])
        return await q.edit_message_text(f"{('🌐' if category == 'plus' else '🚀')} باقات {pack_name} المتاحة:\nاختار الباقة المطلوبة:", reply_markup=InlineKeyboardMarkup(rows))
    if data.startswith("svc:internet:package:"):
        idx = int(data.rsplit(":", 1)[1])
        packages = context.user_data.get("internet_packages", [])
        if idx < 0 or idx >= len(packages):
            return await q.answer("اختيار الباقة انتهت صلاحيته. افتح القائمة من جديد.", show_alert=True)
        package = packages[idx]
        context.user_data["internet_package_selected"] = idx
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأكيد التفعيل", callback_data="svc:internet:confirm")],
            [InlineKeyboardButton("⬅️ رجوع للباقات", callback_data=f"svc:internet:{context.user_data.get('internet_package_category', 'plus')}")],
        ])
        return await q.edit_message_text(
            f"⚠️ تأكيد تفعيل الباقة\n\nالاسم: {package['name']}\nالسعر: {package['price']:g} جنيه\nالبيانات: {package['quota']}\nالمدة: {package['duration']}\n\nهل تريد المتابعة؟",
            reply_markup=kb,
        )
    if data == "svc:internet:confirm":
        packages = context.user_data.get("internet_packages", [])
        idx = context.user_data.pop("internet_package_selected", None)
        if idx is None or idx < 0 or idx >= len(packages):
            return await q.answer("بيانات الباقة انتهت. افتح القائمة من جديد.", show_alert=True)
        package = packages[idx]
        await q.edit_message_text(f"⏳ جاري تفعيل {package['name']}...")
        result = await asyncio.to_thread(_activate_internet_eligible_package, token, phone, package)
        context.user_data.pop("internet_packages", None)
        context.user_data.pop("internet_package_category", None)
        text_result = result['message']
        if result.get("success"):
            text_result += f"\n\n📱 الرقم: {phone}\n💰 السعر: {package['price']:g} جنيه\n💾 البيانات: {package['quota']}\n⏱️ المدة: {package['duration']}"
        return await q.edit_message_text(text_result, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لباقات الإنترنت", callback_data="svc:internet_menu")]]))
    if data == "svc:internet":
        await q.edit_message_text("⏳ جاري جلب باقات الإنترنت...")
        _, result = await asyncio.to_thread(_extra_internet_report,phone,token)
        return await q.edit_message_text(result,reply_markup=back)
    if data == "svc:line":
        await q.edit_message_text("⏳ جاري جلب معلومات الخط...")
        info, err = await asyncio.to_thread(_extra_line_info,phone,token)
        if not info: text=f"تعذر جلب معلومات الخط: {err}"
        else: text=f"📋 معلومات الخط\n📱 الرقم: {phone}\n👤 الاسم: {info['name']}\n📡 النظام: {info['system']}\n🏙️ المدينة: {info['city']}"
        return await q.edit_message_text(text,reply_markup=back)
    if data == "svc:report":
        await q.edit_message_text("⏳ جاري تجهيز تقرير الخط...")
        text = await asyncio.to_thread(_extra_line_report,phone,token)
        return await q.edit_message_text(text,reply_markup=back)
    if data == "svc:calls":
        await q.edit_message_text("⏳ جاري جلب سجل آخر 30 يوم...")
        calls, err = await asyncio.to_thread(_extra_call_history,phone,token,30)
        if calls is None: text=f"تعذر جلب سجل المكالمات: {err}"
        elif not calls: text="📞 لا توجد مكالمات مسجلة خلال آخر 30 يوم."
        else:
            lines=[f"📞 سجل المكالمات — آخر 30 يوم ({len(calls)} مكالمة)","━━━━━━━━━━━━━━━━━━"]
            for i,c in enumerate(calls[:35],1): lines.append(f"{i}. {c['dir']} {c['number']}\n   المدة: {c['duration']} | {c['date']}")
            if len(calls)>35: lines.append(f"… ويوجد {len(calls)-35} سجل إضافي.")
            text="\n".join(lines)
        return await q.edit_message_text(text,reply_markup=back)
    if data == "svc:due":
        await q.edit_message_text("⏳ جاري حساب الرصيد المستحق...")
        lines, err = await asyncio.to_thread(_extra_due_balance,phone,token)
        return await q.edit_message_text(err or "\n".join(lines),reply_markup=back)
    if data == "svc:rollover":
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد تزويد يومين",callback_data="svc:rollover:confirm"),InlineKeyboardButton("إلغاء",callback_data="svc:cancel")]])
        return await q.edit_message_text(f"⏰ تزويد يومين\nالخط: {phone}\nهل تريد إرسال طلب التزويد؟",reply_markup=kb)
    if data == "svc:rollover:confirm":
        await q.edit_message_text("⏳ جاري تنفيذ طلب تزويد اليومين...")
        result=await asyncio.to_thread(_extra_rollover,phone,token)
        return await q.edit_message_text(result["message"],reply_markup=back)
    if data == "svc:365":
        await q.edit_message_text("⏳ جاري جلب عروض 365...")
        offers,err=await asyncio.to_thread(_extra_get_365,phone,token)
        if offers is None: return await q.edit_message_text(err,reply_markup=back)
        if not offers: return await q.edit_message_text("لا توجد عروض 365 متاحة حالياً.",reply_markup=back)
        context.user_data["extra_365_offers"]=offers
        rows=[]
        for i,o in enumerate(offers[:30]): rows.append([InlineKeyboardButton(f"{i+1}. {str(o['description'])[:45]} • {o['price']} جنيه",callback_data=f"svc:365:select:{i}")])
        rows.append([InlineKeyboardButton("⬅️ رجوع",callback_data="svc:back")])
        return await q.edit_message_text(f"🎪 عروض 365 المتاحة للرقم {phone}:",reply_markup=InlineKeyboardMarkup(rows))
    if data.startswith("svc:365:select:"):
        idx=int(data.rsplit(":",1)[1]); offers=context.user_data.get("extra_365_offers",[])
        if idx>=len(offers): return await q.answer("العرض لم يعد متاحاً",show_alert=True)
        offer=offers[idx]; context.user_data["extra_365_selected"]=idx
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد التفعيل",callback_data="svc:365:confirm"),InlineKeyboardButton("إلغاء",callback_data="svc:back")]])
        return await q.edit_message_text(f"تأكيد تفعيل العرض\n{offer['description']}\nالسعر: {offer['price']} جنيه\nسيتم تطبيق العرض على رقمك بعد التأكيد.",reply_markup=kb)
    if data == "svc:365:confirm":
        offers=context.user_data.get("extra_365_offers",[]); idx=context.user_data.get("extra_365_selected")
        if idx is None or idx>=len(offers): return await q.answer("بيانات العرض انتهت",show_alert=True)
        await q.edit_message_text("⏳ جاري تفعيل عرض 365...")
        ok,msg=await asyncio.to_thread(_extra_activate_365,phone,token,offers[idx].get("id"))
        context.user_data.pop("extra_365_offers",None);context.user_data.pop("extra_365_selected",None)
        return await q.edit_message_text(("✅ تم إرسال طلب التفعيل. " if ok else "❌ تعذر التفعيل. ")+msg,reply_markup=back)
    if data == "svc:riha":
        await q.edit_message_text("⏳ جاري جلب عروض ريح بالك...")
        offers,err=await asyncio.to_thread(_extra_get_riha,phone,token)
        if offers is None:return await q.edit_message_text(err,reply_markup=back)
        if not offers:return await q.edit_message_text("لا توجد عروض ريح بالك متاحة حالياً.",reply_markup=back)
        context.user_data["extra_riha_offers"]=offers;rows=[]
        for i,o in enumerate(offers[:30]):
            name=o.get("giftName",o.get("offerName",o.get("name",f"عرض {i+1}")));fees=o.get("giftFees",o.get("price",o.get("cost",0)))
            if isinstance(fees,dict):fees=fees.get("value",fees.get("amount",0))
            rows.append([InlineKeyboardButton(f"{i+1}. {str(name)[:35]} • {fees} جنيه",callback_data=f"svc:riha:select:{i}")])
        rows.append([InlineKeyboardButton("⬅️ رجوع",callback_data="svc:back")])
        return await q.edit_message_text(f"🌟 عروض ريح بالك للرقم {phone}:",reply_markup=InlineKeyboardMarkup(rows))
    if data.startswith("svc:riha:select:"):
        idx=int(data.rsplit(":",1)[1]);offers=context.user_data.get("extra_riha_offers",[])
        if idx>=len(offers):return await q.answer("العرض غير متاح",show_alert=True)
        offer=offers[idx];context.user_data["extra_riha_selected"]=idx
        name=offer.get("giftName",offer.get("offerName",offer.get("name","عرض")));fees=offer.get("giftFees",offer.get("price",offer.get("cost",0)))
        if isinstance(fees,dict):fees=fees.get("value",fees.get("amount",0))
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد التفعيل",callback_data="svc:riha:confirm"),InlineKeyboardButton("إلغاء",callback_data="svc:back")]])
        return await q.edit_message_text(f"تأكيد تفعيل عرض ريح بالك\n{name}\nالسعر: {fees} جنيه\nسيتم تطبيق العرض على رقمك بعد التأكيد.",reply_markup=kb)
    if data == "svc:riha:confirm":
        offers=context.user_data.get("extra_riha_offers",[]);idx=context.user_data.get("extra_riha_selected")
        if idx is None or idx>=len(offers):return await q.answer("بيانات العرض انتهت",show_alert=True)
        await q.edit_message_text("⏳ جاري تفعيل عرض ريح بالك...")
        ok,msg=await asyncio.to_thread(_extra_activate_riha,phone,token,offers[idx])
        context.user_data.pop("extra_riha_offers",None);context.user_data.pop("extra_riha_selected",None)
        return await q.edit_message_text(("✅ تم إرسال طلب التفعيل. " if ok else "❌ تعذر التفعيل. ")+msg,reply_markup=back)
    if data == "svc:next":
        await q.edit_message_text("⏳ جاري جلب عرض النت للشهر الثاني...")
        offer,err=await asyncio.to_thread(_extra_next_month_offer,phone,token)
        if not offer:return await q.edit_message_text(err or "لا يوجد عرض متاح.",reply_markup=back)
        context.user_data["extra_next_offer"]=offer
        price=offer.get("price",{});price_s=price.get("amountToPay","غير محدد")
        renewal=offer.get("renewal") or "غير محدد"
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد التفعيل",callback_data="svc:next:confirm"),InlineKeyboardButton("إلغاء",callback_data="svc:back")]])
        return await q.edit_message_text(f"📅 عرض النت للشهر الثاني\nالمبلغ المطلوب: {price_s} جنيه\nقيمة الباقة: {price.get('bundleFees','غير محدد')} جنيه\nتاريخ التجديد: {renewal}\n\nهل تريد التفعيل؟",reply_markup=kb)
    if data == "svc:next:confirm":
        offer=context.user_data.get("extra_next_offer")
        if not offer:return await q.answer("بيانات العرض انتهت",show_alert=True)
        await q.edit_message_text("⏳ جاري تفعيل العرض...")
        ok,msg=await asyncio.to_thread(_extra_activate_next_month,phone,token,offer)
        context.user_data.pop("extra_next_offer",None)
        return await q.edit_message_text(("✅ تم إرسال طلب التفعيل. " if ok else "❌ تعذر التفعيل. ")+msg,reply_markup=back)
    if data == "svc:stop":
        context.user_data["extra_flow"]="stop_national_id"
        return await q.edit_message_text("🚫 إيقاف الخط\nأدخل الرقم القومي المكوّن من 14 رقم والخاص بمالك الخط. سيتم حذف رسالة الرقم بعد استلامها.")
    if data == "svc:stop:confirm":
        national_id=context.user_data.get("extra_stop_national_id")
        if not national_id:return await q.answer("الرقم القومي غير موجود",show_alert=True)
        context.user_data.pop("extra_flow",None);context.user_data.pop("extra_stop_national_id",None)
        await q.edit_message_text("⏳ جاري إرسال طلب إيقاف الخط...")
        ok,msg=await asyncio.to_thread(_extra_suspend_line,phone,token,national_id)
        return await q.edit_message_text(("✅ تم إرسال طلب تعليق الخط. " if ok else "❌ تعذر تعليق الخط. ")+msg,reply_markup=back)
    if data == "svc:cash":
        context.user_data["extra_flow"]="cash_phone"
        return await q.edit_message_text("💳 ابعت رقم فودافون المراد فحصه (11 رقم):")
    if data == "svc:cash:consent":
        if context.user_data.get("extra_flow")!="cash_consent":return await q.answer("انتهت العملية",show_alert=True)
        target=context.user_data.pop("extra_cash_target",None);context.user_data.pop("extra_flow",None)
        if not target:return await q.answer("الرقم غير موجود",show_alert=True)
        await q.edit_message_text("⏳ جاري فحص حالة المحفظة...")
        found,err=await asyncio.to_thread(_extra_cash_check,phone,token,target)
        if found is True: result=f"✅ ظهرت بيانات محفظة مرتبطة برقم حسابك {target}. لم يتم عرض اسم صاحب المحفظة."
        else: result=f"⚠️ {err or 'لم ترجع الخدمة نتيجة مؤكدة.'} لا يمكن استنتاج عدم وجود محفظة من رد غير مكتمل."
        return await q.edit_message_text(result,reply_markup=back)
    return await q.answer("الاختيار غير متاح.",show_alert=True)


async def show_extra_services(update, context):
    await update.message.reply_text("خدمات إضافية\nاختار الخدمة المطلوبة:", reply_markup=extra_services_kb())


# ================= /start =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    touch_user(user)
    user_id = user.id if user else "غير متاح"
    username = f"@{user.username}" if user and user.username else "غير محدد"

    welcome = (
        f"نورت حبيبي أخوك في بوت أسامة مكي 👋\n\n"
        f"🆔 User ID: {user_id}\n"
        f"👤 User Name: {username}\n\n"
        f"للتواصل مع أخوك المطور:\n"
        f"📞 الهاتف: {CONTACT_PHONE}\n"
        f"💬 واتساب: {WHATSAPP}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📦 اذكر الله - سبحان الله، الحمد لله، لا إله إلا الله، الله أكبر\n"
        f"🕌 صلِّ على الحبيب محمد ﷺ"
    )
    status = get_access_status(user.id if user else None)
    if user and (user.id == ADMIN_ID or status == "approved"):
        clear_flow_state(context)
        await update.message.reply_text(welcome, reply_markup=main_menu_kb(show_admin=(user.id == ADMIN_ID)))
        if get_shared_session(context):
            await update.message.reply_text("جلسة Vodafone جاهزة. اختار الخدمة 👇", reply_markup=services_menu_kb())
        return

    # لا نحتفظ بجلسة Vodafone أو أي خطوة سابقة لحساب غير مفعل.
    context.user_data.clear()
    if status == "pending":
        extra = "\n\n⏳ طلبك بالفعل قيد المراجعة. هيوصلك إشعار بمجرد اتخاذ القرار."
    elif status == "blocked":
        extra = "\n\n🚫 حسابك موقوف حاليًا. تواصل مع المطور لو محتاج مراجعة القرار."
    elif status == "rejected":
        extra = "\n\n❌ طلبك السابق اترفض. تقدر تقدم طلب تفعيل جديد من الزر بالأسفل."
    else:
        extra = "\n\n🔐 استخدام الخدمات يتطلب موافقة المطور أولاً. اضغط طلب تفعيل البوت."
    await update.message.reply_text(welcome + extra, reply_markup=public_menu_kb())


# ================= الأزرار (Callback Router) =================

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    data = q.data or ""

    if data.startswith("access:"):
        return await handle_access_admin_callback(q, context, data)

    if not _is_admin(q.from_user.id):
        return await q.answer("⛔ حسابك غير مفعل لاستخدام البوت.", show_alert=True)
    await q.answer()

    if data == "auth:login":
        clear_flow_state(context)
        context.user_data["auth_step"] = "phone"
        return await q.edit_message_text("🔐 *تسجيل الدخول الموحد*\n\nابعت رقم Vodafone المكوّن من 11 رقم:", parse_mode=ParseMode.MARKDOWN)

    if data == "auth:logout":
        # إنهاء جلسة Vodafone فقط؛ موافقة المستخدم تظل محفوظة في قاعدة الصلاحيات.
        context.user_data.clear()
        await q.edit_message_text("✅ تم تسجيل الخروج وإنهاء جلسة Vodafone.")
        return await q.message.reply_text(
            "تقدر تسجل الدخول برقم Vodafone آخر من الزر بالأسفل.",
            reply_markup=main_menu_kb(show_admin=(q.from_user.id == ADMIN_ID)),
        )

    if data == "menu:main":
        return await show_main_menu_callback(q, context)

    if data == "menu:services":
        if not get_shared_session(context):
            return await q.edit_message_text("⚠️ لازم تسجل الدخول الأول. استخدم /start.")
        await q.edit_message_text("قائمة الخدمات 👇")
        return await q.message.reply_text("اختار الخدمة:", reply_markup=services_menu_kb())

    standalone_callbacks = {"svc:truecaller", "svc:spam", "svc:back", "svc:additional_menu"}
    needs_vodafone_session = data.startswith(("mb:", "fd:", "sys:", "fam:", "svc:")) and data not in standalone_callbacks
    if needs_vodafone_session and not get_shared_session(context):
        clear_flow_state(context)
        await q.answer("انتهت جلسة Vodafone. سجّل الدخول مرة تانية من /start.", show_alert=True)
        return

    if data.startswith("mb:"):
        return await moneyback_callback(q, context, data)
    if data.startswith("fd:"):
        return await flex_discount_callback(q, context, data)
    if data.startswith("sys:"):
        return await systems_callback(q, context, data)
    if data.startswith("fam:"):
        return await family_callback(q, context, data)
    if data.startswith("svc:"):
        return await extra_services_callback(q, context, data)

    return await q.answer("الاختيار غير متاح.", show_alert=True)


# ================= استقبال نصوص/ملفات وقت وجود state =================

async def on_text(update, context):
    text = (update.message.text or "").strip()
    user = update.effective_user
    user_id = user.id if user else None
    touch_user(user)

    if text == BTN_REQUEST_ACCESS:
        status = request_access(user)
        if status == "submitted":
            uname = f"@{user.username}" if user.username else "غير محدد"
            kb = InlineKeyboardMarkup([
                [InlineKeyboardButton("✅ قبول وتفعيل", callback_data=f"access:approve:{user.id}"),
                 InlineKeyboardButton("❌ رفض", callback_data=f"access:reject:{user.id}")]
            ])
            try:
                await context.bot.send_message(
                    chat_id=ADMIN_ID,
                    text=(f"📩 طلب تفعيل جديد\n\n🆔 ID: {user.id}\n"
                          f"👤 Username: {uname}\nالاسم: {user.first_name or 'غير متاح'}"),
                    reply_markup=kb,
                )
            except Exception as exc:
                log.exception("Failed to notify admin about access request: %s", exc)
                set_access_status(user.id, "new")
                await update.message.reply_text("⚠️ تعذر إرسال طلبك للمطور. جرّب طلب التفعيل مرة تانية أو تواصل معه مباشرة.", reply_markup=public_menu_kb())
                return
            return await update.message.reply_text("✅ تم إرسال طلب التفعيل للمطور. هيوصلك إشعار عند الموافقة.", reply_markup=public_menu_kb())
        if status == "pending":
            return await update.message.reply_text("⏳ طلبك قيد المراجعة بالفعل.", reply_markup=public_menu_kb())
        if status == "approved":
            return await update.message.reply_text("✅ حسابك مفعل بالفعل. ابعت /start.", reply_markup=main_menu_kb())
        if status == "blocked":
            return await update.message.reply_text("🚫 حسابك موقوف. تواصل مع المطور.", reply_markup=public_menu_kb())
        return await update.message.reply_text("لا يمكن إرسال الطلب حاليًا. استخدم /start للتحديث.", reply_markup=public_menu_kb())

    if text == BTN_CONTACT:
        if DEVELOPER_URL:
            contact_text = f"📩 للتواصل مع المطور اضغط هنا:\n{DEVELOPER_URL}"
        else:
            contact_text = (
                "📩 بيانات التواصل على تيليجرام لسه مش متضبطة.\n"
                "أضف اسم المستخدم بتاعك في DEVELOPER_TELEGRAM_USERNAME داخل .env.\n"
                f"📞 الهاتف: {CONTACT_PHONE}\n💬 واتساب: {WHATSAPP}"
            )
        return await update.message.reply_text(
            contact_text,
            disable_web_page_preview=True,
            reply_markup=public_menu_kb() if not _is_admin(user_id) else main_menu_kb(show_admin=(user_id == ADMIN_ID)),
        )

    # امنع أي مستخدم غير مفعّل من الوصول إلى خطوات تسجيل الدخول أو الخدمات.
    if not _is_admin(user_id):
        if text.startswith("/"):
            return
        return await update.message.reply_text(
            "⛔ حسابك غير مفعل لاستخدام الخدمات. اضغط *طلب تفعيل البوت* أولاً.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=public_menu_kb(),
        )

    if text == BTN_ADMIN_PANEL:
        return await admin_panel(update, context)

    if text == BTN_EXTRA_SERVICES:
        return await show_extra_services(update, context)

    if text in {BTN_SYSTEMS, BTN_INTERNET, BTN_ROLLOVER, BTN_365, BTN_RIHA, BTN_MY_SERVICES, BTN_MORE_SERVICES}:
        if not get_shared_session(context):
            return await update.message.reply_text("⚠️ سجل الدخول الموحد الأول من /start.")
        if text == BTN_INTERNET:
            return await update.message.reply_text("🌐 باقات الإنترنت\nاختار القسم:", reply_markup=internet_services_kb())
        if text == BTN_MY_SERVICES:
            return await update.message.reply_text("🧰 خدماتي\nاختار الخدمة:", reply_markup=my_services_kb())
        if text == BTN_ROLLOVER:
            return await update.message.reply_text("⏰ تزويد يومين", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("متابعة طلب التزويد", callback_data="svc:rollover")], [InlineKeyboardButton("⬅️ رجوع", callback_data="svc:back")]]))
        if text == BTN_365:
            return await update.message.reply_text("🎪 عروض 365", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("عرض العروض المتاحة", callback_data="svc:365")], [InlineKeyboardButton("⬅️ رجوع", callback_data="svc:back")]]))
        if text == BTN_RIHA:
            return await update.message.reply_text("🌟 عروض ريح بالك", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("عرض عروض ريح بالك", callback_data="svc:riha")], [InlineKeyboardButton("⬅️ رجوع", callback_data="svc:back")]]))
        if text == BTN_MORE_SERVICES:
            return await update.message.reply_text("خدمات أخرى", reply_markup=more_services_menu_kb())

    # أزرار القائمة الرئيسية Reply Keyboard ترسل نصًا عاديًا، وليست Callback Buttons.
    # لذلك نعالج ضغطها قبل خطوات إدخال الرقم أو كلمة المرور.
    if text == "⬅️ رجوع للقائمة الرئيسية":
        return await update.message.reply_text("القائمة الرئيسية للخدمات 👇", reply_markup=services_menu_kb())

    if text == BTN_LOGIN:
        clear_flow_state(context)
        context.user_data["auth_step"] = "phone"
        return await update.message.reply_text(
            "🔐 *تسجيل الدخول الموحد*\n\nابعت رقم Vodafone المكوّن من 11 رقم:",
            parse_mode=ParseMode.MARKDOWN,
        )

    if await extra_services_text_step(update, context):
        return
    if await unified_auth_text_step(update, context):
        return
    if await moneyback_text_step(update, context):
        return
    if await flex_discount_text_step(update, context):
        return
    if await systems_text_step(update, context):
        return
    if await family_text_step(update, context):
        return

    if text == BTN_LOGOUT:
        # امسح التوكن ورقم Vodafone وحالات الخدمات، مع الاحتفاظ بموافقة المستخدم.
        context.user_data.clear()
        return await update.message.reply_text(
            "✅ تم تسجيل الخروج وإنهاء جلسة Vodafone بنجاح.\n\n"
            "تقدر دلوقتي تسجل الدخول برقم Vodafone تاني من زر تسجيل الدخول.",
            reply_markup=main_menu_kb(show_admin=(user_id == ADMIN_ID)),
        )


async def post_init(app: Application):
    init_access_db()
    log.info("Access-control database initialized: %s", ACCESS_DB_PATH)
    log.info("Bot initialized with extra Vodafone services (internet, offers, line info, call history, due balance, rollover, and more).")
    if not VODAFONE_CLIENT_SECRET:
        log.error("⚠️ VODAFONE_CLIENT_SECRET غير مُعرّف! التحقق من بيانات Vodafone لن يعمل.")


# ==================== وظائف الماني باك (من ملف ماني_باك__2_.py - النسخة المحدثة) ====================

class VodafoneMoneyBack:
    def __init__(self):
        self.token = None
        self.phone = None
        self.password = None          # لتجديد التوكن تلقائياً
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'okhttp/4.12.0',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Encoding': 'gzip',
        })

    def use_shared_session(self, phone, token):
        """استخدام جلسة تسجيل الدخول الموحدة بدل طلب بيانات الدخول مرة أخرى."""
        self.phone = phone
        self.token = token
        self.session.headers.update({
            'Authorization': f'Bearer {self.token}',
            'msisdn': self.phone,
        })
    
    def login(self, phone, password):
        """تسجيل الدخول مع إرجاع (bool, message)"""
        self.phone = phone
        self.password = password
        url = "https://mobile.vodafone.com.eg/auth/realms/vf-realm/protocol/openid-connect/token"
        payload = {
            'grant_type': "password",
            'username': phone,
            'password': password,
            'client_secret': VODAFONE_CLIENT_SECRET,
            'client_id': VODAFONE_CLIENT_ID
        }
        headers = {
            'User-Agent': "okhttp/4.12.0",
            'Accept': "application/json, text/plain, */*",
            'Accept-Encoding': "gzip",
            'silentLogin': "true",
            'x-agent-operatingsystem': "15",
            'clientId': "AnaVodafoneAndroid",
            'Accept-Language': "ar",
            'x-agent-device': "Samsung SM-A165F",
            'x-agent-version': "2025.12.2",
            'x-agent-build': "1080",
            'digitalId': "25VT5Q5QWG8DK",
            'device-id': "b26ba335813fad21"
        }
        try:
            response = requests.post(url, data=payload, headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                self.token = data.get('access_token')
                self.session.headers.update({
                    'Authorization': f'Bearer {self.token}',
                    'msisdn': self.phone
                })
                return True, "✅ تم تسجيل الدخول بنجاح"
            else:
                if response.status_code == 401:
                    return False, "⚠️ رقم الهاتف أو كلمة المرور غير صحيحة"
                return False, f"❌ فشل تسجيل الدخول (كود {response.status_code})"
        except Exception as e:
            return False, f"❌ خطأ في الاتصال: {e}"
    
    def refresh_login(self):
        """إعادة تسجيل الدخول تلقائياً باستخدام البيانات المخزنة"""
        if self.phone and self.password:
            return self.login(self.phone, self.password)
        return False, "لا توجد بيانات لتسجيل الدخول"
    
    def get_usage_data(self, days=30):
        """جلب بيانات الاستخدام (تعيد البيانات أو None)"""
        if not self.token:
            return None
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        end_timestamp = int(end_date.timestamp() * 1000)
        start_timestamp = int(start_date.timestamp() * 1000)
        url = "https://mobile.vodafone.com.eg/services/dxl/usagemng/usage"
        params = {
            'relatedParty.id': self.phone,
            'validFor.startDateTime': str(start_timestamp),
            '@type': 'BalanceDetails',
            'validFor.endDateTime': str(end_timestamp),
        }
        headers = {
            'User-Agent': 'okhttp/4.11.0',
            'Connection': 'Keep-Alive',
            'Accept': 'application/json',
            'Accept-Encoding': 'gzip',
            'api-host': 'UsageManagementHost',
            'Authorization': f'Bearer {self.token}',
            'api-version': 'v2',
            'x-agent-operatingsystem': '15',
            'clientId': 'AnaVodafoneAndroid',
            'x-agent-device': 'Samsung SM-A165F',
            'x-agent-version': '2025.12.2',
            'x-agent-build': '1080',
            'msisdn': self.phone,
            'Content-Type': 'application/json',
            'Accept-Language': 'ar'
        }
        try:
            response = requests.get(url, params=params, headers=headers, timeout=15)
            if response.status_code == 200:
                return response.json()
            else:
                return None
        except Exception:
            return None
    
    def get_consumption_data(self):
        """جلب بيانات الاستهلاك (الرصيد)"""
        if not self.token:
            return None
        url = "https://mobile.vodafone.com.eg/services/dxl/usage/usageConsumptionReport"
        params = {'@type': "aggregated", 'bucket.product.publicIdentifier': self.phone}
        headers = {
            'User-Agent': "okhttp/4.12.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'api-host': "usageConsumptionHost",
            'useCase': "aggregated",
            'Authorization': f"Bearer {self.token}",
            'api-version': "v2",
            'device-id': "b26ba335813fad21",
            'x-agent-operatingsystem': "15",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Samsung SM-A165F",
            'x-agent-version': "2025.12.2",
            'x-agent-build': "1080",
            'msisdn': self.phone,
            'Content-Type': "application/json",
            'Accept-Language': "ar"
        }
        try:
            response = requests.get(url, params=params, headers=headers, timeout=10)
            if response.status_code == 200:
                return response.json()
            else:
                return None
        except Exception:
            return None
    
    def extract_moneyback_balance(self, consumption_data):
        """استخراج رصيد الماني باك من بيانات الاستهلاك"""
        if not consumption_data:
            return None
        try:
            for item in consumption_data:
                if item.get("@type") == "OTHERS":
                    for bucket in item.get("bucket", []):
                        if bucket.get("usageType") == "money":
                            for balance in bucket.get("bucketBalance", []):
                                if balance.get("@type") == "Remaining":
                                    remaining = balance.get("remainingValue", {})
                                    # remainingValue بيكون dict فيها amount و units
                                    if isinstance(remaining, dict):
                                        amount = remaining.get("amount", 0)
                                        units = remaining.get("units", "جنيه")
                                    else:
                                        amount = remaining
                                        units = "جنيه"
                                    return {"amount": amount, "units": units}
        except Exception:
            pass
        return None
    
    def parse_moneyback_operations(self, usage_data):
        """تحليل عمليات الماني باك"""
        moneyback_ops = []
        if not usage_data:
            return moneyback_ops
        for item in usage_data:
            item_type = item.get('type', '')
            description = item.get('description', '')
            if item_type == 'Adjustment' and any(word in description.lower() for word in ['فليكس', 'فلکس', 'فلێكس', 'flex', 'باقة', 'باکە']):
                enc_product_id = None
                refundable = False
                for char in item.get('usageCharacteristic', []):
                    name = char.get('name', '')
                    value = char.get('value', '')
                    if name == 'EncProductID':
                        enc_product_id = value
                    elif name == 'RefundableFlag' and value == 'Y':
                        refundable = True
                if enc_product_id and refundable:
                    amount = 0
                    rated_usage = item.get('ratedProductUsage', [])
                    if rated_usage:
                        amount = abs(rated_usage[0].get('taxIncludedRatingAmount', 0))
                    date_str = item.get('date', '')
                    try:
                        if 'T' in date_str:
                            dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
                            readable_date = dt.strftime("%Y-%m-%d")
                        else:
                            readable_date = date_str[:10] if len(date_str) >= 10 else date_str
                    except:
                        readable_date = date_str[:10]
                    
                    bundle_type = 'باقة'
                    if 'فليكس' in description or 'flex' in description.lower():
                        bundle_type = 'باقة فليكس'
                    elif 'ميكس' in description or 'mix' in description.lower():
                        bundle_type = 'باقة ميكس'
                    
                    moneyback_ops.append({
                        'description': description,
                        'amount': amount,
                        'date': date_str,
                        'readable_date': readable_date,
                        'enc_product_id': enc_product_id,
                        'type': bundle_type,
                        'refundable': refundable
                    })
        return moneyback_ops
    
    def refund_bundle(self, enc_product_id, bundle_info):
        """استرداد باقة (ترجع (bool, message))"""
        if not self.token:
            return False, "لم يتم تسجيل الدخول"
        headers = {
            'User-Agent': 'okhttp/4.12.0',
            'Connection': 'Keep-Alive',
            'Accept': 'application/json',
            'Accept-Encoding': 'gzip',
            'api-host': 'ProductOrderingManagement',
            'useCase': 'MONEYBACK',
            'Authorization': f'Bearer {self.token}',
            'api-version': 'v2',
            'x-agent-operatingsystem': '15',
            'clientId': 'AnaVodafoneAndroid',
            'x-agent-device': 'Samsung SM-A165F',
            'x-agent-version': '2025.12.2',
            'x-agent-build': '1080',
            'msisdn': self.phone,
            'Accept-Language': 'ar',
            'Content-Type': 'application/json; charset=UTF-8'
        }
        json_data = {
            'channel': {'name': 'internet'},
            'orderItem': [{
                'action': 'add',
                'product': {
                    'characteristic': [
                        {'name': 'WorkflowName', 'value': 'SelfRefund'},
                        {'name': 'EncProductID', 'value': enc_product_id},
                        {'name': 'ActionID', 'value': '10'},
                    ],
                    'relatedParty': [{'id': self.phone, 'name': 'MSISDN', 'role': 'Subscriber'}],
                },
                'eCode': 0,
            }],
            '@type': 'MoneyBack',
        }
        try:
            response = requests.post(
                'https://mobile.vodafone.com.eg/services/dxl/pom/productOrder',
                headers=headers, json=json_data, timeout=15
            )
            if response.status_code == 200:
                result = response.json()
                state = str(result.get('state', '')).lower()
                status = str(result.get('status', '')).lower()
                response_text = json.dumps(result).lower()
                success_indicators = ['completed', 'success', 'completedsuccessfully', 'تم', 'نجاح', 'اكتمل', 'مكتمل']
                if any(indicator in state or indicator in status or indicator in response_text for indicator in success_indicators):
                    return True, f"✅ تم استرداد {bundle_info['amount']} جنيه بنجاح"
                if any(word in response_text for word in ['already consumed', 'already refunded', 'مستهلكة', 'تم استهلاكها']):
                    return False, "❌ الباقة مستهلكة مسبقاً ولا يمكن استردادها"
                if any(word in response_text for word in ['not eligible', 'غير مؤهلة', 'غير متاحة']):
                    return False, "❌ الباقة غير مؤهلة للاسترداد"
                return True, f"✅ تم بدء عملية الاسترداد، سيصلك تأكيد من فودافون"
            else:
                error_msg = ""
                try:
                    error_response = response.json()
                    error_msg = error_response.get('message', response.text[:100])
                except:
                    error_msg = response.text[:100] if response.text else ""
                return False, f"❌ فشل الاسترداد (كود {response.status_code}) - {error_msg}"
        except Exception as e:
            return False, f"❌ خطأ تقني: {str(e)}"



def extract_service_class_from_token(token: str) -> str:
    """استخراج اسم النظام من بيانات JWT دون التحقق من التوقيع (للعرض فقط)."""
    if not token:
        return "غير محدد"

    clean_token = str(token).strip()
    if clean_token.lower().startswith("bearer "):
        clean_token = clean_token[7:].strip()

    decoded = None
    try:
        # استخدام PyJWT إن كانت مثبتة على الاستضافة.
        import jwt
        decoded = jwt.decode(
            clean_token,
            options={"verify_signature": False, "verify_aud": False, "verify_exp": False},
        )
    except Exception:
        # بديل لا يحتاج مكتبة إضافية: قراءة payload الخاص بـ JWT فقط.
        try:
            parts = clean_token.split(".")
            if len(parts) != 3:
                return "غير محدد"
            payload = parts[1]
            payload += "=" * (-len(payload) % 4)
            decoded = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        except Exception as exc:
            log.warning("Could not decode service class from token: %s", exc)
            return "غير محدد"

    if not isinstance(decoded, dict):
        return "غير محدد"

    user_info = decoded.get("userInfo") or {}
    if isinstance(user_info, dict):
        service_class = user_info.get("serviceClassName")
        if service_class:
            return str(service_class).strip()

    service_class = decoded.get("serviceClassName")
    if service_class:
        return str(service_class).strip()

    return "غير محدد"


def _summary_amount(value):
    """استخراج amount/units من شكل Vodafone المعتاد بأمان."""
    if isinstance(value, dict):
        return value.get("amount"), value.get("units", "")
    return value, ""


def get_login_dashboard_data(phone: str, token: str) -> dict:
    """جلب ملخص الرصيد والفليكسات وMoneyBack بعد الدخول بنفس الـ token."""
    token_service_class = extract_service_class_from_token(token)
    result = {
        "service_class": token_service_class if token_service_class != "غير محدد" else "غير متاح",
        "current_balance": "غير متاح",
        "remaining_flex": "غير متاح",
        "consumed_flex": "غير متاح",
        "limit_flex": "غير متاح",
        "renewal_date": "غير متاح",
        "moneyback_balance": "غير متاح",
    }
    try:
        api = VodafoneMoneyBack()
        api.use_shared_session(phone, token)
        data = api.get_consumption_data()
        if not isinstance(data, list):
            return result

        moneyback = api.extract_moneyback_balance(data)
        if moneyback and moneyback.get("amount") is not None:
            result["moneyback_balance"] = (
                f'{moneyback["amount"]} {moneyback.get("units") or "جنيه"}'
            )

        for item in data:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("@type", "")).upper()

            # اسم النظام: Tariff.name أو ServiceClass داخل subscriptions/characteristic.
            if item_type == "TARIFF":
                name = item.get("name")
                if name:
                    result["service_class"] = str(name)
                for sub in item.get("subscriptions", []) or []:
                    if isinstance(sub, dict) and sub.get("productType") == "ServiceClass" and sub.get("name"):
                        result["service_class"] = str(sub["name"])
                chars = item.get("characteristic", []) or []
                if isinstance(chars, dict):
                    chars = chars.get("characteristicsValue", []) or []
                for char in chars:
                    if not isinstance(char, dict):
                        continue
                    cname = char.get("name") or char.get("characteristicName")
                    if cname == "ServiceClass" and char.get("value"):
                        result["service_class"] = str(char["value"])

            buckets = item.get("bucket", []) or []
            if not isinstance(buckets, list):
                continue
            for bucket in buckets:
                if not isinstance(bucket, dict):
                    continue
                usage_type = str(bucket.get("usageType", "")).lower()
                balances = bucket.get("bucketBalance", []) or []
                for balance in balances:
                    if not isinstance(balance, dict):
                        continue
                    raw = balance.get("remainingValue")
                    amount, units = _summary_amount(raw)
                    if amount is None:
                        continue
                    if usage_type == "flex" or item_type == "FLEX":
                        result["remaining_flex"] = f"{amount} {units or 'FLEX'}"
                        valid_for = balance.get("validFor", {}) or {}
                        end_date = valid_for.get("endDateTime") if isinstance(valid_for, dict) else None
                        if end_date:
                            try:
                                parsed = datetime.fromisoformat(str(end_date).replace("Z", "+00:00"))
                                result["renewal_date"] = parsed.strftime("%Y-%m-%d %H:%M")
                            except Exception:
                                result["renewal_date"] = str(end_date)
                    elif usage_type == "limit":
                        result["limit_flex"] = f"{amount} {units or 'FLEX'}"
                    elif units.upper() in {"LE", "EGP"} or item_type == "TARIFF":
                        result["current_balance"] = f"{amount} {units or 'LE'}"

                # بعض استجابات فودافون ترسل المستهلك داخل bucketCounter.
                counters = bucket.get("bucketCounter", []) or []
                for counter in counters:
                    if not isinstance(counter, dict):
                        continue
                    amount, units = _summary_amount(counter.get("value"))
                    if amount is not None and (units or "FLEX").upper() == "FLEX":
                        result["consumed_flex"] = f"{amount} {units or 'FLEX'}"

        # محاولة إضافية لاستخراج الرصيد من Tariff إن كانت البيانات متداخلة بطريقة مختلفة.
        if result["current_balance"] == "غير متاح":
            for item in data:
                if not isinstance(item, dict) or str(item.get("@type", "")).upper() != "TARIFF":
                    continue
                for bucket in item.get("bucket", []) or []:
                    for balance in bucket.get("bucketBalance", []) or []:
                        amount, units = _summary_amount(balance.get("remainingValue"))
                        if amount is not None:
                            result["current_balance"] = f"{amount} {units or 'LE'}"
                            break
                    if result["current_balance"] != "غير متاح":
                        break
        if token_service_class != "غير محدد":
            result["service_class"] = token_service_class
        return result
    except Exception as exc:
        log.warning("Could not build login dashboard for %s: %s", phone, exc)
        return result


def get_remaining_flex_with_system(token: str, phone: str) -> dict:
    """Compatibility adapter to the dashboard helper already present in this file."""
    raw_token = str(token or "").replace("Bearer ", "", 1).strip()
    return get_login_dashboard_data(phone, raw_token)


def format_login_dashboard(phone: str, first_name: str, info: dict) -> str:
    """تنسيق رسالة ملخص الحساب التي تظهر تلقائياً بعد تسجيل الدخول."""
    display_name = (first_name or "").strip() or "صديقي"
    safe_display_name = html.escape(display_name)
    return (
        f"👋 <b>مرحباً بيك يا {safe_display_name}</b>\n\n"
        f"📱 <b>الرقم المسجل:</b> <code>{html.escape(phone)}</code>\n"
        f"📡 <b>نظامك الحالي:</b> {html.escape(str(info.get('service_class', 'غير متاح')))}\n\n"
        f"📊 <b>معلومات حسابك:</b>\n"
        f"💰 <b>الرصيد الحالي:</b> {html.escape(str(info.get('current_balance', 'غير متاح')))}\n"
        f"🎁 <b>الفليكسات المتبقية:</b> {html.escape(str(info.get('remaining_flex', 'غير متاح')))}\n"
        f"🔥 <b>الفليكسات المستهلكة:</b> {html.escape(str(info.get('consumed_flex', 'غير متاح')))}\n"
        f"⚡ <b>حد الفليكس:</b> {html.escape(str(info.get('limit_flex', 'غير متاح')))}\n"
        f"📅 <b>صلاحية الفليكسات:</b> {html.escape(str(info.get('renewal_date', 'غير متاح')))}\n"
        f"💸 <b>رصيد الماني باك:</b> {html.escape(str(info.get('moneyback_balance', 'غير متاح')))}\n\n"
    )


# ==================== فئة خصم فليكس (موجودة سابقاً) ====================
class VodafoneDiscountAuto:
    def __init__(self):
        self.session = requests.Session()
        self.token = None
        self.phone = None

    def use_shared_session(self, phone: str, token: str):
        """ربط خدمة خصم فليكس بالجلسة الموحدة الحالية."""
        self.phone = phone
        self.token = token
        self.session.headers.update({
            'Authorization': f'Bearer {self.token}',
            'msisdn': self.phone,
        })
        
    def login(self, phone: str, password: str) -> bool:
        url = "https://mobile.vodafone.com.eg/auth/realms/vf-realm/protocol/openid-connect/token"
        payload = {
            'grant_type': "password",
            'username': phone,
            'password': password,
            'client_secret': VODAFONE_CLIENT_SECRET,
            'client_id': VODAFONE_CLIENT_ID
        }
        headers = {
            'User-Agent': "okhttp/4.12.0",
            'Accept': "application/json, text/plain, */*",
            'Accept-Encoding': "gzip",
            'Content-Type': "application/x-www-form-urlencoded",
            'silentLogin': "true",
            'x-agent-operatingsystem': "15",
            'clientId': "AnaVodafoneAndroid",
            'Accept-Language': "ar",
            'x-agent-device': "Samsung SM-A165F",
            'x-agent-version': "2025.12.2",
            'x-agent-build': "1080",
            'digitalId': "25VT5Q5QWG8DK",
            'device-id': "b26ba335813fad21"
        }
        try:
            response = self.session.post(url, data=payload, headers=headers, timeout=30)
            if response.status_code == 200:
                data = response.json()
                self.token = data.get('access_token')
                self.phone = phone
                if self.token:
                    return True
            return False
        except Exception:
            return False
    
    def get_discount_offers(self) -> List[Dict]:
        if not self.token:
            return []
        url = f"https://mobile.vodafone.com.eg/services/dxl/epo/eligibleProductOffering"
        params = {
            'customerAccountId': self.phone,
            'parts.customerAccount.type': "Consumer",
            'Accept-Language': "ar",
            'type': "Tarrifs"
        }
        headers = {
            'User-Agent': "okhttp/4.12.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'api-host': "EligibleProductOfferingHost",
            'useCase': "Tarrifs",
            'Authorization': f"Bearer {self.token}",
            'api-version': "v2",
            'device-id': "b26ba335813fad21",
            'x-agent-operatingsystem': "15",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Samsung SM-A165F",
            'x-agent-version': "2025.12.2",
            'x-agent-build': "1080",
            'msisdn': self.phone,
            'Content-Type': "application/json",
            'Accept-Language': "ar"
        }
        try:
            response = self.session.get(url, params=params, headers=headers, timeout=30)
            if response.status_code == 200:
                return response.json()
            return []
        except Exception:
            return []
    
    def extract_price_from_desc(self, description: str) -> Optional[Dict]:
        try:
            patterns = [
                r'جدد ب(\d+) بدل (\d+)',
                r'ب(\d+) بدل (\d+)',
                r'بسعر (\d+) بدل (\d+)',
                r'و جدد ب(\d+) بدل (\d+)',
                r'خصم (\d+) بدل (\d+)'
            ]
            for pattern in patterns:
                match = re.search(pattern, description)
                if match:
                    discounted = int(match.group(1))
                    original = int(match.group(2))
                    if original > 0:
                        discount_percentage = ((original - discounted) / original) * 100
                    else:
                        discount_percentage = 0
                    return {
                        'original': original,
                        'discounted': discounted,
                        'discount_percentage': discount_percentage
                    }
            return None
        except:
            return None
    
    def extract_bundle_name(self, name: str, description: str) -> str:
        patterns = [r'فليكس (\d+)', r'باقة (\d+)', r'على (\d+)', r'في (\d+)']
        for pattern in patterns:
            match = re.search(pattern, description)
            if match:
                return f"فليكس {match.group(1)}"
        if name:
            return name
        elif 'فليكس' in description:
            return "فليكس"
        else:
            return "الباقة الحالية"
    
    def extract_tariff_id(self, line_item: Dict) -> str:
        characteristics = line_item.get('characteristic', {})
        values = characteristics.get('characteristicsValue', [])
        for char in values:
            if isinstance(char, dict) and char.get('characteristicName') == 'TariffID':
                return char.get('value', '')
        return ''
    
    def extract_product_id(self, line_item: Dict) -> str:
        characteristics = line_item.get('characteristic', {})
        values = characteristics.get('characteristicsValue', [])
        for char in values:
            if isinstance(char, dict) and char.get('characteristicName') == 'TibcoID':
                return char.get('value', '')
        return ''
    
    def extract_tariff_rank(self, line_item: Dict) -> str:
        categories = line_item.get('category', [])
        for cat in categories:
            if isinstance(cat, dict) and cat.get('listHierarchyId') == 'TariffRank':
                return cat.get('value', '')
        return '1'
    
    def extract_offer_rank(self, line_item: Dict) -> str:
        characteristics = line_item.get('characteristic', {})
        values = characteristics.get('characteristicsValue', [])
        for char in values:
            if isinstance(char, dict) and char.get('characteristicName') == 'OfferRank':
                return char.get('value', '')
        return '1'
    
    def extract_cohort_id(self, line_item: Dict) -> str:
        characteristics = line_item.get('characteristic', {})
        values = characteristics.get('characteristicsValue', [])
        for char in values:
            if isinstance(char, dict) and char.get('characteristicName') == 'CohortId':
                return char.get('value', '')
        return '30'
    
    def extract_all_discount_offers(self, offers_data: List) -> List[Dict]:
        all_offers = []
        if not offers_data:
            return all_offers
        
        for offer_group in offers_data:
            if not isinstance(offer_group, dict):
                continue
            parts = offer_group.get('parts', {})
            if not parts:
                continue
            product_offerings = parts.get('productOffering', [])
            if not isinstance(product_offerings, list):
                continue
            
            for product in product_offerings:
                line_items = product.get('lineItem', [])
                if not isinstance(line_items, list):
                    continue
                
                for line_item in line_items:
                    if not isinstance(line_item, dict):
                        continue
                    
                    offer_type = line_item.get('type', '')
                    description = line_item.get('desc', '')
                    name = line_item.get('name', '')
                    
                    is_discount_offer = (
                        offer_type in ['Access fees Discount', 'Usage fees Discount'] and
                        any(keyword in description for keyword in ['جدد', 'خصم', 'بدل', 'خليك'])
                    )
                    
                    if is_discount_offer:
                        price_info = self.extract_price_from_desc(description)
                        if price_info:
                            bundle_name = self.extract_bundle_name(name, description)
                            tariff_id = self.extract_tariff_id(line_item)
                            product_id = self.extract_product_id(line_item)
                            
                            if not tariff_id or not product_id:
                                continue
                            
                            offer_details = {
                                'name': name,
                                'bundle_name': bundle_name,
                                'desc': description,
                                'original_price': price_info['original'],
                                'discounted_price': price_info['discounted'],
                                'discount_amount': price_info['original'] - price_info['discounted'],
                                'discount_percentage': price_info['discount_percentage'],
                                'type': offer_type,
                                'tariff_id': tariff_id,
                                'product_id': product_id,
                                'tariff_rank': self.extract_tariff_rank(line_item),
                                'offer_rank': self.extract_offer_rank(line_item),
                                'cohort_id': self.extract_cohort_id(line_item),
                                'is_half_price': price_info['discount_percentage'] >= 45
                            }
                            all_offers.append(offer_details)
        
        if all_offers:
            half_price_offers = [o for o in all_offers if o['is_half_price']]
            other_offers = [o for o in all_offers if not o['is_half_price']]
            half_price_offers.sort(key=lambda x: x['discount_percentage'], reverse=True)
            other_offers.sort(key=lambda x: x['discount_percentage'], reverse=True)
            return half_price_offers + other_offers
        
        return all_offers
    
    def purchase_offer(self, offer: Dict) -> Tuple[bool, str]:
        if not offer.get('product_id') or not offer.get('tariff_id'):
            return False, "❌ بيانات العرض غير مكتملة"
        
        url = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
        
        payload = {
            "channel": {"name": "MobileApp"},
            "orderItem": [{
                "action": "add",
                "id": offer['product_id'],
                "itemPrice": [
                    {
                        "name": "OriginalPrice",
                        "price": {
                            "taxIncludedAmount": {
                                "unit": "LE",
                                "value": str(offer['discounted_price'])
                            }
                        }
                    },
                    {
                        "name": "MigrationFees",
                        "price": {
                            "taxIncludedAmount": {
                                "unit": "LE",
                                "value": "0.0"
                            }
                        }
                    }
                ],
                "product": {
                    "characteristic": [
                        {"name": "TariffRank", "value": offer.get('tariff_rank', '1')},
                        {"name": "TariffID", "value": offer['tariff_id']},
                        {"name": "Quota"},
                        {"name": "Validity", "@type": "MONTH", "value": "1"},
                        {"name": "MaxAdjustmentNumber", "value": "1"},
                        {"name": "offerRank", "value": offer.get('offer_rank', '1')},
                        {"name": "MigrationDesc", "value": "Intervention Offer Migration"},
                        {"name": "CohortId", "value": offer.get('cohort_id', '30')}
                    ],
                    "productSpecification": [
                        {"id": "Retention With Offer", "name": "Category"},
                        {"id": "Upon Renewal / Repurchase", "name": "MigrationRule"},
                        {"id": "0", "name": "RatePlanType"},
                        {"id": "Flex Family", "name": "BundleType"}
                    ],
                    "relatedParty": [
                        {"id": self.phone, "name": "MSISDN", "@referredType": "prepaid", "role": "Subscriber"},
                        {"id": offer['tariff_id'], "name": "TariffID", "@referredType": "prepaid", "role": "TariffID"}
                    ]
                },
                "@type": offer.get('type', 'Access fees Discount')
            }],
            "@type": "InterventionTariff"
        }
        
        headers = {
            'User-Agent': "okhttp/4.12.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'Content-Type': "application/json; charset=UTF-8",
            'api-host': "ProductOrderingManagement",
            'useCase': "InterventionTariff",
            'Authorization': f"Bearer {self.token}",
            'api-version': "v2",
            'device-id': "b26ba335813fad21",
            'x-agent-operatingsystem': "15",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Samsung SM-A165F",
            'x-agent-version': "2025.12.2",
            'x-agent-build': "1080",
            'msisdn': self.phone,
            'Accept-Language': "ar"
        }
        
        try:
            response = self.session.post(url, data=json.dumps(payload, ensure_ascii=False), headers=headers, timeout=30)
            response_data = {}
            try:
                response_data = response.json()
            except:
                pass
            
            if response.status_code in [200, 201]:
                if response_data.get('code') == "1008":
                    return True, f"✅ تم الاشتراك في خصم {offer['discount_amount']} جنيه على {offer['bundle_name']}"
                elif response_data.get('state') == "completed":
                    return True, f"✅ تم تفعيل خصم {offer['discount_amount']} جنيه على {offer['bundle_name']}"
                else:
                    return True, f"✅ تم إرسال طلب خصم {offer['discount_amount']} جنيه على {offer['bundle_name']}"
            elif response.status_code == 400 and response_data.get('code') == "1008":
                return True, f"✅ تم الاشتراك في خصم {offer['discount_amount']} جنيه على {offer['bundle_name']}"
            else:
                error_code = response_data.get('code', '')
                if error_code == "1001":
                    return False, "❌ تمت معالجة الطلب مسبقاً"
                elif error_code == "1002":
                    return False, "❌ العرض غير متاح حالياً"
                else:
                    return False, f"❌ العرض غير متاح لخطك"
        except Exception:
            return False, f"❌ خطأ في الاتصال"
    
    def run(self, phone: str, password: str) -> Tuple[bool, str]:
        try:
            if not self.login(phone, password):
                return False, "❌ فشل تسجيل الدخول"
            offers_data = self.get_discount_offers()
            if not offers_data:
                return False, "❌ لا توجد عروض متاحة"
            all_offers = self.extract_all_discount_offers(offers_data)
            if not all_offers:
                return False, "❌ لم أجد عروض خصم متاحة"
            selected_offer = all_offers[0]
            success, message = self.purchase_offer(selected_offer)
            if not success and len(all_offers) > 1:
                second_offer = all_offers[1]
                success2, message2 = self.purchase_offer(second_offer)
                if success2:
                    return True, message2
                return False, message2
            return success, message
        except Exception:
            return False, "❌ حدث خطأ غير متوقع"



# ================= MoneyBack (الجلسة الموحدة) =================
def _is_admin(user_id) -> bool:
    """True للمالك أو لأي مستخدم وافق المالك على تفعيله."""
    try:
        return int(user_id) == int(ADMIN_ID) or get_access_status(int(user_id)) == "approved"
    except (TypeError, ValueError, sqlite3.Error):
        return False


def _extract_last_refund_and_status(usage_data: list) -> dict:
    """استخراج آخر باقة تم استرجاعها وحساب حالة الـ 31 يوم"""
    info = {
        "has_last": False,
        "name": "Flex Bundle",
        "amount": 0.0,
        "date_formatted": "",
        "is_allowed": True,
        "status_reason": "متاح الآن (لم يتم استرجاع باقات مؤخراً)"
    }

    if not usage_data or not isinstance(usage_data, list):
        return info

    refund_candidates = []

    for item in usage_data:
        item_type = str(item.get("type", ""))
        desc = str(item.get("description", ""))
        chars = item.get("usageCharacteristic", [])

        # فحص إذا كانت العملية استرجاع أو باقة ماني باك سابقة
        is_refunded = False
        has_enc = False
        for ch in chars:
            c_name = ch.get("name", "")
            c_val = str(ch.get("value", ""))
            if c_name == "EncProductID" and c_val:
                has_enc = True
            if c_name == "RefundableFlag" and c_val == "N":
                is_refunded = True

        if any(w in desc.lower() for w in ["refund", "moneyback", "استرداد", "استرجاع", "ماني باك"]):
            is_refunded = True

        if (item_type == "Adjustment" and has_enc and is_refunded) or is_refunded:
            amount = 0.0
            rated = item.get("ratedProductUsage", [])
            if rated:
                amount = abs(float(rated[0].get("taxIncludedRatingAmount", 0) or 0))

            date_str = item.get("date", "")
            dt_obj = None
            try:
                if "T" in date_str:
                    dt_obj = datetime.fromisoformat(date_str.replace("Z", "+00:00")).replace(tzinfo=None)
                elif len(date_str) >= 10:
                    dt_obj = datetime.strptime(date_str[:10], "%Y-%m-%d")
            except Exception:
                pass

            if dt_obj and amount > 0:
                b_name = "Flex Bundle"
                if "فليكس" in desc or "flex" in desc.lower():
                    b_name = "Flex Bundle"
                elif desc:
                    b_name = desc

                refund_candidates.append({
                    "name": b_name,
                    "amount": amount,
                    "dt": dt_obj
                })

    if refund_candidates:
        # ترتيب العمليات لأخذ أحدث عملية استرجاع
        refund_candidates.sort(key=lambda x: x["dt"], reverse=True)
        last = refund_candidates[0]
        
        now_dt = datetime.now(ZoneInfo("Africa/Cairo")).replace(tzinfo=None)
        days_passed = (now_dt - last["dt"]).days

        info["has_last"] = True
        info["name"] = last["name"]
        info["amount"] = last["amount"]
        info["date_formatted"] = last["dt"].strftime("%Y-%m-%d %I:%M %p")

        if days_passed > 31:
            info["is_allowed"] = True
            info["status_reason"] = "متاح الآن (مرّ أكثر من 31 يوم على آخر استرجاع)"
        else:
            remaining_days = max(1, 31 - days_passed)
            info["is_allowed"] = False
            info["status_reason"] = f"غير متاح حالياً (مرّ {days_passed} يوم، متبقي {remaining_days} يوم)"
    else:
        info["status_reason"] = "متاح الآن (مرّ أكثر من 31 يوم على آخر استرجاع)"

    return info


def moneyback_view(state):
    bal = state.get("balance")
    bal_val = float(bal["amount"]) if bal and bal.get("amount") is not None else 0.0
    
    last_info = state.get("last_refund", {})
    now_cairo = datetime.now(ZoneInfo("Africa/Cairo")).strftime("%Y-%m-%d %I:%M %p")

    # بناء جزء "آخر باقة تم استرجاعها"
    if last_info.get("has_last"):
        last_bundle_section = (
            f"🔄 *آخر باقة تم استرجاعها:*\n"
            f"📦 {last_info['name']}\n"
            f"💰 القيمة: {last_info['amount']:.2f} جنيه\n"
            f"📅 التاريخ: {last_info['date_formatted']}\n\n"
        )
    else:
        last_bundle_section = (
            f"🔄 *آخر باقة تم استرجاعها:*\n"
            f"لا توجد عمليات استرجاع سابقة مسجلة\n\n"
        )

    status_icon = "✅ مسموح" if last_info.get("is_allowed", True) else "❌ غير مسموح"
    status_reason = last_info.get("status_reason", "متاح الآن (مرّ أكثر من 31 يوم على آخر استرجاع)")

    text = (
        f"📋 *تفاصيل الماني باك*\n\n"
        f"📱 *الرقم:* `{state['phone']}`\n\n"
        f"💰 *رصيد الماني باك:* {bal_val:.2f} جنيه\n\n"
        f"{last_bundle_section}"
        f"📊 *حالة الماني باك:* {status_icon}\n"
        f"📅 {status_reason}\n\n"
        f"📅 *وقت التقرير:* {now_cairo}"
    )

    ops = state.get("ops", [])
    rows = [
        [InlineKeyboardButton(f"♻️ استرداد: {o['type']} • {o['amount']} ج ({o['readable_date']})", callback_data=f"mb:r:{i}")]
        for i, o in enumerate(ops)
    ]
    rows.append([InlineKeyboardButton("🔄 تحديث", callback_data="mb:refresh")])
    rows.append([InlineKeyboardButton("❌ إنهاء", callback_data="mb:end")])
    return text, InlineKeyboardMarkup(rows)


async def moneyback_menu_handler(update, context):
    if not _is_admin(update.effective_user.id):
        return await update.message.reply_text("⛔ حسابك غير مفعل. اطلب التفعيل من /start.", reply_markup=public_menu_kb())
    session = get_shared_session(context)
    if not session:
        return await update.message.reply_text("⚠️ سجل الدخول الموحد الأول من /start.", reply_markup=main_menu_kb())

    clear_flow_state(context)
    session = get_shared_session(context)
    msg = await update.message.reply_text("⏳ جاري فتح MoneyBack  ")
    api = VodafoneMoneyBack()
    api.use_shared_session(session["phone"], session["token"])

    consumption = await asyncio.to_thread(api.get_consumption_data)
    usage = await asyncio.to_thread(api.get_usage_data, 60)
    state = {
        "api": api,
        "phone": session["phone"],
        "balance": api.extract_moneyback_balance(consumption),
        "ops": api.parse_moneyback_operations(usage),
        "last_refund": _extract_last_refund_and_status(usage),
    }
    context.user_data["mb"] = state
    view_text, kb = moneyback_view(state)
    await msg.edit_text(view_text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)


async def moneyback_text_step(update, context) -> bool:
    # MoneyBack لا يطلب بيانات دخول؛ يستخدم token الجلسة الموحدة.
    return False


async def moneyback_callback(q, context, data):
    if not _is_admin(q.from_user.id):
        return await q.answer("مش مسموح.", show_alert=True)

    state = context.user_data.get("mb")
    if not state:
        return await q.answer("الجلسة انتهت، دوس MoneyBack من تاني.", show_alert=True)

    if data == "mb:end":
        context.user_data.pop("mb", None)
        return await q.edit_message_text("تم إنهاء الجلسة ✅")

    if data == "mb:view":
        text, kb = moneyback_view(state)
        return await q.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    if data == "mb:refresh":
        await q.answer("جاري التحديث")
        api = state["api"]
        consumption = await asyncio.to_thread(api.get_consumption_data)
        usage = await asyncio.to_thread(api.get_usage_data, 60)
        state["balance"] = api.extract_moneyback_balance(consumption)
        state["ops"] = api.parse_moneyback_operations(usage)
        state["last_refund"] = _extract_last_refund_and_status(usage)
        text, kb = moneyback_view(state)
        return await q.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    if data.startswith("mb:r:"):
        i = data.split(":")[2]
        op = state["ops"][int(i)]
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأكيد الاسترداد", callback_data=f"mb:ok:{i}")],
            [InlineKeyboardButton("❌ إلغاء", callback_data="mb:view")],
        ])
        return await q.edit_message_text(
            f"⚠️ *تأكيد استرداد*\n\n📦 {op['type']}\n💵 {op['amount']} جنيه\n📅 {op['readable_date']}\n📱 `{state['phone']}`",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=kb,
        )

    if data.startswith("mb:ok:"):
        op = state["ops"][int(data.split(":")[2])]
        await q.answer("جاري الاسترداد")
        ok, msg = await asyncio.to_thread(state["api"].refund_bundle, op["enc_product_id"], op)
        log.info("MoneyBack refund phone=%s amount=%s ok=%s", state["phone"], op["amount"], ok)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 تحديث", callback_data="mb:refresh")]])
        return await q.edit_message_text(msg, reply_markup=kb)


    # ================= خصم فليكس (الجلسة الموحدة) =================

async def flex_discount_menu_handler(update, context):
    if not _is_admin(update.effective_user.id):
        return await update.message.reply_text("⛔ حسابك غير مفعل. اطلب التفعيل من /start.", reply_markup=public_menu_kb())
    session = get_shared_session(context)
    if not session:
        return await update.message.reply_text("⚠️ سجل الدخول الموحد الأول من /start.", reply_markup=main_menu_kb())

    clear_flow_state(context)
    session = get_shared_session(context)
    msg = await update.message.reply_text("⏳ جاري فحص عروض خصم فليكس  ")
    api = VodafoneDiscountAuto()
    api.use_shared_session(session["phone"], session["token"])

    offers_data = await asyncio.to_thread(api.get_discount_offers)
    all_offers = api.extract_all_discount_offers(offers_data)
    if not all_offers:
        return await msg.edit_text("مفيش عروض خصم متاحة حالياً على الرقم ده.")

    context.user_data["fd"] = {"api": api, "phone": session["phone"], "offers": all_offers}
    offer = all_offers[0]
    text_out = (
        f"💳 عرض خصم فليكس متاح:\n\n"
        f"📦 الباقة: {offer['bundle_name']}\n"
        f"💰 السعر الأصلي: {offer['original_price']} جنيه\n"
        f"💸 سعر الخصم: {offer['discounted_price']} جنيه\n"
        f"✨ نسبة الخصم: {offer['discount_percentage']:.1f}%\n\n"
        f"⚠️ هيتفعل مباشرة على الخط."
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تأكيد التفعيل", callback_data="fd:confirm:0")],
        [InlineKeyboardButton("❌ إلغاء", callback_data="fd:end")],
    ])
    await msg.edit_text(text_out, reply_markup=kb)


async def flex_discount_text_step(update, context) -> bool:
    # خصم فليكس لا يطلب بيانات دخول؛ يستخدم token الجلسة الموحدة.
    return False


async def flex_discount_callback(q, context, data):
    if not _is_admin(q.from_user.id):
        return await q.answer("مش مسموح.", show_alert=True)

    state = context.user_data.get("fd")
    if not state:
        return await q.answer("الجلسة انتهت، دوس خصم فليكس من تاني.", show_alert=True)

    if data == "fd:end":
        context.user_data.pop("fd", None)
        return await q.edit_message_text("تم الإلغاء ✅")

    if data.startswith("fd:confirm:"):
        i = int(data.split(":")[2])
        offer = state["offers"][i]
        await q.answer("جاري التفعيل")
        success, message = await asyncio.to_thread(state["api"].purchase_offer, offer)
        log.info("FlexDiscount phone=%s offer=%s ok=%s", state["phone"], offer["bundle_name"], success)
        context.user_data.pop("fd", None)
        return await q.edit_message_text(message)

    
# ==================== خدمة تحويل الأنظمة + 14 قرش ====================

def get_bundles_response_2025(access_token: str, msisdn: str):
    """جلب الأنظمة والباقات المتاحة للخط باستخدام بروفايل Vodafone الحالي."""
    url = "https://mobile.vodafone.com.eg/services/dxl/epo/eligibleProductOffering"
    params = {
        "customerAccountId": msisdn,
        "parts.customerAccount.type": "Consumer",
        "Accept-Language": "ar",
        "type": "Tarrifs",
    }
    token = access_token.replace("Bearer ", "").strip()
    headers = {
        "User-Agent": "okhttp/4.12.0",
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip",
        "api-host": "EligibleProductOfferingHost",
        "useCase": "Tarrifs",
        "Authorization": f"Bearer {token}",
        "api-version": "v2",
        "device-id": "b26ba335813fad21",
        "x-agent-operatingsystem": "15",
        "clientId": "AnaVodafoneAndroid",
        "x-agent-device": "Samsung SM-A165F",
        "x-agent-version": "2025.12.2",
        "x-agent-build": "1080",
        "msisdn": msisdn,
        "Content-Type": "application/json",
        "Accept-Language": "ar",
        "Connection": "Keep-Alive",
    }
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        if response.status_code == 200:
            return response.json()
        return None
    except requests.RequestException:
        return None
    except ValueError:
        return None

def _get_id_val(id_list, scheme_id, scheme_name=None):
    for id_item in (id_list or []):
        if scheme_name and id_item.get('schemeName') == scheme_name:
            return id_item.get('value', '')
        elif id_item.get('schemeID') == scheme_id:
            return id_item.get('value', '')
    return ''


def _get_char_val(characteristics, name):
    for char in (characteristics or []):
        if char.get('characteristicName') == name:
            return char.get('value', '')
    return ''


def extract_all_bundles_info_2025(response_data) -> List[Dict]:
    """استخراج تفاصيل الأنظمة المتاحة للتحويل"""
    bundles = []
    if not response_data or not isinstance(response_data, list):
        return bundles

    for item in response_data:
        try:
            status = item.get('status', '')
            parts = item.get('parts', {})
            subscription_ids = parts.get('subscription', {}).get('id', [])

            current_tariff_id = None
            for sub_id in subscription_ids:
                if sub_id.get('schemeID') == 'CurrentTariffID':
                    current_tariff_id = sub_id.get('value')
                    break

            for offering in parts.get('productOffering', []):
                product_id = _get_id_val(offering.get('id', []), 'ProductID')
                tariff_id = _get_id_val(offering.get('id', []), 'TariffID')
                enc_product_id = _get_id_val(offering.get('id', []), 'EncProductID', scheme_name='EncProductID')
                name = offering.get('name', 'غير معروف')
                bundle_type = offering.get('type', 'غير معروف')

                characteristics = offering.get('specification', {}).get('characteristicsValue', [])
                rank = _get_char_val(characteristics, 'Rank')
                quota = _get_char_val(characteristics, 'Quota')
                cohort_id = _get_char_val(characteristics, 'CohortId')

                price_value = 0
                for price_item in offering.get('price', []):
                    if price_item.get('text') == 'mainFees':
                        val = price_item.get('priceValue', {}).get('taxIncludedAmount', {}).get('value')
                        if val is not None:
                            price_value = val
                        break

                bundle_info = {
                    'status': status,
                    'name': name,
                    'type': bundle_type,
                    'product_id': product_id,
                    'tariff_id': tariff_id,
                    'enc_product_id': enc_product_id,
                    'rank': rank,
                    'cohort_id': cohort_id,
                    'price_value': price_value,
                    'quota': quota,
                    'current_tariff_id': current_tariff_id,
                    'categories': {},
                    'offer_rank': '',
                    'max_adj_num': '',
                    'validity': '',
                    'migration_desc': '',
                    'tibco_id': product_id,
                }

                for line_item in offering.get('lineItem', []):
                    if line_item.get('type') in ['Migration Fees', 'Downgrade']:
                        cat_info = {
                            c.get('listHierarchyId'): c.get('value', '')
                            for c in line_item.get('category', [])
                            if c.get('listHierarchyId')
                        }
                        line_chars = line_item.get('characteristic', {}).get('characteristicsValue', [])
                        bundle_info.update({
                            'categories': cat_info,
                            'offer_rank': _get_char_val(line_chars, 'OfferRank'),
                            'max_adj_num': _get_char_val(line_chars, 'MaxAdjNum'),
                            'validity': _get_char_val(line_chars, 'Validity'),
                            'migration_desc': _get_char_val(line_chars, 'MigrationDesc'),
                            'tibco_id': _get_char_val(line_chars, 'TibcoID') or product_id,
                        })
                        break

                if price_value or name != 'غير معروف':
                    bundles.append(bundle_info)
        except Exception:
            continue

    return bundles


def make_upgrade_request(access_token: str, msisdn: str, bundle_info: dict) -> dict:
    """تنفيذ طلب ترقية النظام (Upgrade / Tariff)."""
    payload = {
        "channel": {"name": "MobileApp"},
        "orderItem": [{
            "action": "add",
            "id": bundle_info.get("product_id", "Flex_2024_637"),
            "itemPrice": [{"name": "OriginalPrice", "price": {"taxIncludedAmount": {"unit": "LE", "value": str(int(float(bundle_info.get("price_value") or 0)))}}}],
            "product": {
                "characteristic": [
                    {"name": "TariffRank", "value": str(bundle_info.get("rank") or "1")},
                    {"name": "TariffID", "value": str(bundle_info.get("tariff_id") or "")},
                    {"name": "Quota", "value": str(bundle_info.get("quota") or "")},
                    {"name": "Validity", "@type": "MONTH", "value": ""},
                    {"name": "InterventionFlag", "value": "0"},
                    {"name": "NumberOfSeats", "value": ""},
                ],
                "encProductId": bundle_info.get("enc_product_id", ""),
                "productSpecification": [
                    {"id": "ConsumerType", "name": "Category"},
                    {"id": "0", "name": "RatePlanType"},
                    {"id": bundle_info.get("type", "Flex Family"), "name": "BundleType"},
                ],
                "relatedParty": [
                    {"id": msisdn, "name": "MSISDN", "@referredType": "prepaid", "role": "Subscriber"},
                    {"id": str(bundle_info.get("current_tariff_id") or "523"), "name": "TariffID", "@referredType": "prepaid", "role": "TariffID"},
                ],
            },
            "eCode": 0,
        }],
        "@type": "Tariff",
    }
    token = access_token.replace("Bearer ", "").strip()
    headers = {
        "User-Agent": "okhttp/4.12.0", "Connection": "Keep-Alive", "Accept": "application/json",
        "Accept-Encoding": "gzip", "api-host": "ProductOrderingManagement", "useCase": "Tariff",
        "Authorization": f"Bearer {token}", "api-version": "v2", "device-id": "b26ba335813fad21",
        "x-agent-operatingsystem": "15", "clientId": "AnaVodafoneAndroid", "x-agent-device": "Samsung SM-A165F",
        "x-agent-version": "2025.12.2", "x-agent-build": "1080", "msisdn": msisdn,
        "Accept-Language": "ar", "Content-Type": "application/json; charset=UTF-8",
    }
    url = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        try:
            data = response.json()
        except ValueError:
            data = {}
        code = str(data.get("code", "")) if isinstance(data, dict) else ""
        if response.status_code in (200, 201, 202) or code in ("1008", "2255"):
            return {"success": True, "message": f"✅ تم إرسال/تنفيذ طلب التحويل إلى '{bundle_info.get('name')}'، راجع حالة الخط للتأكيد."}
        reason = data.get("reason", "النظام غير متاح حالياً") if isinstance(data, dict) else "استجابة غير مفهومة"
        return {"success": False, "message": f"❌ فشل التحويل: {reason}"}
    except requests.RequestException as exc:
        return {"success": False, "message": f"❌ خطأ في الاتصال: {exc}"}

def make_downgrade_request(access_token: str, msisdn: str, bundle_info: dict) -> dict:
    """تنفيذ طلب تخفيض أو تحويل النظام (Downgrade / InterventionTariff)."""
    price_value = bundle_info.get("price_value") or 0
    payload = {
        "channel": {"name": "MobileApp"},
        "orderItem": [{
            "action": "add",
            "id": bundle_info.get("product_id", "Flex_2024_631"),
            "itemPrice": [
                {"name": "OriginalPrice", "price": {"taxIncludedAmount": {"unit": "", "value": f"{float(price_value):.1f}"}}},
                {"name": "MigrationFees", "price": {"taxIncludedAmount": {"unit": "LE", "value": "0.0"}}},
            ],
            "product": {
                "characteristic": [
                    {"name": "TariffRank", "value": str(bundle_info.get("rank") or "3")},
                    {"name": "TariffID", "value": str(bundle_info.get("tariff_id") or "")},
                    {"name": "Quota", "value": ""},
                    {"name": "Validity", "value": ""},
                    {"name": "MaxAdjustmentNumber", "value": bundle_info.get("max_adj_num", "")},
                    {"name": "offerRank", "value": str(bundle_info.get("offer_rank") or "2")},
                    {"name": "MigrationDesc", "value": bundle_info.get("migration_desc") or "Intervention Offer Migration"},
                    {"name": "CohortId", "value": str(bundle_info.get("cohort_id") or "24")},
                ],
                "productSpecification": [
                    {"id": bundle_info.get("categories", {}).get("Offer", "Migrations"), "name": "Category"},
                    {"id": bundle_info.get("categories", {}).get("MigrationRule", "Upon Migration"), "name": "MigrationRule"},
                    {"id": bundle_info.get("categories", {}).get("RatePlanType", "0"), "name": "RatePlanType"},
                    {"id": bundle_info.get("categories", {}).get("BundleType", "Flex Family"), "name": "BundleType"},
                ],
                "relatedParty": [
                    {"id": msisdn, "name": "MSISDN", "@referredType": "prepaid", "role": "Subscriber"},
                    {"id": str(bundle_info.get("current_tariff_id") or "523"), "name": "TariffID", "@referredType": "prepaid", "role": "TariffID"},
                ],
            },
            "@type": "Migration Fees", "eCode": 0,
        }],
        "@type": "InterventionTariff",
    }
    token = access_token.replace("Bearer ", "").strip()
    headers = {
        "User-Agent": "okhttp/4.12.0", "Connection": "Keep-Alive", "Accept": "application/json",
        "Accept-Encoding": "gzip", "api-host": "ProductOrderingManagement", "useCase": "InterventionTariff",
        "Authorization": f"Bearer {token}", "api-version": "v2", "device-id": "b26ba335813fad21",
        "x-agent-operatingsystem": "15", "clientId": "AnaVodafoneAndroid", "x-agent-device": "Samsung SM-A165F",
        "x-agent-version": "2025.12.2", "x-agent-build": "1080", "msisdn": msisdn,
        "Accept-Language": "ar", "Content-Type": "application/json; charset=UTF-8",
    }
    url = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        try:
            data = response.json()
        except ValueError:
            data = {}
        code = str(data.get("code", "")) if isinstance(data, dict) else ""
        state = str(data.get("state", "")).lower() if isinstance(data, dict) else ""
        if response.status_code in (200, 201, 202) or code in ("1008", "2255") or state == "completed":
            return {"success": True, "message": f"✅ تم إرسال/تنفيذ طلب التحويل إلى '{bundle_info.get('name')}'، راجع حالة الخط للتأكيد."}
        reason = data.get("reason", "النظام غير متاح حالياً") if isinstance(data, dict) else "استجابة غير مفهومة"
        return {"success": False, "message": f"❌ فشل التحويل: {reason}"}
    except requests.RequestException as exc:
        return {"success": False, "message": f"❌ خطأ في الاتصال: {exc}"}

def make_purchase_request_by_type(access_token: str, msisdn: str, bundle_info: dict) -> dict:
    """اختيار نوع الطلب تلقائياً حسب حالة الباقة"""
    if bundle_info.get('status') == 'Upgrade':
        return make_upgrade_request(access_token, msisdn, bundle_info)
    return make_downgrade_request(access_token, msisdn, bundle_info)


# ── تحويل 14 قرش ──
def run_convert_14_piaster_with_token(phone: str, raw_token: str) -> Tuple[bool, str]:
    """تحويل الرقم إلى باقة ريح بالك كله ب14 قرش باستخدام التوكن"""
    try:
        token = f"Bearer {raw_token}" if not raw_token.startswith("Bearer ") else raw_token
        url_get = "https://mobile.vodafone.com.eg/services/dxl/epo/eligibleProductOffering"
        params = {
            'customerAccountId': phone,
            'parts.customerAccount.type': "Consumer",
            'Accept-Language': "ar",
            'type': "Tarrifs"
        }
        headers = {
            'User-Agent': "okhttp/4.12.0",
            'Accept': "application/json, text/plain, */*",
            'Accept-Encoding': "gzip",
            'x-agent-operatingsystem': "15",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Samsung SM-A165F",
            'x-agent-version': "2025.12.2",
            'x-agent-build': "1080",
            'device-id': "b26ba335813fad21",
            'Accept-Language': "ar",
            'Connection': "Keep-Alive",
            'api-host': "EligibleProductOfferingHost",
            'useCase': "Tarrifs",
            'Authorization': token,
            'api-version': "v2",
            'msisdn': phone,
            'Content-Type': "application/json"
        }
        response = requests.get(url_get, params=params, headers=headers, timeout=30)
        if response.status_code != 200:
            return False, "❌ فشل في جلب معلومات الباقة"

        data = response.json()
        target_name = "ريح بالك كله ب14 قرش"
        enc_product_id, tibco_id, tariff_id, rank = None, None, None, None

        for item in data:
            if 'parts' not in item or 'productOffering' not in item['parts']:
                continue
            for product in item['parts']['productOffering']:
                if product.get('name') == target_name:
                    for id_item in product.get('id', []):
                        if id_item.get('schemeName') == 'EncProductID':
                            enc_product_id = id_item.get('value')
                        elif id_item.get('schemeID') == 'ProductID':
                            tibco_id = id_item.get('value')
                        elif id_item.get('schemeID') == 'TariffID':
                            tariff_id = id_item.get('value')
                    for char in product.get('specification', {}).get('characteristicsValue', []):
                        if char.get('characteristicName') == 'Rank':
                            rank = int(char.get('value', 99))
                    break
            if enc_product_id:
                break

        if not enc_product_id:
            return False, "❌ باقة ريح بالك 14 قرش غير متاحة لهذا الرقم"

        url_post = "https://mobile.vodafone.com.eg/services/dxl/pom/productOrder"
        payload = {
            "channel": {"name": "MobileApp"},
            "orderItem": [{
                "action": "add",
                "id": tibco_id,
                "itemPrice": [{"name": "OriginalPrice", "price": {"taxIncludedAmount": {"unit": "LE", "value": "0"}}}],
                "product": {
                    "characteristic": [
                        {"name": "TariffRank", "value": str(rank) if rank else "1"},
                        {"name": "TariffID", "value": tariff_id if tariff_id else ""},
                        {"name": "Quota", "value": ""},
                        {"name": "Validity", "@type": "MONTH", "value": ""},
                        {"name": "InterventionFlag", "value": "0"},
                        {"name": "DestNoOfSeats", "value": ""}
                    ],
                    "encProductId": enc_product_id,
                    "productSpecification": [
                        {"id": "ConsumerType", "name": "Category"},
                        {"id": "0", "name": "RatePlanType"},
                        {"id": "Other", "name": "BundleType"}
                    ],
                    "relatedParty": [
                        {"id": phone, "name": "MSISDN", "@referredType": "prepaid", "role": "Subscriber"},
                        {"id": tariff_id if tariff_id else "470", "name": "TariffID", "@referredType": "prepaid", "role": "TariffID"}
                    ]
                },
                "eCode": 0
            }],
            "@type": "Tariff"
        }
        headers_post = headers.copy()
        headers_post.update({
            'api-host': "ProductOrderingManagement",
            'useCase': "Tariff",
            'Content-Type': "application/json; charset=UTF-8"
        })
        response_post = requests.post(url_post, data=json.dumps(payload, ensure_ascii=False), headers=headers_post, timeout=30)
        if response_post.status_code in [200, 201, 400]:
            return True, f"✅ تم تحويل الرقم إلى باقة 14 قرش بنجاح!\n\n📱 الرقم: `{phone}`\n📦 الباقة: {target_name}"
        return False, f"❌ فشل التحويل (كود الخطأ: {response_post.status_code})"
    except Exception as e:
        return False, f"❌ حدث خطأ: {str(e)}"


# ── واجهة وأزرار تحويل الأنظمة في البوت ──
def _system_bundle_sort_key(bundle: Dict):
    """ترتيب الأنظمة من السعر الأصغر للأكبر، مع استخدام الرقم بالاسم كحل بديل."""
    raw_price = str(bundle.get("price_value") or "").replace(",", "")
    match = re.search(r"\d+(?:\.\d+)?", raw_price)
    if not match:
        match = re.search(r"\d+(?:\.\d+)?", str(bundle.get("name", "")))
    try:
        price = float(match.group()) if match else float("inf")
    except (TypeError, ValueError):
        price = float("inf")
    return (price, str(bundle.get("name", "")))


def systems_view_kb(bundles: List[Dict]):
    """قائمة تحويل الأنظمة حسب تقسيم فليكس 2021 وفليكس 2024."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📜 فليكس القديمة 2021", callback_data="sys:flex2021")],
        [InlineKeyboardButton("🆕 فليكس الجديدة 2024", callback_data="sys:flex2024")],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="sys:home")],
    ])


async def systems_menu_handler(update, context):
    if not _is_admin(update.effective_user.id):
        return await update.message.reply_text("⛔ حسابك غير مفعل. اطلب التفعيل من /start.", reply_markup=public_menu_kb())
    session = get_shared_session(context)
    if not session:
        return await update.message.reply_text("⚠️ سجل الدخول الموحد الأول من /start.", reply_markup=main_menu_kb())

    clear_flow_state(context)
    session = get_shared_session(context)
    msg = await update.message.reply_text("⏳ جاري جلب الأنظمة المتاحة ")
    raw_bundles = await asyncio.to_thread(get_bundles_response_2025, session["token"], session["phone"])
    bundles = extract_all_bundles_info_2025(raw_bundles) if raw_bundles else []
    # ترتيب القائمة قبل تخزينها يحافظ على تطابق أرقام أزرار الاختيار مع الأنظمة.
    bundles = sorted(bundles, key=_system_bundle_sort_key)
    context.user_data["sys"] = {
        "phone": session["phone"],
        "token": session["token"],
        "bundles": bundles,
    }
    header_text = (
        f"🔄 *تحويل الأنظمة*\n"
        f"📱 الرقم: `{session['phone']}`\n"
        f"✅ الأنظمة المتاحة للخط: {len(bundles)}\n\n"
        "اختار النظام اللي عايز تحول ليه:"
    )
    await msg.edit_text(header_text, parse_mode=ParseMode.MARKDOWN, reply_markup=systems_view_kb(bundles))


async def systems_text_step(update, context) -> bool:
    # تحويل الأنظمة لا يطلب بيانات دخول؛ يستخدم token الجلسة الموحدة.
    return False


async def systems_callback(q, context, data: str):
    if not _is_admin(q.from_user.id):
        return await q.answer("مش مسموح.", show_alert=True)

    # زر الرجوع الرئيسي يعمل حتى لو انتهت حالة قائمة الأنظمة.
    if data == "sys:home":
        context.user_data.pop("sys", None)
        await q.edit_message_text("⬅️ رجعت لقائمة الخدمات.")
        return await q.message.reply_text(
            "اختار الخدمة اللي محتاجها 👇",
            reply_markup=services_menu_kb()
        )

    state = context.user_data.get("sys")
    if not state:
        return await q.answer("الجلسة انتهت، دوس تحويل الأنظمة من تاني.", show_alert=True)

    if data == "sys:flex2021":
        rows = [[InlineKeyboardButton(f"{p['name']}", callback_data=f"sys:flex2021:choose:{i}")] for i,p in enumerate(FLEX_OLD_2021_PLANS)]
        rows.append([InlineKeyboardButton("⬅️ رجوع لقائمة الأنظمة", callback_data="sys:back")])
        return await q.edit_message_text(f"📜 *فليكس القديمة 2021*\n📱 الرقم: `{state['phone']}`\n\nاختار الباقة:", parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(rows))

    if data == "sys:flex2024":
        available = []
        for original_idx, bundle in enumerate(state.get("bundles", [])):
            product_id = str(bundle.get("product_id") or "")
            name = str(bundle.get("name") or "")
            if "Flex_2024_" in product_id or ("فليكس" in name and "2024" in name):
                available.append((original_idx, bundle))
        rows = []
        dynamic_ids = set()
        for original_idx, bundle in available:
            product_id = str(bundle.get("product_id") or "")
            dynamic_ids.add(product_id)
            price = bundle.get("price_value")
            price_text = f" • {price} ج" if price not in (None, "", 0, "0") else ""
            rows.append([InlineKeyboardButton(f"{bundle.get('name', 'فليكس 2024')}{price_text}", callback_data=f"sys:sel:{original_idx}")])
        rows.append([InlineKeyboardButton("⬅️ رجوع لقائمة الأنظمة", callback_data="sys:back")])
        if not available:
            return await q.edit_message_text(
                "🆕 فليكس الجديدة 2024\n\nلم ترجع خدمة Vodafone أي باقات 2024 متاحة لهذا الخط حاليًا.",
                reply_markup=InlineKeyboardMarkup(rows),
            )
        return await q.edit_message_text(
            f"🆕 *فليكس الجديدة 2024*\n📱 الرقم: `{state['phone']}`\n\nاختار الباقة المتاحة:",
            parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(rows),
        )

    if data.startswith("sys:flex2021:choose:"):
        idx = int(data.rsplit(":",1)[1])
        if idx < 0 or idx >= len(FLEX_OLD_2021_PLANS): return await q.answer("اختيار غير صحيح", show_alert=True)
        context.user_data["sys_flex2021_selected"] = idx
        plan = FLEX_OLD_2021_PLANS[idx]
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✅ تأكيد الاشتراك", callback_data="sys:flex2021:confirm"), InlineKeyboardButton("إلغاء", callback_data="sys:flex2021")]])
        return await q.edit_message_text(f"⚠️ تأكيد الاشتراك\nالباقة: {plan['name']}\nالرقم: {state['phone']}\nسيتم إرسال طلب الاشتراك على خطك.", reply_markup=kb)

    if data == "sys:flex2021:confirm":
        idx = context.user_data.pop("sys_flex2021_selected", None)
        if idx is None or idx >= len(FLEX_OLD_2021_PLANS): return await q.answer("بيانات الباقة انتهت", show_alert=True)
        plan = FLEX_OLD_2021_PLANS[idx]
        await q.edit_message_text(f"⏳ جاري تفعيل {plan['name']}...")
        result = await asyncio.to_thread(_extra_flex_old_activate, state["phone"], state["token"], plan["id"])
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لقائمة الأنظمة", callback_data="sys:back")]])
        return await q.edit_message_text(result["message"], reply_markup=kb)

    if data == "sys:back":
        bundles = state["bundles"]
        header_text = (
            f"🔄 *تحويل الأنظمة*\n"
            f"📱 الرقم: `{state['phone']}`\n"
            f"✅ الأنظمة المتاحة للخط: {len(bundles)}\n\n"
            f"اختار النظام اللي عايز تحول ليه:"
        )
        return await q.edit_message_text(header_text, parse_mode=ParseMode.MARKDOWN, reply_markup=systems_view_kb(bundles))

    # تحويل 14 قرش
    if data == "sys:14p":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأكيد تحويل 14 قرش", callback_data="sys:ok14p")],
            [InlineKeyboardButton("⬅️ رجوع", callback_data="sys:back")]
        ])
        return await q.edit_message_text(
            f"⚠️ *تأكيد التحويل*\n\n📱 الرقم: `{state['phone']}`\n📦 النظام: ريح بالك كله بـ 14 قرش",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb
        )

    if data == "sys:ok14p":
        await q.edit_message_text("⏳ جاري التحويل إلى باقة 14 قرش")
        ok, msg = await asyncio.to_thread(run_convert_14_piaster_with_token, state["phone"], state["token"])
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لقائمة الأنظمة", callback_data="sys:back")]])
        return await q.edit_message_text(msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    # اختيار باقة من الأنظمة المتاحة
    if data.startswith("sys:sel:"):
        idx = int(data.split(":")[2])
        bundle = state["bundles"][idx]
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأكيد التحويل", callback_data=f"sys:ok:{idx}")],
            [InlineKeyboardButton("⬅️ رجوع", callback_data="sys:back")]
        ])
        return await q.edit_message_text(
            f"⚠️ *تأكيد تحويل النظام*\n\n"
            f"📱 الرقم: `{state['phone']}`\n"
            f"📦 النظام: {bundle.get('name')}\n"
            f"💰 السعر: {bundle.get('price_value', 0)} جنيه\n"
            f"📊 النوع: {bundle.get('status', 'تغيير نظام')}",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb
        )

    if data.startswith("sys:ok:"):
        idx = int(data.split(":")[2])
        bundle = state["bundles"][idx]
        await q.edit_message_text(f"⏳ جاري التحويل إلى {bundle.get('name')}")
        res = await asyncio.to_thread(make_purchase_request_by_type, state["token"], state["phone"], bundle)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لقائمة الأنظمة", callback_data="sys:back")]])
        return await q.edit_message_text(res.get("message", "تمت العملية"), reply_markup=kb)    



    # ==================== خدمة إدارة العائلة + التطيير ====================
from concurrent.futures import ThreadPoolExecutor, as_completed

MOBILE_INVITE_URL = "https://mobile.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"
WEB_INVITE_URL = "https://web.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"

MOBILE_HEADERS_TEMPLATE = {
    'User-Agent': "okhttp/4.12.0",
    'Connection': "Keep-Alive",
    'Accept': "application/json",
    'Accept-Encoding': "gzip",
    'api-version': "v2",
    'clientId': "AnaVodafoneAndroid",
    'Accept-Language': "ar",
    'Content-Type': "application/json; charset=UTF-8"
}

WEB_HEADERS_TEMPLATE = {
    'Accept': 'application/json',
    'Accept-Language': 'AR',
    'Cache-Control': 'no-cache',
    'Connection': 'keep-alive',
    'Content-Type': 'application/json',
    'Origin': 'https://web.vodafone.com.eg',
    'Referer': 'https://web.vodafone.com.eg/spa/familySharing',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'clientId': 'WebsiteConsumer',
    'api-version': 'v2'
}

def format_phone_number(phone):
    """تحويل رقم الهاتف إلى تنسيق 010xxxxxxxx"""
    phone = str(phone).strip()
    if len(phone) == 11 and phone.startswith("20"):
        return "0" + phone[2:]
    elif len(phone) == 12 and phone.startswith("201"):
        return "0" + phone[2:]
    return phone

def normalize_msisdn(msisdn):
    """تحويل 010xxxxxxxx إلى 2010xxxxxxxx لـ API القبول"""
    if msisdn.startswith('0'):
        return '20' + msisdn[1:]
    return msisdn


# ── 1. دوال عرض الأعضاء والدعوات المعلقة ──
def _family_mobile_headers(access_token: str, msisdn: str) -> dict:
    clean_tok = access_token.replace("Bearer ", "").strip()
    return {
        "Accept": "application/json",
        "Accept-Language": "ar",
        "Authorization": f"Bearer {clean_tok}",
        "Connection": "Keep-Alive",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": "okhttp/4.12.0",
        "api-version": "v2",
        "clientId": "AnaVodafoneAndroid",
        "device-id": "060372c24b51d07a",
        "x-agent-operatingsystem": "15",
        "x-agent-device": "Realme RMX3871",
        "x-agent-version": "2025.10.3",
        "x-agent-build": "1050",
        "msisdn": msisdn,
    }


def get_family_full_status(access_token: str, msisdn: str) -> dict:
    """جلب تفاصيل العائلة الكاملة (الأونر، الأفراد النشطين، الدعوات المعلقة، والدقائق)"""
    clean_token = access_token.replace("Bearer ", "").strip()
    phone_01 = format_phone_number(msisdn)
    phone_20 = normalize_msisdn(phone_01)

    url_mobile = "https://mobile.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup?type=Family"
    url_web = "https://web.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup?type=Family"

    attempts = [
        (url_mobile, _family_mobile_headers(clean_token, phone_01)),
        (url_mobile, _family_mobile_headers(clean_token, phone_20)),
        (url_web, {
            'Accept': 'application/json',
            'Accept-Language': 'AR',
            'Authorization': f'Bearer {clean_token}',
            'Connection': 'keep-alive',
            'Content-Type': 'application/json',
            'Referer': 'https://web.vodafone.com.eg/spa/familySharing/manageFamily',
            'User-Agent': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36',
            'clientId': 'WebsiteConsumer',
            'msisdn': phone_01,
        }),
    ]

    family_data = None
    last_status = None

    for url, headers in attempts:
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            last_status = resp.status_code
            if resp.status_code == 200:
                data = resp.json()
                if data:
                    family_data = data
                    break
        except Exception:
            continue

    if family_data is None:
        if last_status == 404:
            return {
                'success': True,
                'owner_phone': phone_01,
                'owner_next_cycle': 0,
                'owner_remaining': 0,
                'family_minutes': "250.0 من 250.0",
                'active_members': [],
                'pending_members': [],
                'max_members': 2,
                'note': "⚠️ لا توجد عائلة مفعلة على هذا الخط حالياً."
            }
        return {'success': False, 'error': f"فشل جلب بيانات العائلة (كود: {last_status})"}

    active_members = []
    pending_members = []
    owner_next_cycle = 0
    owner_remaining = 0
    family_minutes = "250.0 من 250.0"
    max_members = 2

    try:
        items = family_data if isinstance(family_data, list) else [family_data]

        for group in items:
            if not isinstance(group, dict):
                continue
            parts = group.get('parts', {}) or {}

            # استخراج خصائص الجروب العامة (حد الدورة القادمة للأونر)
            group_chars = parts.get('characteristicsValue', {})
            if isinstance(group_chars, dict):
                for ch in group_chars.get('characteristicsValue', []):
                    name = ch.get('characteristicName', '')
                    val = ch.get('value', 0)
                    if name == 'nextCycleQuota':
                        owner_next_cycle = val
                    elif name == 'maxMembers':
                        try:
                            max_members = int(val)
                        except Exception:
                            pass

            for member in parts.get('member', []) or []:
                m_type = member.get('type')
                status = str(member.get('status', '0'))

                # استخراج رقم الهاتف
                phone_number = "غير معروف"
                for id_item in member.get('id', []) or []:
                    if id_item.get('schemeName') == 'MSISDN':
                        phone_number = format_phone_number(id_item.get('value', ''))
                        break

                # استخراج خصائص العضو
                flex_val = 0
                quota_percent = 10
                quota_amount = 1300
                expire_date = None

                member_chars = member.get('characteristic', {})
                if isinstance(member_chars, dict):
                    for char in member_chars.get('characteristicsValue', []) or []:
                        c_name = char.get('characteristicName')
                        c_val = char.get('value')
                        if c_name == 'flex':
                            flex_val = c_val or 0
                        elif c_name == 'quotaDist1':
                            try:
                                quota_percent = int(c_val)
                                quota_amount = int(quota_percent * 130)
                            except Exception:
                                pass
                        elif c_name == 'invitationExpireDate':
                            expire_date = c_val

                if m_type == 'Owner':
                    owner_remaining = flex_val
                elif m_type == 'Member':
                    if expire_date:
                        date_str = expire_date.split('T')[0] if 'T' in str(expire_date) else str(expire_date)
                        pending_members.append({
                            'phone': phone_number,
                            'flex': flex_val,
                            'expire_date_str': date_str
                        })
                    elif status == '1':
                        active_members.append({
                            'phone': phone_number,
                            'flex': flex_val,
                            'percent': quota_percent,
                            'quota_amount': quota_amount
                        })

        return {
            'success': True,
            'owner_phone': phone_01,
            'owner_next_cycle': owner_next_cycle or 11700,
            'owner_remaining': owner_remaining,
            'family_minutes': family_minutes,
            'active_members': active_members,
            'pending_members': pending_members,
            'max_members': max_members
        }
    except Exception as e:
        return {'success': False, 'error': f"خطأ في تحليل بيانات العائلة: {str(e)}"}

    
# ── 2. دوال إدارة العائلة الأساسية ──

def build_family_dashboard_view(info: dict) -> Tuple[str, InlineKeyboardMarkup]:
    """بناء نص العائلة وأزرار التحكم الديناميكية مطابقة لشكل الصورة تماماً"""
    owner_phone = info.get('owner_phone', '010xxxxxxxx')
    active_members = info.get('active_members', [])
    pending_members = info.get('pending_members', [])
    max_members = info.get('max_members', 2)

    total_current = len(active_members) + len(pending_members)

    lines = [
        f"👥 *أفراد العيلة ({total_current}/{max_members}):*\n",
        f"👤 `{owner_phone}`",
        f"📍 النوع: الأونر",
        f"📈 حد الدورة القادمة: {info.get('owner_next_cycle', 11700)} فليكس",
        f"🎯 الفليكسات المتبقية: {info.get('owner_remaining', 0)} فليكس",
        f"⏱️ دقائق العيلة: {info.get('family_minutes', '250.0 من 250.0')} دقيقة",
        "████████████████████\n"
    ]

    # إضافة الأفراد النشطين
    for m in active_members:
        lines.extend([
            f"👤 `{m['phone']}`",
            f"📍 النوع: فرد",
            f"🎯 النسبة: {m.get('quota_amount', 1300)} ({m.get('percent', 10)}%)",
            f"🎯 الفليكسات المتبقية: {m.get('flex', 0)} فليكس\n"
        ])

    # إضافة الدعوات المعلقة
    for p in pending_members:
        lines.append(f"⏰ `{p['phone']}` (في انتظار قبول طلب الإضافة)\n")

    text_output = "\n".join(lines).strip()

    # بناء الأزرار مطابقة للصورة تماماً
    rows = []

    # أزرار الأفراد النشطين (تعديل النسبة بجانب إزالة)
    for m in active_members:
        p_num = m['phone']
        rows.append([
            InlineKeyboardButton(f"✏️ تعديل نسبة {p_num}", callback_data=f"fam:quick_chg:{p_num}"),
            InlineKeyboardButton(f"❌ إزالة {p_num}", callback_data=f"fam:quick_rem:{p_num}")
        ])

    # أزرار الدعوات المعلقة (قبول الدعوة بجانب إلغاء الدعوة)
    for p in pending_members:
        p_num = p['phone']
        rows.append([
            InlineKeyboardButton(f"✅ قبول دعوة {p_num}", callback_data=f"fam:quick_acc:{p_num}"),
            InlineKeyboardButton(f"❌ إلغاء دعوة {p_num}", callback_data=f"fam:quick_can:{p_num}")
        ])

    # صف إضافة فرد
    rows.append([InlineKeyboardButton("➕ إضافة فرد", callback_data="fam:invite")])

    # صف ترحيل الأيام والفلكسات
    rows.append([
        InlineKeyboardButton("📅 ترحيل الأيام", callback_data="fam:rollover_quick"),
        InlineKeyboardButton("💰 الفلكسات", callback_data="fam:flex_info_quick")
    ])

    # زر تحديث
    rows.append([InlineKeyboardButton("🔄 تحديث", callback_data="fam:info")])
    rows.append([InlineKeyboardButton("⬅️ رجوع للقائمة الرئيسية", callback_data="fam:back")])

    return text_output, InlineKeyboardMarkup(rows)



def add_family_member(access_token, owner_number, member_number, quota_value):
    """إضافة عضو جديد للعائلة"""
    url = "https://web.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "msisdn": owner_number,
        "Accept": "application/json",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36",
        "Origin": "https://web.vodafone.com.eg",
        "Referer": "https://web.vodafone.com.eg/spa/familySharing",
        "clientId": "WebsiteConsumer"
    }
    payload = {
        "name": "FlexFamily",
        "type": "SendInvitation",
        "category": [
            {"value": "523", "listHierarchyId": "PackageID"},
            {"value": "47", "listHierarchyId": "TemplateID"},
            {"value": "523", "listHierarchyId": "TierID"},
            {"value": "percentage", "listHierarchyId": "familybehavior"}
        ],
        "parts": {
            "member": [
                {"id": [{"value": owner_number, "schemeName": "MSISDN"}], "type": "Owner"},
                {"id": [{"value": member_number, "schemeName": "MSISDN"}], "type": "Member"}
            ],
            "characteristicsValue": {
                "characteristicsValue": [
                    {"characteristicName": "quotaDist1", "value": str(quota_value), "type": "percentage"}
                ]
            }
        }
    }
    try:
        response = requests.post(url, data=json.dumps(payload), headers=headers, timeout=45)
        if response.status_code in [200, 201, 204]:
            return True, f"✅ تم إرسال دعوة العضوية بنجاح للرقم `{member_number}` بنسبة {quota_value}%"
        return False, f"❌ فشل إرسال الدعوة: كود {response.status_code}"
    except Exception as e:
        return False, f"❌ خطأ في الاتصال: {str(e)}"


def accept_invitation(member_token, owner_number, member_number):
    """قبول دعوة العضوية"""
    url = "https://web.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"
    headers = {
        "Authorization": f"Bearer {member_token}",
        "msisdn": member_number,
        "Accept": "application/json",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36",
        "Origin": "https://web.vodafone.com.eg",
        "Referer": "https://web.vodafone.com.eg/spa/familySharing",
        "clientId": "WebsiteConsumer"
    }
    payload = {
        "category": [{"listHierarchyId": "TemplateID", "value": "47"}],
        "name": "FlexFamily",
        "parts": {
            "member": [
                {"id": [{"schemeName": "MSISDN", "value": owner_number}], "type": "Owner"},
                {"id": [{"schemeName": "MSISDN", "value": member_number}], "type": "Member"}
            ]
        },
        "type": "AcceptInvitation"
    }
    try:
        response = requests.patch(url, headers=headers, json=payload, timeout=30)
        if response.status_code in [200, 201, 204]:
            return True, f"✅ تم قبول الدعوة بنجاح للرقم `{member_number}`"
        return False, f"❌ فشل قبول الدعوة: كود {response.status_code}"
    except Exception as e:
        return False, f"❌ خطأ في الاتصال: {str(e)}"


def change_family_quota(access_token, owner_number, member_number, quota_percentage):
    """تغيير نسبة العضو في العائلة"""
    url = "https://web.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "msisdn": owner_number,
        "Accept": "application/json",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36",
        "Origin": "https://web.vodafone.com.eg",
        "Referer": "https://web.vodafone.com.eg/spa/familySharing",
        "clientId": "WebsiteConsumer"
    }
    payload = {
        "category": [{"listHierarchyId": "TemplateID", "value": "47"}],
        "parts": {
            "characteristicsValue": {
                "characteristicsValue": [{
                    "characteristicName": "quotaDist1",
                    "type": "percentage",
                    "value": str(quota_percentage)
                }]
            },
            "member": [
                {"id": [{"schemeName": "MSISDN", "value": owner_number}], "type": "Owner"},
                {"id": [{"schemeName": "MSISDN", "value": member_number}], "type": "Member"}
            ]
        },
        "type": "QuotaRedistribution"
    }
    try:
        response = requests.patch(url, headers=headers, json=payload, timeout=30)
        if response.status_code in [200, 201, 204]:
            return True, f"✅ تم تغيير نسبة `{member_number}` إلى {quota_percentage}% بنجاح"
        return False, f"❌ فشل تغيير النسبة: كود {response.status_code}"
    except Exception as e:
        return False, f"❌ حدث خطأ: {str(e)}"


def remove_flex_family_member(access_token, owner_number, member_number):
    """حذف عضو من العائلة"""
    url = "https://web.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "msisdn": owner_number,
        "Accept": "application/json",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36",
        "Origin": "https://web.vodafone.com.eg",
        "Referer": "https://web.vodafone.com.eg/spa/familySharing",
        "clientId": "WebsiteConsumer"
    }
    payload = {
        "name": "FlexFamily",
        "type": "FamilyRemoveMember",
        "category": [{"value": "47", "listHierarchyId": "TemplateID"}],
        "parts": {
            "member": [
                {"id": [{"value": owner_number, "schemeName": "MSISDN"}], "type": "Owner"},
                {"id": [{"value": member_number, "schemeName": "MSISDN"}], "type": "Member"}
            ],
            "characteristicsValue": {
                "characteristicsValue": [
                    {"characteristicName": "Disconnect", "value": "0"},
                    {"characteristicName": "LastMemberDeletion", "value": "1"}
                ]
            }
        }
    }
    try:
        response = requests.patch(url, data=json.dumps(payload), headers=headers, timeout=30)
        if response.status_code in [200, 201, 204]:
            return True, f"✅ تم حذف العضو `{member_number}` بنجاح"
        return False, f"❌ فشل حذف العضو: كود {response.status_code}"
    except Exception as e:
        return False, f"❌ خطأ في حذف العضو: {str(e)}"


def cancel_family_invitation(access_token, owner_number, member_number):
    """إلغاء دعوة العضوية (الدعوة قيد الانتظار)"""
    url = "https://web.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "msisdn": owner_number,
        "Accept": "application/json",
        "Content-Type": "application/json; charset=UTF-8",
        "User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36",
        "Origin": "https://web.vodafone.com.eg",
        "Referer": "https://web.vodafone.com.eg/spa/familySharing",
        "clientId": "WebsiteConsumer"
    }
    payload = {
        "name": "FlexFamily",
        "type": "CancelInvitation",
        "category": [{"value": "47", "listHierarchyId": "TemplateID"}],
        "parts": {
            "member": [
                {"id": [{"schemeName": "MSISDN", "value": owner_number}], "type": "Owner"},
                {"id": [{"schemeName": "MSISDN", "value": member_number}], "type": "Member"}
            ]
        }
    }
    try:
        response = requests.patch(url, data=json.dumps(payload), headers=headers, timeout=30)
        if response.status_code in [200, 201, 204]:
            return True, f"✅ تم إلغاء الدعوة للرقم `{member_number}` بنجاح"
        elif response.status_code == 400:
            return False, "❌ الدعوة غير موجودة أو قد انتهت"
        return False, f"❌ فشل إلغاء الدعوة: كود {response.status_code}"
    except Exception as e:
        return False, f"❌ خطأ في إلغاء الدعوة: {str(e)}"


# ── 3. دوال التطيير (إرسال 4 دعوات متوازية + قبول تلقائي) ──
def _send_single_invitation(owner, member, token, quota_percent, source_type='mobile'):
    payload = {
        "name": "FlexFamily",
        "type": "SendInvitation",
        "category": [
            {"listHierarchyId": "PackageID", "value": "523"},
            {"listHierarchyId": "TemplateID", "value": "47"},
            {"listHierarchyId": "TierID", "value": "523"},
            {"listHierarchyId": "familybehavior", "value": "percentage"}
        ],
        "parts": {
            "member": [
                {"id": [{"schemeName": "MSISDN", "value": owner}], "type": "Owner"},
                {"id": [{"schemeName": "MSISDN", "value": member}], "type": "Member"}
            ],
            "characteristicsValue": {
                "characteristicsValue": [
                    {"characteristicName": "quotaDist1", "value": str(quota_percent), "type": "percentage"}
                ]
            }
        }
    }
    try:
        if source_type == 'mobile':
            headers = MOBILE_HEADERS_TEMPLATE.copy()
            headers['Authorization'] = f'Bearer {token}'
            headers['msisdn'] = owner
            headers['device-id'] = 'b26ba335813fad21'
            resp = requests.post(MOBILE_INVITE_URL, json=payload, headers=headers, timeout=30)
        else:
            headers = WEB_HEADERS_TEMPLATE.copy()
            headers['Authorization'] = f'Bearer {token}'
            headers['msisdn'] = owner
            cookies = {'GUEST_LANGUAGE_ID': 'ar_SA', 'firstLogin': 'true', 'msisdn': owner}
            resp = requests.post(WEB_INVITE_URL, json=payload, headers=headers, cookies=cookies, timeout=30)
        return resp.status_code in (200, 201)
    except Exception:
        return False


def send_multiple_invitations(owner, member, token, quota_percent):
    """إرسال 4 دعوات متوازية (2 موبايل + 2 ويب)"""
    tasks = ['mobile', 'mobile', 'web', 'web']
    success_count = 0
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(_send_single_invitation, owner, member, token, quota_percent, src) for src in tasks]
        for future in as_completed(futures):
            if future.result():
                success_count += 1
    return success_count


def accept_invitation_family_fast(owner, member, token_member):
    """قبول دعوة التطيير"""
    import time
    time.sleep(3)
    payload = {
        "category": [{"listHierarchyId": "TemplateID", "value": "47"}],
        "name": "FlexFamily",
        "parts": {
            "member": [
                {"id": [{"schemeName": "MSISDN", "value": normalize_msisdn(owner)}], "type": "Owner"},
                {"id": [{"schemeName": "MSISDN", "value": normalize_msisdn(member)}], "type": "Member"}
            ]
        },
        "type": "AcceptInvitation"
    }
    headers = MOBILE_HEADERS_TEMPLATE.copy()
    headers['Authorization'] = f'Bearer {token_member}'
    headers['msisdn'] = member
    headers['device-id'] = 'b26ba335813fad21'
    headers['api_id'] = 'APP'
    try:
        resp = requests.patch(MOBILE_INVITE_URL, json=payload, headers=headers, timeout=30)
        return resp.status_code in (200, 201, 204)
    except Exception:
        return False


# ── 4. واجهة وأزرار البوت ──
def family_main_kb():
    rows = [
        [InlineKeyboardButton("📊 عرض الأعضاء والدعوات", callback_data="fam:info")],
        [
            InlineKeyboardButton("📨 إرسال دعوة", callback_data="fam:invite"),
            InlineKeyboardButton("✅ قبول دعوة", callback_data="fam:accept")
        ],
        [
            InlineKeyboardButton("📊 تغيير النسبة", callback_data="fam:quota"),
            InlineKeyboardButton("❌ حذف عضو", callback_data="fam:remove")
        ],
        [
            InlineKeyboardButton("🚫 إلغاء دعوة معلقة", callback_data="fam:cancel_inv"),
            InlineKeyboardButton("✈️ التطيير (4 دعوات)", callback_data="fam:tatyer")
        ],
        [InlineKeyboardButton("❌ إنهاء الجلسة", callback_data="fam:end")]
    ]
    return InlineKeyboardMarkup(rows)


def family_quota_kb(prefix: str):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("10% (1300)", callback_data=f"{prefix}:10"),
            InlineKeyboardButton("20% (2600)", callback_data=f"{prefix}:20"),
            InlineKeyboardButton("40% (5200)", callback_data=f"{prefix}:40"),
        ],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]
    ])


async def family_menu_handler(update, context):
    if not _is_admin(update.effective_user.id):
        return await update.message.reply_text("⛔ حسابك غير مفعل. اطلب التفعيل من /start.", reply_markup=public_menu_kb())
    session = get_shared_session(context)
    if not session:
        return await update.message.reply_text("⚠️ سجل الدخول الموحد الأول من /start.", reply_markup=main_menu_kb())

    clear_flow_state(context)
    session = get_shared_session(context)
    context.user_data["fam"] = {
        "phone": session["phone"],
        "token": session["token"],
    }
    return await update.message.reply_text(
        f"👨‍👩‍👧‍👦 *إدارة العائلة (Flex Family)*\n"
        f"👑 رقم الأونر: `{session['phone']}`\n\n"
        "اختار العملية المطلوبة:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=family_main_kb(),
    )


async def family_text_step(update, context) -> bool:
    step = context.user_data.get("fam_step")
    if not step:
        return False

    text = update.message.text.strip()

    state = context.user_data.get("fam")
    if not state:
        context.user_data.pop("fam_step", None)
        return False

    # إرسال دعوة عادية
    if step == "invite_member":
        clean_phone = re.sub(r"[\s\-]", "", text)
        if not is_valid_phone(clean_phone):
            await update.message.reply_text("❌ رقم غير صحيح، ابعت رقم الفرد (11 رقم):")
            return True
        state["target_member"] = clean_phone
        context.user_data.pop("fam_step", None)
        await update.message.reply_text(
            f"📊 اختار نسبة الحصة للرقم `{clean_phone}`:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=family_quota_kb("fam:inv_q")
        )
        return True

    # تغيير نسبة عضو
    if step == "quota_member":
        clean_phone = re.sub(r"[\s\-]", "", text)
        if not is_valid_phone(clean_phone):
            await update.message.reply_text("❌ رقم غير صحيح، ابعت رقم الفرد (11 رقم):")
            return True
        state["target_member"] = clean_phone
        context.user_data.pop("fam_step", None)
        await update.message.reply_text(
            f"📊 اختار النسبة الجديدة للرقم `{clean_phone}`:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=family_quota_kb("fam:chg_q")
        )
        return True

    # حذف عضو
    if step == "remove_member":
        clean_phone = re.sub(r"[\s\-]", "", text)
        if not is_valid_phone(clean_phone):
            await update.message.reply_text("❌ رقم غير صحيح، ابعت رقم الفرد (11 رقم):")
            return True
        state["target_member"] = clean_phone
        context.user_data.pop("fam_step", None)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأكيد الحذف", callback_data="fam:ok_remove")],
            [InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]
        ])
        await update.message.reply_text(
            f"⚠️ متأكد إنك عايز تحذف الرقم `{clean_phone}` من العائلة؟",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb
        )
        return True

    # إلغاء دعوة معلقة
    if step == "cancel_inv_member":
        clean_phone = re.sub(r"[\s\-]", "", text)
        if not is_valid_phone(clean_phone):
            await update.message.reply_text("❌ رقم غير صحيح، ابعت رقم الفرد (11 رقم):")
            return True
        context.user_data.pop("fam_step", None)
        msg = await update.message.reply_text("⏳ جاري إلغاء الدعوة")
        ok, res_msg = await asyncio.to_thread(cancel_family_invitation, state["token"], state["phone"], clean_phone)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])
        await msg.edit_text(res_msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
        return True

    # قبول دعوة
    if step == "accept_member_phone":
        clean_phone = re.sub(r"[\s\-]", "", text)
        if not is_valid_phone(clean_phone):
            await update.message.reply_text("❌ رقم غير صحيح، ابعت رقم الفرد (11 رقم):")
            return True
        state["accept_member"] = clean_phone
        context.user_data["fam_step"] = "accept_member_pass"
        await update.message.reply_text(f"🔑 ابعت باسورد الفرد (`{clean_phone}`) لقبول الدعوة:", parse_mode=ParseMode.MARKDOWN)
        return True

    if step == "accept_member_pass":
        member_phone = state.get("accept_member")
        context.user_data.pop("fam_step", None)
        try:
            await update.message.delete()
        except Exception:
            pass

        msg = await update.effective_chat.send_message(f"⏳ جاري تسجيل دخول الفرد `{member_phone}` وقبول الدعوة", parse_mode=ParseMode.MARKDOWN)
        auth_res = await asyncio.to_thread(_vodafone_login_sync, member_phone, text)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])
        if not auth_res.get("success"):
            await msg.edit_text(f"❌ فشل تسجيل دخول الفرد: {auth_res.get('message', 'باسورد غير صحيح')}", reply_markup=kb)
            return True

        ok, res_msg = await asyncio.to_thread(accept_invitation, auth_res["token"], state["phone"], member_phone)
        await msg.edit_text(res_msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
        return True

    # خطوات التطيير
    if step == "tatyer_member":
        clean_phone = re.sub(r"[\s\-]", "", text)
        if not is_valid_phone(clean_phone):
            await update.message.reply_text("❌ رقم غير صحيح، ابعت رقم الفرد (11 رقم):")
            return True
        state["tatyer_member"] = clean_phone
        context.user_data.pop("fam_step", None)
        await update.message.reply_text(
            f"✈️ *التطيير للرقم:* `{clean_phone}`\n📊 اختار نسبة الحصة:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=family_quota_kb("fam:tat_q")
        )
        return True

    if step == "tatyer_member_pass":
        member_phone = state.get("tatyer_member")
        quota = state.get("tatyer_quota", 10)
        context.user_data.pop("fam_step", None)
        try:
            await update.message.delete()
        except Exception:
            pass

        msg = await update.effective_chat.send_message(
            f"⏳ جاري إرسال 4 دعوات متوازية للرقم `{member_phone}` وقبولها تلقائياً",
            parse_mode=ParseMode.MARKDOWN
        )
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])

        auth_member = await asyncio.to_thread(_vodafone_login_sync, member_phone, text)
        if not auth_member.get("success"):
            await msg.edit_text(f"❌ فشل تسجيل دخول الفرد: {auth_member.get('message', 'باسورد خاطئ')}", reply_markup=kb)
            return True

        inv_count = await asyncio.to_thread(send_multiple_invitations, state["phone"], member_phone, state["token"], quota)
        acc_ok = await asyncio.to_thread(accept_invitation_family_fast, state["phone"], member_phone, auth_member["token"])

        res_text = (
            f"✈️ *نتيجة عملية التطيير*\n\n"
            f"📨 الدعوات المرسلة بنجاح: {inv_count}/4\n"
            f"✅ القبول التلقائي: {'تم بنجاح ✅' if acc_ok else 'لم يكتمل (يمكنك القبول يدوياً)'}"
        )
        await msg.edit_text(res_text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
        return True

    return False


async def family_callback(q, context, data: str):
    if not _is_admin(q.from_user.id):
        return await q.answer("مش مسموح.", show_alert=True)

    state = context.user_data.get("fam")
    if not state:
        return await q.answer("الجلسة انتهت، دوس أتحكم في عائلتي من تاني.", show_alert=True)

    if data == "fam:end":
        context.user_data.pop("fam", None)
        context.user_data.pop("fam_step", None)
        return await q.edit_message_text("تم إنهاء الجلسة ✅")

    if data == "fam:back":
        context.user_data.pop("fam_step", None)
        return await q.edit_message_text(
            f"👨‍👩‍👧‍👦 *إدارة العائلة*\n👑 رقم الأونر: `{state['phone']}`\n\nاختار العملية المطلوبة:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=family_main_kb()
        )

# عرض الأعضاء والدعوات
# ── عرض تفاصيل العائلة (الشاشة المطابقة للصورة) ──
    if data == "fam:info":
        await q.answer("جاري التحديث")
        info = await asyncio.to_thread(get_family_full_status, state["token"], state["phone"])
        if not info.get("success"):
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])
            return await q.edit_message_text(f"❌ {info.get('error')}", reply_markup=kb)

        view_text, view_kb = build_family_dashboard_view(info)
        return await q.edit_message_text(view_text, parse_mode=ParseMode.MARKDOWN, reply_markup=view_kb)

    # ── العمليات السريعة من شاشة العائلة ──
    if data.startswith("fam:quick_chg:"):
        p_num = data.split(":")[2]
        state["target_member"] = p_num
        context.user_data.pop("fam_step", None)
        return await q.edit_message_text(
            f"📊 اختار النسبة الجديدة للرقم `{p_num}`:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=family_quota_kb("fam:chg_q")
        )

    if data.startswith("fam:quick_rem:"):
        p_num = data.split(":")[2]
        state["target_member"] = p_num
        context.user_data.pop("fam_step", None)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ تأكيد الحذف", callback_data="fam:ok_remove")],
            [InlineKeyboardButton("⬅️ إلغاء ورجوع", callback_data="fam:info")]
        ])
        return await q.edit_message_text(
            f"⚠️ متأكد إنك عايز تحذف الرقم `{p_num}` من العائلة؟",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb
        )

    if data.startswith("fam:quick_can:"):
        p_num = data.split(":")[2]
        await q.edit_message_text(f"⏳ جاري إلغاء الدعوة للرقم `{p_num}`", parse_mode=ParseMode.MARKDOWN)
        ok, res_msg = await asyncio.to_thread(cancel_family_invitation, state["token"], state["phone"], p_num)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لشاشة العائلة", callback_data="fam:info")]])
        return await q.edit_message_text(res_msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    if data.startswith("fam:quick_acc:"):
        p_num = data.split(":")[2]
        state["accept_member"] = p_num
        context.user_data["fam_step"] = "accept_member_pass"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:info")]])
        return await q.edit_message_text(
            f"🔑 لقبول الدعوة مباشرة، ابعت كلمة سر حساب الفرد (`{p_num}`):",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb
        )

    # زر ترحيل الأيام السريع
    if data == "fam:rollover_quick":
        await q.answer("جاري ترحيل الأيام")
        ok, msg = await asyncio.to_thread(activate_rollover, state["phone"], state["token"])
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لشاشة العائلة", callback_data="fam:info")]])
        return await q.edit_message_text(f"📅 *ترحيل الأيام:*\n\n{msg.get('reason', 'تم بنجاح') if isinstance(msg, dict) else msg}", parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    # زر الفلكسات السريع
    if data == "fam:flex_info_quick":
        await q.answer("جاري فحص رصيد الفليكسات")
        flex_info = await asyncio.to_thread(get_remaining_flex_with_system, f"Bearer {state['token']}", state['phone'])
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع لشاشة العائلة", callback_data="fam:info")]])
        text_f = (
            f"💰 *تفاصيل الفلكسات:*\n\n"
            f"• الفليكسات المتبقية: {flex_info.get('remaining_flex', '0 FLEX')}\n"
            f"• الرصيد الحالي: {flex_info.get('current_balance', '0.00 جنيه')}\n"
            f"• تاريخ التجديد: {flex_info.get('renewal_date', 'غير محدد')}"
        )
        return await q.edit_message_text(text_f, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
    
    # إرسال دعوة
    if data == "fam:invite":
        context.user_data["fam_step"] = "invite_member"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:back")]])
        return await q.edit_message_text("📨 *إرسال دعوة*\n\nابعت رقم الفرد المراد إضافته:", parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    if data.startswith("fam:inv_q:"):
        quota = int(data.split(":")[2])
        member = state.get("target_member")
        await q.edit_message_text(f"⏳ جاري إرسال الدعوة للرقم `{member}`", parse_mode=ParseMode.MARKDOWN)
        ok, res_msg = await asyncio.to_thread(add_family_member, state["token"], state["phone"], member, quota)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])
        return await q.edit_message_text(res_msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    # قبول دعوة
    if data == "fam:accept":
        context.user_data["fam_step"] = "accept_member_phone"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:back")]])
        return await q.edit_message_text("✅ *قبول دعوة*\n\nابعت رقم الفرد اللي وصلته الدعوة:", parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    # تغيير النسبة
    if data == "fam:quota":
        context.user_data["fam_step"] = "quota_member"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:back")]])
        return await q.edit_message_text("📊 *تغيير النسبة*\n\nابعت رقم الفرد اللي عايز تغير نسبته:", parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    if data.startswith("fam:chg_q:"):
        quota = int(data.split(":")[2])
        member = state.get("target_member")
        await q.edit_message_text(f"⏳ جاري تغيير النسبة للرقم `{member}`", parse_mode=ParseMode.MARKDOWN)
        ok, res_msg = await asyncio.to_thread(change_family_quota, state["token"], state["phone"], member, quota)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])
        return await q.edit_message_text(res_msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    # حذف عضو
    if data == "fam:remove":
        context.user_data["fam_step"] = "remove_member"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:back")]])
        return await q.edit_message_text("❌ *حذف عضو*\n\nابعت رقم الفرد اللي عايز تحذفه:", parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    if data == "fam:ok_remove":
        member = state.get("target_member")
        await q.edit_message_text(f"⏳ جاري حذف العضو `{member}`", parse_mode=ParseMode.MARKDOWN)
        ok, res_msg = await asyncio.to_thread(remove_flex_family_member, state["token"], state["phone"], member)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])
        return await q.edit_message_text(res_msg, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    # إلغاء دعوة معلقة
    if data == "fam:cancel_inv":
        context.user_data["fam_step"] = "cancel_inv_member"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:back")]])
        return await q.edit_message_text("🚫 *إلغاء دعوة معلقة*\n\nابعت رقم الفرد اللي عايز تلغي دعوته:", parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

    # قائمة التطيير (4 دعوات متوازية)
    if data == "fam:tatyer":
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📨 إرسال 4 دعوات فقط", callback_data="fam:tat_mode:send")],
            [InlineKeyboardButton("🔄 إرسال 4 دعوات + قبول تلقائي", callback_data="fam:tat_mode:accept")],
            [InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]
        ])
        return await q.edit_message_text(
            "✈️ *نظام التطيير (إدارة العائلة المتقدمة)*\n\n"
            "يرسل 4 دعوات متوازية في نفس اللحظة (2 موبايل + 2 ويب):\n"
            "اختار نوع العملية:",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb
        )

    if data.startswith("fam:tat_mode:"):
        state["tatyer_mode"] = data.split(":")[2]
        context.user_data["fam_step"] = "tatyer_member"
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:back")]])
        return await q.edit_message_text("✈️ ابعت رقم الفرد المراد دعوته:", reply_markup=kb)

    if data.startswith("fam:tat_q:"):
        quota = int(data.split(":")[2])
        state["tatyer_quota"] = quota
        member = state.get("tatyer_member")
        mode = state.get("tatyer_mode", "send")

        if mode == "accept":
            context.user_data["fam_step"] = "tatyer_member_pass"
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ إلغاء", callback_data="fam:back")]])
            return await q.edit_message_text(f"🔐 ابعت باسورد الفرد (`{member}`) لتنفيذ الإرسال والقبول التلقائي:", parse_mode=ParseMode.MARKDOWN, reply_markup=kb)

        await q.edit_message_text(f"⏳ جاري إرسال 4 دعوات متوازية للرقم `{member}` بنسبة {quota}%", parse_mode=ParseMode.MARKDOWN)
        inv_count = await asyncio.to_thread(send_multiple_invitations, state["phone"], member, state["token"], quota)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="fam:back")]])
        return await q.edit_message_text(
            f"✈️ *نتيجة التطيير*\n\n✅ تم إرسال {inv_count}/4 دعوات بنجاح للرقم `{member}`",
            parse_mode=ParseMode.MARKDOWN, reply_markup=kb
        )


    
def validate_startup_environment() -> bool:
    problems = []
    if not BOT_TOKEN:
        problems.append("BOT_TOKEN: ضيف توكن البوت من BotFather.")
    if not ADMIN_TELEGRAM_ID:
        problems.append("ADMIN_TELEGRAM_ID: ضيف رقم حسابك الإداري على تيليجرام.")
    elif ADMIN_ID is None:
        problems.append("ADMIN_TELEGRAM_ID: لازم يكون رقم تيليجرام صحيح من غير حروف.")
    if not VODAFONE_CLIENT_SECRET:
        problems.append("VODAFONE_CLIENT_SECRET: ضيف قيمة إعداد تطبيق Vodafone المصرح باستخدامها.")
    if problems:
        print("❌ البوت مش هيبدأ قبل ما تكمل الإعدادات المطلوبة في ملف .env:", flush=True)
        for problem in problems:
            print("- " + problem, flush=True)
        print("راجع .env.example للتفاصيل.", flush=True)
        return False
    return True


def main():
    if not validate_startup_environment():
        return
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.Text([BTN_MONEYBACK]), moneyback_menu_handler))
    app.add_handler(MessageHandler(filters.Text([BTN_FLEX_DISCOUNT]), flex_discount_menu_handler))
    app.add_handler(MessageHandler(filters.Text([BTN_SYSTEMS]), systems_menu_handler))
    app.add_handler(MessageHandler(filters.Text([BTN_FAMILY]), family_menu_handler)) 
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    log.info("Bot Ready. Admin ID: %s | Trader: %s", ADMIN_ID, TRADER_NAME)
    log.info("Bot started. Listening for messages")
    app.run_polling()

if __name__ == "__main__":
    asyncio.set_event_loop(asyncio.new_event_loop())
    main()