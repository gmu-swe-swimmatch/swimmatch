"""Role navigation and swimmer-only post AI access regressions."""
import re
from unittest.mock import Mock

import pytest
from sqlalchemy import select

from backend.models import AIQuestion, Post, User, db
from backend.seed import DEMO_COACH, seed_demo_coach_and_posts
from backend.services.ai_client import PatriotAIClient
from tests.conftest import csrf, login, register


@pytest.fixture(params=["seeded", "registered"])
def coach_posts(request, app, client):
    if request.param == "seeded":
        with app.app_context():
            seed_demo_coach_and_posts()
        response = login(client, email=DEMO_COACH["email"], password=DEMO_COACH["password"])
        email = DEMO_COACH["email"]
    else:
        email = "registered-coach@example.com"
        response = register(client, role="coach", email=email)
    assert response.status_code == 302
    with app.app_context():
        coach = db.session.execute(select(User).where(User.email == email)).scalar_one()
        other = User(name="Other Coach", email="other-coach@example.com", role="coach")
        other.set_password("password123")
        db.session.add(other)
        db.session.flush()
        posts = [Post(coach_id=owner.id, program_name=f"Program {index}", division="NCAA D2",
                      course="SCY", grad_year=2027, message="Recruiting freestylers.",
                      recruiting_events=["100_FREE"], target_times={"100_FREE": 50.0})
                 for index, owner in enumerate((coach, other))]
        db.session.add_all(posts)
        db.session.flush()
        # Old coach history must neither render nor be changed by a denied request.
        db.session.add(AIQuestion(post_id=posts[0].id, user_id=coach.id,
                                  question="Legacy coach question", answer="Legacy answer"))
        db.session.commit()
        return [post.id for post in posts]


def test_coaches_cannot_ask_ai_on_own_or_other_posts(app, client, coach_posts, monkeypatch):
    provider = Mock(side_effect=AssertionError("Coach must never reach the AI provider"))
    service = Mock(side_effect=AssertionError("Coach must never reach the AI service"))
    monkeypatch.setattr(PatriotAIClient, "from_app_config", provider)
    monkeypatch.setattr("backend.routes.ai.ask_about_post", service)
    token = csrf(client, "/posts/")
    with app.app_context():
        before = [row.to_dict() for row in db.session.execute(select(AIQuestion)).scalars()]
    for post_id in [*coach_posts, 999999]:
        response = client.post(f"/posts/{post_id}/ask-ai", json={"question": "Do my times fit?"},
                               headers={"X-CSRFToken": token})
        assert response.status_code == 403
        assert "Only swimmers" in response.get_json()["error"]
    provider.assert_not_called()
    service.assert_not_called()
    with app.app_context():
        assert [row.to_dict() for row in db.session.execute(select(AIQuestion)).scalars()] == before


def test_coach_post_pages_have_no_ai_ui_or_history(client, coach_posts, monkeypatch):
    history = Mock(side_effect=AssertionError("Coach history must not be loaded"))
    monkeypatch.setattr("backend.routes.posts.recent_questions", history)
    for post_id in coach_posts:
        response = client.get(f"/posts/{post_id}")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        for marker in ('id="ai-dialog"', 'class="card ai-card"', "data-ai-open",
                       "Log in to ask AI", "Legacy coach question"):
            assert marker not in html
    history.assert_not_called()


def test_coach_navigation_and_home_hide_programs_and_profile(client, coach_posts):
    for path in ("/", "/posts/", f"/posts/{coach_posts[0]}"):
        response = client.get(path)
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        links = re.findall(r'href="([^"]+)"', html)
        assert not any(link.startswith(("/schools", "/profile")) for link in links)
        assert "Find programs" not in html
        assert "My profile" not in html
        if path == "/":
            assert "Featured programs" not in html
            assert "school-card" not in html
        assert 'href="/posts/"' in html
        assert 'href="/posts/new"' in html


@pytest.mark.parametrize("signed_in", [False, True])
def test_visitors_and_swimmers_keep_program_discovery(app, client, signed_in):
    if signed_in:
        register(client)
    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Find programs" in html
    assert "Featured programs" in html
    assert 'href="/schools' in html
    assert client.get("/schools").status_code in (200, 308)


def test_swimmer_ai_still_invokes_provider_and_saves_history(app, client, monkeypatch):
    with app.app_context():
        seed_demo_coach_and_posts()
        post_id = db.session.execute(select(Post.id)).scalars().first()
    register(client)
    provider = Mock()
    provider.complete.return_value = "Ask the coach about the target time."
    monkeypatch.setattr(PatriotAIClient, "from_app_config", lambda: provider)
    token = csrf(client, f"/posts/{post_id}")
    response = client.post(f"/posts/{post_id}/ask-ai", json={"question": "Do my times fit?"},
                           headers={"X-CSRFToken": token})
    assert response.status_code == 200
    provider.complete.assert_called_once()
    with app.app_context():
        record = db.session.execute(select(AIQuestion)).scalar_one()
        assert record.question == "Do my times fit?"
        assert record.answer == provider.complete.return_value
    html = client.get(f"/posts/{post_id}").get_data(as_text=True)
    assert 'id="ai-dialog"' in html
    assert "data-ai-open" in html
    assert "Do my times fit?" in html
    assert provider.complete.return_value in html


def test_visitor_ai_has_login_prompt_without_dialog(app, client, monkeypatch):
    with app.app_context():
        seed_demo_coach_and_posts()
        post_id = db.session.execute(select(Post.id)).scalars().first()
    history = Mock(side_effect=AssertionError("Visitor history must not be loaded"))
    monkeypatch.setattr("backend.routes.posts.recent_questions", history)
    html = client.get(f"/posts/{post_id}").get_data(as_text=True)
    assert "Log in to ask AI" in html
    assert 'id="ai-dialog"' not in html
    history.assert_not_called()
