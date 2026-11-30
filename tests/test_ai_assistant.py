"""AI assistant ("Ask AI" on a post page). Patriot AI is replaced by a fake, so no key is needed."""
import json

import pytest
from sqlalchemy import select

from backend.models import AIQuestion, Post, User, db
from backend.services import ai_assistant
from backend.services.ai_assistant import (
    SUGGESTED_QUESTIONS,
    ask_about_post,
    build_post_context,
    recent_questions,
    validate_question,
)
from backend.services.ai_client import AIServiceError, PatriotAIClient
from tests.conftest import csrf, register


class FakeAI:
    """Stands in for Patriot AI and remembers what it was sent."""

    def __init__(self, answer="You are about 1.5 seconds off the target.", error=None):
        self.answer, self.error, self.calls = answer, error, []

    def complete(self, system_prompt, user_prompt):
        self.calls.append((system_prompt, user_prompt))
        if self.error:
            raise AIServiceError(self.error)
        return self.answer


def _make_post(app):
    with app.app_context():
        coach = User(name="Coach Dana", email="coach@example.com", role="coach")
        coach.set_password("password123")
        db.session.add(coach)
        db.session.flush()
        post = Post(
            coach_id=coach.id, program_name="Riverbend University", division="NCAA D2", course="SCY",
            grad_year=2027, message="Looking for a 200/500 freestyler.",
            recruiting_events=["200_FREE", "500_FREE"], target_times={"200_FREE": 102.0, "500_FREE": 275.0},
        )
        db.session.add(post)
        db.session.commit()
        return post.id


def _swimmer(app):
    with app.app_context():
        return db.session.execute(select(User).where(User.role == "swimmer")).scalars().one()


# ---- context sent to the AI ---------------------------------------------------------------

def test_context_includes_the_posts_details(app):
    post_id = _make_post(app)
    with app.app_context():
        text = build_post_context(db.session.get(Post, post_id))
    for expected in ["Riverbend University", "NCAA D2", "short-course yards (SCY)", "2027",
                     "200 Free: 1:42.00", "500 Free: 4:35.00", "200/500 freestyler"]:
        assert expected in text


def test_three_suggested_questions_from_the_user_stories():
    assert len(SUGGESTED_QUESTIONS) == 3


# ---- validation ---------------------------------------------------------------------------

def test_empty_question_is_rejected():
    assert validate_question("   ")[1] == "Type a question or pick one of the suggestions."


def test_long_question_is_rejected():
    assert "300 characters" in validate_question("x" * 301)[1]


def test_question_whitespace_is_cleaned():
    assert validate_question("  Am I   fast enough? ") == ("Am I fast enough?", None)


# ---- asking and saving --------------------------------------------------------------------

def test_ask_sends_question_with_post_and_saves_answer(app, client):
    post_id = _make_post(app)
    register(client)
    fake = FakeAI()
    with app.app_context():
        post, swimmer = db.session.get(Post, post_id), _swimmer(app)
        record, error = ask_about_post(post, swimmer, SUGGESTED_QUESTIONS[0], client=fake)
        assert error is None and record.answer == fake.answer
        _, prompt = fake.calls[0]
        assert "Riverbend University" in prompt and SUGGESTED_QUESTIONS[0] in prompt
        assert [q.question for q in recent_questions(post, swimmer)] == [SUGGESTED_QUESTIONS[0]]


def test_service_failure_returns_message_and_saves_nothing(app, client):
    post_id = _make_post(app)
    register(client)
    with app.app_context():
        post, swimmer = db.session.get(Post, post_id), _swimmer(app)
        record, error = ask_about_post(post, swimmer, "Am I fast enough?", client=FakeAI(error="AI is down."))
        assert record is None and error == "AI is down."
        assert db.session.execute(select(AIQuestion)).first() is None


def test_unconfigured_client_explains_itself():
    with pytest.raises(AIServiceError, match="isn't set up"):
        PatriotAIClient("", "", "").complete("s", "u")


def test_client_sends_chat_completions_request(app, monkeypatch):
    sent = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return json.dumps({"choices": [{"message": {"content": " Hi! "}}]}).encode()

    def fake_urlopen(request, timeout):
        sent.update(url=request.full_url, auth=request.headers["Authorization"], body=json.loads(request.data))
        return FakeResponse()

    monkeypatch.setattr("backend.services.ai_client.urllib.request.urlopen", fake_urlopen)
    with app.app_context():
        answer = PatriotAIClient("https://ai.example.edu/v1/", "key123", "model-x").complete("sys", "user")
    assert answer == "Hi!"
    assert sent["url"] == "https://ai.example.edu/v1/chat/completions"
    assert sent["auth"] == "Bearer key123"
    assert sent["body"]["model"] == "model-x" and sent["body"]["messages"][1]["content"] == "user"


