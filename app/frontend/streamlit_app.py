"""Streamlit dashboard. It talks only to the FastAPI backend.

Run:  streamlit run app/frontend/streamlit_app.py
"""
import os

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")

EXAMPLES = [
    "How many new customers signed up last month?",
    "Show me last month's best customers.",
    "Show me recent orders.",
    "Find high-value customers.",
    "Show successful payments.",
    "Show top-selling products.",
    "Show monthly revenue this year.",
    "Show revenue by category last month.",
]

st.set_page_config(page_title="Text-to-SQL Clarification Engine", layout="wide")


def call_api(question, answers, provider, use_clarification=True):
    try:
        reply = requests.post(f"{API_URL}/query", timeout=120, json={
            "question": question, "answers": answers, "provider": provider,
            "use_clarification": use_clarification})
        reply.raise_for_status()
        return reply.json()
    except requests.HTTPError:
        message = "The question must be 3 to 500 characters." if reply.status_code == 422 \
            else f"The API returned error {reply.status_code}."
    except requests.RequestException:
        message = f"Cannot reach the API at {API_URL}. Start it with: uvicorn app.main:app"
    return {"status": "error", "question": question, "error": message, "error_type": "input"}


def show_chart(frame: pd.DataFrame):
    """Chart only when it makes sense: a few rows, one label column, one measure."""
    if not 2 <= len(frame) <= 60:
        return
    numbers = [c for c in frame.select_dtypes("number").columns if not c.endswith("_id")]
    labels = [c for c in frame.columns if c not in frame.select_dtypes("number").columns]
    if not numbers or not labels:
        return
    ids = [c for c in frame.columns if c.endswith("_id")]
    if not frame[labels[0]].is_unique:
        if not ids:
            return
        # Two customers can share a name, so add the id to keep their bars separate.
        frame = frame.assign(**{labels[0]: frame[labels[0]] + " #" + frame[ids[0]].astype(str)})
    st.markdown(f"**{numbers[-1].replace('_', ' ').capitalize()} by {labels[0].replace('_', ' ')}**")
    if labels[0] in ("month", "date", "order_date", "year"):
        st.line_chart(frame, x=labels[0], y=numbers[-1])
    else:
        st.bar_chart(frame, x=labels[0], y=numbers[-1], horizontal=True, sort=f"-{numbers[-1]}")


def show_response(data, key):
    if data["status"] == "error":
        st.error(f"**{ {'ai': 'AI error', 'database': 'Database error'}.get(data.get('error_type'), 'Error') }:** {data['error']}")
    elif data["status"] == "rejected":
        st.error(f"**Query rejected (not executed):** {data['error']}")

    if data.get("interpreted_intent"):
        st.markdown(f"**Interpreted as:** {data['interpreted_intent']}")
    for note in data.get("assumptions") or []:
        st.warning(note)

    result = data.get("result")
    if data["status"] == "success":
        st.success(data["summary"])
        st.caption(f"Query executed: {result['row_count']} row(s) in {result['elapsed_ms']} ms")
        if result["rows"]:
            frame = pd.DataFrame(result["rows"], columns=result["columns"])
            st.dataframe(frame, hide_index=True, key=f"table_{key}")
            show_chart(frame)

    if data.get("sql"):
        with st.expander("Generated SQL"):
            st.code(data["sql"], language="sql", wrap_lines=True)
            if data.get("explanation"):
                st.write(data["explanation"])
            if data.get("tables_used"):
                st.caption("Relevant tables: " + ", ".join(data["tables_used"]))


def start(question):
    st.session_state.update(question=question.strip(), answers=[], response=None, pending=True)


def run_pending(provider):
    state = st.session_state
    if not state.get("pending"):
        return
    with st.status("Working...", expanded=False) as status:
        st.write("Checking for ambiguity, generating SQL, validating and executing")
        state.response = call_api(state.question, state.answers, provider)
        done = {"success": "Query executed", "needs_clarification": "Clarification required"}
        status.update(label=done.get(state.response["status"], "Stopped"),
                      state="complete" if state.response["status"] in done else "error")
    state.pending = False
    if state.response["status"] != "needs_clarification":
        state.history.insert(0, {"question": state.question,
                                 "choices": ", ".join(a["label"] for a in state.answers),
                                 "status": state.response["status"],
                                 "sql": state.response.get("sql")})
        del state.history[20:]


