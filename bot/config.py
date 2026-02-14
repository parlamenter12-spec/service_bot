import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")

# Более надёжный способ загрузки списка админов
admin_ids_str = os.getenv("ADMIN_IDS", "")
ADMIN_IDS = []
if admin_ids_str:
    for part in admin_ids_str.split(","):
        part = part.strip()  # удаляем лишние пробелы
        if part.isdigit():   # проверяем, что это число
            ADMIN_IDS.append(int(part))

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///data/db.sqlite3")

# Для отладки (можно удалить позже)
print(f"✅ Загружены ADMIN_IDS: {ADMIN_IDS}")