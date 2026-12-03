"""Profile editing, ownership, and non-destructive SQLite upgrades."""
import sqlite3
from datetime import date

import pytest
from sqlalchemy import event, inspect, select
from sqlalchemy.exc import IntegrityError

from backend.app import create_app
from backend.models import Swimmer, SwimmerEventTime, User, db
from backend.profiles import backfill_swimmer_profiles, new_swimmer_profile, upgrade_profile_schema
from tests.conftest import csrf, logout, register


def profile_id(app, email="swimmer@example.com"):
    with app.app_context():
        user = db.session.scalar(select(User).where(User.email == email))
        return user.swimmer_profile.id


def test_registration_creates_empty_linked_profile(app, client):
    register(client, name="Avery Example")
    with app.app_context():
        user = db.session.scalar(select(User).where(User.email == "swimmer@example.com"))
        swimmer = user.swimmer_profile
        assert swimmer.user is user
        assert (swimmer.first_name, swimmer.last_name) == ("Avery", "Example")
        assert swimmer.gpa is None and swimmer.grad_year is None
        assert swimmer.email is None and swimmer.times_by_event() == {}
    body = client.get("/profile").get_data(as_text=True)
    assert "Avery Example" in body
    assert 'value="None"' not in body
    assert "Class of None" not in body


def test_single_name_profile_and_coach_registration(app, client):
    register(client, name="Avery")
    swimmer_id = profile_id(app)
    with app.app_context():
        assert db.session.get(Swimmer, swimmer_id).last_name == ""
    logout(client)
    register(client, role="coach", email="coach@example.com")
    with app.app_context():
        coach = db.session.scalar(select(User).where(User.role == "coach"))
        assert coach.swimmer_profile is None


def test_two_accounts_and_legacy_profile_never_cross(app, client):
    with app.app_context():
        legacy = db.session.scalar(select(Swimmer).order_by(Swimmer.id))
        legacy_id = legacy.id
        assert legacy.user_id is None
    register(client, name="First Owner")
    first_id = profile_id(app)
    logout(client)
    register(client, name="Second Owner", email="second@example.com")
    second_id = profile_id(app, "second@example.com")
    body = client.get("/profile").get_data(as_text=True)
    assert "Second Owner" in body and "First Owner" not in body and "Jordan" not in body
    assert client.get(f"/athlete/api/{second_id}").status_code == 200
    assert client.get(f"/api/schools/match/{second_id}").status_code == 200
    token = csrf(client, "/profile")
    for swimmer_id in (first_id, legacy_id, 999999):
        assert client.get(f"/athlete/api/{swimmer_id}").status_code == 404
        assert client.get(f"/api/schools/match/{swimmer_id}").status_code == 404
        for action in ("update", "delete"):
            assert client.post(f"/athlete/{swimmer_id}/{action}", data={"csrf_token": token}).status_code == 404


@pytest.mark.parametrize("role, expected", [(None, 302), ("coach", 403)])
def test_profile_and_api_role_guards(app, client, role, expected):
    if role:
        register(client, role=role)
    with app.app_context():
        swimmer_id = db.session.scalar(select(Swimmer.id))
    for path in ("/profile", f"/athlete/api/{swimmer_id}", f"/api/schools/match/{swimmer_id}"):
        assert client.get(path).status_code == expected
    token = csrf(client, "/posts/" if role else "/login")
    for path in ("/athlete/create", f"/athlete/{swimmer_id}/update", f"/athlete/{swimmer_id}/delete"):
        assert client.post(path, data={"csrf_token": token}).status_code == expected


def test_profile_form_saves_and_displays_edits_without_changing_account(app, client):
    register(client)
    swimmer_id = profile_id(app)
    data = {
        "csrf_token": csrf(client, "/profile"), "first_name": " Sam ", "last_name": "Lee",
        "grad_year": "2030", "gpa": "0", "club_team": " Pool Club ", "high_school": "East HS",
        "intended_major": "Biology", "time_50_FREE": "21.10", "time_200_FREE": "1:41.80",
        "user_id": "99999", "role": "coach", "email": "new@example.com", "time_UNKNOWN": "22.22",
    }
    response = client.post(f"/athlete/{swimmer_id}/update", data=data, follow_redirects=True)
    assert response.status_code == 200 and response.request.path == "/profile"
    body = response.get_data(as_text=True)
    for text in ("Profile saved.", "Sam Lee", "Pool Club", "East HS", "Biology", "21.10", "1:41.80"):
        assert text in body
    assert "Draft · not saved" not in body
    assert client.get(f"/athlete/api/{swimmer_id}").json == {
        "id": swimmer_id, "name": "Sam Lee", "grad_year": 2030, "gpa": 0,
        "club_team": "Pool Club", "times_scy": {"50_FREE": 21.1, "200_FREE": 101.8},
    }
    with app.app_context():
        swimmer = db.session.get(Swimmer, swimmer_id)
        assert swimmer.user.name == "Test Swimmer" and swimmer.user.is_swimmer
        assert swimmer.email is None and swimmer.user.email == "swimmer@example.com"


