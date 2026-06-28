from models import Gender, UserGoal, UserProfile

GOAL_ACTIVITY = {
    UserGoal.WEIGHT_LOSS: 1.375,
    UserGoal.MUSCLE_GAIN: 1.55,
    UserGoal.MAINTENANCE: 1.375,
}

GOAL_ADJUSTMENT = {
    UserGoal.WEIGHT_LOSS: -500,
    UserGoal.MUSCLE_GAIN: +300,
    UserGoal.MAINTENANCE: 0,
}


def calculate_bmr(gender: Gender, weight_kg: float, height_cm: int, age: int) -> float:
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if gender == Gender.MALE else base - 161


def calculate_daily_kcal(bmr: float, goal: UserGoal) -> int:
    return round(bmr * GOAL_ACTIVITY[goal] + GOAL_ADJUSTMENT[goal])


def calculate_macros(daily_kcal: int) -> tuple[int, int, int]:
    """Returns (protein_g, fat_g, carbs_g)."""
    protein_g = round(daily_kcal * 0.30 / 4)
    fat_g = round(daily_kcal * 0.25 / 9)
    carbs_g = round(daily_kcal * 0.45 / 4)
    return protein_g, fat_g, carbs_g


def calculate_full_plan(
    gender: Gender,
    weight_kg: float,
    height_cm: int,
    age: int,
    goal: UserGoal,
) -> tuple[int, int, int, int]:
    """Returns (daily_kcal, protein_g, fat_g, carbs_g)."""
    bmr = calculate_bmr(gender, weight_kg, height_cm, age)
    kcal = calculate_daily_kcal(bmr, goal)
    protein_g, fat_g, carbs_g = calculate_macros(kcal)
    return kcal, protein_g, fat_g, carbs_g
