import streamlit as st
from pathlib import Path
from src.study_assistant.core import analyze_image
from src.study_assistant.schemas import StudyAnalysis
from src.study_assistant.core import analyze_image, get_study_tips_for_material

st.set_page_config(
    page_title="Study Assistant",
    page_icon="📚",
    layout="centered",
)

st.markdown(
    """
<style>
    .term-card {
        background: #f0f2f6;
        border-left: 4px solid #4f8bf9;
        padding: 10px 16px;
        border-radius: 4px;
        margin-bottom: 8px;
    }
    .quiz-option { padding: 4px 0; }
    .correct { color: #28a745; font-weight: bold; }
    .incorrect { color: #dc3545; }
</style>
""",
    unsafe_allow_html=True,
)


if "result" not in st.session_state:
    st.session_state.result = None
if "quiz_answers" not in st.session_state:
    st.session_state.quiz_answers = {}
if "quiz_submitted" not in st.session_state:
    st.session_state.quiz_submitted = False


st.title("Multimodal Study Assistant")
st.caption("Завантаж фото конспекту і отримай підсумок, терміни та квіз")

uploaded = st.file_uploader(
    "Обери зображення конспекту або скриншот тексту",
    type=["jpg", "jpeg", "png", "webp"],
)

mode = st.radio(
    "Режим аналізу:",
    options=["📝 Підсумок + Квіз", "📖 Лише підсумок", "🧠 Лише квіз"],
    horizontal=True,
)

analyze_btn = st.button("🔍 Аналізувати", use_container_width=True, type="primary")

if analyze_btn:
    if not uploaded:
        st.warning("Спочатку завантаж зображення!")
    else:

        st.session_state.quiz_answers = {}
        st.session_state.quiz_submitted = False

        with st.spinner("⏳ Gemini аналізує зображення..."):
            try:
                image_bytes = uploaded.read()
                mime_type = f"image/{Path(uploaded.name).suffix.lstrip('.').lower()}"
                if mime_type == "image/jpg":
                    mime_type = "image/jpeg"

                result: StudyAnalysis = analyze_image(image_bytes, mime_type)
                st.session_state.result = result
                st.success("✅ Аналіз завершено!")

            except RuntimeError as e:
                st.error(f"❌ {e}")
                st.session_state.result = None

result: StudyAnalysis | None = st.session_state.result

if result:
    st.divider()

    if mode in ("📝 Підсумок + Квіз", "📖 Лише підсумок"):
        st.subheader("📝 Короткий зміст")
        st.info(result.summary)

        if st.button("💡 Отримати поради для вивчення", use_container_width=True):
            with st.spinner("Gemini підбирає поради..."):
                try:
                    tips = get_study_tips_for_material(result.summary)
                    st.subheader("💡 Поради для вивчення")
                    for tip in tips:
                        if tip.startswith("\n💬"):
                            st.info(tip.strip())
                        else:
                            st.markdown(f"• {tip}")
                except RuntimeError as e:
                    st.error(f"❌ {e}")

        if result.terms:
            st.subheader("📚 Терміни")
            for term in result.terms:
                st.markdown(
                    f"<div class='term-card'>"
                    f"<strong>{term.term}</strong> — {term.explanation}"
                    f"</div>",
                    unsafe_allow_html=True,
                )

    if mode in ("📝 Підсумок + Квіз", "🧠 Лише квіз"):
        st.subheader("🧠 Квіз")

        if not result.quiz:
            st.warning("Квіз не вдалося згенерувати для цього матеріалу.")
        else:
            with st.form("quiz_form"):
                for i, q in enumerate(result.quiz):
                    st.markdown(f"**{i + 1}. {q.question}**")
                    st.session_state.quiz_answers[i] = st.radio(
                        label=f"q_{i}",
                        options=q.options,
                        index=None,
                        label_visibility="collapsed",
                        key=f"q_{i}",
                    )
                    st.markdown("")

                submitted = st.form_submit_button(
                    "✅ Перевірити відповіді",
                    use_container_width=True,
                    type="primary",
                )

            if submitted:

                unanswered = [
                    i + 1
                    for i, ans in st.session_state.quiz_answers.items()
                    if ans is None
                ]
                if unanswered:
                    st.warning(
                        f"Дай відповідь на питання: {', '.join(map(str, unanswered))}"
                    )
                else:
                    score = 0
                    st.subheader("📊 Результати")

                    for i, q in enumerate(result.quiz):
                        chosen = st.session_state.quiz_answers[i]
                        correct_opt = q.options[q.correct_index]
                        is_correct = chosen == correct_opt

                        if is_correct:
                            score += 1
                            st.success(f"✅ **{i + 1}. {q.question}**\n\n{chosen}")
                        else:
                            st.error(
                                f"❌ **{i + 1}. {q.question}**\n\n"
                                f"Твоя відповідь: {chosen}\n\n"
                                f"Правильна відповідь: {correct_opt}"
                            )

                            if q.explanation:
                                st.info(f"💡 {q.explanation}")

                    total = len(result.quiz)
                    pct = score / total

                    if pct == 1.0:
                        st.balloons()
                        st.success(f"🏆 Відмінно! {score}/{total}")
                    elif pct >= 0.7:
                        st.success(f"👍 Добре! {score}/{total}")
                    elif pct >= 0.5:
                        st.warning(
                            f"📚 Непогано! {score}/{total} — є над чим працювати"
                        )
                    else:
                        st.error(f"💪 {score}/{total} — варто повторити матеріал")
