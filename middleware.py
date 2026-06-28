from typing import Callable, Awaitable, Any
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
import database


class UserMiddleware(BaseMiddleware):
    """Injects current UserProfile into handler data when available."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user and not user.is_bot:
            profile = await database.get_user(user.id)
            data["user_profile"] = profile
        else:
            data["user_profile"] = None
        return await handler(event, data)
