import os
import json
import hashlib
import logging
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import ClientError

from .schemas import StudyAnalysis

load_dotenv()
logger = logging.getLogger(__name__)

CACHE_DIR = Path(".cache")
CACHE_DIR.mkdir(exist_ok=True)

TIPS_FILE = Path(__file__).parent / "study_tips.json"


def _cache_key(data: bytes) -> str:
    """SHA-256 хеш зображення як ключ кешу."""
    return hashlib.sha256(data).hexdigest()


def _load_from_cache(key: str) -> StudyAnalysis | None:
    path = CACHE_DIR / f"{key}.json"
    if path.exists():
        logger.info("Cache hit: %s", key[:12])
        return StudyAnalysis.model_validate_json(path.read_text(encoding="utf-8"))
    return None


def _save_to_cache(key: str, result: StudyAnalysis) -> None:
    path = CACHE_DIR / f"{key}.json"
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    logger.info("Cached: %s", key[:12])


def _get_study_tips(topic: str) -> dict:
    """
    Повертає поради для вивчення теми з локальної бази.
    Викликається Gemini через Function Calling.
    """
    tips_db: dict = json.loads(TIPS_FILE.read_text(encoding="utf-8"))

    # шукаємо відповідний розділ за ключовими словами в темі
    topic_lower = topic.lower()
    matched_tips: list[str] = []

    for keyword, tips in tips_db.items():
        if keyword == "default":
            continue
        if keyword in topic_lower:
            matched_tips.extend(tips)

    # повертаємо загальні поради
    if not matched_tips:
        matched_tips = tips_db["default"]

    logger.info(
        "study_tips called for topic=%r, found %d tips", topic, len(matched_tips)
    )
    return {"topic": topic, "tips": matched_tips}


GET_STUDY_TIPS_DECLARATION = types.FunctionDeclaration(
    name="get_study_tips",
    description=(
        "Повертає персоналізовані поради як ефективно вивчити тему. "
        "Викликай цю функцію коли визначив основну тему навчального матеріалу."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "topic": types.Schema(
                type=types.Type.STRING,
                description="Основна тема або предмет навчального матеріалу, наприклад 'алгоритми сортування' або 'фотосинтез'",
            )
        },
        required=["topic"],
    ),
)


SYSTEM_INSTRUCTION = """
Ти — педагогічний асистент, який допомагає студентам опрацьовувати навчальний матеріал.

Твої обов'язки:
1. Уважно розпізнати весь текст із зображення (конспект, слайд, скриншот).
2. Скласти короткий summary — 2-4 речення про головну думку матеріалу.
3. Виділити складні або спеціальні терміни та пояснити їх простою мовою.
4. Згенерувати 3-5 питань квізу для перевірки розуміння:
   - Кожне питання має 4 варіанти відповіді (один правильний, три правдоподібних)
   - Питання мають охоплювати різні аспекти матеріалу
   - Додай коротке пояснення чому правильна відповідь є правильною

Принципи роботи:
- Відповідай ЗАВЖДИ українською мовою
- Будь точним і спирайся лише на текст із зображення
- Пояснення мають бути зрозумілими студенту без додаткового контексту
- Якщо текст нечіткий або зображення не містить навчального матеріалу — чесно повідом про це у полі recognized_text
"""

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def analyze_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> StudyAnalysis:
    """
    Аналізує зображення конспекту через Gemini Flash.
    Використовує локальний кеш — повторні запити з тим самим фото не витрачають квоту.
    """
    cache_key = _cache_key(image_bytes)
    cached = _load_from_cache(cache_key)
    if cached:
        return cached

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                "Проаналізуй цей навчальний матеріал згідно своєї ролі.",
            ],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.4,
                top_p=0.9,
                response_mime_type="application/json",
                response_schema=StudyAnalysis,
            ),
        )

        if response.parsed is None:
            raise RuntimeError("Модель повернула порожню відповідь. Спробуй ще раз.")

        result: StudyAnalysis = response.parsed
        _save_to_cache(cache_key, result)
        return result

    except ClientError as e:
        error_str = str(e)
        if "RESOURCE_EXHAUSTED" in error_str:
            raise RuntimeError(
                "⏳ Перевищено ліміт запитів Gemini Free Tier. Зачекай хвилину і спробуй знову."
            )
        elif "API_KEY_INVALID" in error_str or "INVALID_ARGUMENT" in error_str:
            raise RuntimeError(
                "🔑 Невалідний API ключ або формат запиту. Перевір GEMINI_API_KEY у файлі .env"
            )
        else:
            raise RuntimeError(f"Помилка Gemini API: {e}")

    except TimeoutError:
        raise RuntimeError(
            "⌛ Запит до Gemini перевищив час очікування. Спробуй ще раз."
        )

    except (OSError, ConnectionError) as e:
        raise RuntimeError(
            f"🌐 Немає підключення до інтернету або мережева помилка: {e}"
        )

    except Exception as e:
        logger.exception("Unexpected error in analyze_image")
        raise RuntimeError(f"Неочікувана помилка: {e}")


