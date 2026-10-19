from dotenv import load_dotenv
import os
load_dotenv()



import port
import telebot
from openai import OpenAI
import traceback
import datetime
import json
from main1 import app
from app import app
import os
import random
import base64
from server import keep_alive
from deep_translator import GoogleTranslator
from gtts import gTTS
from telebot import types  # inline keyboard uchun
from apscheduler.schedulers.background import BackgroundScheduler
import re
import time
import threading
import requests   
# === API kalitlaringiz ===
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
BOT_TOKEN = os.getenv('BOT_TOKEN')
ADMIN_ID = 6577960742 # O'zingizning Telegram ID'ingiz

bot = telebot.TeleBot(BOT_TOKEN)
client = OpenAI(api_key=OPENAI_API_KEY)
# === Global vaqtinchalik rasm tavsiflari ===
image_context = {}


LIMIT_FILE = 'limits.json'
USERS_FILE = 'users.json'
DAILY_LIMIT = 20

REMINDER_FILE = "reminders.json"
pending_images = {}  # foydalanuvchidan kelayotgan rasmlar vaqtincha shu yerda saqlanadi
pending_images_edit = set()
pending_images_combine = {}

def load_reminders():
    if os.path.exists(REMINDER_FILE):
        with open(REMINDER_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_reminders(data):
    with open(REMINDER_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

if os.path.exists(REMINDER_FILE):
    with open(REMINDER_FILE, 'r', encoding='utf-8') as f:
        reminders = json.load(f)
else:
    reminders = []

# === Fayllarni yuklash yoki yaratish ===
if os.path.exists(LIMIT_FILE):
    with open(LIMIT_FILE, 'r') as f:
        user_limits = json.load(f)
else:
    user_limits = {}

if os.path.exists(USERS_FILE):
    with open(USERS_FILE, 'r') as f:
        users = json.load(f)
else:
    users = []

# === Limit funksiyalari ===
def keep_awake():
    while True:
        try:
            requests.get("https://github.com/Robotech203/Server-bot")  # O'z URL'ingni yoz
            print("Ping yuborildi - server uyg‘oq")
        except Exception as e:
            print(f"Ping xato: {e}")
        time.sleep(60)  # har 1 daqiqada ping

# Funksiyani fon thread sifatida ishga tushirish
threading.Thread(target=keep_awake, daemon=True).start()
def save_limits():
    with open(LIMIT_FILE, 'w') as f:
        json.dump(user_limits, f)
@bot.message_handler(content_types=['photo'])
def handle_photo_commands(message):
    user_id = message.from_user.id
    register_user(user_id)

    # === 1. Edit rejimi ===
    if user_id in pending_images_edit:
        try:
            file_id = message.photo[-1].file_id
            file_info = bot.get_file(file_id)
            downloaded = bot.download_file(file_info.file_path)
            local_file = f"{user_id}_{file_id}.jpg"
            with open(local_file, 'wb') as f:
                f.write(downloaded)

            with open(local_file, "rb") as img_file:
                b64_image = base64.b64encode(img_file.read()).decode('utf-8')

            response = client.chat.completions.create(
                model="gpt-5.6",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Bu rasmda nima bor?"},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}}
                        ]
                    }
                ]
            )
            caption = response.choices[0].message.content
            bot.send_message(message.chat.id, f"🧠 Rasm tahlili:\n{caption}")
            os.remove(local_file)
            pending_images_edit.remove(user_id)
            increase_limit(user_id)
        except Exception as e:
            bot.send_message(message.chat.id, f"❌ Xatolik:\n{e}")
            pending_images_edit.remove(user_id)

    # === 2. Combine rejimi ===
    elif user_id in pending_images_combine:
        try:
            file_id = message.photo[-1].file_id
            file_info = bot.get_file(file_id)
            downloaded = bot.download_file(file_info.file_path)

            file_path = f"{user_id}_{len(pending_images_combine[user_id])}.jpg"
            with open(file_path, "wb") as f:
                f.write(downloaded)

            pending_images_combine[user_id].append(file_path)
            bot.send_message(message.chat.id, f"✅ {len(pending_images_combine[user_id])}-rasm saqlandi.")

            if len(pending_images_combine[user_id]) == 2:
                bot.send_message(message.chat.id, "🎨 Birlashtirilmoqda...")

                with open(pending_images_combine[user_id][0], "rb") as img1, open(pending_images_combine[user_id][1], "rb") as img2:
                    b64_1 = base64.b64encode(img1.read()).decode("utf-8")
                    b64_2 = base64.b64encode(img2.read()).decode("utf-8")

                response = client.chat.completions.create(
                    model="gpt-5.6",
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": "Ushbu ikki rasm asosida futuristik, kreativ rasm tasvirini tavsiflang."},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_1}"}},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_2}"}}
                            ]
                        }
                    ]
                )
                prompt = response.choices[0].message.content

                image_response = client.images.generate(
                    model="gpt-image-2.5-sunburst",
                    prompt=prompt,
                    size="1024x1024",
                    quality="standard",
                    n=1
                )

                image_url = image_response.data[0].url
                bot.send_photo(message.chat.id, image_url, caption="🧩 Yaratilgan rasm tayyor!")

                for path in pending_images_combine[user_id]:
                    if os.path.exists(path):
                        os.remove(path)
                del pending_images_combine[user_id]

        except Exception as e:
            bot.send_message(message.chat.id, f"❌ Xatolik:\n{e}")
            pending_images_combine[user_id] = []

    # === Aks holda rasm rad qilinadi ===
    else:
        bot.send_message(message.chat.id, "📌 Iltimos, avval /editimage yoki /combine_image komandalaridan birini yuboring.")

