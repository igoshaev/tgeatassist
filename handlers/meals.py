import logging
from datetime import date
from io import BytesIO
from typing import Optional

from aiogram import Router, F, Bot
from aiogram.filters import Command
from aiogram.types import Message

import database
from models import UserProfile, DailyTotals
from services.ai_analysis import analyze_food_photo, analyze_food_text, generate_next_meal_advice, FoodAnalysis

logger = logging.getLogger(__name__)
router = Router()

FOOD_KEYWORDS = frozenset({
    # Русские
    "съел", "съела", "поел", "поела", "завтрак", "обед", "ужин", "перекус",
    "выпил", "выпила", "покушал", "покушала", "скушал", "скушала",
    "завтракал", "завтракала", "обедал", "обедала", "ужинал", "ужинала",
    "пицца", "бургер", "салат", "суп", "каша", "гречка", "рис", "макароны",
    "курица", "мясо", "рыба", "яйца", "творог", "йогурт", "кефир", "молоко",
    "хлеб", "бутерброд", "сэндвич", "блины", "овсянка", "мюсли",
    "яблоко", "банан", "апельсин", "фрукт", "овощ", "ягода",
    "кофе", "чай", "сок", "смузи", "протеин", "ккал", "калории",
    # English
    "ate", "eating", "breakfast", "lunch", "dinner", "snack",
    "pizza", "burger", "salad", "chicken", "rice", "pasta", "soup",
    "protein", "calories", "kcal",
})


def _looks_like_food(text: str) -> bool:
    words = set(text.lower().split())
    return bool(words & FOOD_KEYWORDS)


def _daily_summary(totals: DailyTotals, profile: UserProfile, advice: str = "") -> str:
    pct = min(100, round(totals.kcal / profile.daily_kcal * 100)) if profile.daily_kcal else 0
    remaining_kcal = max(0, profile.daily_kcal - totals.kcal)
    remaining_protein = max(0, profile.daily_protein - totals.protein_g)
    remaining_fat = max(0, profile.daily_fat - totals.fat_g)
    remaining_carbs = max(0, profile.daily_carbs - totals.carbs_g)

    bar_filled = pct // 10
    bar = "█" * bar_filled + "░" * (10 - bar_filled)

    if pct < 40:
        status = "День только начинается — впереди ещё много возможностей!"
    elif pct < 70:
        status = "Хороший прогресс, ты на верном пути."
    elif pct < 95:
        status = "Почти у цели — осталось совсем немного."
    elif pct <= 105:
        status = "Норма выполнена на 100% — отличный день!"
    else:
        over = totals.kcal - profile.daily_kcal
        status = f"Норма немного превышена на {over:.0f} ккал — ничего страшного, завтра скорректируем."

    lines = [
        f"\n<b>📊 Итог дня:</b> {totals.kcal:.0f} / {profile.daily_kcal} ккал [{bar}] {pct}%",
        status,
        f"Ещё можно: <b>{remaining_kcal:.0f}</b> ккал · Б <b>{remaining_protein:.0f}</b>г · "
        f"Ж <b>{remaining_fat:.0f}</b>г · У <b>{remaining_carbs:.0f}</b>г",
    ]
    if advice:
        lines.append(f"\n💡 {advice}")
    return "\n".join(lines)


async def _process_analysis(
    message: Message,
    analysis: Optional[FoodAnalysis],
    user: UserProfile,
    source_label: str,
) -> None:
    if analysis is None:
        await message.reply(
            f"{user.name}, не удалось определить состав блюда. "
            "Попробуйте ещё раз или используйте /meal с текстовым описанием."
        )
        return

    today = date.today()
    await database.log_meal(
        user_id=user.id,
        meal_date=today,
        description=analysis.food_name,
        kcal=analysis.kcal,
        protein_g=analysis.protein_g,
        fat_g=analysis.fat_g,
        carbs_g=analysis.carbs_g,
    )

    totals = await database.get_daily_totals(user.id, today)

    remaining_kcal = max(0.0, user.daily_kcal - totals.kcal)
    remaining_protein = max(0.0, user.daily_protein - totals.protein_g)
    remaining_fat = max(0.0, user.daily_fat - totals.fat_g)
    remaining_carbs = max(0.0, user.daily_carbs - totals.carbs_g)

    advice = await generate_next_meal_advice(remaining_kcal, remaining_protein, remaining_fat, remaining_carbs)

    confidence_icon = {"high": "✅", "medium": "⚠️", "low": "❓"}.get(analysis.confidence, "")

    parts = [
        f"<b>🍽 {analysis.food_name}</b> {confidence_icon}",
        f"<i>{analysis.portion_description}</i>",
    ]
    if analysis.motivational_message:
        parts.append(f"\n{analysis.motivational_message}")
    parts.append(
        f"\nПриём: <b>{analysis.kcal:.0f}</b> ккал · "
        f"Б <b>{analysis.protein_g:.0f}</b>г · "
        f"Ж <b>{analysis.fat_g:.0f}</b>г · "
        f"У <b>{analysis.carbs_g:.0f}</b>г"
    )
    parts.append(_daily_summary(totals, user, advice))
    text = "\n".join(parts)
    await message.reply(text, parse_mode="HTML")