def ask_tab(provider):
    state = st.session_state
    st.caption("Try an example")
    columns = st.columns(4)
    for i, example in enumerate(EXAMPLES):
        if columns[i % 4].button(example, key=f"ex_{i}", width="stretch"):
            start(example)

    with st.form("ask"):
        typed = st.text_input("Your question", max_chars=500,
                              placeholder="How many new customers signed up last month?")
        if st.form_submit_button("Ask", type="primary") and typed.strip():
            start(typed)

    run_pending(provider)
    data = state.get("response")
    if not data:
        return
    st.subheader(data["question"])
    for a in state.answers:
        st.caption(f"You clarified '{a['term']}': {a['label']}")

    if data["status"] == "needs_clarification":
        c = data["clarification"]
        with st.container(border=True):
            st.info(f"**Clarification required.** {c['ambiguity']}")
            labels = [o["label"] for o in c["options"]]
            choice = st.radio(c["question"], labels, index=None, key=f"c_{c['ambiguity_id']}")
            if st.button("Continue", type="primary", disabled=choice is None):
                option = c["options"][labels.index(choice)]
                state.answers = state.answers + [{
                    "ambiguity_id": c["ambiguity_id"], "term": c["term"],
                    "value": option["value"], "label": option["label"]}]
                state.pending = True
                st.rerun()
    else:
        show_response(data, "ask")


def compare_tab(provider):
    st.write("The same question handled two ways. Clarification reduces ambiguity; "
             "it does not guarantee that the SQL is correct.")
    if provider == "demo":
        st.caption("Demo mode: the 'without' guess is scripted (for example best = most orders). "
                   "With Gemini or OpenAI, the model makes its own guess.")
    question = st.text_input("Question to compare", "Show me last month's best customers.", max_chars=500)
    state = st.session_state
    if st.button("Run comparison", type="primary"):
        state.compare = {"question": question,
                         "without": call_api(question, [], provider, use_clarification=False),
                         "first": call_api(question, [], provider), "answers": [], "with": None}
    data = state.get("compare")
    if not data:
        return
    left, right = st.columns(2)
    with left:
        st.subheader("Without clarification")
        st.caption("Generates SQL immediately")
        show_response(data["without"], "without")
    with right:
        st.subheader("With clarification")
        current = data["with"] or data["first"]
        if current["status"] == "needs_clarification":
            c = current["clarification"]
            st.info(f"**Clarification required.** {c['ambiguity']}")
            labels = [o["label"] for o in c["options"]]
            choice = st.radio(c["question"], labels, index=None, key=f"cmp_{c['ambiguity_id']}")
            if st.button("Apply choice", disabled=choice is None):
                option = c["options"][labels.index(choice)]
                data["answers"] = data["answers"] + [{
                    "ambiguity_id": c["ambiguity_id"], "term": c["term"],
                    "value": option["value"], "label": option["label"]}]
                data["with"] = call_api(data["question"], data["answers"], provider)
                st.rerun()
        else:
            for a in data["answers"]:
                st.caption(f"You chose: {a['label']}")
            if not data["answers"]:
                st.caption("No clarification needed: the question was already clear.")
            show_response(current, "with")


def history_tab():
    if not st.session_state.history:
        st.write("No queries yet.")
    for i, item in enumerate(st.session_state.history):
        with st.expander(f"{item['question']}  ({item['status']})"):
            if item["choices"]:
                st.write(f"Clarified: {item['choices']}")
            if item["sql"]:
                st.code(item["sql"], language="sql", wrap_lines=True)
            st.button("Run again", key=f"again_{i}", on_click=start, args=(item["question"],))


def main():
    st.session_state.setdefault("history", [])
    st.title("Text-to-SQL with Intelligent Clarification")
    st.write("Ask about customers, orders, payments and products in plain English. "
             "If a question is ambiguous, you are asked what you mean before any SQL runs.")
    try:
        info = requests.get(f"{API_URL}/providers", timeout=5).json()
    except requests.RequestException:
        info = {"default": "demo", "available": ["demo"]}
        st.error(f"Cannot reach the API at {API_URL}. Start it with: uvicorn app.main:app")
    available = info["available"]
    default = available.index(info["default"]) if info["default"] in available else 0
    provider = st.sidebar.selectbox("AI provider", available, index=default)
    if provider == "demo":
        st.sidebar.info("Demo mode uses scripted SQL, not AI. Only the example questions work. "
                        "Add an API key to .env for free-form questions.")

    ask, compare, history = st.tabs(["Ask", "Without vs With", "History"])
    with ask:
        ask_tab(provider)
    with compare:
        compare_tab(provider)
    with history:
        history_tab()


main()
