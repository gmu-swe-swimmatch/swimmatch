"""Demo fixtures behave like ordinary accounts and survive repeat startup."""
import pytest
from sqlalchemy import select

from backend.app import create_app
from backend.models import Post, Swimmer, SwimmerEventTime, User, db
from backend.seed import (
    DEMO_COACH, DEMO_SWIMMER, DEMO_SWIMMER_TIMES, FIXTURE_COACH,
    SAMPLE_POSTS, seed_if_empty,
)
from tests.conftest import csrf, login, register


def test_demo_swimmer_owns_distinct_profile_and_preserves_edits(app):
    with app.app_context():
        app.config['SEED_DEMO_ACCOUNTS'] = True
        seed_if_empty()
        user = db.session.execute(select(User).where(User.email == DEMO_SWIMMER['email'])).scalar_one()
        profile = user.swimmer_profile
        assert profile.full_name == 'Avery Bennett'
        assert {time.event: time.time_seconds for time in profile.event_times} == DEMO_SWIMMER_TIMES
        jordan = db.session.execute(select(Swimmer).where(Swimmer.first_name == 'Jordan')).scalar_one()
        assert jordan.user_id is None and jordan.id != profile.id
        profile.gpa = 3.6
        profile.event_times[0].time_seconds = 25.12
        db.session.commit()
        seed_if_empty()
        assert user.swimmer_profile.gpa == 3.6
        assert user.swimmer_profile.event_times[0].time_seconds == 25.12
        assert len(db.session.execute(select(Swimmer)).scalars().all()) == 2
        assert len(db.session.execute(select(SwimmerEventTime)).scalars().all()) == 16
    client = app.test_client()
    login(client, email=DEMO_SWIMMER['email'], password=DEMO_SWIMMER['password'])
    page = client.get('/profile').get_data(as_text=True)
    assert 'Avery Bennett' in page and 'Jordan Rivera' not in page


def test_fixture_posts_have_separate_owner_and_survive_restart(app, client):
    with app.app_context():
        app.config['SEED_DEMO_ACCOUNTS'] = True
        seed_if_empty()
        posts = db.session.execute(select(Post).order_by(Post.seed_key)).scalars().all()
        assert len(posts) == 6 and len({post.seed_key for post in posts}) == 6
        assert all("Men's Swimming" in post.program_name for post in posts)
        dana = db.session.execute(select(User).where(User.email == DEMO_COACH['email'])).scalar_one()
        fixture_coach = db.session.execute(select(User).where(User.email == FIXTURE_COACH['email'])).scalar_one()
        own = next(post for post in posts if post.coach_id == dana.id)
        other = next(post for post in posts if post.coach_id == fixture_coach.id)
        own_id, other_id = own.id, other.id
        other.message = 'Edited during QA'
        db.session.commit()
        seed_if_empty()
        assert db.session.get(Post, other_id).message == 'Edited during QA'
        assert len(db.session.execute(select(Post)).scalars().all()) == 6
    login(client, email=DEMO_COACH['email'], password=DEMO_COACH['password'])
    assert 'Manage your post' in client.get(f'/posts/{own_id}').get_data(as_text=True)
    assert 'Manage your post' not in client.get(f'/posts/{other_id}').get_data(as_text=True)
    assert client.get(f'/posts/{other_id}/edit').status_code == 403
    assert client.post(f'/posts/{other_id}/delete', data={'csrf_token': csrf(client, '/posts/')}).status_code == 403


def test_existing_posts_do_not_prevent_seeding_and_legacy_posts_are_adopted(app):
    with app.app_context():
        coach = User(name=DEMO_COACH['name'], email=DEMO_COACH['email'], role='coach')
        coach.set_password(DEMO_COACH['password'])
        db.session.add(coach)
        db.session.flush()
        legacy = Post(coach_id=coach.id, **SAMPLE_POSTS[0])
        db.session.add(legacy)
        db.session.commit()
        legacy_id = legacy.id
        app.config['SEED_DEMO_ACCOUNTS'] = True
        seed_if_empty()
        adopted = db.session.get(Post, legacy_id)
        assert adopted.seed_key == 'demo-dana-1'
        assert adopted.updated_at is None
        assert len(db.session.execute(select(Post)).scalars().all()) == 6


