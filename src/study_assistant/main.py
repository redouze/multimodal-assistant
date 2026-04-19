import os
import json
import logging
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .core import analyze_image, explain_wrong_answer, get_study_tips_for_material
from .schemas import Mode, StudyAnalysis

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=os.getenv("TELEGRAM_BOT_TOKEN"))
dp = Dispatcher(storage=MemoryStorage())

HISTORY_FILE = Path("history.json")
MAX_HISTORY = 10


def load_history() -> list[dict]:
    if HISTORY_FILE.exists():
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    return []


def save_to_history(result: StudyAnalysis) -> None:
    history = load_history()
    entry = {
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "summary": result.summary,
        "terms_count": len(result.terms),
        "quiz_count": len(result.quiz),
        "analysis": result.model_dump(),
    }
    history.insert(0, entry)
    history = history[:MAX_HISTORY]
    HISTORY_FILE.write_text(
        json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8"
    )


class QuizStates(StatesGroup):
    waiting_for_mode = State()
    in_quiz = State()


def mode_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Підсумок + Квіз", callback_data="mode:summary_quiz")
    builder.button(text="📖 Лише підсумок", callback_data="mode:summary")
    builder.button(text="🧠 Лише квіз", callback_data="mode:quiz")
    builder.adjust(1)
    return builder.as_markup()


def history_keyboard(history: list[dict]):
    builder = InlineKeyboardBuilder()
    for i, entry in enumerate(history):
        builder.button(
            text=f"📄 {entry['date']} — {entry['summary'][:40]}...",
            callback_data=f"history:{i}",
        )
    builder.adjust(1)
    return builder.as_markup()


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "👋 Привіт! Я — твій навчальний асистент.\n\n"
        "📸 Надішли фото конспекту або скриншот тексту — "
        "я розпізнаю матеріал і допоможу його опрацювати.\n\n"
        "Введи /help щоб дізнатись більше."
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "📚 *Як користуватись ботом:*\n\n"
        "1\. Надішли фото конспекту або скриншот\n"
        "2\. Обери режим аналізу:\n\n"
        "   📝 *Підсумок \\+ Квіз* — короткий зміст, терміни та інтерактивний квіз\n"
        "   📖 *Лише підсумок* — короткий зміст і пояснення термінів\n"
        "   🧠 *Лише квіз* — одразу питання без підказок\n\n"
        "*Команди:*\n"
        "/start — початок роботи\n"
        "/help — ця довідка\n"
        "/history — переглянути останні аналізи\n"
        "/cancel — скасувати поточний квіз",
        parse_mode="MarkdownV2",
    )


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    current = await state.get_state()
    if current is None:
        await message.answer("Немає активного квізу для скасування.")
        return
    await state.clear()
    await message.answer("❌ Квіз скасовано. Надішли нове фото коли будеш готовий!")


@dp.message(Command("history"))
async def cmd_history(message: Message):
    history = load_history()
    if not history:
        await message.answer("📭 Історія порожня. Надішли фото конспекту щоб почати!")
        return
    await message.answer(
        "🗂 *Останні аналізи:*\nОбери щоб переглянути або почати квіз:",
        reply_markup=history_keyboard(history),
        parse_mode="Markdown",
    )


@dp.callback_query(F.data.startswith("history:"))
async def handle_history_selection(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.split(":")[1])
    history = load_history()

    if idx >= len(history):
        await callback.answer("❌ Запис не знайдено.")
        return

    entry = history[idx]
    result = StudyAnalysis(**entry["analysis"])

    await callback.message.delete()
    await state.update_data(analysis=result.model_dump())
    await state.set_state(QuizStates.waiting_for_mode)

    await callback.message.answer(
        f"📄 *{entry['date']}*\n\n_{result.summary}_\n\nОбери режим:",
        reply_markup=mode_keyboard(),
        parse_mode="Markdown",
    )
    await callback.answer()


@dp.message(F.photo)
async def handle_photo(message: Message, state: FSMContext):
    processing_msg = await message.answer("⏳ Аналізую зображення...")

    try:
        photo = message.photo[-1]
        file = await bot.get_file(photo.file_id)
        image_bytes = await bot.download_file(file.file_path)
        result: StudyAnalysis = analyze_image(image_bytes.read())

        save_to_history(result)

        await state.set_state(QuizStates.waiting_for_mode)
        await state.update_data(analysis=result.model_dump())

        await processing_msg.delete()
        await message.answer("✅ Готово! Обери режим:", reply_markup=mode_keyboard())

    except RuntimeError as e:
        await processing_msg.delete()
        await message.answer(f"❌ {e}")


@dp.callback_query(F.data.startswith("mode:"), QuizStates.waiting_for_mode)
async def handle_mode_selection(callback: CallbackQuery, state: FSMContext):
    mode = callback.data.split(":")[1]
    data = await state.get_data()
    result = StudyAnalysis(**data["analysis"])

    await callback.message.delete()

    if mode == Mode.SUMMARY_QUIZ:
        await send_summary(callback.message, result)
        await send_study_tips(callback.message, result)
        await start_interactive_quiz(callback.message, state, result)

    elif mode == Mode.SUMMARY:
        await send_summary(callback.message, result)
        await state.clear()

    elif mode == Mode.QUIZ:
        await start_interactive_quiz(callback.message, state, result)

    await callback.answer()


