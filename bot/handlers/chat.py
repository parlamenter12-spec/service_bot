from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from bot.database import get_session
from bot.models import Request, User
from bot.config import ADMIN_IDS
from sqlalchemy import select
from bot.utils import bot
from bot.keyboards import get_close_chat_keyboard

router = Router()

@router.message()
async def client_reply_handler(message: Message, state: FSMContext):
    """Обрабатывает все сообщения от клиентов (не сотрудников)"""
    user_id = message.from_user.id
    
    # Если это сотрудник (админ или мастер) - игнорируем (они общаются через команды)
    if user_id in ADMIN_IDS:
        return
    async for session in get_session():
        user = await session.get(User, user_id)
        if user and user.role in ['master', 'admin']:
            return
    
    # Ищем активные заявки клиента (статус не completed и не cancelled)
    async for session in get_session():
        result = await session.execute(
            select(Request).where(
                Request.user_id == user_id,
                Request.status.notin_(['completed', 'cancelled'])
            )
        )
        active_requests = result.scalars().all()
    
    if not active_requests:
        await message.answer("У вас нет активных заявок. Если вы хотите создать новую, нажмите /start.")
        return
    
    if len(active_requests) == 1:
        # Одна активная заявка - считаем, что ответ по ней
        req = active_requests[0]
        await forward_reply_to_staff(message, req)
    else:
        # Несколько активных заявок - просим уточнить номер
        req_list = "\n".join([f"• №{req.id} ({req.device_type})" for req in active_requests])
        await message.answer(
            f"У вас несколько активных заявок:\n{req_list}\n"
            "Пожалуйста, укажите номер заявки, к которой относится ваше сообщение:"
        )
        await state.set_state("waiting_client_request_number")
        await state.update_data(client_message=message.text)

@router.message(StateFilter("waiting_client_request_number"))
async def process_client_request_number(message: Message, state: FSMContext):
    try:
        req_id = int(message.text)
    except ValueError:
        await message.answer("❌ Пожалуйста, введите число (номер заявки).")
        return
    
    async for session in get_session():
        req = await session.get(Request, req_id)
        if not req or req.user_id != message.from_user.id:
            await message.answer("❌ Заявка с таким номером не найдена или не принадлежит вам.")
            await state.clear()
            return
        
        data = await state.get_data()
        original_text = data.get('client_message', '')
        await forward_reply_to_staff(message, req, original_text)
    await state.clear()

async def forward_reply_to_staff(message: Message, request: Request, original_text: str = None):
    """Пересылает ответ клиента всем ответственным сотрудникам"""
    text = original_text if original_text else message.text
    # Отправляем админам
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"📩 Ответ от клиента по заявке №{request.id}\n"
                f"Клиент: {request.user_name or 'неизвестен'}\n"
                f"Сообщение: {text}\n\n"
                f"Чтобы ответить, используйте /request {request.id}",
                reply_markup=get_close_chat_keyboard()
            )
        except:
            pass
    
    # Отправляем мастеру, если назначен
    if request.assigned_admin and request.assigned_admin not in ADMIN_IDS:
        try:
            await bot.send_message(
                request.assigned_admin,
                f"📩 Ответ от клиента по заявке №{request.id}\n"
                f"Клиент: {request.user_name or 'неизвестен'}\n"
                f"Сообщение: {text}\n\n"
                f"Чтобы ответить, используйте /mrequest {request.id}",
                reply_markup=get_close_chat_keyboard()
            )
        except:
            pass
    
    await message.answer("✅ Ваше сообщение передано сотрудникам. Ожидайте ответа.")