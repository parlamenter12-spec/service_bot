from bot.keyboards import get_admin_panel, get_status_keyboard, get_admins_keyboard, get_masters_management_keyboard, get_request_actions_keyboard, get_close_chat_keyboard
from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from bot.config import ADMIN_IDS
from bot.database import get_session
from bot.models import User, Request, RequestHistory
from bot.states import AdminStates, ChatStates
from sqlalchemy import select, update, func, delete
from aiogram.types import BufferedInputFile
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
import io

router = Router()

def is_admin(message: Message) -> bool:
    return message.from_user.id in ADMIN_IDS

@router.message(Command("admin"), is_admin)
async def admin_panel(message: Message):
    await message.answer("👨‍💼 Панель администратора:", reply_markup=get_admin_panel())

@router.callback_query(F.data == "admin_all")
async def show_all_requests(callback: CallbackQuery):
    async for session in get_session():
        result = await session.execute(select(Request).order_by(Request.created_at.desc()))
        requests = result.scalars().all()
    if not requests:
        await callback.message.answer("Нет заявок.")
        return
    for req in requests[:5]:
        await callback.message.answer(
            f"№{req.id} | {req.created_at.strftime('%d.%m %H:%M')} | {req.device_type} | {req.status}"
        )

@router.callback_query(F.data == "admin_change_status")
async def change_status_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("Введите номер заявки:")
    await state.set_state(AdminStates.choosing_request)

@router.message(StateFilter(AdminStates.choosing_request))
async def choose_request(message: Message, state: FSMContext):
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("Некорректный номер.")
        return
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req:
            await message.answer("Заявка не найдена.")
            await state.clear()
            return
        await state.update_data(request_id=req_id)
        await state.set_state(AdminStates.changing_status)
        await message.answer("Выберите новый статус:", reply_markup=get_status_keyboard())

@router.callback_query(StateFilter(AdminStates.changing_status), F.data.startswith("setstatus_"))
async def set_status(callback: CallbackQuery, state: FSMContext):
    new_status = callback.data.replace("setstatus_", "")
    data = await state.get_data()
    req_id = data['request_id']
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req:
            await callback.message.edit_text("❌ Заявка не найдена.")
            await state.clear()
            return
        
        old_status = req.status  # запоминаем старый статус
        req.status = new_status
        req.updated_at = func.now()
        await session.commit()
        
        # 🔄 Запись в историю
        from bot.utils import log_status_change
        await log_status_change(
            request_id=req_id,
            changed_by=callback.from_user.id,
            old_status=old_status,
            new_status=new_status,
            comment=req.admin_comment or ""
        )
        
        # Уведомление клиенту
        from bot.utils import send_status_notification
        await send_status_notification(
            user_id=req.user_id,
            request_id=req_id,
            new_status=new_status,
            comment=req.admin_comment or ""
        )
        
        await state.update_data(request_id=req_id, new_status=new_status)
    
    await state.set_state(AdminStates.assigning_admin)
    await callback.message.edit_text(
        f"✅ Статус заявки №{req_id} изменён на {new_status}.\n\n"
        "👥 Теперь назначьте ответственного сотрудника:",
        reply_markup=get_admins_keyboard()
    )

@router.callback_query(StateFilter(AdminStates.assigning_admin), F.data.startswith("assign_"))
async def assign_admin(callback: CallbackQuery, state: FSMContext):
    # Получаем, кого назначили (или "none")
    assigned = callback.data.replace("assign_", "")
    assigned_id = int(assigned) if assigned != "none" else None
    
    # Получаем данные из state
    data = await state.get_data()
    req_id = data['request_id']
    new_status = data['new_status']
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if req:
            # Записываем назначенного администратора
            req.assigned_admin = assigned_id
            req.updated_at = func.now()
            await session.commit()
            
            # 🔔 Отправляем уведомление клиенту о смене статуса
            from bot.utils import send_status_notification
            await send_status_notification(
                user_id=req.user_id,
                request_id=req_id,
                new_status=new_status,
                comment=req.admin_comment or ""
            )
            
            # Если заявка закрыта (статус completed) — запрашиваем оценку
            if new_status == "completed":
                await callback.bot.send_message(
                    req.user_id,
                    "🙏 Спасибо, что воспользовались нашими услугами!\n"
                    "Пожалуйста, оцените качество обслуживания:",
                    reply_markup=get_feedback_keyboard(req_id)
                )

            # 🔔 Уведомляем назначенного сотрудника (если он есть)
            if assigned_id:
                await callback.bot.send_message(
                    assigned_id,
                    f"🔔 Вам назначена заявка №{req_id}.\n"
                    f"📱 Устройство: {req.device_type}\n"
                    f"📝 Проблема: {req.problem_description[:100]}...\n"
                    f"👤 Клиент: {req.user_name or 'не указан'}\n"
                    f"📞 Телефон: {req.phone or 'не указан'}"
                )
    
    # Завершаем состояние
    await callback.message.edit_text(f"✅ Исполнитель назначен. Заявка №{req_id} обновлена.")
    await state.clear()

