import random
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

# ---------- НАСТРОЙКИ ----------
BOT_TOKEN = "8937293893:AAG9MXUa3VrgGJvKPzvvGdjhCfqCMqboMOA"
CHAT_ID = -1003291642815        # ID чата (или @username)
ADMIN_ID = 6436480996            # Telegram ID администратора

# ---------- ПРИЗЫ ----------
PRIZE_REAL = {
    "bear":    "🐻",
    "gift":    "🎁",
    "rocket":  "🚀",
    "nft":     "NFT"
}
PRIZE_STARS = {
    "🐻": 15,
    "🎁": 25,
    "🚀": 50,
    "NFT": 400
}
# Набор для «неверных» кнопок (строго 2 NFT, 1 🚀, 1 🎁)
FAKE_PRIZES = ["NFT", "NFT", "🚀", "🎁"]

# ---------- ГЛОБАЛЬНОЕ СОСТОЯНИЕ ----------
MESSAGE_COUNTER = 0
games = {}  # ключ: game_id, значение: {user_id, real_prize_emoji, message_num, username}

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------- ОПРЕДЕЛЕНИЕ ПРИЗА ПО НОМЕРУ СООБЩЕНИЯ ----------
def get_real_prize(msg_num: int):
    if msg_num < 45:
        return PRIZE_REAL["bear"]
    elif 45 <= msg_num < 100:
        return PRIZE_REAL["gift"]
    elif 100 <= msg_num < 600:
        return PRIZE_REAL["rocket"]
    elif 600 <= msg_num <= 10000:
        return PRIZE_REAL["nft"]
    else:  # >10000 на всякий случай
        return PRIZE_REAL["nft"]

# ---------- ОБРАБОТЧИК ВСЕХ СООБЩЕНИЙ ДЛЯ ПОДСЧЁТА ----------
async def count_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MESSAGE_COUNTER
    if update.effective_chat.id != CHAT_ID:
        return
    if update.effective_user.is_bot:
        return
    MESSAGE_COUNTER += 1

# ---------- ОБРАБОТЧИК ДЛЯ 🎰 777 ----------
async def handle_dice_777(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global MESSAGE_COUNTER, games
    if update.effective_chat.id != CHAT_ID:
        return
    if update.effective_user.is_bot:
        return

    dice = update.message.dice
    # Проверяем, что это слот-машина и выпало 777
    if not (dice.emoji == "🎰" and dice.value == 777):
        return

    # Номер сообщения ДО этого (кубик уже учтён в count_message)
    msg_num_for_prize = MESSAGE_COUNTER - 1

    real_prize = get_real_prize(msg_num_for_prize)
    user = update.effective_user
    user_id = user.id
    message_id = update.message.message_id

    # Готовим 5 кнопок: одна с real_prize, остальные 4 с фейками
    buttons_content = [real_prize] + FAKE_PRIZES
    random.shuffle(buttons_content)

    # Уникальный идентификатор игры
    game_id = f"{user_id}_{message_id}"
    games[game_id] = {
        "user_id": user_id,
        "real_prize": real_prize,
        "message_num": msg_num_for_prize,
        "username": user.username or user.full_name
    }

    # Формируем клавиатуру (кнопки по 2 в ряд)
    keyboard = []
    row = []
    for prize in buttons_content:
        callback_data = f"game:{game_id}:{prize}"
        btn_text = prize
        row.append(InlineKeyboardButton(btn_text, callback_data=callback_data))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    reply_markup = InlineKeyboardMarkup(keyboard)

    # Отвечаем на сообщение с кубиком клавиатурой
    await update.message.reply_text(
        f"🎰 Выбери коробку и получи приз!\n"
        f"(Сообщений до розыгрыша: {msg_num_for_prize})",
        reply_markup=reply_markup
    )

# ---------- ОБРАБОТЧИК НАЖАТИЯ НА КНОПКУ ----------
async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global games
    query = update.callback_query
    data = query.data
    user = update.effective_user

    # Парсим callback_data: game:game_id:prize
    parts = data.split(":")
    if len(parts) != 3 or parts[0] != "game":
        await query.answer("Неверные данные", show_alert=True)
        return
    _, game_id, chosen_prize = parts

    game = games.get(game_id)
    if not game:
        await query.answer("Игра уже завершена", show_alert=True)
        return
    # Проверка, что нажал тот же игрок
    if user.id != game["user_id"]:
        await query.answer("Это не ваша игра ❌", show_alert=True)
        return

    # Игра завершена, удаляем из памяти
    del games[game_id]

    real_prize = game["real_prize"]
    message_num = game["message_num"]
    username = game["username"]
    stars = PRIZE_STARS.get(chosen_prize, 0)

    # 1. Редактируем сообщение с кнопками
    await query.edit_message_text(
        f"🎉 Ты открыл коробку: {chosen_prize}\n"
        f"Получено: {stars} ⭐",
        reply_markup=None
    )

    # 2. Публичное сообщение в чат
    if chosen_prize == real_prize:
        public_text = f"🎉 {username} угадал(а) приз и получает {chosen_prize} ({stars}⭐)!"
    else:
        public_text = f"😢 {username} выбрал(а) {chosen_prize} и получает {stars}⭐. Настоящий приз был {real_prize}."
    await context.bot.send_message(chat_id=CHAT_ID, text=public_text)

    # 3. Уведомление администратору в личку
    admin_msg = (
        f"📊 Информация о розыгрыше:\n"
        f"Игрок: @{username} (ID: {user.id})\n"
        f"Номер сообщения: {message_num}\n"
        f"Реальный приз: {real_prize}\n"
        f"Выбранный приз: {chosen_prize}\n"
        f"Выдано: {stars} ⭐"
    )
    try:
        await context.bot.send_message(chat_id=ADMIN_ID, text=admin_msg)
    except Exception as e:
        logger.warning(f"Не удалось отправить админу: {e}")

    await query.answer()

# ---------- КОМАНДА ДЛЯ АДМИНИСТРАТОРА /set_counter ----------
async def set_counter(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("Только администратор может менять счётчик.")
        return
    try:
        new_val = int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text("Использование: /set_counter число")
        return
    global MESSAGE_COUNTER
    MESSAGE_COUNTER = new_val
    await update.message.reply_text(f"Счётчик сообщений установлен на {MESSAGE_COUNTER}")

# ---------- ТОЧКА ВХОДА ----------
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # Подсчёт всех сообщений (не ботов) в первую очередь
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, count_message), group=0)

    # Обработка 🎰 со значением 777
    app.add_handler(MessageHandler(filters.Dice(), handle_dice_777), group=1)

    # Кнопки игрового выбора
    app.add_handler(CallbackQueryHandler(button_callback, pattern="^game:"))

    # Команда админа
    app.add_handler(CommandHandler("set_counter", set_counter))

    logger.info("Бот запущен")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()