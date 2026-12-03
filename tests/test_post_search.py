"""Browse / filter coach posts: business logic in backend/services/posts.py."""
import pytest

from backend.models import Post, User, db
from backend.services.posts import (
    available_grad_years,
    count_active_filters,
    parse_post_filters,
    search_posts,
)


def _add_posts(app):
    """Two coaches sharing a board, with overlapping events and different filters."""
    with app.app_context():
        coach = User(name="Coach Taylor Reed", email="coach@example.com", role="coach")
        coach.set_password("password123")
        other = User(name="Coach Kim Lane", email="lane@example.com", role="coach", password_hash="unused")
        db.session.add_all([coach, other])
        db.session.flush()
        for author, program, division, course, year, events in [
            (coach, "Riverbend", "NCAA D2", "SCY", 2027, ["100_BACK", "200_FREE"]),
            (coach, "Northfield Relay Openings", "NCAA D2", "LCM", 2028, ["200_FREE"]),
            (other, "Lakeshore", "NCAA D3", "SCY", 2027, ["100_BACK"]),
        ]:
            db.session.add(Post(
                coach_id=author.id, program_name=program, division=division, course=course,
                grad_year=year, message="Recruiting.", recruiting_events=events,
                target_times={},
            ))
        db.session.commit()


# ---- parse_post_filters -------------------------------------------------------------------

def test_parse_keeps_valid_values():
    assert parse_post_filters("NCAA D2", "scy", "2027") == {
        "division": "NCAA D2", "course": "SCY", "grad_year": 2027,
    }


def test_parse_treats_unknown_values_as_all():
    assert parse_post_filters("Made Up", "XYZ", "soon") == {
        "division": "", "course": "", "grad_year": None,
    }


def test_count_active_filters():
    assert count_active_filters(parse_post_filters()) == 0
    assert count_active_filters(parse_post_filters("NCAA D2", "", "2027")) == 2


# ---- search_posts / available_grad_years --------------------------------------------------

def test_no_filters_returns_every_post(app):
    _add_posts(app)
    with app.app_context():
        assert len(search_posts(parse_post_filters())) == 3


def test_filters_combine(app):
    _add_posts(app)
    with app.app_context():
        names = [p.program_name for p in search_posts(parse_post_filters("NCAA D2", "SCY", "2027"))]
        assert names == ["Riverbend"]


def test_available_grad_years_are_distinct_and_sorted(app):
    _add_posts(app)
    with app.app_context():
        assert available_grad_years() == [2027, 2028]


# ---- the browse page still works through the route ----------------------------------------

def test_browse_page_shows_filtered_posts(app, client):
    _add_posts(app)
    html = client.get("/posts/?division=NCAA+D3").get_data(as_text=True)
    assert "Lakeshore" in html and "Riverbend" not in html


@pytest.mark.parametrize(("query", "expected"), [
    ("200 free", ["Northfield Relay Openings", "Riverbend"]),
    ("  100   BACK  ", ["Lakeshore", "Riverbend"]),
    ("200 freestyle", ["Northfield Relay Openings", "Riverbend"]),
    ("lay open", ["Northfield Relay Openings"]),
    ("r REED", ["Northfield Relay Openings", "Riverbend"]),
    ("Recruiting.", []),  # The message body is outside the search fields.
    ("%", []),
    ("_", []),
])
def test_text_search(app, query, expected):
    _add_posts(app)
    with app.app_context():
        assert [p.program_name for p in search_posts(parse_post_filters(), query)] == expected


def test_browse_search_combines_with_filters(app, client):
    _add_posts(app)
    html = client.get("/posts/", query_string={"q": "100 back", "division": "NCAA D3"}).get_data(as_text=True)
    assert 'name="q" value="100 back"' in html
    assert "Lakeshore" in html and "Riverbend" not in html and "Northfield" not in html
    empty = client.get("/posts/?q=nonexistent").get_data(as_text=True)
    assert "No matching posts" in empty and "Show all posts" in empty
