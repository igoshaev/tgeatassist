import aiosqlite
from datetime import date, datetime
from typing import Optional
from models import UserProfile, WeightEntry, MealEntry, DailyTotals, Gender, UserGoal

_DB_PATH: str = ""

DDL = """
CREATE TABLE IF NOT EXISTS users (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id         INTEGER UNIQUE NOT NULL,
    chat_id             INTEGER NOT NULL,
    name                TEXT NOT NULL,
    age                 INTEGER NOT NULL DEFAULT 0,
    gender              TEXT NOT NULL DEFAULT '' CHECK(gender IN ('', 'male', 'female')),
    weight_kg           REAL NOT NULL DEFAULT 0,
    height_cm           INTEGER NOT NULL DEFAULT 170,
    goal                TEXT NOT NULL DEFAULT '' CHECK(goal IN ('', 'weight_loss', 'muscle_gain', 'maintenance')),
    daily_kcal          INTEGER NOT NULL DEFAULT 0,
    daily_protein       INTEGER NOT NULL DEFAULT 0,
    daily_fat           INTEGER NOT NULL DEFAULT 0,
    daily_carbs         INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    onboarding_complete INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS weight_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    weight_kg   REAL NOT NULL,
    date        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meals (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    date             TEXT NOT NULL,
    meal_description TEXT NOT NULL,
    kcal             REAL NOT NULL,
    protein_g        REAL NOT NULL,
    fat_g            REAL NOT NULL,
    carbs_g          REAL NOT NULL,
    logged_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_meals_user_date ON meals(user_id, date);
CREATE INDEX IF NOT EXISTS idx_weight_user_date ON weight_log(user_id, date);
"""


async def init_db(db_path: str) -> None:
    global _DB_PATH
    _DB_PATH = db_path
    async with aiosqlite.connect(db_path) as conn:
        await conn.executescript(DDL)
        await conn.commit()


def _conn() -> aiosqlite.connect:
    return aiosqlite.connect(_DB_PATH)


def _row_to_profile(row: aiosqlite.Row) -> UserProfile:
    return UserProfile(
        id=row["id"],
        telegram_id=row["telegram_id"],
        chat_id=row["chat_id"],
        name=row["name"],
        age=row["age"],
        gender=Gender(row["gender"]) if row["gender"] else Gender.MALE,
        weight_kg=row["weight_kg"],
        height_cm=row["height_cm"],
        goal=UserGoal(row["goal"]) if row["goal"] else UserGoal.MAINTENANCE,
        daily_kcal=row["daily_kcal"],
        daily_protein=row["daily_protein"],
        daily_fat=row["daily_fat"],
        daily_carbs=row["daily_carbs"],
        onboarding_complete=bool(row["onboarding_complete"]),
        created_at=datetime.fromisoformat(row["created_at"]),
    )


async def get_user(telegram_id: int) -> Optional[UserProfile]:
    async with _conn() as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            "SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)
        ) as cur:
            row = await cur.fetchone()
            return _row_to_profile(row) if row else None


async def get_or_create_user(telegram_id: int, chat_id: int, name: str) -> UserProfile:
    user = await get_user(telegram_id)
    if user:
        return user
    async with _conn() as conn:
        await conn.execute(
            "INSERT OR IGNORE INTO users (telegram_id, chat_id, name) VALUES (?, ?, ?)",
            (telegram_id, chat_id, name),
        )
        await conn.commit()
    return await get_user(telegram_id)


async def update_user_fields(telegram_id: int, **fields) -> None:
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [telegram_id]
    async with _conn() as conn:
        await conn.execute(
            f"UPDATE users SET {set_clause} WHERE telegram_id = ?", values
        )
        await conn.commit()


async def mark_onboarding_complete(telegram_id: int) -> None:
    await update_user_fields(telegram_id, onboarding_complete=1)


async def log_weight(user_id: int, weight_kg: float, log_date: date) -> None:
    async with _conn() as conn:
        await conn.execute(
            "INSERT INTO weight_log (user_id, weight_kg, date) VALUES (?, ?, ?)",
            (user_id, weight_kg, log_date.isoformat()),
        )
        await conn.commit()


async def get_weight_history(user_id: int, limit: int = 5) -> list[WeightEntry]:
    async with _conn() as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            "SELECT * FROM weight_log WHERE user_id = ? ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, limit),
        ) as cur:
            rows = await cur.fetchall()
    return [
        WeightEntry(
            id=r["id"],
            user_id=r["user_id"],
            weight_kg=r["weight_kg"],
            date=date.fromisoformat(r["date"]),
        )
        for r in rows
    ]


async def log_meal(
    user_id: int,
    meal_date: date,
    description: str,
    kcal: float,
    protein_g: float,
    fat_g: float,
    carbs_g: float,
) -> None:
    async with _conn() as conn:
        await conn.execute(
            """INSERT INTO meals (user_id, date, meal_description, kcal, protein_g, fat_g, carbs_g)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, meal_date.isoformat(), description, kcal, protein_g, fat_g, carbs_g),
        )
        await conn.commit()


async def get_daily_totals(user_id: int, meal_date: date) -> DailyTotals:
    async with _conn() as conn:
        async with conn.execute(
            """SELECT COALESCE(SUM(kcal),0) as kcal,
                      COALESCE(SUM(protein_g),0) as protein_g,
                      COALESCE(SUM(fat_g),0) as fat_g,
                      COALESCE(SUM(carbs_g),0) as carbs_g
               FROM meals WHERE user_id = ? AND date = ?""",
            (user_id, meal_date.isoformat()),
        ) as cur:
            row = await cur.fetchone()
    return DailyTotals(
        kcal=row[0],
        protein_g=row[1],
        fat_g=row[2],
        carbs_g=row[3],
    )


async def get_meals_today(user_id: int, meal_date: date) -> list[MealEntry]:
    async with _conn() as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(
            "SELECT * FROM meals WHERE user_id = ? AND date = ? ORDER BY logged_at",
            (user_id, meal_date.isoformat()),
        ) as cur:
            rows = await cur.fetchall()
    return [
        MealEntry(
            id=r["id"],
            user_id=r["user_id"],
            date=date.fromisoformat(r["date"]),
            meal_description=r["meal_description"],
            kcal=r["kcal"],
            protein_g=r["protein_g"],
            fat_g=r["fat_g"],
            carbs_g=r["carbs_g"],
            logged_at=datetime.fromisoformat(r["logged_at"]),
        )
        for r in rows
    ]
