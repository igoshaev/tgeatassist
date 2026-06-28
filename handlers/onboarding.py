from aiogram import Router, F, Bot
from aiogram.filters import CommandStart, Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from typing import Optional

import database
from models import Gender, UserGoal, UserProfile, GOAL_LABELS, GENDER_LABELS
from services.nutrition import calculate_full_plan

router = Router()


class OnboardingStates(StatesGroup):
    waiting_for_name = State()
    waiting_for_age = State()
    waiting_for_gender = State()
    waiting_for_height = State()
    waiting_for_weight = State()
    waiting_for_goal = State()


def _gender_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👨 Мужской", callback_data="gender:male"),
            InlineKeyboardButton(text="👩 Женский", callback_data="gender:female"),
        ]
    ])


def _goal_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬇️ Похудение", callback_data="goal:weight_loss")],
        [InlineKeyboardButton(text="💪 Набор массы", callback_data="goal:muscle_gain")],
        [InlineKeyboardButton(text="⚖️ Поддержание веса", callback_data="goal:maintenance")],
    ])


def _profile_text(user: UserProfile) -> str:
    gender_label = GENDER_LABELS.get(user.gender, user.gender)
    goal_label = GOAL_LABELS.get(user.goal, user.goal)
    return (
        f"<b>👤 Ваш профиль</b>\n\n"
        f"Имя: {user.name}\n"
        f"Возраст: {user.age} лет\n"
        f"Пол: {gender_label}\n"
        f"Рост: {user.height_cm} см\n"
        f"Вес: {user.weight_kg} кг\n"
        f"Цель: {goal_label}\n\n"
        f"<b>🍽 Дневная норма КБЖУ:</b>\n"
        f"Калории: {user.daily_kcal} ккал\n"
        f"Белки: {user.daily_protein} г\n"
        f"Жиры: {user.daily_fat} г\n"
        f"Углеводы: {user.daily_carbs} г"
    )


# ── /start в группе → редирект в ЛС ────────────────────────────────────────

@router.message(CommandStart(), F.chat.type.in_({"group", "supergroup"}))
async def cmd_start_group(message: Message, bot: Bot) -> None:
    me = await bot.get_me()
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="▶️ Начать в личных сообщениях",
            url=f"https://t.me/{me.username}?start=hi",
        )]
    ])
    await message.reply(
        "Привет! Я помогу отслеживать питание. "
        "Нажми кнопку ниже, чтобы пройти настройку в личных сообщениях 👇",
        reply_markup=keyboard,
    )


# ── /start в ЛС ─────────────────────────────────────────────────────────────

@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start_private(message: Message, state: FSMContext, user_profile: Optional[UserProfile]) -> None:
    if user_profile and user_profile.onboarding_complete:
        await message.answer(_profile_text(user_profile), parse_mode="HTML")
        return

    tg_name = message.from_user.full_name
    await database.get_or_create_user(message.from_user.id, message.chat.id, tg_name)
    await state.clear()
    await message.answer(
        f"Привет! 👋\n\n"
        "Я — ваш персональный ассистент по питанию. "
        "Помогу рассчитать дневную норму КБЖУ и отслеживать приёмы пищи.\n\n"
        "Для начала — <b>как вас называть?</b>",
        parse_mode="HTML",
    )
    await state.set_state(OnboardingStates.waiting_for_name)


# ── /profile ─────────────────────────────────────────────────────────────────

@router.message(Command("profile"))
async def cmd_profile(message: Message, user_profile: Optional[UserProfile]) -> None:
    if not user_profile or not user_profile.onboarding_complete:
        await message.answer("Сначала пройдите настройку: /start")
        return
    await message.answer(_profile_text(user_profile), parse_mode="HTML")


# ── FSM: имя ─────────────────────────────────────────────────────────────────

@router.message(StateFilter(OnboardingStates.waiting_for_name))
async def process_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not name or len(name) > 50:
        await message.answer("Пожалуйста, введите имя (не более 50 символов):")
        return

    await database.update_user_fields(message.from_user.id, name=name)
    await state.update_data(name=name)
    await message.answer(
        f"Приятно познакомиться, <b>{name}</b>! 😊\n\n"
        "<b>Сколько вам лет?</b>",
        parse_mode="HTML",
    )
    await state.set_state(OnboardingStates.waiting_for_age)


# ── FSM: возраст ─────────────────────────────────────────────────────────────

