import base64
import os
import random
from datetime import datetime

import requests
import telebot
from telebot import types
from dotenv import load_dotenv

load_dotenv()
bot = telebot.TeleBot(os.getenv("BOT_TOKEN"))

# ---------- ШІ (Google Gemini) ----------
AI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
AI_KEY = (os.getenv("GEMINI_API_KEY") or "").strip().strip("\"'")
# Бот пробує моделі по черзі, поки якась не відповість
MODELS = [
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]
MAX_HISTORY = 20
PHOTO_PROMPT = "Опиши, що на фото. Якщо там завдання, розв'яжи його й коротко поясни."

# Режими ШІ: ключ -> (назва на кнопці, інструкція для моделі)
MODES = {
    "default": (
        "🤖 Звичайний",
        "Ти дружній помічник у Telegram. Відповідай коротко і мовою користувача.",
    ),
    "teacher": (
        "📚 Вчитель",
        "Ти терплячий вчитель. Пояснюй простими словами, покроково, з прикладами. "
        "Відповідай мовою користувача.",
    ),
    "translator": (
        "🌍 Перекладач",
        "Ти перекладач. Якщо користувач пише українською, переклади англійською. "
        "Якщо іншою мовою, переклади українською. Надсилай лише переклад, без пояснень.",
    ),
    "joker": (
        "😄 Жартівник",
        "Ти веселий жартівник. Відповідай з гумором, коротко, мовою користувача.",
    ),
}

history = {}  # chat_id -> список повідомлень
modes = {}  # chat_id -> ключ режиму

if not AI_KEY:
    print("⚠️ GEMINI_API_KEY не знайдено. Перевір .env")

# ---------- Погода ----------
CITY_NAME = "Олександрія"
CITY_LAT = 50.5333
CITY_LON = 32.2667

WMO = {
    0: "☀️ Ясно", 1: "🌤 Переважно ясно", 2: "⛅ Мінлива хмарність",
    3: "☁️ Похмуро", 45: "🌫 Туман", 48: "🌫 Паморозь",
    51: "🌦 Легка мряка", 53: "🌦 Мряка", 55: "🌦 Сильна мряка",
    61: "🌧 Невеликий дощ", 63: "🌧 Дощ", 65: "🌧 Сильний дощ",
    71: "🌨 Невеликий сніг", 73: "🌨 Сніг", 75: "❄️ Сильний сніг",
    80: "🌦 Злива", 81: "🌧 Сильна злива", 82: "⛈ Дуже сильна злива",
    95: "⛈ Гроза", 96: "⛈ Гроза з градом", 99: "⛈ Сильна гроза з градом",
}
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]


def fetch_weather(lat, lon, title):
    try:
        cur = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,apparent_temperature,"
                           "relative_humidity_2m,wind_speed_10m,weather_code",
                "wind_speed_unit": "ms",
                "timezone": "auto",
            },
            timeout=10,
        ).json()["current"]
    except Exception as e:
        print("Weather error:", e)
        return "Не вдалося отримати погоду, спробуй пізніше."

    return (
        f"📍 {title}\n"
        f"{WMO.get(cur['weather_code'], 'Невідомо')}\n"
        f"🌡 {cur['temperature_2m']}°C (відчувається як {cur['apparent_temperature']}°C)\n"
        f"💧 Вологість: {cur['relative_humidity_2m']}%\n"
        f"💨 Вітер: {cur['wind_speed_10m']} м/с\n"
        f"🕒 Оновлено: {datetime.now().strftime('%H:%M')}"
    )


def forecast_text(lat, lon, title):
    try:
        d = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                         "precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": 4,
            },
            timeout=10,
        ).json()["daily"]
    except Exception as e:
        print("Forecast error:", e)
        return "Не вдалося отримати прогноз, спробуй пізніше."

D, [02.12.2026 09:38]
lines = [f"📅 Прогноз: {title}"]
    for i, day in enumerate(d["time"]):
        dt = datetime.strptime(day, "%Y-%m-%d")
        if i == 0:
            name = "Сьогодні"
        elif i == 1:
            name = "Завтра"
        else:
            name = WEEKDAYS[dt.weekday()]
        rain = d["precipitation_probability_max"][i]
        rain_txt = f", 💧 {rain}%" if rain is not None else ""
        lines.append(
            f"{name} ({dt:%d.%m}): {WMO.get(d['weather_code'][i], '?')}, "
            f"{round(d['temperature_2m_min'][i])}…{round(d['temperature_2m_max'][i])}°C"
            f"{rain_txt}"
        )
         return "\n".join(lines)