def test_profile_update_edits_and_clears_only_submitted_scy_rows(app, client):
    register(client, name="Sam")
    swimmer_id = profile_id(app)
    with app.app_context():
        swimmer = db.session.get(Swimmer, swimmer_id)
        swimmer.club_team, swimmer.gpa, swimmer.grad_year = "Old club", 3.8, 2031
        rows = [SwimmerEventTime(event=code, course=course, time_seconds=seconds,
                                 meet_name="Finals", swum_on=date(2026, 3, 1))
                for code, course, seconds in (("50_FREE", "SCY", 25), ("50_FREE", "LCM", 28),
                                              ("100_FREE", "SCY", 55), ("200_FREE", "SCY", 115))]
        swimmer.event_times.extend(rows)
        db.session.commit()
        scy_id = rows[0].id
    data = {"csrf_token": csrf(client, "/profile"), "time_50_FREE": "24.5", "time_100_FREE": "",
            "club_team": "  ", "gpa": "", "grad_year": "", "last_name": ""}
    for _ in range(2):
        assert client.post(f"/athlete/{swimmer_id}/update", data=data).status_code == 302
    with app.app_context():
        swimmer = db.session.get(Swimmer, swimmer_id)
        assert swimmer.first_name == "Sam" and swimmer.last_name == ""
        assert swimmer.gpa is None and swimmer.grad_year is None and swimmer.club_team is None
        assert {(t.event, t.course): t.time_seconds for t in swimmer.event_times} == {
            ("50_FREE", "SCY"): 24.5, ("50_FREE", "LCM"): 28, ("200_FREE", "SCY"): 115,
        }
        scy = db.session.get(SwimmerEventTime, scy_id)
        assert (scy.meet_name, scy.swum_on) == ("Finals", date(2026, 3, 1))


@pytest.mark.parametrize("field,value", [
    ("first_name", " "), ("last_name", "x" * 81), ("club_team", "x" * 121),
    ("high_school", "x" * 121), ("intended_major", "x" * 121), ("grad_year", "2030.5"),
    ("grad_year", "2023"), ("grad_year", "2036"), ("gpa", "5.01"), ("gpa", "-0.01"),
    ("gpa", "NaN"), ("gpa", "inf"), ("gpa", "3.456"), ("time_200_FREE", "1:60.00"),
    ("time_200_FREE", "not a time"), ("time_200_FREE", "0.00"),
])
def test_invalid_profile_keeps_draft_without_saving_any_edits(app, client, field, value):
    register(client)
    swimmer_id = profile_id(app)
    url = f"/athlete/{swimmer_id}/update"
    token = csrf(client, "/profile")
    assert client.post(url, data={"csrf_token": token, "time_50_FREE": "24.80"}).status_code == 302
    response = client.post(url, data={"csrf_token": token, "high_school": "Draft school",
                                      "time_50_FREE": "", "time_100_FREE": "51.25", field: value})
    assert response.status_code == 400
    body = response.get_data(as_text=True)
    assert 'role="alert"' in body and f'href="#{field}"' in body and 'value="51.25"' in body
    with app.app_context():
        swimmer = db.session.get(Swimmer, swimmer_id)
        assert swimmer.high_school is None and swimmer.times_by_event() == {"50_FREE": 24.8}


def test_profile_update_requires_csrf(app, client):
    register(client)
    swimmer_id = profile_id(app)
    assert client.post(f"/athlete/{swimmer_id}/update", data={"first_name": "Changed"}).status_code == 400
    assert client.get(f"/athlete/api/{swimmer_id}").json["name"] == "Test Swimmer"


