"""Business logic for the "Ask AI" assistant on a recruiting post.

The assistant answers questions about ONE post. Every request sends the post's details (program,
division, course, grad year, recruiting events with target times, and the coach's message) along
with the user's question, so the answer is about that post and not general advice.

The three suggested questions come from our user stories:
  * User Story #2 (Mert, international swimmer): "What LCM times match these targets?" — his times
    are in long-course meters, the target times are usually short-course yards.
  * User Story #2: "What is this coach looking for?"
  * Feature 1C (messaging): "What should I say in my first message?"
"""
from sqlalchemy import select

from backend.models import AIQuestion, EVENT_LABELS, db
from backend.services.ai_client import AIServiceError, PatriotAIClient

MAX_QUESTION_LENGTH = 300
HISTORY_LIMIT = 5

SUGGESTED_QUESTIONS = [
    "I swim in long-course meters. Roughly what LCM times would match this program's target times?",
    "In simple terms, what kind of swimmer is this coach looking for?",
    "What should I include in my first message to this coach?",
]

SYSTEM_PROMPT = (
    "You are the SwimMatch recruiting assistant. You help high school and international swimmers "
    "understand one college swim program's recruiting post. Answer only from the post details given "
    "and general swimming knowledge. Times are given in the post's course: SCY means short-course "
    "yards and LCM means long-course meters. When a swimmer gives a time in a different course, say "
    "that you are converting it and that the conversion is an estimate. Keep answers under 120 words, "
    "friendly and concrete. If the question is not about swimming recruiting or this post, say you "
    "can only help with questions about this post."
)


def _format_time(seconds):
    minutes, secs = divmod(round(seconds, 2), 60)
    return f"{int(minutes)}:{secs:05.2f}" if minutes else f"{secs:.2f}"


def build_post_context(post):
    """Describe the post in plain text for the AI request."""
    course_name = "short-course yards (SCY)" if post.course == "SCY" else "long-course meters (LCM)"
    events = []
    for code in post.recruiting_events or []:
        seconds = (post.target_times or {}).get(code)
        target = _format_time(seconds) if seconds is not None else "no target time given"
        events.append(f"- {EVENT_LABELS.get(code, code)}: {target}")
    return "\n".join([
        f"Program: {post.program_name}",
        f"Division: {post.division}",
        f"Course for target times: {course_name}",
        f"Recruiting class (graduation year): {post.grad_year}",
        "Recruiting events and target times:",
        *(events or ["- none listed"]),
        f"Coach's message: {post.message}",
    ])


def validate_question(question):
    """Return (clean_question, error_message)."""
    question = " ".join((question or "").split())
    if not question:
        return "", "Type a question or pick one of the suggestions."
    if len(question) > MAX_QUESTION_LENGTH:
        return question, f"Keep your question under {MAX_QUESTION_LENGTH} characters."
    return question, None


def ask_about_post(post, user, question, client=None):
    """Ask the AI about a post and save the question and answer.

    Returns (AIQuestion, None) on success or (None, error_message) if the question is invalid or
    the AI service is unavailable.
    """
    question, error = validate_question(question)
    if error:
        return None, error

    client = client or PatriotAIClient.from_app_config()
    prompt = f"Recruiting post:\n{build_post_context(post)}\n\nSwimmer's question: {question}"
    try:
        answer = client.complete(SYSTEM_PROMPT, prompt)
    except AIServiceError as service_error:
        return None, str(service_error)

    record = AIQuestion(post_id=post.id, user_id=user.id, question=question, answer=answer)
    db.session.add(record)
    db.session.commit()
    return record, None


DRAFT_NOTES_MAX_LENGTH = 200

DRAFT_SYSTEM_PROMPT = (
    "You help a high school or international swimmer write their FIRST message to a college swim "
    "coach about the coach's recruiting post. Write the message itself, in first person, ready to "
    "send: a greeting to the coach by name, one or two sentences about the swimmer using only the "
    "facts they gave, one question about the program, and a polite sign-off with the swimmer's name. "
    "Never invent times, schools or achievements. If the swimmer gave no times, leave a placeholder "
    "like [your best time]. Keep it under 120 words. Return only the message text."
)


def draft_first_message(post, user, notes="", client=None):
    """Draft a swimmer's first message to the coach of `post`, using the swimmer's notes.

    The draft is saved like any other AI question so it appears in the user's AI history.
    Returns (draft_text, None) or (None, error_message).
    """
    notes = " ".join((notes or "").split())
    if len(notes) > DRAFT_NOTES_MAX_LENGTH:
        return None, f"Keep your notes under {DRAFT_NOTES_MAX_LENGTH} characters."

    client = client or PatriotAIClient.from_app_config()
    prompt = "\n".join([
        f"Coach's name: {post.coach.name}",
        f"Recruiting post:\n{build_post_context(post)}",
        f"Swimmer's name: {user.name}",
        f"What the swimmer wants to mention: {notes or 'nothing specific'}",
    ])
    try:
        draft = client.complete(DRAFT_SYSTEM_PROMPT, prompt)
    except AIServiceError as service_error:
        return None, str(service_error)

    label = f"Draft my first message{': ' + notes if notes else ''}"[:MAX_QUESTION_LENGTH]
    db.session.add(AIQuestion(post_id=post.id, user_id=user.id, question=label, answer=draft))
    db.session.commit()
    return draft, None


def recent_questions(post, user, limit=HISTORY_LIMIT):
    """The user's latest questions about this post, newest first."""
    stmt = (
        select(AIQuestion)
        .where(AIQuestion.post_id == post.id, AIQuestion.user_id == user.id)
        .order_by(AIQuestion.created_at.desc(), AIQuestion.id.desc())
        .limit(limit)
    )
    return db.session.execute(stmt).scalars().all()
