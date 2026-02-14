from aiogram import Bot
from bot.config import BOT_TOKEN
from bot.models import RequestHistory
from bot.database import get_session
import qrcode
from io import BytesIO
from aiogram.types import BufferedInputFile

# Создаём экземпляр бота для отправки сообщений
bot = Bot(token=BOT_TOKEN)

async def send_status_notification(user_id: int, request_id: int, new_status: str, comment: str = ""):
    """
    Отправляет клиенту уведомление об изменении статуса заявки.
    user_id: Telegram ID клиента
    request_id: номер заявки
    new_status: новый статус (new, in_progress, ready, completed, cancelled)
    comment: комментарий администратора (если есть)
    """
    status_emoji = {
        "new": "🟡",
        "in_progress": "🟠",
        "ready": "🟢",
        "completed": "🔵",
        "cancelled": "⚫"
    }
    emoji = status_emoji.get(new_status, "📌")
    
    # Переводим техническое название статуса в человеко-читаемое
    status_text = {
        "new": "Новая",
        "in_progress": "В работе",
        "ready": "Готово к выдаче",
        "completed": "Выдано",
        "cancelled": "Отменена"
    }.get(new_status, new_status)
    
    text = (f"📦 *Заявка №{request_id}*\n"
            f"Статус изменён на: {emoji} {status_text}\n")
    if comment:
        text += f"💬 *Комментарий:* {comment}"
    
    await bot.send_message(user_id, text, parse_mode="Markdown")

async def log_status_change(request_id: int, changed_by: int, old_status: str, new_status: str, comment: str = ""):
    """Сохраняет запись об изменении статуса в историю."""
    async for session in get_session():
        history = RequestHistory(
            request_id=request_id,
            changed_by=changed_by,
            old_status=old_status,
            new_status=new_status,
            comment=comment
        )
        session.add(history)
        await session.commit()

def generate_qr_code(data: str) -> BufferedInputFile:
    """
    Генерирует QR-код с указанными данными и возвращает объект для отправки как фото.
    """
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    bio = BytesIO()
    img.save(bio, format='PNG')
    bio.seek(0)
    return BufferedInputFile(bio.read(), filename="qr.png")

async def send_message_to_client(user_id: int, request_id: int, text: str, sender_id: int):
    """
    Отправляет сообщение от сотрудника клиенту.
    """
    await bot.send_message(
        user_id,
        f"✉️ *Сообщение по заявке №{request_id}*\n\n{text}\n\n"
        "Вы можете ответить на это сообщение, просто написав его в чат.",
        parse_mode="Markdown"
    )