def test_deleting_a_post_deletes_its_ai_questions(app, client):
    post_id = _make_post(app)
    register(client)
    with app.app_context():
        ask_about_post(db.session.get(Post, post_id), _swimmer(app), "Am I fast enough?", client=FakeAI())
        db.session.delete(db.session.get(Post, post_id))
        db.session.commit()
        assert db.session.execute(select(AIQuestion)).first() is None


# ---- the endpoint the overlay calls -------------------------------------------------------

def test_endpoint_requires_login(app, client):
    post_id = _make_post(app)
    response = client.post(f"/posts/{post_id}/ask-ai", json={"question": "Hi"},
                           headers={"X-CSRFToken": csrf(client, "/login")})
    assert response.status_code in (302, 401)


def test_endpoint_returns_answer_and_page_shows_history(app, client, monkeypatch):
    post_id = _make_post(app)
    register(client)
    monkeypatch.setattr(ai_assistant.PatriotAIClient, "from_app_config", classmethod(lambda cls: FakeAI()))
    token = csrf(client, f"/posts/{post_id}")
    response = client.post(f"/posts/{post_id}/ask-ai", json={"question": "Am I fast enough?"},
                           headers={"X-CSRFToken": token})
    assert response.status_code == 200
    assert response.get_json()["answer"] == "You are about 1.5 seconds off the target."
    page = client.get(f"/posts/{post_id}").get_data(as_text=True)
    assert "Your earlier questions" in page and "Am I fast enough?" in page


def test_endpoint_rejects_empty_question(app, client):
    post_id = _make_post(app)
    register(client)
    token = csrf(client, f"/posts/{post_id}")
    response = client.post(f"/posts/{post_id}/ask-ai", json={"question": ""}, headers={"X-CSRFToken": token})
    assert response.status_code == 400 and "suggestions" in response.get_json()["error"]


def test_logged_out_visitor_sees_login_prompt(app, client):
    post_id = _make_post(app)
    page = client.get(f"/posts/{post_id}").get_data(as_text=True)
    assert "Log in to ask AI" in page


# ---- "Help me write this" on the new-message form -----------------------------------------

def test_draft_uses_coach_post_and_notes_and_is_saved(app, client):
    post_id = _make_post(app)
    register(client, name="Mert Kaya")
    fake = FakeAI(answer="Hi Coach Dana, I'm Mert...")
    with app.app_context():
        post, swimmer = db.session.get(Post, post_id), _swimmer(app)
        draft, error = ai_assistant.draft_first_message(post, swimmer, "200 Free 1:55.8 LCM", client=fake)
        assert error is None and draft.startswith("Hi Coach Dana")
        _, prompt = fake.calls[0]
        assert "Coach Dana" in prompt and "Mert Kaya" in prompt and "1:55.8 LCM" in prompt
        assert "Riverbend University" in prompt
        assert recent_questions(post, swimmer)[0].question == "Draft my first message: 200 Free 1:55.8 LCM"


def test_draft_rejects_long_notes(app, client):
    post_id = _make_post(app)
    register(client)
    with app.app_context():
        _, error = ai_assistant.draft_first_message(db.session.get(Post, post_id), _swimmer(app), "x" * 201,
                                                    client=FakeAI())
        assert "200 characters" in error


def test_draft_endpoint_for_swimmers_only(app, client, monkeypatch):
    post_id = _make_post(app)
    monkeypatch.setattr(ai_assistant.PatriotAIClient, "from_app_config", classmethod(lambda cls: FakeAI("Draft!")))
    register(client)
    token = csrf(client, f"/posts/{post_id}")
    ok = client.post(f"/posts/{post_id}/draft-message", json={"notes": ""}, headers={"X-CSRFToken": token})
    assert ok.status_code == 200 and ok.get_json()["draft"] == "Draft!"

    client.post("/logout", data={"csrf_token": token})
    register(client, role="coach", email="coach2@example.com")
    token = csrf(client, f"/posts/{post_id}")
    denied = client.post(f"/posts/{post_id}/draft-message", json={}, headers={"X-CSRFToken": token})
    assert denied.status_code == 403


def test_new_message_page_has_help_me_write_button(app, client):
    post_id = _make_post(app)
    register(client)
    page = client.get(f"/messages/new/{post_id}").get_data(as_text=True)
    assert "Help me write this" in page
