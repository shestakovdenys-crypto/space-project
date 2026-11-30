import os
import telebot
from telebot import types
from dotenv import load_dotenv

load_dotenv()
bot = telebot.TeleBot(os.getenv("BOT_TOKEN"))


def main_menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("ℹ️ Інфо", "👍 Оцінити")
    return kb


@bot.message_handler(commands=["start"])
def start(message):
    bot.send_message(
        message.chat.id,
        "Привіт! Напиши щось, і я повторю. Або обери дію з меню 👇",
        reply_markup=main_menu(),
    )


@bot.message_handler(func=lambda m: m.text == "ℹ️ Інфо")
def info(message):
    bot.send_message(message.chat.id, "Я ехо-бот з кнопками.")


@bot.message_handler(func=lambda m: m.text == "👍 Оцінити")
def rate(message):
    kb = types.InlineKeyboardMarkup()
    kb.add(
        types.InlineKeyboardButton("Подобається 👍", callback_data="like"),
        types.InlineKeyboardButton("Не дуже 👎", callback_data="dislike"),
    )
    kb.add(types.InlineKeyboardButton("Відкрити сайт", url="https://example.com"))
    bot.send_message(message.chat.id, "Як тобі бот?", reply_markup=kb)


@bot.callback_query_handler(func=lambda call: True)
def on_callback(call):
    answers = {"like": "Дякую! 😊", "dislike": "Шкода 😔"}
    bot.answer_callback_query(call.id)
    bot.edit_message_text(
        answers.get(call.data, "Невідома кнопка"),
        call.message.chat.id,
        call.message.message_id,
    )


# Ехо завжди останнім
@bot.message_handler(content_types=["text"])
def echo(message):
    bot.send_message(message.chat.id, message.text)


bot.infinity_polling()