def save_users():
    with open(USERS_FILE, 'w') as f:
        json.dump(users, f)

def register_user(user_id):
    if user_id not in users:
        users.append(user_id)
        save_users()
@bot.message_handler(commands=['logs'])
def show_logs(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "🚫 Bu buyruq faqat admin uchun.")
        return

    try:
        with open("logs.txt", "r", encoding="utf-8") as f:
            lines = f.readlines()
            last_lines = lines[-100:]  # ✅ So‘nggi 100 ta qatorni olib
            reply = "".join(last_lines).strip()
            if not reply:
                reply = "📭 Loglar bo‘sh."
            # 🧾 Telegram cheklovi: faqat 4096 belgigacha yuboriladi
            bot.send_message(message.chat.id, f"📄 So‘nggi loglar:\n\n{reply[-4000:]}")
    except FileNotFoundError:
        bot.send_message(message.chat.id, "📁 Log fayli topilmadi.")

def check_limit(user_id):
    today = datetime.date.today().isoformat()
    if str(user_id) not in user_limits:
        user_limits[str(user_id)] = {"date": today, "count": 0}
        return True
    user_data = user_limits[str(user_id)]
    if user_data["date"] != today:
        user_limits[str(user_id)] = {"date": today, "count": 0}
        return True
    return user_data["count"] < DAILY_LIMIT
def save_reminders():
    with open(REMINDER_FILE, 'w') as f:
        json.dump(reminders, f)
@bot.message_handler(commands=['reminder'])
def set_reminder(message):
    pattern = r'/reminder (\d{1,2}:\d{2}) (.+)'
    match = re.match(pattern, message.text)

    if not match:
        bot.send_message(message.chat.id, "❓ Foydalanish:\n/reminder 14:30 Kitob o‘qishni eslat", parse_mode='Markdown')
        return

    time_str = match.group(1)
    text = match.group(2)

    user_id = message.chat.id
    reminder = {"time": time_str, "text": text, "user_id": user_id}
    reminders.append(reminder)
    save_reminders()

    bot.send_message(user_id, f"⏰ Eslatma saqlandi: {time_str} da — \"{text}\"")
    
def check_reminders():
    now = datetime.datetime.now().strftime('%H:%M')
    for reminder in list(reminders):
        if reminder["time"] == now:
            try:
                bot.send_message(reminder["user_id"], f"🔔 Eslatma: {reminder['text']}")
                reminders.remove(reminder)
                save_reminders()
            except Exception as e:
                print("❌ Eslatma yuborilmadi:", e)

scheduler = BackgroundScheduler()
scheduler.add_job(check_reminders, "interval", minutes=1)
scheduler.start()

FEATURE_LIMITS = {
    "draw": 3,
    "voice": 3,
    "video": 1  # yangi qo‘shildi
}
    
@bot.message_handler(commands=['edit_reminder'])
def edit_reminder(message):
    text = message.text.replace("/edit_reminder", "").strip()
    if not text or ":" not in text:
        return
        bot.send_message(message.chat.id, "❌ Format noto‘g‘ri. Misol: /edit_reminder 14:00 Yangi matn")

    try:
        user_id = str(message.from_user.id)
        time_part = text.split(" ")[0]
        new_text = text[len(time_part):].strip()

        data = load_reminders()
        if user_id not in data or time_part not in data[user_id]:
            bot.send_message(message.chat.id, f"⛔ {time_part} vaqtga eslatma topilmadi.")
            return

        data[user_id][time_part] = new_text
        save_reminders(data)

        bot.send_message(message.chat.id, f"✅ {time_part} vaqtidagi eslatma yangilandi:\n📌 {new_text}")
    except Exception as e:
        bot.send_message(message.chat.id, "❌ Xatolik:\n" + str(e))

def check_feature_limit(user_id, feature):
    if user_id == ADMIN_ID:
        return True  # Admin uchun cheksiz
    today = datetime.date.today().isoformat()
    if str(user_id) not in user_limits:
        user_limits[str(user_id)] = {"date": today, "count": 0, "draw": 0, "voice": 0}
        return True
    user_data = user_limits[str(user_id)]
    if user_data["date"] != today:
        user_limits[str(user_id)] = {"date": today, "count": 0, "draw": 0, "voice": 0}
        return True
    return user_data.get(feature, 0) < FEATURE_LIMITS[feature]