def default_weather():
    return fetch_weather(CITY_LAT, CITY_LON, f"{CITY_NAME}, Україна")


def default_forecast():
    return forecast_text(CITY_LAT, CITY_LON, f"{CITY_NAME}, Україна")


def city_report(city):
    try:
        geo = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "uk"},
            timeout=10,
        ).json()
    except Exception as e:
        print("Geo error:", e)
        return "Не вдалося знайти місто, спробуй пізніше."
    if not geo.get("results"):
        return f"Не знайшов місто «{city}» 😕"
    p = geo["results"][0]
    title = f"{p['name']}, {p.get('country', '')}"
    lat, lon = p["latitude"], p["longitude"]
    return fetch_weather(lat, lon, title) + "\n\n" + forecast_text(lat, lon, title)


def weather_kb():
    kb = types.InlineKeyboardMarkup()
    kb.add(
        types.InlineKeyboardButton("🔄 Оновити", callback_data="w:refresh"),
        types.InlineKeyboardButton("📅 Прогноз", callback_data="w:forecast"),
    )
    kb.add(types.InlineKeyboardButton("🏙 Інше місто", callback_data="w:other"))
    return kb


# ---------- Курс валют (НБУ) ----------
def get_rates():
    try:
        data = requests.get(
            "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?json",
            timeout=10,
        ).json()
        rates = {item["cc"]: item["rate"] for item in data}
        date = data[0]["exchangedate"]
    except Exception as e:
        print("Rates error:", e)
        return "Не вдалося отримати курс, спробуй пізніше."

    flags = {"USD": "🇺🇸", "EUR": "🇪🇺", "PLN": "🇵🇱", "GBP": "🇬🇧"}
    lines = [f"💱 Курс НБУ на {date}:"]
    for code, flag in flags.items():
        if code in rates:
            lines.append(f"{flag} {code}: {rates[code]:.2f} грн")
    return "\n".join(lines)


# ---------- Ігри ----------
RPS = {"rock": "✊ Камінь", "scissors": "✌️ Ножиці", "paper": "✋ Папір"}
BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}  # хто кого б'є
scores = {}  # chat_id -> рахунок у "Камінь-ножиці-папір"
guess_games = {}  # chat_id -> стан гри "Вгадай число"


def games_kb():
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton("✊ Камінь-ножиці-папір", callback_data="g:rps"))
    kb.add(types.InlineKeyboardButton("🔢 Вгадай число", callback_data="g:guess"))
    kb.add(
        types.InlineKeyboardButton("🎲 Кубик", callback_data="g:dice"),
        types.InlineKeyboardButton("🎯 Дартс", callback_data="g:dart"),
    )
    return kb


def rps_kb():
    kb = types.InlineKeyboardMarkup()
    kb.add(*[
        types.InlineKeyboardButton(name, callback_data=f"r:{key}")
        for key, name in RPS.items()
    ])
    return kb


def play_rps(chat_id, user):
    bot_pick = random.choice(list(RPS))
    s = scores.setdefault(chat_id, {"win": 0, "lose": 0, "draw": 0})
    if user == bot_pick:
        result = "🤝 Нічия"
        s["draw"] += 1
    elif BEATS[user] == bot_pick:
        result = "🎉 Ти виграв!"
        s["win"] += 1
    else:
        result = "😈 Я виграв!"
        s["lose"] += 1
    return (
        f"Ти: {RPS[user]}\n"
        f"Я: {RPS[bot_pick]}\n\n"
        f"{result}\n\n"
        f"🏆 Рахунок: {s['win']} : {s['lose']} (нічиїх: {s['draw']})\n"
        f"Граємо ще?"
    )

