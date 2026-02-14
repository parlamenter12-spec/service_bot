from aiogram.fsm.state import State, StatesGroup

class OrderForm(StatesGroup):
    device_type = State()
    problem_description = State()
    photo = State()
    name = State()
    phone = State()
    confirm = State()

class AdminStates(StatesGroup):
    choosing_request = State()
    changing_status = State()
    assigning_admin = State()

class ChatStates(StatesGroup):
    waiting_for_message = State()          # состояние для сотрудника, когда он пишет сообщение
    waiting_client_reply = State()         # состояние для клиента, когда от него ждут ответа по конкретной заявке