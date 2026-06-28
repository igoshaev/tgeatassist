from enum import Enum
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional


class Gender(str, Enum):
    MALE = "male"
    FEMALE = "female"


class UserGoal(str, Enum):
    WEIGHT_LOSS = "weight_loss"
    MUSCLE_GAIN = "muscle_gain"
    MAINTENANCE = "maintenance"


GOAL_LABELS = {
    UserGoal.WEIGHT_LOSS: "Похудение",
    UserGoal.MUSCLE_GAIN: "Набор массы",
    UserGoal.MAINTENANCE: "Поддержание веса",
}

GENDER_LABELS = {
    Gender.MALE: "Мужской",
    Gender.FEMALE: "Женский",
}


@dataclass
class UserProfile:
    id: int
    telegram_id: int
    chat_id: int
    name: str
    age: int
    gender: Gender
    weight_kg: float
    height_cm: int
    goal: UserGoal
    daily_kcal: int
    daily_protein: int
    daily_fat: int
    daily_carbs: int
    onboarding_complete: bool
    created_at: datetime


@dataclass
class WeightEntry:
    id: int
    user_id: int
    weight_kg: float
    date: date


@dataclass
class MealEntry:
    id: int
    user_id: int
    date: date
    meal_description: str
    kcal: float
    protein_g: float
    fat_g: float
    carbs_g: float
    logged_at: datetime


@dataclass
class DailyTotals:
    kcal: float
    protein_g: float
    fat_g: float
    carbs_g: float
