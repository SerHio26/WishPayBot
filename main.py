import requests
from bs4 import BeautifulSoup
import telebot
import schedule
import time
import json
import os
from datetime import datetime

# Конфигурация
TOKEN = "8367275574:AAHKP1ydGtFlB2MQorpuyY5XBg6BrllEM0I"  # Замените на ваш токен
DB_FILE = "price_watchers.json"
LOG_FILE = "price_checker.log"

# Инициализация бота
bot = telebot.TeleBot(TOKEN)


# Функция для логирования
def log(message):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_message = f"[{timestamp}] {message}"
    print(log_message)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_message + "\n")


# Загрузка данных пользователей
def load_watchers():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            log("Error reading DB file, initializing new DB")
    return {}


# Сохранение данных пользователей
def save_watchers(watchers):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(watchers, f, ensure_ascii=False, indent=2)


# Функция для парсинга цены с сайта
def get_price(url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()  # Проверка на успешный ответ

        soup = BeautifulSoup(response.text, 'html.parser')

        # Здесь должен быть селектор для конкретного сайта
        # Пример для общего случая (нужно заменить на конкретный селектор):
        price_element = soup.find("span", class_="ds-text ds-text_weight_bold ds-text_color_price-term ds-text_typography_headline-3 ds-text_headline-3_tight ds-text_headline-3_bold")

        if price_element:
            # Извлечение числа из текста и удаление нечисловых символов
            price_text = price_element.text.strip()
            # Удаляем все нечисловые символы, кроме точки
            price_clean = ''.join(c for c in price_text if c.isdigit() or c == '.')
            return float(price_clean)

        return None

    except Exception as e:
        log(f"Error getting price from {url}: {str(e)}")
        return None


# Функция проверки цен и отправки уведомлений
def check_prices():
    watchers = load_watchers()

    for chat_id, user_data in watchers.items():
        for watch_id, watch_data in user_data['watches'].items():
            url = watch_data['url']
            target_price = float(watch_data['target_price'])
            product_name = watch_data['name']

            current_price = get_price(url)

            if current_price is None:
                log(f"Failed to get price for {product_name} ({url})")
                continue

            log(f"Checked price for {product_name}: current={current_price}, target={target_price}")

            # Если цена ниже или равна целевой, отправляем уведомление
            if current_price := target_price:
                message = f"🔥 Цена снижена! 🔥\n\n" \
                          f"Товар: *{product_name}*\n" \
                          f"Текущая цена: *{current_price}* руб.\n" \
                          f"Ваша целевая цена: {target_price} руб.\n\n" \
                          f"[Перейти к товару]({url})"

            try:
                bot.send_message(chat_id, message, parse_mode="Markdown", disable_web_page_preview=False)
                log(f"Notification sent to {chat_id} about {product_name}")
            except Exception as e:
                log(f"Error sending message to {chat_id}: {str(e)}")

# Обработчик команды /start
@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(
        message.chat.id,
        "Привет! Я бот для отслеживания цен на товары. "
        "Используй /help, чтобы узнать доступные команды."
    )


# Обработчик команды /help
@bot.message_handler(commands=['help'])
def help(message):
    help_text = """
*Список доступных команд:*
/add <название> <url> <целевая цена> - Добавить товар для отслеживания
/list - Показать список отслеживаемых товаров
/delete <id> - Удалить товар из отслеживания
/check <id> - Проверить текущую цену товара
    """
    bot.send_message(message.chat.id, help_text, parse_mode="Markdown")


# Обработчик команды /add
@bot.message_handler(commands=['add'])
def add_watcher(message):
    try:
        # Извлекаем параметры из сообщения
        parts = message.text.split()
        if len(parts) < 4:
            bot.send_message(
                message.chat.id,
                "Неверный формат. Используйте: /add <название> <url> <целевая цена>"
            )
            return
        _, name, url, target_price = parts

        # Проверяем URL
        if not url.startswith(('https://', 'https://')):
            bot.send_message(message.chat.id, "Неверный формат URL. URL должен начинаться с http:// или https://")
            return

        # Проверяем цену
        try:
            target_price = float(target_price)
        except ValueError:
            bot.send_message(message.chat.id, "Неверный формат цены. Цена должна быть числом.")
            return

        # Проверяем доступность цены на сайте
        current_price = get_price(url)
        if current_price is None:
            bot.send_message(
                message.chat.id,
                "Не удалось получить текущую цену с указанного URL. "
                "Проверьте правильность ссылки или свяжитесь с администратором."
            )
            return

        # Загружаем данные и добавляем новое отслеживание
        chat_id = str(message.chat.id)
        watchers = load_watchers()

        if chat_id not in watchers:
            watchers[chat_id] = {'username': message.from_user.username or 'Unknown', 'watches': {}}

        # Генерируем уникальный ID для нового отслеживания
        watch_id = str(int(time.time()))

        watchers[chat_id]['watches'][watch_id] = {
            'name': name,
            'url': url,
            'target_price': target_price,
            'added_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        save_watchers(watchers)

        bot.send_message(
            message.chat.id,
            f"✅ Товар *{name}* добавлен для отслеживания!\n"
            f"ID товара: `{watch_id}`\n"
            f"Текущая цена: *{current_price}* руб.\n"
            f"Целевая цена: *{target_price}* руб.\n\n"
            f"Вы получите уведомление, когда цена станет ниже или равна вашей целевой цене.",
            parse_mode="Markdown"
        )

    except Exception as e:
        bot.send_message(message.chat.id, f"Произошла ошибка: {str(e)}")
        log(f"Error in add_watcher: {str(e)}")


# Обработчик команды /list
@bot.message_handler(commands=['list'])
def list_watchers(message):
    chat_id = str(message.chat.id)
    watchers = load_watchers()

    if chat_id not in watchers or not watchers[chat_id]['watches']:
        bot.send_message(message.chat.id, "У вас нет отслеживаемых товаров.")
        return

    response = "*Ваши отслеживаемые товары:*\n\n"

    for watch_id, watch_data in watchers[chat_id]['watches'].items():
        response += f"*ID:* `{watch_id}`\n"
        response += f"*Название:* {watch_data['name']}\n"
        response += f"*Целевая цена:* {watch_data['target_price']} руб.\n"
        response += f"*Добавлен:* {watch_data['added_at']}\n"
        response += f"[Ссылка на товар]({watch_data['url']})\n\n"
        response += "-------------------\n\n"

    bot.send_message(message.chat.id, response, parse_mode="Markdown", disable_web_page_preview=True)


# Обработчик команды /delete
@bot.message_handler(commands=['delete'])
def delete_watcher(message):
    try:
        parts = message.text.split(' ')
        if len(parts) != 2:
            bot.send_message(message.chat.id, "Неверный формат. Используйте: /delete &lt;id&gt;")
            return

        watch_id = parts[1]
        chat_id = str(message.chat.id)
        watchers = load_watchers()

        if (chat_id not in watchers or
                'watches' not in watchers[chat_id] or
                watch_id not in watchers[chat_id]['watches']):
            bot.send_message(message.chat.id, f"Товар с ID {watch_id} не найден.")
            return

        product_name = watchers[chat_id]['watches'][watch_id]['name']
        del watchers[chat_id]['watches'][watch_id]
        save_watchers(watchers)

        bot.send_message(
            message.chat.id,
            f"✅ Товар *{product_name}* удален из отслеживания!",
            parse_mode="Markdown"
        )

    except Exception as e:
        bot.send_message(message.chat.id, f"Произошла ошибка: {str(e)}")
        log(f"Error in delete_watcher: {str(e)}")


# Обработчик команды /check
@bot.message_handler(commands=['check'])
def check_now(message):
    try:
        parts = message.text.split(' ')
        if len(parts) != 2:
            bot.send_message(message.chat.id, "Неверный формат. Используйте: /check &lt;id&gt;")
            return

        watch_id = parts[1]
        chat_id = str(message.chat.id)
        watchers = load_watchers()

        if (chat_id not in watchers or
                'watches' not in watchers[chat_id] or
                watch_id not in watchers[chat_id]['watches']):
            bot.send_message(message.chat.id, f"Товар с ID {watch_id} не найден.")
            return

        watch_data = watchers[chat_id]['watches'][watch_id]
        current_price = get_price(watch_data['url'])

        if current_price is None:
            bot.send_message(
                message.chat.id,
                f"Не удалось получить текущую цену для товара *{watch_data['name']}*. "
                f"Попробуйте позже или проверьте URL.",
                parse_mode="Markdown"
            )
            return


        if current_price := float(watch_data['target_price']):
            status = "🎉 ЦЕНА СНИЖЕНА!"
        else:
            "Цена пока выше целевой"

        bot.send_message(
            message.chat.id,
            f"*{watch_data['name']}*\n\n"
            f"Текущая цена: *{current_price}* руб.\n"
            f"Целевая цена: *{watch_data['target_price']}* руб.\n\n"
            f"Статус: *{status}*\n\n"
            f"[Перейти к товару]({watch_data['url']})",
            parse_mode="Markdown"
        )

    except Exception as e:
        bot.send_message(message.chat.id, f"Произошла ошибка: {str(e)}")
        log(f"Error in check_now: {str(e)}")


# Планировщик для проверки цен
def schedule_checker():
    # Проверяем цены два раза в день
    schedule.every().day.at("10:00").do(check_prices)
    schedule.every().day.at("18:00").do(check_prices)

    while True:
        schedule.run_pending()
        time.sleep(60)


# Основная функция
def main():
    log("Starting price monitoring bot")

    # Запускаем планировщик в отдельном потоке
    import threading
    scheduler_thread = threading.Thread(target=schedule_checker)
    scheduler_thread.daemon = True
    scheduler_thread.start()

    # Запускаем бота
    try:
        bot.polling(none_stop=True)
    except Exception as e:
        log(f"Bot polling error: {str(e)}")


if __name__ == "__main__":
    main()
