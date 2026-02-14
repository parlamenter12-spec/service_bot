import asyncio
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from loguru import logger
from bot.config import BOT_TOKEN, ADMIN_IDS
from bot.database import engine
from bot.models import Base
from bot.middlewares import AntiFloodMiddleware
from bot.handlers import common, client, admin, master, chat

async def on_startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("База данных готова")
    
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, "🚀 Бот запущен!")
        except:
            pass
    logger.info("Бот успешно запущен")

async def on_shutdown():
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, "🛑 Бот остановлен.")
        except:
            pass
    logger.error("Бот остановлен!")

async def main():
    global bot
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    
    dp.message.middleware(AntiFloodMiddleware(limit=5, interval=3))
    
    dp.include_router(common.router)
    dp.include_router(client.router)
    dp.include_router(admin.router)
    dp.include_router(master.router)
    dp.include_router(chat.router)
    
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())