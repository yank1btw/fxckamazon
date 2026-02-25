import asyncio
import sqlite3
import logging
import os
from datetime import datetime
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

# --- ЗАГРУЗКА ПЕРЕМЕННЫХ ИЗ .env ---
load_dotenv()  # 👈 Загружаем .env в окружение

# --- НАСТРОЙКИ (из переменных окружения) ---
API_TOKEN = os.getenv("BOT_TOKEN")  # 👈 Безопасное получение
ADMIN_ID = int(os.getenv("ADMIN_ID", 0))  # 👈 С дефолтом и конвертацией
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "support_admin")
ADS_USERNAME = os.getenv("ADS_USERNAME", "ads_manager")
DB_PATH = os.getenv("DB_PATH", "users.db")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# 🔐 Проверка: если токен не найден — останавливаем запуск
if not API_TOKEN:
    raise ValueError("❌ BOT_TOKEN не найден в .env или переменных окружения!")

bot = Bot(token=API_TOKEN)
dp = Dispatcher()
logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO))

# --- РАБОТА С БАЗОЙ ДАННЫХ (SQLite) ---
def init_db(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users 
                   (user_id INTEGER PRIMARY KEY, 
                    accepted INTEGER DEFAULT 0,
                    accepted_at TEXT)''')
    conn.commit()
    conn.close()

def set_accepted(user_id, db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        'INSERT OR REPLACE INTO users (user_id, accepted, accepted_at) VALUES (?, ?, ?)',
        (user_id, 1, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def is_accepted(user_id, db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute('SELECT accepted FROM users WHERE user_id = ?', (user_id,))
    res = cur.fetchone()
    conn.close()
    return res[0] if res else 0

def get_all_users(db_path=DB_PATH):
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute('SELECT user_id FROM users WHERE accepted = 1')
    users = [row[0] for row in cur.fetchall()]
    conn.close()
    return users

# --- КЛАВИАТУРЫ ---
def get_start_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Принять соглашение", callback_data="accept_rules")
    return builder.as_markup()

def get_main_menu():
    builder = ReplyKeyboardBuilder()
    builder.button(text="Выгрузить материал")
    builder.button(text="Поддержка")
    builder.button(text="Реклама")
    builder.adjust(1, 2)
    return builder.as_markup(resize_keyboard=True)

def get_admin_kb():
    builder = InlineKeyboardBuilder()
    builder.button(text="📊 Статистика", callback_data="admin_stats")
    builder.button(text="📢 Рассылка", callback_data="admin_broadcast")
    return builder.as_markup()

# --- ТЕКСТ ПОЛЬЗОВАТЕЛЬСКОГО СОГЛАШЕНИЯ ---
POLICY_TEXT = (
    "📜 **Пользовательское соглашение**\n\n"
    "Пожалуйста, внимательно ознакомьтесь с настоящим Пользовательским соглашением перед началом использования сервиса.\n\n"
    
    "**Telegram-бот не осуществляет продажу и распространение:**\n"
    "• баз данных, логов, дампов и иных материалов, содержащих персональные данные граждан РФ и стран СНГ;\n"
    "• обучения работе с вышеуказанными материалами.\n\n"
    
    "Вся представленная в боте информация получена из открытых источников и не идентифицируется как персональные данные.\n\n"
    
    "Нажимая кнопку «Принять», вы подтверждаете своё согласие с настоящими правилами и условиями. После акцепта соглашения претензии и иные возражения по его содержанию не принимаются.\n\n"
    
    "**Правила использования сервиса**\n\n"
    "1️⃣ Информация в боте предоставляется исключительно для ознакомительных целей. Запрещается использовать её для незаконного обогащения, противоправных действий, а также передавать полученные данные третьим лицам или приобретать доступ «в складчину». В случае выявления нарушений доступ к сервису будет заблокирован.\n\n"
    
    "2️⃣ Пополнение баланса является окончательным. Возврат средств (Moneyback) не осуществляется ни при каких обстоятельствах.\n\n"
    
    "3️⃣ Администрация не гарантирует достоверность, уникальность и актуальность предоставляемых данных, а также не осуществляет выборки по индивидуальным запросам. Все действия пользователя совершаются на его страх и риск. Претензии по поводу полученной информации не принимаются.\n\n"
    
    "4️⃣ Стоимость услуг может изменяться в любое время без предварительного уведомления.\n\n"
    
    "5️⃣ Пользователь обязан самостоятельно отслеживать изменения правил и информацию в разделе FAQ.\n\n"
    
    "6️⃣ О выявленных уязвимостях, технических неисправностях и ошибках необходимо сообщать в службу поддержки.\n\n"
    
    "7️⃣ Запрещается совместная покупка доступа, передача информации другим пользователям либо предоставление сведений третьим лицам за вознаграждение.\n\n"
    
    "**Обязательства Администрации**\n"
    "Администрация сервиса обязуется:\n"
    "• обеспечивать стабильную работу бота;\n"
    "• своевременно обновлять техническую часть сервиса, внедрять новые функции и улучшать существующий функционал;\n"
    "• продлевать срок подписки на период фактической недоступности бота."
)

# --- ХЕНДЛЕРЫ АДМИН-ПАНЕЛИ ---

@dp.message(Command("admin"), F.from_user.id == ADMIN_ID)
async def admin_panel(message: types.Message):
    await message.answer("🛠 Панель администратора:", reply_markup=get_admin_kb())

@dp.callback_query(F.data == "admin_stats", F.from_user.id == ADMIN_ID)
async def show_stats(callback: types.CallbackQuery):
    users = get_all_users()
    await callback.message.answer(f"📈 Всего активных пользователей: {len(users)}")
    await callback.answer()

@dp.callback_query(F.data == "admin_broadcast", F.from_user.id == ADMIN_ID)
async def start_broadcast(callback: types.CallbackQuery):
    await callback.message.answer("📝 Чтобы сделать рассылку, отправьте сообщение, начав его со слова: `РАССЫЛКА`", parse_mode="Markdown")
    await callback.answer()

@dp.message(F.text.startswith("РАССЫЛКА"), F.from_user.id == ADMIN_ID)
async def perform_broadcast(message: types.Message):
    broadcast_text = message.text.replace("РАССЫЛКА", "").strip()
    if not broadcast_text:
        await message.answer("❌ Пустое сообщение для рассылки.")
        return
        
    users = get_all_users()
    count, blocked = 0, 0
    
    status_msg = await message.answer(f"🚀 Начинаю рассылку на {len(users)} чел...")
    
    for user_id in users:
        try:
            await bot.send_message(user_id, broadcast_text, parse_mode="Markdown")
            count += 1
            await asyncio.sleep(0.05)
        except TelegramForbiddenError:
            blocked += 1
        except Exception as e:
            logging.warning(f"Не удалось отправить пользователю {user_id}: {e}")
            blocked += 1
            
    await status_msg.edit_text(f"✅ Рассылка завершена!\n📤 Доставлено: {count}\n🚫 Заблокировали бота: {blocked}")

# --- ХЕНДЛЕРЫ ПОЛЬЗОВАТЕЛЯ ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    
    if is_accepted(user_id):
        await message.answer("Добро пожаловать! Выберите пункт меню:", reply_markup=get_main_menu())
        return
    
    await message.answer(
        POLICY_TEXT,
        reply_markup=get_start_kb(),
        parse_mode="Markdown",
        disable_web_page_preview=True
    )

@dp.callback_query(F.data == "accept_rules")
async def process_accept(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    set_accepted(user_id)
    
    await callback.answer("✅ Соглашение принято!", show_alert=False)
    await callback.message.delete()
    
    await callback.message.answer(
        "🎉 Регистрация завершена!\nТеперь вы можете пользоваться всеми функциями бота:",
        reply_markup=get_main_menu()
    )

# --- ЗАЩИЩЁННЫЕ ХЕНДЛЕРЫ ---

@dp.message(F.text == "Поддержка")
async def support(message: types.Message):
    if not is_accepted(message.from_user.id):
        await message.answer("⚠️ Сначала примите соглашение, используя команду /start")
        return
    await message.answer(f"🛠 По всем вопросам: @{SUPPORT_USERNAME}")

@dp.message(F.text == "Реклама")
async def ads(message: types.Message):
    if not is_accepted(message.from_user.id):
        await message.answer("⚠️ Сначала примите соглашение, используя команду /start")
        return
    await message.answer(
        f"💰 **Прайс на рекламу:**\n"
        f"• Пост в канале: 100$\n"
        f"• Закреплённое сообщение: 250$\n\n"
        f"📩 Контакт для связи: @{ADS_USERNAME}",
        parse_mode="Markdown"
    )

@dp.message(F.text == "Выгрузить материал")
async def upload_request(message: types.Message):
    if not is_accepted(message.from_user.id):
        await message.answer("⚠️ Сначала примите соглашение, используя команду /start")
        return
    await message.answer("📥 Я готов принять файл. Отправьте архив (.zip, .rar) или документ.")

# --- ОБРАБОТКА ФАЙЛОВ ---

@dp.message(F.document | F.photo | F.video)
async def handle_files(message: types.Message):
    if not is_accepted(message.from_user.id):
        await message.answer("⚠️ Сначала примите соглашение, используя команду /start")
        return
        
    file_info = None
    if message.document:
        file_info = f"📄 Документ: {message.document.file_name}"
    elif message.photo:
        file_info = "🖼️ Фотография"
    elif message.video:
        file_info = "🎬 Видео"
        
    await message.answer(f"✅ {file_info} принят в работу!\nОжидайте обработки.")

@dp.message()
async def handle_everything(message: types.Message):
    if not is_accepted(message.from_user.id):
        await message.answer(
            "⚠️ Для использования бота сначала примите соглашение:\n\n"
            "Нажмите /start и ознакомьтесь с условиями.",
            reply_markup=get_start_kb()
        )
        return

    if message.text and message.text.startswith('/'):
        return
        
    if message.text and message.text not in ["Выгрузить материал", "Поддержка", "Реклама"]:
        await message.answer(
            "❓ Я не распознал команду. Используйте кнопки меню ниже:",
            reply_markup=get_main_menu()
        )

# --- ЗАПУСК ---
async def main():
    init_db(DB_PATH)
    logging.info(f"🤖 Бот запущен (Admin ID: {ADMIN_ID})")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("🛑 Бот остановлен пользователем")