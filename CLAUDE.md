# TgEatAssist — Telegram Nutrition Assistant Bot

## Запуск

```bash
source .venv/bin/activate
python3 main.py
```

## Стек

- **Python 3.12** (arm64, `/Library/Frameworks/Python.framework/Versions/3.12`)
- **aiogram 3.29** — Telegram Bot framework (async, polling)
- **aiosqlite** — асинхронный SQLite
- **openai 1.40.6** + **httpx<0.28.0** — GPT-4o Vision (httpx зафиксирован из-за несовместимости proxies в 0.28+)
- **python-dotenv** — конфигурация через `.env`

## Структура

```
TgEatAssist/
├── main.py                  # точка входа: init DB, middleware, routers, polling
├── config.py                # BOT_TOKEN, OPENAI_API_KEY, DATABASE_PATH из .env
├── models.py                # Gender/UserGoal (str enum) + dataclasses: UserProfile, MealEntry, WeightEntry, DailyTotals
├── database.py              # весь SQLite CRUD; init_db() задаёт глобальный _DB_PATH
├── middleware.py            # UserMiddleware: инжектирует user_profile: Optional[UserProfile] в каждый handler
├── services/
│   ├── nutrition.py         # calculate_full_plan() → Mifflin-St Jeor BMR + активность + макросы
│   └── ai_analysis.py      # analyze_food_photo(bytes) / analyze_food_text(str) → FoodAnalysis dataclass
└── handlers/
    ├── onboarding.py        # /start, /profile + FSM: age→gender→height→weight→goal
    ├── weight.py            # /weight <кг>
    └── meals.py             # /meal, /today, F.photo, автодетект текста по ключевым словам
```

## База данных (SQLite, tgeatassist.db)

```
users        — профиль пользователя, КБЖУ-план, onboarding_complete
weight_log   — история взвешиваний (user_id, weight_kg, date)
meals        — приёмы пищи за день (user_id, date, kcal, protein_g, fat_g, carbs_g)
```

Все date-поля хранятся как ISO-строки (`YYYY-MM-DD`). Пользователь идентифицируется по `telegram_id` (не по `id`). `database.get_or_create_user()` вызывается при первом контакте.

## Ключевые паттерны

**Инжекция профиля.** `UserMiddleware` кладёт `user_profile` в `data` до вызова любого хэндлера. Все хэндлеры принимают `user_profile: Optional[UserProfile]` как параметр — лишних запросов к БД не делают.

**FSM онбординга.** Состояния в `OnboardingStates(StatesGroup)`. В группе `/start` редиректит в ЛС через inline-кнопку. В ЛС — последовательный сбор данных, пол и цель через `InlineKeyboardMarkup` + `callback_query`.

**Анализ еды.** GPT-4o вызывается с `response_format={"type": "json_object"}` — возвращает строго JSON с полями `kcal`, `protein_g`, `fat_g`, `carbs_g`, `next_meal_advice`. Фото скачивается через `bot.download_file()` → `BytesIO` → base64. Ошибки API/JSON перехватываются, возвращается `None`.

**Автодетект в группе.** `handle_possible_food_text` срабатывает только если текст содержит слова из `FOOD_KEYWORDS` (завтрак, съел, chicken и т.д.) — дешёвый фильтр перед вызовом OpenAI.

## Конфигурация (.env)

```
BOT_TOKEN=...
OPENAI_API_KEY=...
DATABASE_PATH=./tgeatassist.db
```

## Настройка BotFather (обязательно для групп)

`/mybots → Bot Settings → Group Privacy → Disable` — иначе бот видит только команды, но не обычные сообщения и фото.

## Команды бота

| Команда | Хэндлер | Описание |
|---|---|---|
| `/start` | onboarding.py | Онбординг или показ профиля |
| `/profile` | onboarding.py | Профиль + КБЖУ-план |
| `/weight 75.5` | weight.py | Записать вес, показать историю |
| `/meal описание` | meals.py | Записать приём пищи текстом |
| `/today` | meals.py | Сводка КБЖУ за сегодня |

## Известные ограничения

- FSM-состояния хранятся в `MemoryStorage` — сбрасываются при перезапуске бота. Пользователь посреди онбординга должен начать заново.
- Дата определяется по серверному времени. Если пользователи в других часовых поясах — нужно добавить `timezone` в `users` и считать `date.today()` с учётом зоны.
- Нет rate-limit на вызовы OpenAI — в активном групповом чате стоит добавить per-user throttling.
