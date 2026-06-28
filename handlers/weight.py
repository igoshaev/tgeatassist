from datetime import date
from typing import Optional

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

import database
from models import UserProfile

router = Router()


@router.message(Command("weight"))
async def cmd_weight(message: Message, user_profile: Optional[UserProfile]) -> None:
    if not user_profile or not user_profile.onboarding_complete:
        await message.answer("Сначала пройдите настройку: /start")
        return

    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        await message.answer(
            "Укажите вес после команды. Например:\n<code>/weight 75.5</code>",
            parse_mode="HTML",
        )
        return

    try:
        new_weight = float(parts[1].replace(",", "."))
        if not (30.0 <= new_weight <= 300.0):
            raise ValueError
    except ValueError:
        await message.answer("Некорректный вес. Введите число от 30 до 300 кг.")
        return

    await database.log_weight(user_profile.id, new_weight, date.today())
    await database.update_user_fields(message.from_user.id, weight_kg=new_weight)

    history = await database.get_weight_history(user_profile.id, limit=5)

    lines = [f"<b>⚖️ {user_profile.name}, вес записан!</b>\n"]
    if len(history) >= 2:
        delta = history[0].weight_kg - history[1].weight_kg
        arrow = "⬆️" if delta > 0 else ("⬇️" if delta < 0 else "➡️")
        lines.append(f"Текущий вес: <b>{new_weight} кг</b> {arrow} {delta:+.1f} кг\n")
    else:
        lines.append(f"Текущий вес: <b>{new_weight} кг</b>\n")

    if len(history) > 1:
        lines.append("<b>История взвешиваний:</b>")
        for entry in history:
            lines.append(f"  {entry.date.strftime('%d.%m.%Y')} — {entry.weight_kg} кг")

    await message.answer("\n".join(lines), parse_mode="HTML")
