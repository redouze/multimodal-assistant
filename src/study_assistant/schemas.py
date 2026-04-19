from pydantic import BaseModel, Field
from enum import Enum


class Mode(str, Enum):
    SUMMARY_QUIZ = "summary_quiz"
    SUMMARY = "summary"
    QUIZ = "quiz"


class Term(BaseModel):
    term: str = Field(description="Назва терміну або поняття з тексту")
    explanation: str = Field(
        description="Просте пояснення терміну зрозумілою мовою, без жаргону"
    )


class QuizQuestion(BaseModel):
    question: str = Field(description="Чітке питання за матеріалом тексту")
    options: list[str] = Field(
        description="Рівно 4 варіанти відповіді - один правильний, три правдоподібних але неправильних",
        min_length=4,
        max_length=4,
    )
    correct_index: int = Field(
        description="Індекс правильної відповіді у списку options (0, 1, 2 або 3)",
        ge=0,
        le=3,
    )
    explanation: str = Field(
        description="Коротке пояснення чому правильна відповідь є правильною"
    )


class StudyAnalysis(BaseModel):
    recognized_text: str = Field(
        description="Повний розпізнаний текст із зображення, збережений дослівно"
    )
    summary: str = Field(
        description="Короткий переказ матеріалу у 2-4 реченнях, виділяючи головну думку"
    )
    terms: list[Term] = Field(
        description="Список складних або спеціальних термінів з тексту. Порожній список якщо термінів немає"
    )
    quiz: list[QuizQuestion] = Field(
        description="3-5 питань для перевірки розуміння матеріалу"
    )