@router.message(StateFilter(OnboardingStates.waiting_for_age))
async def process_age(message: Message, state: FSMContext) -> None:
    try:
        age = int(message.text.strip())
        if not (10 <= age <= 100):
            raise ValueError
    except ValueError:
        await message.answer("Пожалуйста, введите корректный возраст (от 10 до 100 лет):")
        return

    await state.update_data(age=age)
    await message.answer("Отлично! Укажите ваш <b>пол</b>:", parse_mode="HTML", reply_markup=_gender_keyboard())
    await state.set_state(OnboardingStates.waiting_for_gender)


# ── FSM: пол ─────────────────────────────────────────────────────────────────

@router.callback_query(StateFilter(OnboardingStates.waiting_for_gender), F.data.startswith("gender:"))
async def process_gender(callback: CallbackQuery, state: FSMContext) -> None:
    gender_value = callback.data.split(":")[1]
    await state.update_data(gender=gender_value)
    await callback.message.edit_text(
        f"Пол: {GENDER_LABELS[Gender(gender_value)]} ✅\n\n"
        "Теперь введите ваш <b>рост</b> в сантиметрах:",
        parse_mode="HTML",
    )
    await state.set_state(OnboardingStates.waiting_for_height)
    await callback.answer()


# ── FSM: рост ─────────────────────────────────────────────────────────────────

@router.message(StateFilter(OnboardingStates.waiting_for_height))
async def process_height(message: Message, state: FSMContext) -> None:
    try:
        height = int(message.text.strip())
        if not (100 <= height <= 250):
            raise ValueError
    except ValueError:
        await message.answer("Пожалуйста, введите корректный рост в см (от 100 до 250):")
        return

    await state.update_data(height_cm=height)
    await message.answer("Хорошо! Введите ваш текущий <b>вес</b> в кг (например: 75.5):", parse_mode="HTML")
    await state.set_state(OnboardingStates.waiting_for_weight)


# ── FSM: вес ─────────────────────────────────────────────────────────────────

@router.message(StateFilter(OnboardingStates.waiting_for_weight))
async def process_weight(message: Message, state: FSMContext) -> None:
    try:
        weight = float(message.text.strip().replace(",", "."))
        if not (30.0 <= weight <= 300.0):
            raise ValueError
    except ValueError:
        await message.answer("Пожалуйста, введите корректный вес в кг (от 30 до 300):")
        return

    await state.update_data(weight_kg=weight)
    await message.answer(
        "Отлично! Какова ваша <b>цель</b>?",
        parse_mode="HTML",
        reply_markup=_goal_keyboard(),
    )
    await state.set_state(OnboardingStates.waiting_for_goal)


# ── FSM: цель ─────────────────────────────────────────────────────────────────

@router.callback_query(StateFilter(OnboardingStates.waiting_for_goal), F.data.startswith("goal:"))
async def process_goal(callback: CallbackQuery, state: FSMContext) -> None:
    goal_value = callback.data.split(":")[1]
    data = await state.get_data()
    await state.clear()

    gender = Gender(data["gender"])
    goal = UserGoal(goal_value)
    weight_kg = data["weight_kg"]
    height_cm = data["height_cm"]
    age = data["age"]

    kcal, protein_g, fat_g, carbs_g = calculate_full_plan(gender, weight_kg, height_cm, age, goal)

    telegram_id = callback.from_user.id
    await database.update_user_fields(
        telegram_id,
        age=age,
        gender=gender.value,
        weight_kg=weight_kg,
        height_cm=height_cm,
        goal=goal.value,
        daily_kcal=kcal,
        daily_protein=protein_g,
        daily_fat=fat_g,
        daily_carbs=carbs_g,
    )
    await database.mark_onboarding_complete(telegram_id)

    user = await database.get_user(telegram_id)
    display_name = user.name if user else data.get("name", "")

    # log initial weight
    if user:
        from datetime import date
        await database.log_weight(user.id, weight_kg, date.today())

    goal_label = GOAL_LABELS[goal]
    await callback.message.edit_text(
        f"🎉 <b>{display_name}, настройка завершена!</b>\n\n"
        f"Цель: {goal_label} ✅\n\n"
        f"<b>Ваша дневная норма КБЖУ:</b>\n"
        f"🔥 Калории: <b>{kcal}</b> ккал\n"
        f"🥩 Белки: <b>{protein_g}</b> г\n"
        f"🥑 Жиры: <b>{fat_g}</b> г\n"
        f"🍚 Углеводы: <b>{carbs_g}</b> г\n\n"
        "Отправляйте мне фото еды или описывайте приёмы пищи — "
        "я буду считать калории в реальном времени!\n\n"
        "Команды:\n"
        "/today — сводка за сегодня\n"
        "/weight 75.5 — записать вес\n"
        "/meal описание — записать приём пищи\n"
        "/profile — ваш профиль",
        parse_mode="HTML",
    )
    await callback.answer()