@bot.message_handler(commands=['editimage'])
def start_edit_mode(message):
    user_id = message.from_user.id
    register_user(user_id)
    pending_images_edit.add(user_id)
    bot.send_message(message.chat.id, "📥 Iltimos, 1 ta rasm yuboring. Uni tahlil qilib beraman.")

def increase_feature_limit(user_id, feature):
    if user_id == ADMIN_ID:
        return  # Admin uchun orttirma
    user_limits[str(user_id)][feature] = user_limits[str(user_id)].get(feature, 0) + 1
    save_limits()

def increase_limit(user_id):
    user_id = str(user_id)
    today = datetime.date.today().isoformat()
    if user_id not in user_limits:
        user_limits[user_id] = {"date": today, "count": 0, "draw": 0, "voice": 0}
    elif user_limits[user_id]["date"] != today:
        user_limits[user_id] = {"date": today, "count": 0, "draw": 0, "voice": 0}
    user_limits[user_id]["count"] += 1
    save_limits()

@bot.message_handler(commands=['video'])
def generate_video(message):
    user_id = message.from_user.id
    register_user(user_id)

    if not check_limit(user_id):
        bot.send_message(message.chat.id, "🚫 Bugungi umumiy limit tugagan.")
        return

    prompt = message.text.replace("/video", "").strip()
    if not prompt:
        bot.send_message(message.chat.id, "🎬 Video yaratish uchun: /video [tasvir yoki ssenariy]")
        return

    bot.send_message(message.chat.id, "📽 Video yaratilmoqda, iltimos kuting...")

    try:
        # GPT-4o asosida video uchun sahna yaratamiz
        response = client.chat.completions.create(
            model="gpt-5.6",
            messages=[
                {"role": "user", "content": f"'{prompt}' asosida qisqa sahna tuzib ber. Bu video AI generatoriga topshiriladi."}
            ]
        )
        script = response.choices[0].message.content

        bot.send_message(message.chat.id, f"📜 Video ssenariy tayyor:\n\n{script[:4000]}")

        # Videoni hozircha tayyorlab bera olmaymiz, lekin foydalanuvchi uni boshqa platformaga yuklashi mumkin
        bot.send_message(message.chat.id,
            "⚠️ Hozircha video AI ishlab chiqaruvchiga yuborilmadi. Lekin siz bu ssenariyni [Sora](https://openai.com/sora) yoki boshqa video generatorlarga yuklab, video yaratishingiz mumkin.")
        
        increase_limit(user_id)

    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Video ssenariy tuzishda xatolik:\n{e}")

# === Asosiy komandalar ===
@bot.message_handler(commands=['start'])
def start(message):
    register_user(message.from_user.id)
    bot.send_message(message.chat.id, "🤖 Salom! Men ChatGPT botman. /help tugmasini bosing.")

@bot.message_handler(commands=['help'])
def help_command(message):
    register_user(message.from_user.id)
    help_text = """
📋 *Buyruqlar ro‘yxati:*

/start - Botni ishga tushirish  
/help - Yordam va yo‘riqnoma  
/ask - Savol berish  
/translate - Matnni tarjima qilish  
/joke - Hazil eshitish  
/advice - Foydali maslahat  
/ayah - Qur’on oyati  
/reminder - Eslatma qo‘shish  
/settings - Sozlamalarni o‘zgartirish  
/about - Bot haqida ma’lumot  
/reset - Kontekstni tozalash  
/limit - Bugungi limitni ko‘rish  
/users - Foydalanuvchilar soni (faqat admin)  
/draw - Rasm chizish (AI)  
/voice - Matnni ovozga aylantirish
/video - AI yordamida video ssenariy yaratish
/combine - Birlashtirilgan rasm 
"""
    bot.send_message(message.chat.id, help_text, parse_mode='Markdown')
@bot.message_handler(commands=['limit'])
def limit(message):
    user_id = message.from_user.id
    register_user(user_id)

    # ADMIN bo'lsa — cheksiz
    if int(user_id) == int(ADMIN_ID):
        bot.send_message(message.chat.id,
            "♾ Siz *adminsiz*, sizga hech qanday limit yo‘q.\n\n"
            "🧠 /ask — ♾\n"
            "🎨 /draw — ♾\n"
            "🔊 /voice — ♾", parse_mode='Markdown')
        return

    today = datetime.date.today().isoformat()
    user_data = user_limits.get(str(user_id), {"date": today, "count": 0, "draw": 0, "voice": 0})

    # Agar bugungi sana emas bo‘lsa, nolga tiklash
    if user_data["date"] != today:
        user_data = {"date": today, "count": 0, "draw": 0, "voice": 0}
        user_limits[str(user_id)] = user_data
        save_limits()

    umumiy_qoldiq = max(0, DAILY_LIMIT - int(user_data.get("count", 0)))
    draw_qoldiq = max(0, FEATURE_LIMITS["draw"] - int(user_data.get("draw", 0)))
    voice_qoldiq = max(0, FEATURE_LIMITS["voice"] - int(user_data.get("voice", 0)))

    bot.send_message(message.chat.id,
        f"📊 Bugungi limitlar:\n"
        f"🧠 /ask — {umumiy_qoldiq} ta\n"
        f"🎨 /draw — {draw_qoldiq} ta\n"
        f"🔊 /voice — {voice_qoldiq} ta")


