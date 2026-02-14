from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message
from bot.keyboards import get_main_menu

router = Router()

@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "👋 Добро пожаловать в сервисный центр Паяльник!\n"
        "Здесь вы можете оставить заявку на ремонт или узнать статус.",
        reply_markup=get_main_menu()
    )

@router.message(F.text == "ℹ️ О нас")
async def about(message: Message):
    await message.answer("🏢 Сервисный центр «Паяльник»\nРаботаем с 2010 года. Гарантия до 1 года.")

@router.message(F.text == "📞 Контакты")
async def contacts(message: Message):
    await message.answer(
        "📍 Адрес: ул. Тухачевского, д. 44\n"
        "🕒 Пн-Пт 10:00–20:00, Сб 11:00–18:00\n"
        "📞 Телефон: +7 (996) 738-88-73"
    )