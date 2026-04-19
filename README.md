# Multimodal Study Assistant

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13-blue?style=for-the-badge&logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/Google%20Gemini-2.5%20Flash-4285F4?style=for-the-badge&logo=google&logoColor=white">
  <img src="https://img.shields.io/badge/Telegram-Bot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white"/>
  <img src="https://img.shields.io/badge/Streamlit-Web%20UI-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white"/>
  <img src="https://img.shields.io/badge/uv-package%20manager-DE5FE9?style=for-the-badge&logo=astral&logoColor=white"/>
</p>

<p align="center">
  Telegram-бот та веб-інтерфейс для аналізу навчальних матеріалів на базі <strong>Google Gemini Flash</strong>.
  Надішли фото конспекту — отримай підсумок, пояснення термінів, квіз та персональні поради.
</p>

---

## ✨ Можливості

| Функція | Опис |
|--------|------|
| 📸 **Vision** | Розпізнавання тексту з фото конспектів та скриншотів |
| 📝 **Підсумок** | Короткий зміст матеріалу у 2-4 реченнях |
| 📚 **Терміни** | Пояснення складних понять простою мовою |
| 🧠 **Квіз** | 3-5 питань з варіантами відповідей та розбором помилок |
| 💡 **Поради** | Персональні поради для вивчення теми (Function Calling) |
| 🗂 **Історія** | Перегляд та повторне проходження попередніх матеріалів |
| ⚡ **Кеш** | Повторний аналіз того ж фото не витрачає API квоту |

---

## 🎮 Режими роботи

| Режим | Функціонал |
|--------|------|
| 📝 Підсумок + Квіз | зміст + терміни + поради + інтерактивний квіз
| 📖 Лише підсумок | зміст + терміни
| 🧠 Лише квіз | одразу питання без підказок

---

## 🚀 Встановлення та запуск

### 1. Встановлення uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Клонування та встановлення залежностей

```bash
git clone git@github.com:redouze/multimodal-assistant.git
cd ai-study-assistant
uv sync
```

### 3. Налаштування змінних середовища

```bash
cp .env.example .env
```

Відредагуй `.env`:

```env
GEMINI_API_KEY=<токен від Gemini API>
TELEGRAM_BOT_TOKEN=<токен Телеграм бота>
```

### 4. Запуск

**Telegram бот:**
```bash
uv run bot
```

**Веб-інтерфейс у Streamlit**
```bash
uv run streamlit run streamlit_app.py
```

---

## 🤖 Технічні деталі

### Модель
**Gemini 2.5 Flash** — обрана за поєднання vision-можливостей, швидкості та безкоштовного доступу через Free Tier.

### Параметри генерації

| Параметр | Значення | Обґрунтування |
|----------|----------|---------------|
| `temperature` | `0.4` | Точність важливіша за креативність при аналізі тексту |
| `temperature` | `0.7` | Природніше пояснення помилок у квізі |
| `top_p` | `0.9` | Баланс між різноманітністю формулювань та точністю |

### Structured Output
Всі відповіді Gemini валідуються через Pydantic-схему `StudyAnalysis` - гарантує стабільний JSON без додаткового парсингу.

### Function Calling
`get_study_tips` - Gemini сам визначає тему матеріалу і викликає локальну функцію для отримання порад. Результат повертається назад моделі для формулювання персоналізованої відповіді.

### Кешування
SHA-256 хеш зображення використовується як ключ кешу. Повторний аналіз того ж фото повертає результат миттєво без виклику API.

---

## ⌨️ Команди бота

| Команда | Дія |
|---------|-----|
| `/start` | Початок роботи |
| `/help` | Довідка по режимах |
| `/history` | Останні 10 проаналізованих матеріалів |
| `/cancel` | Скасувати поточний квіз |

---

## 🛠 Технології

- [Google Gemini API](https://ai.google.dev/) - LLM з vision та function calling
- [aiogram 3](https://docs.aiogram.dev/) - асинхронний Telegram bot framework
- [Streamlit](https://streamlit.io/) - веб-інтерфейс
- [Pydantic](https://docs.pydantic.dev/) - валідація та structured output
- [uv](https://docs.astral.sh/uv/) - менеджер пакетів та віртуального середовища