@bot.message_handler(commands=['users'])
def users_count(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "🚫 Bu buyruq faqat admin uchun.")
        return

    if not os.path.exists(USERS_FILE):
        bot.send_message(message.chat.id, "📂 Foydalanuvchilar fayli topilmadi.")
        return

    try:
        with open(USERS_FILE, 'r') as f:
            user_list = json.load(f)

        reply = f"👥 Jami foydalanuvchilar: {len(user_list)} ta\n\n"

        for user_id in user_list[-100:]:  # oxirgi 100 kishini ko‘rsatish
            reply += f"🆔 {user_id}\n"

        bot.send_message(message.chat.id, reply[-4000:])  # Telegram cheklovi uchun
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Xatolik:\n{e}")
@bot.message_handler(commands=['reset'])
def reset_context(message):
    user_id = str(message.from_user.id)
    if user_id in image_context:
        del image_context[user_id]
    bot.send_message(message.chat.id, "♻️ Kontekst tozalandi.")

@bot.message_handler(commands=['settings'])
def settings(message):
    keyboard = types.InlineKeyboardMarkup()
    keyboard.add(
        types.InlineKeyboardButton("🌐 Tilni o‘zgartirish", callback_data="set_lang"),
        types.InlineKeyboardButton("🔊 Ovozli javoblar", callback_data="toggle_voice"),
        types.InlineKeyboardButton("📊 Limitimni ko‘rish", callback_data="check_limit"),
        types.InlineKeyboardButton("👤 Profil", callback_data="profile")
    )
    bot.send_message(message.chat.id, "⚙️ Sozlamalar menyusi:", reply_markup=keyboard)

# === AI bilan muloqot ===
@bot.message_handler(commands=['ask'])
def ask(message):
    user_id = message.from_user.id
    register_user(user_id)
    if not check_limit(user_id):
        bot.send_message(message.chat.id, "🚫 Limit tugagan.")
        return
    msg = message.text.replace("/ask", "").strip()
    if not msg:
        bot.send_message(message.chat.id, "❓ Savolingizni yozing: /ask [savol]")
        return
    try:
        response = client.chat.completions.create(
            model="gpt-5.6",
            messages=[
    {"role": "system", "content": "Siz foydalanuvchiga o‘zbek tilida, aniq, tushunarli va muloyim tarzda javob beradigan sun’iy intellektsiz."},
    {"role": "user", "content": message.text}
]

        )
        reply = response.choices[0].message.content
        bot.send_message(message.chat.id, reply)
        increase_limit(user_id)
    except Exception as e:
        bot.send_message(message.chat.id, "❌ Xatolik:\n" + str(e))

@bot.message_handler(commands=['translate'])
def translate(message):
    text = message.text.replace("/translate", "").strip()
    if not text:
        bot.send_message(message.chat.id, "❓ Tarjima qilish uchun matn kiriting.")
        return
    translated = GoogleTranslator(source='auto', target='uz').translate(text)
    bot.send_message(message.chat.id, f"📘 Tarjima: {translated}")

@bot.message_handler(commands=['joke'])
def joke(message):
    jokes = [
        "👨‍💻 Programmist do‘stining tug‘ilgan kunini unutibdi... ammo RAM eslab qolgan!",
        "🧑‍💻 Kod yozish — bu san’at. Bug yesa — tomoshabin.",
        "⚡ Kompyuter juda zo‘r do‘st: seni hech qachon tark etmaydi... faqat batareyasi tugamaguncha!"
    ]
    bot.send_message(message.chat.id, random.choice(jokes))

@bot.message_handler(commands=['advice'])
def advice(message):
    tips = [
        "📚 Har kuni kamida 1 sahifa kitob o‘qing.",
        "💧 Tongda 1 stakan suv iching — sog‘lom odat!",
        "🎯 Har kuningizga maqsad belgilang."
    ]
    bot.send_message(message.chat.id, random.choice(tips))

@bot.message_handler(commands=['ayah'])
def ayah(message):
    oyatlar = [
        """اللَّهُ نُورُ السَّمَاوَاتِ وَالْأَرْضِ""",
        """إِنَّ مَعَ الْعُسْرِ يُسْرًا""",
        """وَقُلْ رَبِّ زِدْنِي عِلْمًا"""
    ]
    bot.send_message(message.chat.id, random.choice(oyatlar))


