"""Streamlit front end. All logic lives in the API; this file only renders and collects input."""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from study_buddy.ui.client import ApiError, StudyBuddyClient

st.set_page_config(page_title="Study Buddy", page_icon="📚", layout="wide")


@st.cache_resource
def get_client() -> StudyBuddyClient:
    return StudyBuddyClient(
        os.getenv("API_BASE_URL", "http://localhost:8000"), os.getenv("API_KEY") or None
    )


client = get_client()
state = st.session_state
state.setdefault("quiz", None)
state.setdefault("grade", None)
state.setdefault("quiz_nonce", 0)  # changes per quiz so widget keys never collide


def generate(payload: dict[str, object]) -> None:
    with st.spinner("Generating questions..."):
        try:
            created = client.create_quiz(payload)
        except ApiError as exc:
            st.error(str(exc))
            return
    state.quiz = created
    state.grade = None
    state.quiz_nonce += 1
    for warning in created["warnings"]:
        st.warning(warning)


def submit() -> None:
    quiz = state.quiz["quiz"]
    answers = {
        q["id"]: state.get(f"ans_{state.quiz_nonce}_{q['id']}") or "" for q in quiz["questions"]
    }
    try:
        state.grade = client.grade(quiz["id"], answers)
    except ApiError as exc:
        st.error(str(exc))


st.title("📚 Study Buddy")
tab_quiz, tab_progress = st.tabs(["Quiz", "Progress"])

with st.sidebar:
    st.header("Quiz settings")
    topic = st.text_input("Topic", placeholder="Photosynthesis, TCP, SQL joins")
    qtype = st.selectbox(
        "Question type",
        ["mcq", "fill_blank"],
        format_func=lambda v: "Multiple choice" if v == "mcq" else "Fill in the blank",
    )
    difficulty = st.selectbox("Difficulty", ["easy", "medium", "hard"], index=1)
    count = st.number_input("Number of questions", 1, 10, 5)

    st.subheader("Ground in your notes (optional)")
    upload = st.file_uploader("PDF, TXT or MD", type=["pdf", "txt", "md"])
    if upload is not None and st.button("Index document"):
        try:
            doc = client.upload(upload.name, upload.getvalue())
            st.success(f"Indexed {doc['filename']} ({doc['chunks']} chunks)")
        except ApiError as exc:
            st.error(str(exc))
    try:
        docs = client.documents()
    except ApiError as exc:
        docs = []
        st.error(str(exc))
    doc_choice = st.selectbox(
        "Use document",
        [None, *[d["id"] for d in docs]],
        format_func=lambda i: (
            "None (general knowledge)"
            if i is None
            else next(d["filename"] for d in docs if d["id"] == i)
        ),
    )

    if st.button("Generate quiz", type="primary", disabled=len(topic.strip()) < 2):
        generate(
            {
                "topic": topic.strip(),
                "question_type": qtype,
                "difficulty": difficulty,
                "num_questions": int(count),
                "document_id": doc_choice,
            }
        )

with tab_quiz:
    if state.quiz is None:
        st.info("Pick a topic in the sidebar and generate a quiz.")
    else:
        quiz = state.quiz["quiz"]
        stats = state.quiz["stats"]
        st.caption(
            f"{quiz['topic']} · {quiz['difficulty']} · "
            f"{stats['accepted']} questions · "
            f"{stats['input_tokens'] + stats['output_tokens']} tokens"
        )
        graded = state.grade is not None
        for i, q in enumerate(quiz["questions"], start=1):
            key = f"ans_{state.quiz_nonce}_{q['id']}"
            st.markdown(f"**{i}. {q['question']}**")
            if q["type"] == "mcq":
                st.radio("Answer", q["options"], index=None, key=key, disabled=graded,
                         label_visibility="collapsed")  # fmt: skip
            else:
                st.text_input("Answer", key=key, disabled=graded, label_visibility="collapsed")
        if not graded:
            st.button("Submit quiz", type="primary", on_click=submit)
        else:
            grade = state.grade
            st.subheader(f"Score: {grade['correct']}/{grade['total']} ({grade['percentage']}%)")
            if grade.get("next_review_at"):
                st.caption(f"Suggested next review: {grade['next_review_at'][:10]}")
            for i, r in enumerate(grade["results"], start=1):
                (st.success if r["is_correct"] else st.error)(f"{i}. {r['question']}")
                if not r["is_correct"]:
                    st.write(f"Your answer: {r['user_answer'] or '(blank)'}")
                    st.write(f"Correct answer: **{r['correct_answer']}**")
                if r["explanation"]:
                    st.caption(r["explanation"])
            frame = pd.DataFrame(grade["results"])
            st.download_button("Download results (CSV)", frame.to_csv(index=False), "results.csv")

with tab_progress:
    try:
        rows = client.progress()
    except ApiError as exc:
        rows = []
        st.error(str(exc))
    if not rows:
        st.info("Complete a quiz to start tracking progress.")
    else:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        due = [r["topic"] for r in rows if r["due"]]
        if due:
            st.warning("Due for review: " + ", ".join(due))
