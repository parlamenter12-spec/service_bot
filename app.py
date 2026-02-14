# app.py
import asyncio
import logging
import os
import sys
from aiohttp import web

# Убеждаемся, что Python видит папку bot
sys.path.insert(0, os.path.dirname(__file__))

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from bot.handlers import common, client, admin, master, chat
from bot.middlewares import AntiFloodMiddleware
from bot.database import engine
from bot.models import Base

logging.basicConfig(level=logging.INFO)

# --- Конфигурация из переменных окружения (их зададим позже в панели Bothost) ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    logging.error("Критическая ошибка: BOT_TOKEN не задан в переменных окружения.")
    sys.exit(1)

# --- Инициализация бота ---
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

dp.message.middleware(AntiFloodMiddleware())
dp.include_router(common.router)
dp.include_router(client.router)
dp.include_router(admin.router)
dp.include_router(master.router)
dp.include_router(chat.router)

# --- Функции жизненного цикла ---
async def on_startup():
    """Что сделать при старте: создать БД, установить вебхук."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logging.info("✅ База данных SQLite готова.")

    # Bothost сам передаст публичный URL бота в переменную PUBLIC_URL
    public_url = os.getenv("PUBLIC_URL")
    if not public_url:
        logging.error("PUBLIC_URL не задан!")
        return
    webhook_url = f"{public_url}/webhook"
    await bot.set_webhook(url=webhook_url)
    logging.info(f"✅ Вебхук успешно установлен на {webhook_url}")

async def on_shutdown():
    """Что сделать при остановке: удалить вебхук, закрыть соединения."""
    await bot.delete_webhook()
    await bot.session.close()
    await engine.dispose()
    logging.info("🛑 Бот корректно остановлен.")

# --- Обработчик для Telegram (принимает POST-запросы) ---
async def webhook_handler(request):
    update = await request.json()
    asyncio.create_task(dp.feed_update(bot, update))
    return web.Response()

# --- Запуск веб-приложения ---
async def init_app():
    await on_startup()
    app = web.Application()
    app.router.add_post('/webhook', webhook_handler)
    app.on_shutdown.append(lambda _: on_shutdown())
    return app

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 8080))
    web.run_app(init_app(), host='0.0.0.0', port=port)