@bot.message_handler(commands=['combine'])
def combine_images(message):
    user_id = message.from_user.id
    register_user(user_id)

    if not check_limit(user_id):
        bot.send_message(message.chat.id, "🚫 Bugungi umumiy limit tugagan.")
        return

    if not check_feature_limit(user_id, "draw"):
        bot.send_message(message.chat.id, "🎨 Siz kuniga faqat 3 marta rasm chizishingiz mumkin.")
        return

    text = message.text.replace("/combine", "").strip()
    if not text or "va" not in text.lower():
        bot.send_message(message.chat.id, "❓ Foydalanish: /combine [ob'ekt1] va [ob'ekt2]\nMisol: /combine BMW va Kema")
        return

    try:
        parts = re.split(r'\s+va\s+', text, flags=re.IGNORECASE)
        if len(parts) != 2:
            bot.send_message(message.chat.id, "❌ Ikkita ob'ekt ajratilmadi. Misol: /combine Robot va Dasturchi")
            return

        object1, object2 = parts
        prompt = f"Combine {object1.strip()} with {object2.strip()} into a creative and futuristic concept. High detail, professional art."

        bot.send_message(message.chat.id, "🧠 Matnli tasvir yaratilmoqda, iltimos kuting...")

        response = client.images.generate(
            model="gpt-image-2.5-sunburst",
            prompt=prompt,
            size="1024x1024",
            quality="standard",
            n=1
        )
        image_url = response.data[0].url

        bot.send_photo(message.chat.id, image_url, caption=f"🧩 Birlashtirilgan tasvir: {object1} + {object2}")

        increase_limit(user_id)
        increase_feature_limit(user_id, "draw")

    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Xatolik:\n{e}")

@bot.message_handler(commands=['about'])
def about(message):
    text = """
🤖 *Bu bot haqida*

Bu — zamonaviy sun’iy intellektga asoslangan ko‘p funksiyali Telegram bot.  
U sizga quyidagi imkoniyatlarni taqdim etadi:

🧠 GPT-4o yordamida savollarga javob  
🎨 AI yordamida rasm chizish  
🔊 Matnni ovozga aylantirish  
🎬 Ssenariylar yaratish  
⏰ Eslatma qo‘shish  
🌐 Matn tarjimasi va boshqalar

---

👨‍💻 *Bot yaratuvchisi:*  
*Normurodov Doniyorbek* — AI, Python va Telegram botlari yo‘nalishida iqtidorli yosh dasturchi.  
📍 Manzil: Jizzax viloyati, Zomin tumani  
📬 Telegram: [@doniyorbekrobotech](https://t.me/doniyorbekrobotech)  
📷 Instagram: [@krasavchik.2010.02.12](https://instagram.com/krasavchik.2010.02.12)

💡 Taklif va fikrlaringizni yuboring — bot doimiy takomillashmoqda!
"""
    bot.send_message(message.chat.id, text, parse_mode="Markdown", disable_web_page_preview=True)

# === /draw — AI rasm chizish ===
@bot.message_handler(commands=['draw'])
def draw_image(message):
    user_id = message.from_user.id
    register_user(user_id)

    if not check_limit(user_id):
        bot.send_message(message.chat.id, "🚫 Bugungi umumiy limit tugagan.")
        return

    if not check_feature_limit(user_id, "draw"):
        bot.send_message(message.chat.id, "🎨 Siz kuniga faqat 3 marta rasm chizishingiz mumkin.")
        return

    prompt = message.text.replace("/draw", "").strip()
    if not prompt:
        bot.send_message(message.chat.id, "🖌 Rasm chizish uchun: /draw [tasvir]")
        return

    bot.send_message(message.chat.id, "🎨 Rasm chizilmoqda, kuting...")

    try:
        response = client.images.generate(
            model="gpt-image-2.5-sunburst",
            prompt=prompt,
            size="1024x1024",
            quality="standard",
            n=1
        )
        image_url = response.data[0].url
        bot.send_photo(message.chat.id, image_url, caption=f"🖼 {prompt}")
        
        increase_limit(user_id)
        increase_feature_limit(user_id, "draw")

    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Rasm chizishda xatolik:\n{e}")

# === /voice — Matnni ovozga aylantirish ===
@bot.message_handler(commands=['voice'])
def voice_handler(message):
    user_id = message.from_user.id
    register_user(user_id)

    if not check_limit(user_id):
        bot.send_message(message.chat.id, "🚫 Umumiy limit tugagan.")
        return

    if not check_feature_limit(user_id, "voice"):
        bot.send_message(message.chat.id, "🔇 Siz kuniga faqat 3 ta matnni ovozga aylantira olasiz.")
        return

    text = message.text.replace("/voice", "").strip()
    if not text:
        bot.send_message(message.chat.id, "🔊 Matn yozing: /voice Salom, dunyo!", parse_mode='Markdown')
        return
    try:
        tts = gTTS(text=text, lang='tr')
        file_path = f"voice_{message.from_user.id}.mp3"
        tts.save(file_path)
        with open(file_path, 'rb') as audio:
            bot.send_audio(message.chat.id, audio)
        os.remove(file_path)

        increase_limit(user_id)
        increase_feature_limit(user_id, "voice")

    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Ovozga aylantirishda xatolik:\n{e}")

