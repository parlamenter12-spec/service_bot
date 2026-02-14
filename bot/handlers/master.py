from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from bot.database import get_session
from bot.models import User, Request, RequestHistory
from bot.keyboards import get_master_menu, get_status_keyboard, get_main_menu, get_request_actions_keyboard, get_close_chat_keyboard
from bot.states import ChatStates
from bot.config import ADMIN_IDS
from sqlalchemy import select, update, func
from bot.utils import send_status_notification, log_status_change, send_message_to_client, bot

router = Router()

# Проверка, является ли пользователь мастером
async def is_master(user_id: int) -> bool:
    async for session in get_session():
        user = await session.get(User, user_id)
        return user and user.role == 'master'
    return False

@router.message(Command("master"))
async def master_panel(message: Message):
    if not await is_master(message.from_user.id):
        await message.answer("⛔ У вас нет прав мастера.")
        return
    await message.answer(
        "🛠 Панель мастера.\n"
        "Выберите действие:",
        reply_markup=get_master_menu()
    )

@router.message(F.text == "📋 Мои заявки")
async def my_requests(message: Message):
    if not await is_master(message.from_user.id):
        return
    async for session in get_session():
        result = await session.execute(
            select(Request).where(Request.assigned_admin == message.from_user.id).order_by(Request.created_at.desc())
        )
        requests = result.scalars().all()
    
    if not requests:
        await message.answer("У вас нет назначенных заявок.")
        return
    
    for req in requests[:5]:
        status_emoji = {"new": "🟡", "in_progress": "🟠", "ready": "🟢", "completed": "🔵", "cancelled": "⚫"}
        emoji = status_emoji.get(req.status, "📌")
        text = f"📌 Заявка №{req.id}\n{emoji} Статус: {req.status}\n📱 {req.device_type}\n👤 {req.user_name or 'клиент'} {req.phone or ''}"
        await message.answer(text)

@router.message(F.text == "✏️ Изменить статус")
async def master_change_status_start(message: Message, state: FSMContext):
    if not await is_master(message.from_user.id):
        return
    await message.answer("Введите номер заявки, статус которой хотите изменить:")
    await state.set_state("master_waiting_request_id")

@router.message(StateFilter("master_waiting_request_id"))
async def master_change_status_request(message: Message, state: FSMContext):
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("❌ Некорректный номер.")
        return
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req:
            await message.answer("❌ Заявка не найдена.")
            await state.clear()
            return
        if req.assigned_admin != message.from_user.id:
            await message.answer("⛔ Эта заявка не назначена на вас.")
            await state.clear()
            return
        await state.update_data(request_id=req_id)
        await state.set_state("master_changing_status")
        await message.answer("Выберите новый статус:", reply_markup=get_status_keyboard())

@router.callback_query(StateFilter("master_changing_status"), F.data.startswith("setstatus_"))
async def master_set_status(callback: CallbackQuery, state: FSMContext):
    new_status = callback.data.replace("setstatus_", "")
    data = await state.get_data()
    req_id = data['request_id']
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req:
            await callback.message.edit_text("❌ Заявка не найдена.")
            await state.clear()
            return
        old_status = req.status
        req.status = new_status
        req.updated_at = func.now()
        await session.commit()
        
        # Логируем изменение
        await log_status_change(
            request_id=req_id,
            changed_by=callback.from_user.id,
            old_status=old_status,
            new_status=new_status,
            comment=""
        )
        
        # Уведомляем клиента
        await send_status_notification(
            user_id=req.user_id,
            request_id=req_id,
            new_status=new_status,
            comment=""
        )
    
    await callback.message.edit_text(f"✅ Статус заявки №{req_id} изменён на {new_status}.")
    await state.clear()

@router.message(F.text == "🔍 История заявки")
async def master_history_start(message: Message, state: FSMContext):
    if not await is_master(message.from_user.id):
        return
    await message.answer("Введите номер заявки для просмотра истории:")
    await state.set_state("master_history_request")

@router.message(StateFilter("master_history_request"))
async def master_history_show(message: Message, state: FSMContext):
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("❌ Некорректный номер.")
        return
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req or req.assigned_admin != message.from_user.id:
            await message.answer("⛔ У вас нет доступа к этой заявке.")
            await state.clear()
            return
        
        result = await session.execute(
            select(RequestHistory).where(RequestHistory.request_id == req_id).order_by(RequestHistory.created_at)
        )
        history = result.scalars().all()
    
    if not history:
        await message.answer("📭 История отсутствует.")
    else:
        text = f"📜 История заявки №{req_id}:\n\n"
        for entry in history:
            emoji = "🟡" if entry.new_status == "new" else "🟠" if entry.new_status == "in_progress" else "🟢" if entry.new_status == "ready" else "🔵"
            text += f"{emoji} {entry.created_at.strftime('%d.%m %H:%M')} — {entry.old_status or '—'} → {entry.new_status}\n"
            if entry.comment:
                text += f"   💬 {entry.comment}\n"
        await message.answer(text)
    
    await state.clear()

