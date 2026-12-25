"""FastAPI routes for the Socratic Tutor console."""

from concurrent.futures import ThreadPoolExecutor
from typing import Literal, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from backend.state import SocraticState, store

router = APIRouter(prefix="/api/socratic", tags=["Socratic"])

SUBJECTS = ["Math", "Physics", "History", "Computer Science", "General"]


class SubjectRequest(BaseModel):
    subject: str


class TurnRequest(BaseModel):
    action: Literal["chat", "hint", "reveal"] = "chat"
    message: Optional[str] = None


def _compute_progress_payload(history: list) -> dict:
    if not history:
        return {
            "total_attempted": 0,
            "by_subject": {},
            "weak_areas": [],
            "strong_areas": [],
        }

    # Lazy-import pandas only once at least 1 question has been completed
    from socratic.utils.progress import aggregate_progress

    agg_df, weak_areas, strong_areas = aggregate_progress(history)

    by_subject = {}
    for sub in agg_df["subject"].unique():
        sub_df = agg_df[agg_df["subject"] == sub]
        rows = []
        for _, row in sub_df.iterrows():
            rows.append({
                "topic": str(row["topic"]),
                "hints_used": round(float(row["hints_used"]), 1),
                "self_solved": bool(row["self_solved"]),
            })
        by_subject[str(sub)] = rows

    weak_list = [
        {"subject": str(r["subject"]), "topic": str(r["topic"])}
        for _, r in weak_areas.iterrows()
    ]
    strong_list = [
        {"subject": str(r["subject"]), "topic": str(r["topic"])}
        for _, r in strong_areas.iterrows()
    ]

    return {
        "total_attempted": len(history),
        "by_subject": by_subject,
        "weak_areas": weak_list,
        "strong_areas": strong_list,
    }


def _serialize_socratic(st_state: SocraticState) -> dict:
    return {
        "subjects": SUBJECTS,
        "current_subject": st_state.current_subject,
        "messages": st_state.messages,
        "hint_level": st_state.hint_level,
        "current_question": st_state.current_question,
        "current_topic": st_state.current_topic,
        "completed": st_state.completed,
        "completion_message": st_state.completion_message,
        "history": st_state.history,
        "progress": _compute_progress_payload(st_state.history),
    }


def _reset_topic(st_state: SocraticState) -> None:
    st_state.messages = []
    st_state.hint_level = 0
    st_state.current_question = ""
    st_state.current_topic = ""
    st_state.completed = False
    st_state.completion_message = ""


@router.get("/state")
def get_state(x_session_id: str = Header(default="default")):
    session = store.get_session(x_session_id)
    return _serialize_socratic(session.socratic)


@router.post("/subject")
def set_subject(
    req: SubjectRequest,
    x_session_id: str = Header(default="default"),
):
    if req.subject not in SUBJECTS:
        raise HTTPException(status_code=400, detail=f"Invalid subject. Choose from: {SUBJECTS}")
    session = store.get_session(x_session_id)
    if req.subject != session.socratic.current_subject:
        session.socratic.current_subject = req.subject
        _reset_topic(session.socratic)
    return _serialize_socratic(session.socratic)


@router.post("/reset")
def reset_topic(x_session_id: str = Header(default="default")):
    session = store.get_session(x_session_id)
    _reset_topic(session.socratic)
    return _serialize_socratic(session.socratic)


@router.post("/turn")
def socratic_turn(
    req: TurnRequest,
    x_session_id: str = Header(default="default"),
):
    from socratic.core.hint_engine import extract_topic, get_next_hint

    session = store.get_session(x_session_id)
    sc = session.socratic

    if sc.completed:
        raise HTTPException(status_code=400, detail="Current topic is already completed. Start a new topic first.")

    student_input = None
    override_level = None
    is_first_turn = False

    if req.action == "reveal":
        if not sc.current_question:
            raise HTTPException(status_code=400, detail="Ask a question first.")
        student_input = ""
        override_level = 4
        display_text = "*(Asked to reveal the answer)*"
    elif req.action == "hint":
        if not sc.current_question:
            raise HTTPException(status_code=400, detail="Ask a question first.")
        student_input = ""
        display_text = "*(Asked for a hint)*"
    else:
        msg = (req.message or "").strip()
        if not msg:
            raise HTTPException(status_code=400, detail="Message cannot be empty.")
        student_input = msg
        display_text = msg

    if not sc.current_question and student_input.strip() != "":
        sc.current_question = student_input
        is_first_turn = True

    sc.messages.append({"role": "user", "content": display_text})

    effective_level = override_level if override_level is not None else sc.hint_level
    hint_student_input = "" if is_first_turn else student_input

    if is_first_turn:
        # Run topic classification and level-0 hint concurrently (~2x faster first response)
        with ThreadPoolExecutor(max_workers=2) as pool:
            topic_fut = pool.submit(extract_topic, sc.current_question, sc.current_subject)
            hint_fut = pool.submit(
                get_next_hint,
                sc.current_question,
                sc.current_subject,
                effective_level,
                hint_student_input,
            )
            sc.current_topic = topic_fut.result()
            understood, reply_text = hint_fut.result()
    else:
        understood, reply_text = get_next_hint(
            question=sc.current_question,
            subject=sc.current_subject,
            hint_level=effective_level,
            student_input=hint_student_input,
        )

    resolved_just_now = False
    if understood:
        sc.completed = True
        sc.completion_message = "🎉 You got it!"
        resolved_just_now = True
    elif effective_level == 4:
        sc.completed = True
        sc.completion_message = "Here's the full explanation above."
        resolved_just_now = True
    else:
        sc.hint_level = min(4, sc.hint_level + 1)

    if resolved_just_now:
        sc.history.append({
            "subject": sc.current_subject,
            "topic": sc.current_topic,
            "question": sc.current_question,
            "hints_used": effective_level,
            "self_solved": understood,
        })

    sc.messages.append({"role": "assistant", "content": reply_text})
    return _serialize_socratic(sc)