# ── Фото ─────────────────────────────────────────────────────────────────────

@router.message(F.photo)
async def handle_food_photo(message: Message, bot: Bot, user_profile: Optional[UserProfile]) -> None:
    if not user_profile or not user_profile.onboarding_complete:
        return  # silently ignore in groups; in DM user needs /start

    await message.reply("🔍 Анализирую фото...")

    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    buf = BytesIO()
    await bot.download_file(file.file_path, destination=buf)
    image_bytes = buf.getvalue()

    analysis = await analyze_food_photo(image_bytes, caption=message.caption)
    await _process_analysis(message, analysis, user_profile, "photo")


# ── /meal команда ─────────────────────────────────────────────────────────────

@router.message(Command("meal"))
async def handle_meal_command(message: Message, user_profile: Optional[UserProfile]) -> None:
    if not user_profile or not user_profile.onboarding_complete:
        await message.answer("Сначала пройдите настройку: /start")
        return

    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer(
            "Опишите приём пищи после команды. Например:\n"
            "<code>/meal гречка 200г с куриной грудкой</code>",
            parse_mode="HTML",
        )
        return

    description = parts[1].strip()
    await message.reply("🔍 Считаю КБЖУ...")
    analysis = await analyze_food_text(description)
    await _process_analysis(message, analysis, user_profile, "text")


# ── /today — сводка за день ───────────────────────────────────────────────────

@router.message(Command("today"))
async def cmd_today(message: Message, user_profile: Optional[UserProfile]) -> None:
    if not user_profile or not user_profile.onboarding_complete:
        await message.answer("Сначала пройдите настройку: /start")
        return

    today = date.today()
    totals = await database.get_daily_totals(user_profile.id, today)
    meals = await database.get_meals_today(user_profile.id, today)

    if not meals:
        await message.answer(
            f"📋 <b>{user_profile.name}, сегодня {today.strftime('%d.%m.%Y')}</b>\n\n"
            "Приёмов пищи пока нет.\n\n"
            f"Норма: {user_profile.daily_kcal} ккал | "
            f"Б: {user_profile.daily_protein}г | "
            f"Ж: {user_profile.daily_fat}г | "
            f"У: {user_profile.daily_carbs}г",
            parse_mode="HTML",
        )
        return

    lines = [f"📋 <b>{user_profile.name}, сегодня {today.strftime('%d.%m.%Y')}</b>\n"]
    for i, m in enumerate(meals, 1):
        lines.append(
            f"{i}. {m.meal_description} — {m.kcal:.0f} ккал "
            f"(Б{m.protein_g:.0f}/Ж{m.fat_g:.0f}/У{m.carbs_g:.0f})"
        )

    lines.append(
        f"\n<b>Итого:</b> {totals.kcal:.0f} / {user_profile.daily_kcal} ккал | "
        f"Б: {totals.protein_g:.0f}/{user_profile.daily_protein}г | "
        f"Ж: {totals.fat_g:.0f}/{user_profile.daily_fat}г | "
        f"У: {totals.carbs_g:.0f}/{user_profile.daily_carbs}г"
    )

    remaining = max(0, user_profile.daily_kcal - totals.kcal)
    pct = min(100, round(totals.kcal / user_profile.daily_kcal * 100)) if user_profile.daily_kcal else 0
    bar_filled = pct // 10
    bar = "█" * bar_filled + "░" * (10 - bar_filled)
    lines.append(f"\n[{bar}] {pct}% выполнено")
    lines.append(f"Осталось: {remaining:.0f} ккал")

    await message.answer("\n".join(lines), parse_mode="HTML")


# ── Обычный текст (автодетект еды) ───────────────────────────────────────────

@router.message(F.text & ~F.text.startswith("/"))
async def handle_possible_food_text(message: Message, user_profile: Optional[UserProfile]) -> None:
    if not user_profile or not user_profile.onboarding_complete:
        return  # no onboarding prompt on every text in group

    text = message.text or ""
    if not _looks_like_food(text):
        return

    analysis = await analyze_food_text(text)
    await _process_analysis(message, analysis, user_profile, "text_auto")