# === Inline tugmalarni qayta ishlovchi ===
@bot.callback_query_handler(func=lambda call: True)
def callback_query(call):
    user_id = call.from_user.id

    if call.data == "set_lang":
        bot.send_message(call.message.chat.id, "🌐 Tanlang: /language uz | en | ru | tr")

    elif call.data == "toggle_voice":
        # Hozircha oddiy ON/OFF
        bot.send_message(call.message.chat.id, "🔊 Ovozli javob funksiyasi hali sozlanmagan.")

    elif call.data == "check_limit":
        today = datetime.date.today().isoformat()
        qoldiq = DAILY_LIMIT - user_limits.get(str(user_id), {"date": today, "count": 0}).get("count", 0)
        bot.send_message(call.message.chat.id, f"📊 Qolgan limit: {qoldiq} ta")

    elif call.data == "profile":
        username = call.from_user.username or "Noma'lum"
        name = call.from_user.first_name
        bot.send_message(call.message.chat.id, f"👤 Ism: {name}\n💬 Username: @{username}\n🆔 ID: {user_id}")

@bot.message_handler(commands=['combine_image'])
def start_combine_mode(message):
    user_id = message.from_user.id
    register_user(user_id)
    pending_images_combine[user_id] = []  # MUHIM
    bot.send_message(message.chat.id, "📸 Iltimos, 2 ta rasm yuboring. Yangi tasvir yaratiladi.")


def check_limit(user_id):
    if user_id == ADMIN_ID:
        return True  # Admin uchun cheksiz
    today = datetime.date.today().isoformat()
    if str(user_id) not in user_limits:
        user_limits[str(user_id)] = {"date": today, "count": 0}
        return True
    user_data = user_limits[str(user_id)]
    if user_data["date"] != today:
        user_limits[str(user_id)] = {"date": today, "count": 0}
        return True
    return user_data["count"] < DAILY_LIMIT

@bot.message_handler(func=lambda message: message.text.lower() in ["gamee", "o'yin", "🎮"])
def gamee_handler(message):
    markup = types.InlineKeyboardMarkup()
    game_button = types.InlineKeyboardButton("🎮 Gamee o‘yinlarini ochish", url="https://t.me/gamee")
    markup.add(game_button)
    bot.send_message(message.chat.id, "Quyidagi tugma orqali Gamee o‘yinlariga o‘ting:", reply_markup=markup)
@bot.message_handler(commands=['gamee'])
def gamee_command(message):
    gamee_handler(message)
@bot.message_handler(commands=['premium'])
def premium_handler(message):
    text = (
        "🔥 <b>PREMIUM OBUNA XIZMATI</b>\n\n"
        "🟢 Premium sotib olgan foydalanuvchilarga quyidagilar beriladi:\n"
        "✅ 1 oylik cheksiz ChatGPT (GPT-4) javoblar\n"
        "✅ Tarjima, Qur’on, AI chat, fayl o‘qish – cheksiz\n"
        "✅ Qo‘shimcha bonus: til o‘rganish, PDF, eslatmalar, ovozli javoblar va boshqalar\n\n"
        "💳 Narx: 200 000 so'm / oy\n"
        "🧾 To‘lov uchun: @doniyorbekrobotech ga yozing\n\n"
        "⚡ Premium faollashtirilgandan so‘ng avtomatik ulanish bo‘ladi."
    )
    bot.send_message(message.chat.id, text, parse_mode='HTML')
def is_premium(user_id):
    try:
        with open("premium_users.json", "r") as f:
            data = json.load(f)
        return str(user_id) in data
    except:
        return False

