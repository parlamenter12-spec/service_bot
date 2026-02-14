from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from bot.states import OrderForm
from bot.keyboards import get_device_type_keyboard, get_cancel_keyboard, get_main_menu
from bot.database import get_session
from bot.models import User, Request
from sqlalchemy import select

router = Router()

@router.message(F.text == "📝 Новая заявка")
async def start_order(message: Message, state: FSMContext):
    await state.set_state(OrderForm.device_type)
    await message.answer("Выберите тип устройства:", reply_markup=get_device_type_keyboard())

@router.callback_query(F.data == "cancel")
async def cancel_order(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Заявка отменена.")
    await callback.message.answer("Главное меню:", reply_markup=get_main_menu())

@router.message(StateFilter(OrderForm.device_type))
async def process_device_type(message: Message, state: FSMContext):
    await state.update_data(device_type=message.text)
    await state.set_state(OrderForm.problem_description)
    await message.answer("Опишите проблему:", reply_markup=get_cancel_keyboard())

@router.message(StateFilter(OrderForm.problem_description))
async def process_problem(message: Message, state: FSMContext):
    if len(message.text) < 5:
        await message.answer("Слишком коротко. Опишите подробнее.")
        return
    await state.update_data(problem_description=message.text)
    await state.set_state(OrderForm.photo)
    await message.answer("Пришлите фото (или напишите 'пропустить'):", reply_markup=get_cancel_keyboard())

@router.message(StateFilter(OrderForm.photo), F.photo)
async def process_photo(message: Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    await state.update_data(photo=photo_id)
    await state.set_state(OrderForm.name)
    await message.answer("Как к вам обращаться?", reply_markup=get_cancel_keyboard())

@router.message(StateFilter(OrderForm.photo), F.text.lower() == "пропустить")
async def skip_photo(message: Message, state: FSMContext):
    await state.update_data(photo=None)
    await state.set_state(OrderForm.name)
    await message.answer("Как к вам обращаться?", reply_markup=get_cancel_keyboard())

@router.message(StateFilter(OrderForm.name))
async def process_name(message: Message, state: FSMContext):
    if len(message.text) < 2:
        await message.answer("Имя слишком короткое.")
        return
    await state.update_data(name=message.text)
    await state.set_state(OrderForm.phone)
    await message.answer("Ваш номер телефона:", reply_markup=get_cancel_keyboard())

@router.message(StateFilter(OrderForm.phone))
async def process_phone(message: Message, state: FSMContext):
    await state.update_data(phone=message.text)
    await state.set_state(OrderForm.confirm)
    data = await state.get_data()
    summary = (
        f"📋 Проверьте данные:\n"
        f"Устройство: {data['device_type']}\n"
        f"Проблема: {data['problem_description']}\n"
        f"Фото: {'✅ есть' if data.get('photo') else '❌ нет'}\n"
        f"Имя: {data['name']}\n"
        f"Телефон: {data['phone']}\n\n"
        f"Всё верно?"
    )
    from bot.keyboards import InlineKeyboardBuilder
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да", callback_data="confirm_order")
    builder.button(text="❌ Нет", callback_data="cancel")
    await message.answer(summary, reply_markup=builder.as_markup())

@router.callback_query(F.data == "confirm_order", StateFilter(OrderForm.confirm))
async def confirm_order(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    async for session in get_session():
        # 🔥 ИСПРАВЛЕНИЕ: Используем merge вместо get + add
        from sqlalchemy import select
        
        # Пытаемся найти существующего пользователя
        stmt = select(User).where(User.telegram_id == callback.from_user.id)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if user:
            # Если пользователь уже есть — обновляем его данные
            user.username = callback.from_user.username
            user.first_name = callback.from_user.first_name
            user.last_name = callback.from_user.last_name
            user.phone = data['phone']  # обновляем телефон, если изменился
        else:
            # Если нет — создаём нового
            user = User(
                telegram_id=callback.from_user.id,
                username=callback.from_user.username,
                first_name=callback.from_user.first_name,
                last_name=callback.from_user.last_name,
                phone=data['phone'],
                role='client'
            )
            session.add(user)
        
        # Сохраняем изменения (commit позже)
        await session.flush()
        
        # Создаём заявку
        request = Request(
            user_id=callback.from_user.id,
            device_type=data['device_type'],
            problem_description=data['problem_description'],
            photo_file_id=data.get('photo'),
            status="new",
            user_name=data['name'],
            phone=data['phone']
        )
        session.add(request)
        await session.commit()
        req_id = request.id
        
        # Генерируем и отправляем QR-код
        from bot.utils import generate_qr_code
        qr_data = f"Заявка №{req_id}\nСервисный центр\nТелефон: {data['phone']}"
        qr_file = generate_qr_code(qr_data)
        await callback.message.answer_photo(
            photo=qr_file,
            caption=f"🔳 Ваш QR-код заявки №{req_id}. Покажите его в сервисном центре."
        )

    await state.clear()
    await callback.message.edit_text(f"✅ Заявка №{req_id} создана!")
    await callback.message.answer("Главное меню:", reply_markup=get_main_menu())

@router.message(F.text == "🔍 Статус заявки")
async def ask_status(message: Message, state: FSMContext):
    await message.answer("Введите номер заявки:")
    await state.set_state("waiting_for_request_id")

@router.message(StateFilter("waiting_for_request_id"))
async def show_status(message: Message, state: FSMContext):
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("Номер должен быть числом.")
        return
    
    async for session in get_session():
        result = await session.execute(
            select(Request).where(Request.id == req_id, Request.user_id == message.from_user.id)
        )
        request = result.scalar_one_or_none()
        if not request:
            await message.answer("Заявка не найдена.")
            await state.clear()
            return
        
        status_emoji = {"new": "🟡", "in_progress": "🟠", "ready": "🟢", "completed": "🔵", "cancelled": "⚫"}
        emoji = status_emoji.get(request.status, "📌")
        text = f"📌 Заявка №{request.id}\nСтатус: {emoji} {request.status}\n"
        if request.admin_comment:
            text += f"💬 Комментарий: {request.admin_comment}"
        await message.answer(text)
    await state.clear()

@router.callback_query(F.data.startswith("rate_"))
async def process_feedback(callback: CallbackQuery):
    # Разбираем callback_data: rate_123_5 или rate_123_skip
    parts = callback.data.split("_")
    request_id = int(parts[1])
    rating_or_skip = parts[2]
    
    async for session in get_session():
        if rating_or_skip == "skip":
            # Пользователь пропустил оценку
            await callback.message.edit_text("✅ Спасибо! Ваше мнение важно для нас.")
            return
        
        rating = int(rating_or_skip)
        
        # Сохраняем оценку
        from bot.models import Feedback
        feedback = Feedback(
            request_id=request_id,
            rating=rating,
            comment=None
        )
        session.add(feedback)
        await session.commit()
        
        # Благодарим за оценку
        await callback.message.edit_text(
            f"⭐ Спасибо за оценку {rating}!\n"
            "Если хотите, можете оставить текстовый комментарий к заявке (напишите его сейчас)."
        )
        # Здесь можно было бы запросить комментарий через FSM, но для простоты оставим так.
        # Пользователь может просто написать сообщение, а мы его перехватим отдельным хендлером.