from aiogram import BaseMiddleware
from aiogram.types import Message
from typing import Callable, Dict, Any, Awaitable
import time
from cachetools import TTLCache

class AntiFloodMiddleware(BaseMiddleware):
    def __init__(self, limit: int = 3, interval: int = 2):
        self.limit = limit
        self.interval = interval
        self.cache = TTLCache(maxsize=10000, ttl=interval)

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any]
    ) -> Any:
        user_id = event.from_user.id
        current_time = time.time()
        user_msgs = self.cache.get(user_id, [])
        user_msgs = [t for t in user_msgs if current_time - t < self.interval]
        
        if len(user_msgs) >= self.limit:
            await event.answer("⏳ Пожалуйста, не отправляйте сообщения так часто.")
            return
        
        user_msgs.append(current_time)
        self.cache[user_id] = user_msgs
        return await handler(event, data)