@router.message(F.text == "◀️ Выход")
async def master_exit(message: Message):
    await message.answer("Главное меню:", reply_markup=get_main_menu())

@router.message(Command("mrequest"))
async def master_request_actions(message: Message, state: FSMContext):
    # Проверяем, что пользователь – мастер
    if not await is_master(message.from_user.id):
        await message.answer("⛔ У вас нет прав мастера.")
        return
    await message.answer("Введите номер заявки:")
    await state.set_state("master_waiting_request_action")

@router.message(StateFilter("master_waiting_request_action"))
async def master_process_request_action(message: Message, state: FSMContext):
    if not await is_master(message.from_user.id):
        return
    
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("❌ Некорректный номер. Введите число.")
        return
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req:
            await message.answer("❌ Заявка с таким номером не найдена.")
            await state.clear()
            return
        
        # Проверяем, назначена ли заявка на этого мастера
        if req.assigned_admin != message.from_user.id:
            await message.answer("⛔ Эта заявка не назначена на вас.")
            await state.clear()
            return
        
        # Сохраняем номер заявки в состоянии
        await state.update_data(request_id=req_id)
        
        # Показываем информацию о заявке и клавиатуру с действиями
        await message.answer(
            f"📌 Заявка №{req_id}\n"
            f"👤 Клиент: {req.user_name or 'неизвестен'}\n"
            f"📱 Телефон: {req.phone or 'не указан'}\n"
            f"📝 Проблема: {req.problem_description}\n\n"
            f"Выберите действие:",
            reply_markup=get_request_actions_keyboard(req_id)
        )
    
    await state.clear()  # состояние больше не нужно, дальше будем использовать ChatStates

@router.callback_query(F.data.startswith("chat_to_client_"))
async def master_start_chat(callback: CallbackQuery, state: FSMContext):
    # Проверяем права (мастер или админ)
    is_master_user = await is_master(callback.from_user.id)
    is_admin_user = callback.from_user.id in ADMIN_IDS
    if not (is_master_user or is_admin_user):
        await callback.answer("⛔ Нет прав", show_alert=True)
        return
    
    # Извлекаем номер заявки из callback_data
    request_id = int(callback.data.split("_")[-1])
    
    # Если это мастер (не админ), дополнительно проверяем, что заявка назначена на него
    if not is_admin_user:
        async for session in get_session():
            req = await session.get(Request, request_id)
            if not req or req.assigned_admin != callback.from_user.id:
                await callback.answer("⛔ Эта заявка не назначена на вас", show_alert=True)
                return
    
    # Сохраняем номер заявки в состоянии
    await state.update_data(request_id=request_id)
    
    # Устанавливаем состояние ожидания сообщения
    await state.set_state(ChatStates.waiting_for_message)
    
    # Редактируем сообщение с просьбой ввести текст
    await callback.message.edit_text(
        "✏️ Введите сообщение, которое хотите отправить клиенту:",
        reply_markup=get_close_chat_keyboard()
    )
    await callback.answer()

@router.message(ChatStates.waiting_for_message)
async def send_message_to_client_handler(message: Message, state: FSMContext):
    # Получаем данные из состояния
    data = await state.get_data()
    request_id = data.get('request_id')
    if not request_id:
        await message.answer("Ошибка: не выбрана заявка. Попробуйте снова через /mrequest.")
        await state.clear()
        return
    
    # Получаем информацию о заявке, чтобы узнать user_id клиента
    async for session in get_session():
        req = await session.get(Request, request_id)
        if not req:
            await message.answer("❌ Заявка не найдена. Возможно, она была удалена.")
            await state.clear()
            return
        
        # Отправляем сообщение клиенту через функцию из utils
        await send_message_to_client(
            user_id=req.user_id,
            request_id=request_id,
            text=message.text,
            sender_id=message.from_user.id
        )
    
    # Подтверждаем отправку мастеру
    await message.answer("✅ Сообщение отправлено клиенту. Когда клиент ответит, вы получите уведомление.")
    
    # Сбрасываем состояние, так как диалог завершён (можно оставить состояние, но для простоты сбросим)
    await state.clear()

@router.callback_query(F.data == "close_current_chat")
async def close_chat(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("✅ Диалог завершён.")
    await callback.answer()