def test_edited_original_demo_post_is_kept_without_a_copy(app):
    with app.app_context():
        coach = User(name=DEMO_COACH['name'], email=DEMO_COACH['email'], role='coach')
        coach.set_password(DEMO_COACH['password'])
        db.session.add(coach)
        db.session.flush()
        originals = [Post(coach_id=coach.id, **data) for data in SAMPLE_POSTS]
        db.session.add_all(originals)
        db.session.commit()
        original_ids = [post.id for post in originals]
        originals[0].message = 'Edited before fixture IDs existed'
        db.session.commit()
        edited_at = originals[0].updated_at

        app.config['SEED_DEMO_ACCOUNTS'] = True
        for _ in range(2):
            seed_if_empty()
            posts = db.session.scalars(select(Post).order_by(Post.id)).all()
            dana_posts = [post for post in posts if post.coach_id == coach.id]
            assert len(posts) == 6
            assert [post.id for post in dana_posts] == original_ids
            assert dana_posts[0].message == 'Edited before fixture IDs existed'
            assert dana_posts[0].updated_at == edited_at
            assert [post.seed_key for post in dana_posts] == [None, 'demo-dana-2', 'demo-dana-3']
            assert all(post.coach.email == FIXTURE_COACH['email'] for post in posts[3:])


@pytest.mark.parametrize(('demo', 'role', 'expected_posts'), [
    (DEMO_SWIMMER, 'coach', 6),
    (DEMO_SWIMMER, 'swimmer', 6),
    (DEMO_COACH, 'swimmer', 3),
    (FIXTURE_COACH, 'coach', 3),
])
def test_startup_skips_fixtures_for_preexisting_accounts(app, client, caplog, demo, role, expected_posts):
    # The address was registered while demo seeding was disabled.
    assert register(client, name=demo['name'], email=demo['email'], role=role).status_code == 302
    with app.app_context():
        user = db.session.scalar(select(User).where(User.email == demo['email']))
        user_id, password_hash = user.id, user.password_hash
        profile_id = user.swimmer_profile.id if user.is_swimmer else None

    restarted = create_app({
        'TESTING': True,
        'SQLALCHEMY_DATABASE_URI': app.config['SQLALCHEMY_DATABASE_URI'],
        'SEED_DEMO_ACCOUNTS': True,
    })
    with restarted.app_context():
        try:
            user = db.session.scalar(select(User).where(User.email == demo['email']))
            assert (user.id, user.role, user.password_hash) == (user_id, role, password_hash)
            assert user.posts == []
            if profile_id is not None:
                assert user.swimmer_profile.id == profile_id
                assert user.swimmer_profile.event_times == []
            else:
                assert user.swimmer_profile is None
            assert len(db.session.scalars(select(Post)).all()) == expected_posts
            assert len(db.session.scalars(select(User)).all()) == 3
        finally:
            db.session.remove()
            db.engine.dispose()
    assert f"Skipping demo seed for {demo['email']}" in caplog.text


def test_demo_flag_disables_all_demo_accounts_and_posts(app):
    with app.app_context():
        seed_if_empty()
        assert db.session.execute(select(User)).first() is None
        assert db.session.execute(select(Post)).first() is None


def test_previous_demo_posts_upgrade_in_place(app):
    with app.app_context():
        app.config['SEED_DEMO_ACCOUNTS'] = True
        seed_if_empty()
        posts = {post.seed_key: post for post in db.session.scalars(select(Post))}
        legacy = posts['demo-dana-3']
        legacy_id = legacy.id
        legacy.seed_key = None
        legacy.program_name = 'Lakeshore State University Summer Long Course'
        keyed = posts['fixture-morgan-1']
        keyed.program_name = "Carolina Pines College Women's Swimming"
        keyed.target_times = {"100_BACK": 57.50}  # Custom QA edit.
        keyed.message = 'New practice schedule'
        db.session.commit()
        edited_at = keyed.updated_at

        for _ in range(2):
            seed_if_empty()
            adopted = db.session.get(Post, legacy_id)
            assert adopted.seed_key == 'demo-dana-3' and "Men's Swimming" in adopted.program_name
            assert keyed.program_name == "Carolina Pines College Men's Swimming"
            assert keyed.target_times == {"100_BACK": 57.50}
            assert keyed.message == 'New practice schedule' and keyed.updated_at == edited_at
            assert len(db.session.scalars(select(Post)).all()) == 6