# ---------- Відповіді ШІ (текст і фото) ----------
def ask_ai(chat_id, text, image_b64=None):
    system = MODES[modes.get(chat_id, "default")][1]
    msgs = history.setdefault(chat_id, [])
    # В історії зберігаємо лише текст, без самої картинки
    msgs.append({"role": "user", "content": f"[фото] {text}" if image_b64 else text})
    del msgs[:-MAX_HISTORY]

    to_send = list(msgs)
    if image_b64:
        to_send[-1] = {
            "role": "user",
            "content": [
                {"type": "text", "text": text},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                },
            ],
        }

    for model in MODELS:
        try:
            r = requests.post(
                AI_URL,
                headers={"Authorization": f"Bearer {AI_KEY}"},
                json={
                    "model": model,
                    "messages": [{"role": "system", "content": system}] + to_send,
                    "max_tokens": 3000,
                },
                timeout=60 if image_b64 else 30,
            )
            if not r.ok:
                print(f"AI error [{model}]:", r.status_code, r.text[:300])
                continue
            answer = r.json()["choices"][0]["message"]["content"]
            if answer:
                msgs.append({"role": "assistant", "content": answer})
                return answer
            print(f"AI error [{model}]: порожня відповідь")
        except Exception as e:
            print(f"AI error [{model}]:", e)
    msgs.pop()
    return "Не вдалося отримати відповідь, спробуй пізніше."


def send_long(chat_id, text):
    # Telegram не приймає повідомлення довші за ~4096 символів
    for i in range(0, len(text), 4000):
        bot.send_message(chat_id, text[i:i + 4000])


def modes_kb():
    kb = types.InlineKeyboardMarkup()
    for key, (name, _) in MODES.items():
        kb.add(types.InlineKeyboardButton(name, callback_data=f"m:{key}"))
    return kb


# ---------- Меню й обробники ----------
def main_menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("🌤 Погода", "💱 Курс")
    kb.add("🎮 Ігри", "🎭 Режим ШІ")
    kb.add("👍 Оцінити", "ℹ️ Інфо")
    kb.add("🧹 Новий діалог")
    return kb


@bot.message_handler(commands=["start"])
def start(message):
    bot.send_message(
        message.chat.id,
        "Привіт! Я вмію:\n"
        "💬 розмовляти (просто пиши)\n"
        "📷 розбирати фото (надішли фото, підпис стане питанням)\n"
        "🌤 показувати погоду й прогноз\n"
        "💱 показувати курс валют\n"
        "🎮 грати в ігри\n"
        "🎭 змінювати свій характер\n\n"
        "Обирай дію в меню 👇",
        reply_markup=main_menu(),
    )


@bot.message_handler(func=lambda m: m.text == "🌤 Погода")
def weather_btn(message):
    bot.send_chat_action(message.chat.id, "typing")
    bot.send_message(message.chat.id, default_weather(), reply_markup=weather_kb())


@bot.message_handler(commands=["weather"])
def weather_cmd(message):
    parts = message.text.split(maxsplit=1)
    if len(parts) > 1:
        bot.send_message(message.chat.id, city_report(parts[1]))
    else:
        weather_btn(message)


def weather_city(message):
    if not message.text or message.text.startswith("/"):
        bot.send_message(message.chat.id, "Потрібна назва міста текстом.")
        return
    bot.send_chat_action(message.chat.id, "typing")
    bot.send_message(message.chat.id, city_report(message.text))


@bot.message_handler(func=lambda m: m.text == "💱 Курс")
def rates_btn(message):
    bot.send_chat_action(message.chat.id, "typing")
    bot.send_message(message.chat.id, get_rates())


@bot.message_handler(func=lambda m: m.text == "🎮 Ігри")
def games_btn(message):
    bot.send_message(message.chat.id, "Обери гру:", reply_markup=games_kb())

D, [02.12.2026 09:38]
@bot.message_handler(func=lambda m: m.text == "🎭 Режим ШІ")
def modes_btn(message):
    current = MODES[modes.get(message.chat.id, "default")][0]
    bot.send_message(
        message.chat.id,
        f"Зараз: {current}\nОбери, як мені відповідати:",
        reply_markup=modes_kb(),
    )


@bot.message_handler(commands=["reset"])
@bot.message_handler(func=lambda m: m.text == "🧹 Новий діалог")
def reset(message):
    history.pop(message.chat.id, None)
    bot.send_message(message.chat.id, "Почнемо з чистого аркуша ✨")


@bot.message_handler(func=lambda m: m.text == "ℹ️ Інфо")
def info(message):
    bot.send_message(
        message.chat.id,
        "Я ШІ-бот: розмовляю, розбираю фото 📷, показую погоду, "
        "курс валют і граю в ігри 🎮",
    )


