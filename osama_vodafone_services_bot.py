"""نقطة التشغيل: البوت الفعلي في bot.py. الملف ده مجرد واجهة عشان أمر التشغيل على الاستضافة."""
import runpy

if __name__ == "__main__":
    runpy.run_path("bot.py", run_name="__main__")
