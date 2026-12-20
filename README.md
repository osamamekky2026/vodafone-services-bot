# بوت خدمات Vodafone — أسامة مكي (نسخة الاستضافة)

بوت تيليجرام (long polling) شغال على Render على خطة Free.

- الملف الأساسي: `osama_vodafone_services_bot.py`
- `keepalive.py`: سيرفر HTTP صغير بيرد على بورت المنصة عشان الخدمة تفضل شغالة وRender يعرف إنها healthy.
- الإعدادات كلها من Environment Variables على Render (مش من `.env`): `BOT_TOKEN`، `ADMIN_TELEGRAM_ID`، `VODAFONE_CLIENT_SECRET`.
- ملف `.env` مش موجود هنا ومش المفروض يترفع على GitHub خالص.

Build: `pip install -r requirements.txt`
Start: `python keepalive.py & python osama_vodafone_services_bot.py`