async def send_study_tips(message: Message, result: StudyAnalysis) -> None:
    thinking = await message.answer("🔍 Підбираю поради для вивчення...")
    try:
        tips = get_study_tips_for_material(result.summary)
        text = "💡 *Поради для вивчення цього матеріалу:*\n\n"
        for tip in tips:
            if tip.startswith("\n💬"):
                text += tip
            else:
                text += f"• {tip}\n"
        await thinking.delete()
        await message.answer(text, parse_mode="Markdown")
    except RuntimeError as e:
        await thinking.delete()
        await message.answer(f"⚠️ Не вдалось отримати поради: {e}")


async def send_summary(message: Message, result: StudyAnalysis):
    text = f"📝 *Короткий зміст:*\n{result.summary}\n"

    if result.terms:
        text += "\n📚 *Терміни:*\n"
        for term in result.terms:
            text += f"• *{term.term}* — {term.explanation}\n"

    await message.answer(text, parse_mode="Markdown")


async def start_interactive_quiz(
    message: Message,
    state: FSMContext,
    result: StudyAnalysis,
):
    if not result.quiz:
        await message.answer("❌ Квіз не вдалося згенерувати.")
        await state.clear()
        return

    await state.set_state(QuizStates.in_quiz)
    await state.update_data(
        quiz=[q.model_dump() for q in result.quiz],
        current_q=0,
        score=0,
        user_answers=[],
    )
    await send_question(message, state)


async def send_question(message: Message, state: FSMContext):
    data = await state.get_data()
    quiz = data["quiz"]
    idx = data["current_q"]
    q = quiz[idx]
    total = len(quiz)

    builder = InlineKeyboardBuilder()
    for i, opt in enumerate(q["options"]):
        builder.button(text=opt, callback_data=f"answer:{i}")
    builder.adjust(1)

    await message.answer(
        f"🧠 *Питання {idx + 1}/{total}*\n\n{q['question']}",
        reply_markup=builder.as_markup(),
        parse_mode="Markdown",
    )


@dp.callback_query(F.data.startswith("answer:"), QuizStates.in_quiz)
async def handle_answer(callback: CallbackQuery, state: FSMContext):
    chosen = int(callback.data.split(":")[1])
    data = await state.get_data()
    quiz = data["quiz"]
    idx = data["current_q"]
    score = data["score"]
    user_answers = data["user_answers"]
    q = quiz[idx]

    is_correct = chosen == q["correct_index"]
    if is_correct:
        score += 1

    await callback.message.delete()

    if is_correct:
        await callback.message.answer("✅ *Правильно!*", parse_mode="Markdown")
    else:
        
        thinking_msg = await callback.message.answer("💭 Аналізую твою відповідь...")
        try:
            explanation = explain_wrong_answer(
                question=q["question"],
                options=q["options"],
                correct_index=q["correct_index"],
                chosen_index=chosen,
                question_explanation=q.get("explanation", ""),
            )
        finally:
            await thinking_msg.delete()

        await callback.message.answer(
            f"❌ *Неправильно*\n\n{explanation}", parse_mode="Markdown"
        )

    user_answers.append(
        {
            "question": q["question"],
            "options": q["options"],
            "correct_index": q["correct_index"],
            "chosen_index": chosen,
            "is_correct": is_correct,
            "explanation": q.get("explanation", ""),
        }
    )

    next_idx = idx + 1
    await state.update_data(current_q=next_idx, score=score, user_answers=user_answers)

    if next_idx < len(quiz):
        await send_question(callback.message, state)
    else:
        await send_quiz_results(callback.message, state)

    await callback.answer()


async def send_quiz_results(message: Message, state: FSMContext):
    data = await state.get_data()
    score = data["score"]
    user_answers = data["user_answers"]
    total = len(user_answers)

    if score == total:
        grade = "🏆 Відмінно! Ти чудово засвоїв матеріал."
    elif score >= total * 0.7:
        grade = "👍 Добре! Є невеликі прогалини."
    elif score >= total * 0.5:
        grade = "📚 Непогано, але варто повторити."
    else:
        grade = "💪 Матеріал потребує повторення."

    text = f"📊 *Результат: {score}/{total}* — {grade}\n\n*Розбір відповідей:*"

    for i, ans in enumerate(user_answers, 1):
        icon = "✅" if ans["is_correct"] else "❌"
        text += f"\n\n{icon} *{i}. {ans['question']}*\n"
        for j, opt in enumerate(ans["options"]):
            if j == ans["correct_index"] and j == ans["chosen_index"]:
                text += f"  ✅ {opt} ← твоя відповідь\n"
            elif j == ans["chosen_index"]:
                text += f"  ❌ {opt} ← твоя відповідь\n"
            elif j == ans["correct_index"]:
                text += f"  ✅ {opt} ← правильна\n"
            else:
                text += f"  ▫️ {opt}\n"

    await message.answer(text, parse_mode="Markdown")
    await state.clear()


@dp.message()
async def handle_other(message: Message):
    await message.answer(
        "📸 Надішли фото конспекту або скриншот тексту — я його проаналізую!\n"
        "Або введи /help для довідки."
    )


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
