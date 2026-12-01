"""Final sprint UX for messaging: inbox Search (text + 2 filters) and Complementary view (by post)."""
import pytest

from backend.models import User, db
from backend.services.messages import (
    count_active_inbox_filters,
    group_by_post,
    parse_inbox_filters,
    search_conversations,
)
from tests.conftest import login, logout, register
from tests.test_messages import make_post, reply, send_new


@pytest.fixture
def inbox(app, client):
    """Coach Carter has two posts. Sam writes about both; Alex writes about Lakeshore only.

    Ends logged in as the coach. Returns {"lakeshore": id, "riverbend": id}.
    """
    register(client, role="coach", email="coach@example.com", name="Coach Carter")
    lakeshore = make_post(app, program="Lakeshore State")
    riverbend = make_post(app, program="Riverbend University")
    logout(client)

    register(client, email="sam@example.com", name="Sam Swimmer")
    send_new(client, lakeshore, body="Hi coach, my 100 free is 47.2.")
    send_new(client, riverbend, body="Do you have an engineering major?")
    logout(client)

    register(client, email="alex@example.com", name="Alex Diver")
    send_new(client, lakeshore, body="Interested in your sprint group.")
    logout(client)

    login(client, email="coach@example.com")
    return {"lakeshore": lakeshore, "riverbend": riverbend}


def _coach(app):
    return db.session.query(User).filter_by(email="coach@example.com").one()


# ---- parsing the URL --------------------------------------------------------------------

def test_parse_defaults():
    assert parse_inbox_filters() == {"q": "", "unread": False, "post_id": None, "view": "list"}


def test_parse_cleans_values_and_ignores_bad_ones():
    f = parse_inbox_filters(q="  sam   swimmer ", unread="1", post="7", view="by-post")
    assert f == {"q": "sam swimmer", "unread": True, "post_id": 7, "view": "by-post"}
    assert parse_inbox_filters(post="abc", view="grid")["post_id"] is None
    assert parse_inbox_filters(view="grid")["view"] == "list"


def test_search_text_is_capped():
    assert len(parse_inbox_filters(q="x" * 500)["q"]) == 100


def test_view_choice_is_not_counted_as_a_filter():
    assert count_active_inbox_filters(parse_inbox_filters(view="by-post")) == 0
    assert count_active_inbox_filters(parse_inbox_filters(q="sam", unread="1", post="3")) == 3


# ---- Search: text + two filters ---------------------------------------------------------

def test_search_matches_other_persons_name(app, client, inbox):
    with app.app_context():
        results = search_conversations(_coach(app), parse_inbox_filters(q="alex"))
        assert [c.swimmer.name for c in results] == ["Alex Diver"]


def test_search_matches_message_text_case_insensitive(app, client, inbox):
    with app.app_context():
        results = search_conversations(_coach(app), parse_inbox_filters(q="ENGINEERING"))
        assert [c.subject for c in results] == ["Riverbend University"]


def test_search_matches_program_in_subject(app, client, inbox):
    with app.app_context():
        assert len(search_conversations(_coach(app), parse_inbox_filters(q="lakeshore"))) == 2


def test_filter_by_recruiting_post(app, client, inbox):
    with app.app_context():
        results = search_conversations(_coach(app), parse_inbox_filters(post=str(inbox["riverbend"])))
        assert [c.swimmer.name for c in results] == ["Sam Swimmer"]


def test_unread_filter_hides_conversations_already_read(app, client, inbox):
    with app.app_context():
        coach = _coach(app)
        first = search_conversations(coach, parse_inbox_filters())[0]
        first_id = first.id
    client.get(f"/messages/{first_id}")  # coach opens one thread → it is read
    with app.app_context():
        unread = search_conversations(_coach(app), parse_inbox_filters(unread="1"))
        assert first_id not in [c.id for c in unread] and len(unread) == 2


def test_text_and_filters_combine(app, client, inbox):
    with app.app_context():
        f = parse_inbox_filters(q="sam", post=str(inbox["lakeshore"]))
        results = search_conversations(_coach(app), f)
        assert [(c.swimmer.name, c.subject) for c in results] == [("Sam Swimmer", "Lakeshore State")]


def test_search_never_shows_other_peoples_conversations(app, client, inbox):
    logout(client)
    login(client, email="alex@example.com")
    page = client.get("/messages/?q=engineering").get_data(as_text=True)
    assert "No conversations match" in page


# ---- Complementary view: grouped by recruiting post -------------------------------------

def test_group_by_post_puts_each_post_once_with_counts(app, client, inbox):
    with app.app_context():
        coach = _coach(app)
        groups = group_by_post(search_conversations(coach, parse_inbox_filters()), coach)
        by_name = {g["post"].program_name: g for g in groups}
        assert set(by_name) == {"Lakeshore State", "Riverbend University"}
        assert len(by_name["Lakeshore State"]["conversations"]) == 2
        assert by_name["Lakeshore State"]["unread"] == 2


def test_most_active_post_comes_first(app, client, inbox):
    with app.app_context():
        riverbend_convo = search_conversations(_coach(app), parse_inbox_filters(post=str(inbox["riverbend"])))[0].id
    reply(client, riverbend_convo, "Yes, we do!")  # Riverbend now has the newest message
    with app.app_context():
        coach = _coach(app)
        groups = group_by_post(search_conversations(coach, parse_inbox_filters()), coach)
        assert groups[0]["post"].program_name == "Riverbend University"


# ---- the inbox page ---------------------------------------------------------------------

def test_inbox_page_shows_search_and_both_views(client, inbox):
    page = client.get("/messages/").get_data(as_text=True)
    assert 'name="q"' in page and 'name="unread"' in page and 'name="post"' in page
    assert "Newest first" in page and "By recruiting post" in page
    assert "3 conversations" in page


def test_by_post_view_shows_group_headings(client, inbox):
    page = client.get("/messages/?view=by-post").get_data(as_text=True)
    assert 'class="convo-group"' in page and "Riverbend University" in page
    assert "2 conversations" in page


def test_switching_view_keeps_search(client, inbox):
    page = client.get("/messages/?q=sam&view=list").get_data(as_text=True)
    assert "view=by-post" in page and "q=sam" in page


def test_no_match_shows_clear_search(client, inbox):
    page = client.get("/messages/?q=zzzz").get_data(as_text=True)
    assert "No conversations match" in page and "Clear search" in page


def test_new_user_still_sees_first_time_empty_state(client):
    register(client, email="new@example.com")
    page = client.get("/messages/").get_data(as_text=True)
    assert "No messages yet" in page and 'name="q"' not in page