@bot.message_handler(func=lambda m: m.text == "👍 Оцінити")
def rate(message):
    kb = types.InlineKeyboardMarkup()
    kb.add(
        types.InlineKeyboardButton("Подобається 👍", callback_data="like"),
        types.InlineKeyboardButton("Не дуже 👎", callback_data="dislike"),
    )
    bot.send_message(message.chat.id, "Як тобі бот?", reply_markup=kb)


@bot.callback_query_handler(func=lambda call: True)
def on_callback(call):
    bot.answer_callback_query(call.id)
    chat_id = call.message.chat.id
    msg_id = call.message.message_id
    data = call.data

    # Погода
    if data == "w:refresh":
        try:
            bot.edit_message_text(
                default_weather(), chat_id, msg_id, reply_markup=weather_kb()
            )
        except telebot.apihelper.ApiTelegramException:
            pass  # текст не змінився
    elif data == "w:forecast":
        bot.send_message(chat_id, default_forecast())
    elif data == "w:other":
        msg = bot.send_message(chat_id, "Напиши назву міста:")
        bot.register_next_step_handler(msg, weather_city)

    # Ігри
    elif data == "g:rps":
        bot.send_message(chat_id, "✊✌️✋ Обирай:", reply_markup=rps_kb())
    elif data == "g:guess":
        guess_games[chat_id] = {"n": random.randint(1, 100), "tries": 0}
        bot.send_message(
            chat_id,
            "🔢 Я загадав число від 1 до 100. Пиши свої варіанти!\n"
            "Щоб здатися, напиши «стоп».",
        )
    elif data == "g:dice":
        bot.send_dice(chat_id, emoji="🎲")
    elif data == "g:dart":
        bot.send_dice(chat_id, emoji="🎯")
    elif data.startswith("r:"):
        user = data[2:]
        if user in RPS:
            try:
                bot.edit_message_text(
                    play_rps(chat_id, user), chat_id, msg_id, reply_markup=rps_kb()
                )
            except telebot.apihelper.ApiTelegramException:
                pass

    # Режими ШІ
    elif data.startswith("m:"):
        key = data[2:]
        if key in MODES:
            modes[chat_id] = key
            history.pop(chat_id, None)  # новий режим, нова розмова
            bot.edit_message_text(
                f"Режим: {MODES[key][0]} ✅\nДіалог почато заново.", chat_id, msg_id
            )

    # Оцінка
    elif data in ("like", "dislike"):
        answers = {"like": "Дякую! 😊", "dislike": "Шкода 😔"}
        bot.edit_message_text(answers[data], chat_id, msg_id)


# Гра "Вгадай число": ловить цифри та слово "стоп", поки гра триває
@bot.message_handler(
    func=lambda m: bool(m.text)
    and m.chat.id in guess_games
    and (m.text.strip().isdecimal() or m.text.strip().lower() == "стоп")
)
def guess_handler(message):
    chat_id = message.chat.id
    game = guess_games[chat_id]
    text = message.text.strip()

    if text.lower() == "стоп":
        del guess_games[chat_id]
        bot.send_message(chat_id, f"Гру завершено. Я загадував {game['n']} 🙂")
        return

    n = int(text)
    game["tries"] += 1
    if n == game["n"]:
        del guess_games[chat_id]
        bot.send_message(chat_id, f"🎉 Вгадав! Це {n}. Спроб: {game['tries']}")
    elif n < game["n"]:
        bot.send_message(chat_id, "⬆️ Більше")
    else:
        bot.send_message(chat_id, "⬇️ Менше")

# Фото: ШІ дивиться на картинку
@bot.message_handler(content_types=["photo"])
def photo(message):
    bot.send_chat_action(message.chat.id, "typing")
    try:
        file_info = bot.get_file(message.photo[-1].file_id)
        data = bot.download_file(file_info.file_path)
    except Exception as e:
        print("Photo error:", e)
        bot.send_message(message.chat.id, "Не вдалося завантажити фото 😕")
        return
    b64 = base64.b64encode(data).decode()
    question = message.caption or PHOTO_PROMPT
    send_long(message.chat.id, ask_ai(message.chat.id, question, b64))


# Текстові відповіді ШІ завжди останні
@bot.message_handler(content_types=["text"])
def chat(message):
    bot.send_chat_action(message.chat.id, "typing")
    send_long(message.chat.id, ask_ai(message.chat.id, message.text))


print("Бот запущено")
bot.infinity_polling(skip_pending=True)