@router.message(Command("export"))
async def export_requests(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    
    await message.answer("⏳ Формирую Excel-отчёт...")
    
    async for session in get_session():
        from sqlalchemy import select
        result = await session.execute(select(Request).order_by(Request.created_at.desc()))
        requests = result.scalars().all()
    
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment
    import io
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Заявки"
    
    headers = ["ID", "Дата создания", "Telegram ID", "Имя", "Телефон", 
               "Устройство", "Проблема", "Статус", "Ответственный", "Комментарий"]
    ws.append(headers)
    
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    
    for req in requests:
        row = [
            req.id,
            req.created_at.strftime("%Y-%m-%d %H:%M") if req.created_at else "",
            req.user_id,
            req.user_name or "",
            req.phone or "",
            req.device_type or "",
            req.problem_description or "",
            req.status or "",
            req.assigned_admin or "",
            req.admin_comment or ""
        ]
        ws.append(row)
    
    for column in ws.columns:
        max_length = 0
        col_letter = column[0].column_letter
        for cell in column:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        ws.column_dimensions[col_letter].width = min(max_length + 2, 50)
    
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    from aiogram.types import BufferedInputFile
    await message.answer_document(
        BufferedInputFile(file=excel_file.read(), filename="requests_export.xlsx")
    )

@router.callback_query(F.data == "admin_export")
async def admin_export_callback(callback: CallbackQuery):
    # Просто вызываем ту же функцию, что и команда /export
    await export_requests(callback.message)
    await callback.answer()  # убираем "часики" на кнопке

@router.message(Command("request"))
async def request_actions(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer("Введите номер заявки:")
    await state.set_state("waiting_request_for_action")

@router.message(StateFilter("waiting_request_for_action"))
async def process_request_action(message: Message, state: FSMContext):
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("❌ Некорректный номер.")
        await state.clear()
        return
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req:
            await message.answer("❌ Заявка не найдена.")
            await state.clear()
            return
        await state.update_data(request_id=req_id)
        await message.answer(
            f"Заявка №{req_id}\n"
            f"Клиент: {req.user_name or 'неизвестен'}\n"
            f"Телефон: {req.phone or 'не указан'}\n"
            f"Выберите действие:",
            reply_markup=get_request_actions_keyboard(req_id)
        )
    await state.clear()

@router.callback_query(F.data.startswith("chat_to_client_"))
async def start_chat_with_client(callback: CallbackQuery, state: FSMContext):
    request_id = int(callback.data.split("_")[-1])
    await state.update_data(request_id=request_id)
    await state.set_state(ChatStates.waiting_for_message)
    await callback.message.edit_text(
        "✏️ Введите сообщение, которое хотите отправить клиенту:",
        reply_markup=get_close_chat_keyboard()
    )
    await callback.answer()

@router.message(ChatStates.waiting_for_message)
async def send_message_to_client(message: Message, state: FSMContext):
    data = await state.get_data()
    request_id = data.get('request_id')
    if not request_id:
        await message.answer("Ошибка: не выбрана заявка.")
        await state.clear()
        return
    
    async for session in get_session():
        req = await session.get(Request, request_id)
        if not req:
            await message.answer("❌ Заявка не найдена.")
            await state.clear()
            return
        
        # Отправляем сообщение клиенту
        from bot.utils import send_message_to_client
        await send_message_to_client(
            user_id=req.user_id,
            request_id=request_id,
            text=message.text,
            sender_id=message.from_user.id
        )
        
        # Устанавливаем клиенту состояние ожидания ответа
        await state.set_state(ChatStates.waiting_client_reply)
        await state.update_data(request_id=request_id, sender_id=message.from_user.id)
        
        await message.answer("✅ Сообщение отправлено клиенту. Когда клиент ответит, вы получите уведомление.")

# ---------- УПРАВЛЕНИЕ МАСТЕРАМИ ----------
@router.callback_query(F.data == "admin_masters")
async def admin_masters_menu(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    await callback.message.edit_text(
        "👥 Управление мастерами:",
        reply_markup=get_masters_management_keyboard()
    )

@router.callback_query(F.data == "master_add")
async def master_add_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        return
    await callback.message.edit_text(
        "✏️ Введите Telegram ID пользователя, которого хотите сделать мастером:"
    )
    await state.set_state("waiting_master_id")

@router.message(StateFilter("waiting_master_id"))
async def master_add_process(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        master_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Некорректный ID. Введите число.")
        return
    
    async for session in get_session():
        # Ищем пользователя
        user = await session.get(User, master_id)
        if not user:
            # Если пользователь ещё не зарегистрирован в боте, создаём запись с минимальными данными
            user = User(
                telegram_id=master_id,
                username=None,
                first_name="Мастер",
                last_name="",
                phone="",
                role='master'
            )
            session.add(user)
            await session.commit()
            await message.answer(f"✅ Пользователь с ID {master_id} добавлен как мастер (новая запись).")
        else:
            # Обновляем роль
            user.role = 'master'
            await session.commit()
            await message.answer(f"✅ Пользователь {user.first_name or ''} (ID {master_id}) теперь мастер.")
    
    await state.clear()
    # Возвращаемся в меню мастеров
    await message.answer("👥 Управление мастерами:", reply_markup=get_masters_management_keyboard())

@router.callback_query(F.data == "master_list")
async def master_list(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        return
    async for session in get_session():
        result = await session.execute(select(User).where(User.role == 'master'))
        masters = result.scalars().all()
    
    if not masters:
        await callback.message.edit_text("📭 Нет добавленных мастеров.", reply_markup=get_masters_management_keyboard())
        return
    
    text = "📋 Список мастеров:\n\n"
    for master in masters:
        text += f"• {master.first_name or 'Без имени'} (@{master.username or 'нет'}) — ID: {master.telegram_id}\n"
    
    await callback.message.edit_text(text, reply_markup=get_masters_management_keyboard())

@router.callback_query(F.data == "master_remove")
async def master_remove_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        return
    await callback.message.edit_text(
        "✏️ Введите Telegram ID мастера, которого хотите удалить:"
    )
    await state.set_state("waiting_remove_master_id")

@router.message(StateFilter("waiting_remove_master_id"))
async def master_remove_process(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        master_id = int(message.text.strip())
    except ValueError:
        await message.answer("❌ Некорректный ID.")
        return
    
    async for session in get_session():
        user = await session.get(User, master_id)
        if not user or user.role != 'master':
            await message.answer("❌ Мастер с таким ID не найден.")
        else:
            user.role = 'client'  # Возвращаем обычного клиента
            await session.commit()
            await message.answer(f"✅ Мастер (ID {master_id}) удалён.")
    
    await state.clear()
    await message.answer("👥 Управление мастерами:", reply_markup=get_masters_management_keyboard())

@router.message(Command("history"))
async def show_history(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer("Введите номер заявки для просмотра истории:")
    await state.set_state("waiting_history_request")

@router.message(StateFilter("waiting_history_request"))
async def process_history_request(message: Message, state: FSMContext):
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("❌ Некорректный номер.")
        await state.clear()
        return
    
    async for session in get_session():
        from sqlalchemy import select
        result = await session.execute(
            select(RequestHistory).where(RequestHistory.request_id == req_id).order_by(RequestHistory.created_at)
        )
        history = result.scalars().all()
    
    if not history:
        await message.answer("📭 История для этой заявки отсутствует.")
        await state.clear()
        return
    
    text = f"📜 История заявки №{req_id}:\n\n"
    for entry in history:
        emoji = "🟡" if entry.new_status == "new" else "🟠" if entry.new_status == "in_progress" else "🟢" if entry.new_status == "ready" else "🔵" if entry.new_status == "completed" else "⚫"
        text += f"{emoji} {entry.created_at.strftime('%d.%m %H:%M')} — {entry.old_status or '—'} → {entry.new_status}\n"
        if entry.comment:
            text += f"   💬 {entry.comment}\n"
        text += f"   👤 Изменил: {entry.changed_by}\n\n"
    
    await message.answer(text)
    await state.clear()

# Кнопка "Назад" в админ-панель
@router.callback_query(F.data == "admin_back")
async def admin_back(callback: CallbackQuery):
    await callback.message.edit_text(
        "👨‍💼 Панель администратора:",
        reply_markup=get_admin_panel()
    )

@router.callback_query(F.data == "close_current_chat")
async def close_chat(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("✅ Диалог завершён.")
    await callback.answer()