def test_create_delete_remain_unimplemented(app, client):
    register(client)
    swimmer_id = profile_id(app)
    token = csrf(client, "/profile")
    assert client.post("/athlete/create", data={"csrf_token": token}).status_code == 501
    assert client.post(f"/athlete/{swimmer_id}/delete", data={"csrf_token": token}).status_code == 501
    assert client.get(f"/athlete/api/{swimmer_id}").status_code == 200


def test_missing_profile_does_not_fall_back_to_legacy(app, client):
    register(client)
    swimmer_id = profile_id(app)
    with app.app_context():
        db.session.delete(db.session.get(Swimmer, swimmer_id))
        db.session.commit()
    body = client.get("/profile").get_data(as_text=True)
    assert "No swimmer profile yet" in body and "profile setup" in body
    assert "Delete" not in body and "Jordan" not in body
    assert client.get(f"/athlete/api/{swimmer_id}").status_code == 404


def test_backfill_is_idempotent_does_not_claim_email_matches(app):
    with app.app_context():
        legacy = db.session.scalar(select(Swimmer))
        user = User(name="Existing Swimmer", email=legacy.email, role="swimmer", password_hash="unused")
        other = User(name="Another Swimmer", email="another@example.com", role="swimmer", password_hash="unused")
        coach = User(name="Coach", email="coach@example.com", role="coach", password_hash="unused")
        db.session.add_all([user, other, coach])
        db.session.commit()
        backfill_swimmer_profiles()
        first_id = user.swimmer_profile.id
        assert legacy.user_id is None and first_id != legacy.id
        assert user.swimmer_profile.full_name == "Existing Swimmer"
        assert other.swimmer_profile.id != first_id and coach.swimmer_profile is None
        backfill_swimmer_profiles()
        assert user.swimmer_profile.id == first_id
        db.session.add(new_swimmer_profile(user))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_existing_sqlite_schema_upgrades_before_seed_and_backfills(tmp_path):
    path = tmp_path / "legacy.db"
    # Reproduce original tables by removing only the new ownership/fixture
    # columns from the model DDL; all legacy data is written with sqlite3.
    from sqlalchemy.schema import CreateTable
    from sqlalchemy.dialects import sqlite
    from backend.models import Post
    with sqlite3.connect(path) as connection:
        for model, new_column in ((User, None), (Swimmer, "user_id"), (Post, "seed_key")):
            ddl = str(CreateTable(model.__table__).compile(dialect=sqlite.dialect()))
            if new_column:
                lines = [line for line in ddl.splitlines() if new_column not in line]
                ddl = "\n".join(lines).replace(", \n)", "\n)").replace(",\n)", "\n)")
            connection.execute(ddl)
        connection.execute("INSERT INTO users (name,email,password_hash,role) VALUES ('Legacy Account','legacy@example.com','unused','swimmer')")
        connection.execute("INSERT INTO swimmers (first_name,last_name,email) VALUES ('Jordan','Legacy','legacy@example.com')")
    config = {"TESTING": True, "SEED_DEMO_ACCOUNTS": False, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}"}
    for _ in range(2):
        application = create_app(config)
        with application.app_context():
            upgrade_profile_schema()
            columns = {column["name"] for column in inspect(db.engine).get_columns("swimmers")}
            assert "user_id" in columns
            assert "seed_key" in {column["name"] for column in inspect(db.engine).get_columns("posts")}
            legacy = db.session.get(Swimmer, 1)
            user = db.session.get(User, 1)
            assert legacy.user_id is None
            assert user.swimmer_profile.full_name == "Legacy Account"
            assert db.session.query(Swimmer).filter(Swimmer.user_id == user.id).count() == 1
            assert user.swimmer_profile.gpa is None
            db.session.remove()
            db.engine.dispose()


def test_registration_rolls_back_account_when_profile_insert_fails(app, client):
    def fail_profile_insert(mapper, connection, target):
        raise IntegrityError("profile insert", {}, Exception("forced constraint failure"))

    event.listen(Swimmer, "before_insert", fail_profile_insert)
    try:
        assert register(client).status_code == 400
    finally:
        event.remove(Swimmer, "before_insert", fail_profile_insert)
    with app.app_context():
        assert db.session.scalar(select(User).where(User.email == "swimmer@example.com")) is None
        assert db.session.query(Swimmer).filter(Swimmer.user_id.is_not(None)).count() == 0
