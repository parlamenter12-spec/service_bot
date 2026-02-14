from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import ReplyKeyboardBuilder, InlineKeyboardBuilder
from bot.config import ADMIN_IDS

def get_main_menu():
    builder = ReplyKeyboardBuilder()
    builder.add(KeyboardButton(text="📝 Новая заявка"))
    builder.add(KeyboardButton(text="🔍 Статус заявки"))
    builder.add(KeyboardButton(text="ℹ️ О нас"))
    builder.add(KeyboardButton(text="📞 Контакты"))
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True)

def get_device_type_keyboard():
    devices = ["💻 Ноутбук", "📱 Смартфон", "🖨 Принтер", "🖥 Компьютер", "🎧 Наушники", "🕹 Консоль", "Другое"]
    builder = ReplyKeyboardBuilder()
    for device in devices:
        builder.add(KeyboardButton(text=device))
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True)

def get_cancel_keyboard():
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(text="❌ Отменить", callback_data="cancel"))
    return builder.as_markup()

def get_admin_panel():
    builder = InlineKeyboardBuilder()
    builder.add(InlineKeyboardButton(text="📋 Все заявки", callback_data="admin_all"))
    builder.add(InlineKeyboardButton(text="🆕 Новые", callback_data="admin_new"))
    builder.add(InlineKeyboardButton(text="✏️ Изменить статус", callback_data="admin_change_status"))
    builder.add(InlineKeyboardButton(text="👥 Мастера", callback_data="admin_masters"))
    builder.add(InlineKeyboardButton(text="📥 Экспорт Excel", callback_data="admin_export"))  # новая строка
    builder.adjust(1)
    return builder.as_markup()

def get_admins_keyboard():
    builder = InlineKeyboardBuilder()
    for admin_id in ADMIN_IDS:
        builder.button(text=f"👤 Админ {admin_id}", callback_data=f"assign_{admin_id}")
    builder.button(text="❌ Без исполнителя", callback_data="assign_none")
    builder.adjust(1)
    return builder.as_markup()

def get_status_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🟡 Новая", callback_data="setstatus_new")
    builder.button(text="🟠 В работе", callback_data="setstatus_in_progress")
    builder.button(text="🟢 Готово", callback_data="setstatus_ready")
    builder.button(text="🔵 Выдано", callback_data="setstatus_completed")
    builder.button(text="⚫ Отменена", callback_data="setstatus_cancelled")
    builder.adjust(2)
    return builder.as_markup()

def get_feedback_keyboard(request_id: int):
    """Клавиатура с 5 звёздами для оценки."""
    builder = InlineKeyboardBuilder()
    for i in range(1, 6):
        builder.button(text=f"{'⭐' * i}", callback_data=f"rate_{request_id}_{i}")
    builder.button(text="⏩ Пропустить", callback_data=f"rate_{request_id}_skip")
    builder.adjust(5, 1)
    return builder.as_markup()
    
def get_admins_keyboard():
    """Инлайн-клавиатура со списком администраторов."""
    from bot.config import ADMIN_IDS
    builder = InlineKeyboardBuilder()
    for admin_id in ADMIN_IDS:
        # Здесь можно было бы получить username, но для простоты показываем ID
        builder.button(text=f"👤 Админ {admin_id}", callback_data=f"assign_{admin_id}")
    builder.button(text="❌ Без исполнителя", callback_data="assign_none")
    builder.adjust(1)
    return builder.as_markup()
    
def get_masters_management_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить мастера", callback_data="master_add")
    builder.button(text="📋 Список мастеров", callback_data="master_list")
    builder.button(text="❌ Удалить мастера", callback_data="master_remove")
    builder.button(text="◀️ Назад", callback_data="admin_back")
    builder.adjust(1)
    return builder.as_markup()

def get_master_menu():
    builder = ReplyKeyboardBuilder()
    builder.add(KeyboardButton(text="📋 Мои заявки"))
    builder.add(KeyboardButton(text="✏️ Изменить статус"))
    builder.add(KeyboardButton(text="🔍 История заявки"))
    builder.add(KeyboardButton(text="◀️ Выход"))
    builder.adjust(2)
    return builder.as_markup(resize_keyboard=True)

def get_request_actions_keyboard(request_id: int):
    """Клавиатура для действий с конкретной заявкой (в админке/для мастера)"""
    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Написать клиенту", callback_data=f"chat_to_client_{request_id}")
    builder.button(text="◀️ Назад", callback_data="admin_back")
    builder.adjust(1)
    return builder.as_markup()

def get_client_reply_keyboard(request_id: int):
    """Клавиатура для клиента, когда он отвечает на сообщение сотрудника"""
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Написать ответ", callback_data=f"reply_to_request_{request_id}")
    builder.button(text="❌ Закрыть чат", callback_data=f"close_chat_{request_id}")
    builder.adjust(1)
    return builder.as_markup()

def get_close_chat_keyboard():
    """Кнопка для завершения диалога сотрудником"""
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Завершить диалог", callback_data="close_current_chat")
    return builder.as_markup()