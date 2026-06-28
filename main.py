import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

import config
import database
from middleware import UserMiddleware
from handlers import onboarding, weight, meals


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    await database.init_db(config.DATABASE_PATH)
    logging.info("Database initialised at %s", config.DATABASE_PATH)

    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    dp.update.middleware(UserMiddleware())

    # router order matters: onboarding FSM handlers take priority
    dp.include_router(onboarding.router)
    dp.include_router(weight.router)
    dp.include_router(meals.router)

    me = await bot.get_me()
    logging.info("Starting bot @%s", me.username)

    await dp.start_polling(bot, skip_updates=True)


if __name__ == "__main__":
    asyncio.run(main())
