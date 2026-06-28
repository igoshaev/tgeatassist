import json
import base64
import logging
from dataclasses import dataclass
from openai import AsyncOpenAI, APIError
import config

logger = logging.getLogger(__name__)

client = AsyncOpenAI(api_key=config.OPENAI_API_KEY)

SYSTEM_PROMPT = """
Ты дружелюбный нутрициолог-ИИ с поддерживающим тоном. При анализе еды (фото или текстовое описание) отвечай ТОЛЬКО JSON-объектом в точно таком формате:
{
  "food_name": "название блюда",
  "portion_description": "описание порции, например: 1 тарелка ~300г",
  "kcal": число,
  "protein_g": число,
  "fat_g": число,
  "carbs_g": число,
  "motivational_message": "тёплая похвала или поддержка на русском — 1 предложение, конкретная и искренняя (не шаблонная), связана с самим блюдом или выбором пользователя",
  "confidence": "high или medium или low"
}
Не включай никакого другого текста. Указывай реалистичные значения для стандартных порций.
Если на фото этикетка — используй данные с неё. Если готовое блюдо — оцени вес и состав визуально.
""".strip()


@dataclass
class FoodAnalysis:
    food_name: str
    portion_description: str
    kcal: float
    protein_g: float
    fat_g: float
    carbs_g: float
    motivational_message: str
    confidence: str


def _parse_response(content: str) -> FoodAnalysis:
    data = json.loads(content)
    return FoodAnalysis(
        food_name=data.get("food_name", "Неизвестное блюдо"),
        portion_description=data.get("portion_description", ""),
        kcal=float(data.get("kcal", 0)),
        protein_g=float(data.get("protein_g", 0)),
        fat_g=float(data.get("fat_g", 0)),
        carbs_g=float(data.get("carbs_g", 0)),
        motivational_message=data.get("motivational_message", ""),
        confidence=data.get("confidence", "low"),
    )


async def analyze_food_photo(image_bytes: bytes, caption: str | None = None) -> FoodAnalysis | None:
    try:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        user_text = (
            f"Проанализируй еду на фото. Пользователь уточняет: «{caption}»"
            if caption
            else "Проанализируй еду на фото и верни JSON."
        )
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{b64}",
                                "detail": "low",
                            },
                        },
                    ],
                },
            ],
            max_tokens=400,
            response_format={"type": "json_object"},
        )
        return _parse_response(response.choices[0].message.content)
    except (APIError, json.JSONDecodeError, KeyError) as e:
        logger.error("analyze_food_photo error: %s", e)
        return None


async def generate_next_meal_advice(
    remaining_kcal: float,
    remaining_protein_g: float,
    remaining_fat_g: float,
    remaining_carbs_g: float,
) -> str:
    prompt = (
        f"До конца дня осталось добрать: {remaining_kcal:.0f} ккал, "
        f"белки {remaining_protein_g:.0f}г, жиры {remaining_fat_g:.0f}г, углеводы {remaining_carbs_g:.0f}г. "
        "Дай короткий практичный совет (1-2 предложения) на русском — что лучше съесть в следующий приём пищи, "
        "чтобы закрыть эти показатели. Не повторяй цифры из условия, говори конкретными продуктами."
    )
    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=120,
        )
        return response.choices[0].message.content.strip()
    except APIError as e:
        logger.error("generate_next_meal_advice error: %s", e)
        return ""


async def analyze_food_text(description: str) -> FoodAnalysis | None:
    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Проанализируй эту еду: {description}"},
            ],
            max_tokens=400,
            response_format={"type": "json_object"},
        )
        return _parse_response(response.choices[0].message.content)
    except (APIError, json.JSONDecodeError, KeyError) as e:
        logger.error("analyze_food_text error: %s", e)
        return None