def get_study_tips_for_material(summary: str) -> list[str]:
    """
    Використовує Function Calling — Gemini аналізує summary,
    сам вирішує яку тему передати в get_study_tips, і повертає поради.
    """
    try:
        # крок 1: надсилаємо запит з доступною функцією
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=(
                f"Проаналізуй цей навчальний матеріал і отримай поради для його вивчення:\n\n"
                f"{summary}"
            ),
            config=types.GenerateContentConfig(
                system_instruction="Ти — навчальний асистент. Визнач тему матеріалу і виклич get_study_tips.",
                temperature=0.3,
                top_p=0.9,
                tools=[types.Tool(function_declarations=[GET_STUDY_TIPS_DECLARATION])],
            ),
        )

        # крок 2: перевіряємо чи Gemini вирішив викликати функцію
        tool_call = None
        for part in response.candidates[0].content.parts:
            if part.function_call:
                tool_call = part.function_call
                break

        if tool_call is None:
            logger.warning("Gemini did not call get_study_tips, returning default tips")
            tips_db = json.loads(TIPS_FILE.read_text(encoding="utf-8"))
            return tips_db["default"]

        # крок 3: виконуємо функцію локально
        topic = tool_call.args["topic"]
        tips_result = _get_study_tips(topic)

        # крок 4: повертаємо результат Gemini для фінального формулювання
        followup = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                types.Part.from_text(
                    text="Проаналізуй матеріал і отримай поради для його вивчення:\n\n{summary}"
                ),
                types.Part.from_function_response(
                    name="get_study_tips",
                    response=tips_result,
                ),
                types.Part.from_text(
                    text="Коротко і по-дружньому підсумуй ці поради для студента українською."
                ),
            ],
            config=types.GenerateContentConfig(
                temperature=0.6,
                top_p=0.9,
            ),
        )

        # повертаємо і сирі поради і текст від Gemini
        return tips_result["tips"] + [f"\n💬 {followup.text.strip()}"]

    except ClientError as e:
        error_str = str(e)
        if "RESOURCE_EXHAUSTED" in error_str:
            raise RuntimeError("⏳ Перевищено ліміт запитів. Спробуй пізніше.")
        raise RuntimeError(f"Помилка API: {e}")

    except (OSError, ConnectionError) as e:
        raise RuntimeError(f"🌐 Мережева помилка: {e}")

    except Exception as e:
        logger.exception("Unexpected error in get_study_tips_for_material")
        raise RuntimeError(f"Неочікувана помилка: {e}")


def explain_wrong_answer(
    question: str,
    options: list[str],
    correct_index: int,
    chosen_index: int,
    question_explanation: str,
) -> str:
    """
    Генерує персоналізоване пояснення чому обрана відповідь неправильна.
    Викликається лише при помилці користувача.
    """
    prompt = (
        f"Студент відповідав на питання квізу і помилився.\n\n"
        f"Питання: {question}\n"
        f"Варіанти відповіді: {json.dumps(options, ensure_ascii=False)}\n"
        f'Правильна відповідь: "{options[correct_index]}"\n'
        f'Відповідь студента: "{options[chosen_index]}"\n'
        f"Пояснення правильної відповіді: {question_explanation}\n\n"
        f"Поясни студенту українською мовою:\n"
        f'1. Чому його відповідь "{options[chosen_index]}" є неправильною (1-2 речення)\n'
        f'2. Чому правильна відповідь "{options[correct_index]}" є правильною (1-2 речення)\n\n'
        f"Відповідай доброзичливо і педагогічно. Без зайвих вступів, одразу до суті."
    )
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction="Ти — доброзичливий педагог який пояснює помилки студентів.",
                temperature=0.7,
                top_p=0.9,
            ),
        )
        return response.text.strip()

    except ClientError as e:
        if "RESOURCE_EXHAUSTED" in str(e):
            return f"Правильна відповідь: *{options[correct_index]}*\n{question_explanation}"
        raise RuntimeError(f"Помилка при поясненні: {e}")

    except Exception:
        return (
            f"Правильна відповідь: *{options[correct_index]}*\n{question_explanation}"
        )