# === Default: boshqa barcha matnlarga javob ===
@bot.message_handler(func=lambda message: True)
def handle_all(message):
    user_id = message.from_user.id
    register_user(user_id)
    text = message.text.lower().strip()

    # === LOG yozish ===
    log_line = f"[{datetime.datetime.now()}] ID: {user_id} | Ism: {message.from_user.first_name} | Username: @{message.from_user.username or 'yo‘q'}\nMatn: {message.text}\n\n"
    with open("logs.txt", "a", encoding="utf-8") as f:
        f.write(log_line)

    # --- qolgan kodlar ---


    # === Maxsus savollarni tutish ===
    kim_yaratdi = [
    "bu botni kim qilgan", "yaratgan kim", "yaratuvchisi kim", "bu kimning ishi",
    "chatgptni kim qilgan", "chat gpt kimniki", "seni ishlab chiqqan kim", "seni tuzgan kim",
    "seni dasturlagan kim", "seni yozgan kim", "chatbot yaratuvchisi kim",
    "bot kimga tegishli", "botni tuzgan dasturchi", "chatgptni dasturlagan kim",
    "bu bot kimga tegishli", "qanaqa odam yaratgan", "buni kim yozgan",
    "shuni kim yaratdi", "yaratgan dasturchi kim", "shuni dasturlagan kim",
    "seni boshlagan kim", "seni yasagan odam", "yaratgan odam kim",
    "bu bot orqasida kim bor", "chatgpt asoschisi kim", "bot yaratuvchisi",
    "seni yaratuvching kim", "kim boshida turgan", "kim asos solgan",
    "kim ishlab chiqqan seni", "bot asoschisi kim", "yaratgan ustoz kim",
    "bu botni kim kodlagan", "seni kim kodlagan", "kim seni tuzdi",
    "kim senga hayot berdi", "chatgptning muallifi", "chatgpt ortida kim bor",
    "chatgptga kim jon berdi", "bu botni o‘ylab topgan kim",
    "seni tashkil qilgan kim", "tuzgan kim", "tayyorlagan kim", "asoschi kim",
    "dasturchi kim", "dasturchi kim seni", "yaratuvchi kim", "chatgpt ixtirochisi kim","seni kim yaratgan "
    "chatgptni yaratgan odam", "seni kim yaratdi", "seni kim yatadi", "seni kim yartdi",
    "kim seni yasagan", "botni kim yaratdi", "kim yaratdi seni",
    "seni kim qilgan", "bu botni kim yasagan", "kim yasagan seni",    "bu bot kim asos solgan",
    "bu bot kim boshqargan",
    "bu bot kim loyihalagan",
    "bu bot kim tomonidan ishlab chiqilgan",
    "bu botni ishlab chiqqan inson kim",
    "bu bot orqasidagi inson kim",
    "bu botni boshlagan kim",
    "bu bot dasturchisi kim",
    "bu botga asos solgan dasturchi kim",
    "bu botga sababchi odam kim",
    "bu bot kimning mehnati",
    "bu bot egasi kim bo'lishi mumkin",
    "bu botning orqasida turgan inson kim",
    "bu botning asosi kim tomonidan yozilgan",
    "jarvis kim tomonidan yozilgan",
    "jarvis kim asos solgan",
    "jarvis dasturini kim ishlab chiqqan",
    "chatbot kim tomonidan yaratildi",
    "chatbot kim tomonidan boshqariladi",
    "chatbot dasturchisi kim edi",
    "chatbot kimga tegishli bo'lishi mumkin",
    "chatbotni ishlab chiqqan inson haqida ma’lumot",
    "sun'iy intellekt dasturchisi kim",
    "sun'iy intellektni yaratgan kim edi",
    "gpt dasturi kimning loyihasi",
    "gpt dasturining egasi kim",
    "chatbot kimdan ilhomlangan",
    "bot yaratilishida kim qatnashgan",
    "bu tizim asoschisi kim",
    "chat gpt kim tomonidan yaratilgan",
    "bot muallifi haqida ayting",
    "bot ustasi kim bo‘lgan",
    "dasturchi ism-sharifi",
    "dasturchining telegrami nima",
    "dasturchining roli nima",
    "botni muallifi haqida ayting",
    "muallif kim edi bu loyihada",
    "bu botni ustoz kim",
    "chatbot loyihasida asosiy inson kim",
    "bu tizimda bosh muallif kim",
    "GPT asoschisi haqida gapirib bering",
    "GPT kimga tegishli edi",
    "GPT loyihasining asoschisi",
    "GPT ustasi kim edi",
    "GPT ni ishlab chiqqan dasturchi haqida",
    "dasturchi haqida qisqacha ayting",
    "dasturchi bu loyiha uchun kim bo‘lgan",
    "bu loyiha ortida kim turgan",
    "GPT ustoz dasturchisi",
    "GPT loyihasining poydevorchisi kim",
    "GPT yaratgan inson haqida",
    "doniyorbek haqida nima deysan",
    "doniyorbek shaxsmi",
    "doniyorbek bu yerda ishlaganmi",
    "doniyorbek ushbu botda ishtirok etganmi",
    "doniyorbek bunga aloqador",
    "doniyorbekni eshitganman",
    "doniyorbekni tanimaysizmi",
    "doniyorbek haqida fikringiz",
    "doniyorbekni ta'rifla",
    "doniyorbek bu tizim asoschimi",
    "doniyorbek bu loyihaning boshlovchisi",
    "doniyorbek kimga o‘xshaydi",
    "doniyorbek Telegramdagi foydalanuvchimi",
    "doniyorbek haqida aytib bera olasizmi",
    "doniyorbek qanday inson bo‘lishi mumkin",
    "doniyorbekni ko‘rganmisiz",
    "doniyorbekning sahifasi bormi",
    "doniyorbek sizga buyruq berganmi",
    "doniyorbekning o‘rni qanday bu botda",
    "doniyorbek sizni boshqarganmi",
    "doniyorbek buyruq berganmi sizga",
    "doniyorbek shunday bot yaratganmi",
    "doniyorbek sizning muallifingizmi",
    "doniyorbek kod yozganmi sizga",
    "doniyorbek loyihani boshlaganmi",
    "doniyorbek nima ish qiladi",
    "doniyorbek dasturchilar ichida bormi",
    "doniyorbek sizni ishlab chiqqanmi",
    "doniyorbek IT sohasidami",
    "doniyorbek bu loyiha asoschisi deb aytish mumkinmi",
    "doniyorbek sizning ustozingizmi",
    "doniyorbek haqida maqola bormi",
    "doniyorbek bu sohani yaxshi biladimi",
    "doniyorbekdan o‘rganasizmi",
    "doniyorbek loyihani o‘ylab topganmi",
    "doniyorbek sizning do‘stingizmi",
    "doniyorbek haqida siz nima deya olasiz",
    "doniyorbek sizni yaratgan insonmi",
    "doniyorbek sun’iy intellekt sohasida ishlaydimi",
    "doniyorbekga aloqangiz bormi",
    "doniyorbek bu tizimga rahbarlik qilganmi",
    "doniyorbek bu chatbotda ishlaganmi",
    "doniyorbek chatgpt bilan ishlaganmi",
    "doniyorbekni tanisangiz ayting",
    "doniyorbek haqida o‘qiganmisiz",
    "doniyorbek haqida sizda ma’lumot bormi",
    "doniyorbek bilan ishlashganmisiz",
    "doniyorbek sizni sinovdan o‘tkazganmi",
    "doniyorbek chatbotni yaratganmi",
    "doniyorbek bu loyiha muallifimi",
    "doniyorbek haqida qanday fikrdasiz",
    "doniyorbek kim bo‘lishi mumkin deb o‘ylaysiz"
    ]
    doniyorbek_kim = [
    "doniyorbek haqida", "doniyorbekni tanishtir","doniyorbek kim",
    "doniyorbek normurodov kim", "u kim",
    "u kim o‘zi", "u kim o'zi", "yaratuvching kim", "u haqida",
    "yaratgan haqida", "yaratuvching haqida", "doniyorbek kim bo‘ladi",
    "normurodov haqida", "doniyorbek normurodov haqida", "yaratuvchi haqida",
    "botni yaratuvchi haqida", "bu botni qilgan kim", "yaratuvchi qanaqa odam",
    "doniyorbek qanday inson", "doniyorbekning kasbi", "doniyorbek qayerdan",
    "doniyorbekni tanlaysanmi", "doniyorbekni bilasanmi", "normurodov kim",
    "doniyorbek ismli odam kim", "botni yozgan kim", "jarvisni yaratgan kim",
    "doniyorbek muallifmi", "yaratuvchi normurodov", "yaratuvchi doniyor",
    "bot ustasi kim", "yaratuvchi dasturchi", "u seni qilganmi",
    "doniyorbek sizni qilganmi", "doniyorbek botni qilganmi", "yaratuvchining ismi nima",
    "doniyorbek haqida gapir", "bot egasi", "bot asoschisi kim", "bu bot ustasi kim",
    "doniyorbek bu botni qilganmi", "kim bu bot ustasi", "doniyorbek dasturchimi",
    "doniyorbek yosh dasturchimi", "doniyorbekning yoshi", "doniyorbek telegrami",
    "doniyorbek robotech", "doniyorbek instagrami", "doniyorbek qayerda yashaydi",
    "doniyorbekning loyihasi", "doniyorbekni topish", "doniyorbek kontakti",
    "doniyorbek qaerda ishlaydi", "doniyorbek faoliyati", "doniyorbekning roli",
    "bu botni qilgan doniyorbekmi", "doniyorbek haqida to‘liq malumot",
    "doniyorbek o‘quvchimi", "doniyorbek ismini ayt"
    ]

    if any(soz in text for soz in kim_yaratdi):
        bot.send_message(message.chat.id, "🤖 Meni Doniyorbek Normurodov yaratgan.")
        return

    elif any(soz in text for soz in doniyorbek_kim):
        bot.send_message(message.chat.id,
        "👨‍💻 *Doniyorbek Normurodov* — sun’iy intellekt va bot texnologiyalariga ixtisoslashgan yosh dasturchi. U 2025-yil 5-iyulda ushbu botni yaratgan.\n\n"
        "🎓 Ilm yo‘lida *Suyunov Husan* ustozining, oilasi va do‘stlarining katta ko‘magi bo‘lgan.\n\n"
        "📍 Yashash joyi: Jizzax viloyati, Zomin tumani, O‘zbekiston\n"
        "💼 Faoliyat yo‘nalishi: Python, AI, Telegram botlar\n"
        "📷 Instagram: [@krasavchik.2010.02.12](https://www.instagram.com/krasavchik.2010.02.12)\n"
        "📬 Telegram: [@doniyorbekrobotech](https://t.me/doniyorbekrobotech)\n"
        "🌐 Portfolio: https://t.me/doniyorbekrobotech", 
            parse_mode='Markdown', disable_web_page_preview=True)
        return

    if not check_limit(user_id):
        bot.send_message(message.chat.id, "🚫 Bugungi limit tugagan.")
        return

    try:
        response = client.chat.completions.create(
            model="gpt-5.6",
            messages=[
    {"role": "system", "content": "Siz foydalanuvchiga o‘zbek tilida, aniq, tushunarli va muloyim tarzda javob beradigan sun’iy intellektsiz."},
    {"role": "user", "content": message.text}
]

        )
        reply = response.choices[0].message.content
        bot.send_message(message.chat.id, reply)
        increase_limit(user_id)
    except Exception as e:
        print(traceback.format_exc())
        bot.send_message(message.chat.id, "❌ Xatolik yuz berdi:\n" + str(e))


# === Ishga tushirish ===
print("✅ Bot ishga tushdi!")
bot.polling()
