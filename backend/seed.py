"""Seed sample data so the pages render on first run.

All schools, people and times below are FICTIONAL placeholders.
"""
from datetime import date

from flask import current_app
from sqlalchemy import select, update

from backend.models import Post, School, SchoolEventStandard, Swimmer, SwimmerEventTime, User, db
from backend.models.user import ROLE_COACH, ROLE_SWIMMER

# Baseline men's SCY recruiting times (seconds) for a strong D1 program.
# Each sample school scales these by a factor so standards look realistic.
BASE_RECRUIT_TIMES = {
    "50_FREE": 20.40,
    "100_FREE": 44.60,
    "200_FREE": 97.80,
    "500_FREE": 263.50,
    "100_BACK": 48.60,
    "100_BREAST": 54.90,
    "100_FLY": 48.10,
    "200_IM": 108.90,
}
WALKON_MULTIPLIER = 1.035

SAMPLE_SCHOOLS = [
    {
        "name": "Lakeshore State University", "short_name": "LSU", "city": "Milwaukee", "state": "WI",
        "division": "NCAA D1", "conference": "Great Lakes Athletic", "enrollment": 31000,
        "avg_gpa": 3.7, "acceptance_rate": 0.58, "roster_size": 34, "primary_color": "#0a1f3c",
        "pool": "50m x 25yd natatorium, 10 lanes", "factor": 1.00,
        "description": "A large public research university with a nationally ranked distance group "
                       "and a strong engineering school.",
    },
    {
        "name": "Pacific Crest University", "short_name": "PCU", "city": "Monterey", "state": "CA",
        "division": "NCAA D1", "conference": "Coastal Pacific", "enrollment": 18500,
        "avg_gpa": 3.85, "acceptance_rate": 0.31, "roster_size": 28, "primary_color": "#1b4f72",
        "pool": "Outdoor 50m pool, year-round training", "factor": 0.985,
        "description": "Sprint-focused program with outdoor training and a top marine-science department.",
    },
    {
        "name": "Red Mesa University", "short_name": "RMU", "city": "Tucson", "state": "AZ",
        "division": "NCAA D1", "conference": "Desert Southwest", "enrollment": 26000,
        "avg_gpa": 3.5, "acceptance_rate": 0.72, "roster_size": 30, "primary_color": "#9c3b2b",
        "pool": "Outdoor 50m + indoor diving well", "factor": 1.025,
        "description": "Altitude-adjacent training base known for developing IMers and backstrokers.",
    },
    {
        "name": "Carolina Pines College", "short_name": "CPC", "city": "Asheville", "state": "NC",
        "division": "NCAA D2", "conference": "Blue Ridge Conference", "enrollment": 7200,
        "avg_gpa": 3.45, "acceptance_rate": 0.68, "roster_size": 26, "primary_color": "#1f5d4c",
        "pool": "25yd x 8 lanes, renovated 2022", "factor": 1.055,
        "description": "Close-knit mountain campus with consistent conference titles and small class sizes.",
    },
    {
        "name": "Gulf Coast A&M", "short_name": "GCA", "city": "Corpus Christi", "state": "TX",
        "division": "NCAA D2", "conference": "Gulf South Coastal", "enrollment": 11800,
        "avg_gpa": 3.3, "acceptance_rate": 0.79, "roster_size": 29, "primary_color": "#b5651d",
        "pool": "Outdoor 50m, covered for winter", "factor": 1.065,
        "description": "Growing program with generous athletic aid and a strong sprint free group.",
    },
    {
        "name": "Hudson Valley Institute of Technology", "short_name": "HVT", "city": "Troy", "state": "NY",
        "division": "NCAA D3", "conference": "Empire Athletic", "enrollment": 6900,
        "avg_gpa": 3.9, "acceptance_rate": 0.42, "roster_size": 32, "primary_color": "#7a1f2b",
        "pool": "25yd x 8 lanes", "factor": 1.085,
        "description": "Rigorous STEM institute where the team GPA routinely tops 3.5.",
    },
    {
        "name": "Northwoods College", "short_name": "NWC", "city": "Duluth", "state": "MN",
        "division": "NCAA D3", "conference": "North Star Collegiate", "enrollment": 3100,
        "avg_gpa": 3.6, "acceptance_rate": 0.64, "roster_size": 24, "primary_color": "#2e4a3a",
        "pool": "25yd x 6 lanes, new facility planned", "factor": 1.11,
        "description": "Liberal-arts college on Lake Superior with a welcoming, development-first culture.",
    },
    {
        "name": "Bluegrass Christian College", "short_name": "BCC", "city": "Lexington", "state": "KY",
        "division": "NAIA", "conference": "Mid-South Aquatics", "enrollment": 2400,
        "avg_gpa": 3.4, "acceptance_rate": 0.81, "roster_size": 22, "primary_color": "#283c8c",
        "pool": "25yd x 8 lanes", "factor": 1.10,
        "description": "NAIA contender with flexible scholarship packaging and a strong nursing program.",
    },
]

SAMPLE_SWIMMER = {
    "first_name": "Jordan", "last_name": "Rivera", "email": "jordan.rivera@example.com",
    "gender": "M", "grad_year": 2027, "hometown": "Naperville", "state": "IL",
    "club_team": "Prairie Aquatic Club", "high_school": "Naperville Central HS",
    "gpa": 3.72, "intended_major": "Mechanical Engineering",
    "bio": "Sprint/mid-distance freestyler and IMer. Looking for a strong engineering school "
           "with a team that trains year-round.",
}
SAMPLE_SWIMMER_TIMES = {
    "50_FREE": 21.10,
    "100_FREE": 46.20,
    "200_FREE": 101.80,
    "500_FREE": 278.50,
    "100_BACK": 51.40,
    "100_BREAST": 58.90,
    "100_FLY": 50.20,
    "200_IM": 113.60,
}


def seed_if_empty():
    """Insert sample schools and one sample swimmer if the tables are empty."""
    if db.session.execute(select(School).limit(1)).first() is None:
        for data in SAMPLE_SCHOOLS:
            data = dict(data)
            factor = data.pop("factor")
            school = School(website="#", **data)
            for event, base in BASE_RECRUIT_TIMES.items():
                recruit = round(base * factor, 2)
                school.standards.append(
                    SchoolEventStandard(
                        event=event,
                        gender="M",
                        recruit_time=recruit,
                        walkon_time=round(recruit * WALKON_MULTIPLIER, 2),
                    )
                )
            db.session.add(school)

    if db.session.execute(select(Swimmer).limit(1)).first() is None:
        swimmer = Swimmer(**SAMPLE_SWIMMER)
        for event, seconds in SAMPLE_SWIMMER_TIMES.items():
            swimmer.event_times.append(
                SwimmerEventTime(
                    event=event,
                    time_seconds=seconds,
                    course="SCY",
                    meet_name="Winter Sectionals (sample)",
                    swum_on=date(2026, 3, 14),
                )
            )
        db.session.add(swimmer)

    db.session.commit()

    if current_app.config.get("SEED_DEMO_ACCOUNTS", False):
        seed_demo_coach_and_posts()
        seed_demo_swimmer()


# --- Demo accounts + recruiting posts -----------------------------------------------------
# Local-development credentials only (documented in README). Disable with SWIMMATCH_SEED_DEMO=0.
DEMO_COACH = {"name": "Coach Dana Whitfield", "email": "coach@swimmatch.test", "password": "SwimCoach2026!"}
DEMO_SWIMMER = {"name": "Avery Bennett", "email": "swimmer@swimmatch.test", "password": "SwimSwimmer2026!"}

FIXTURE_COACH = {"name": "Coach Morgan Ellis", "email": "fixtures-coach@swimmatch.test", "password": "SwimFixtures2026!"}

DEMO_SWIMMER_PROFILE = {
    "first_name": "Avery", "last_name": "Bennett", "email": DEMO_SWIMMER["email"],
    "gender": "F", "grad_year": 2028, "hometown": "Fairfax", "state": "VA",
    "club_team": "Fairfax Aquatics", "high_school": "Fairfax High School",
    "gpa": 3.85, "intended_major": "Computer Science",
    "bio": "Backstroke and freestyle swimmer exploring college programs with strong academics.",
}
DEMO_SWIMMER_TIMES = {
    "50_FREE": 24.80, "100_FREE": 53.60, "200_FREE": 116.40, "500_FREE": 313.20,
    "100_BACK": 58.30, "100_BREAST": 69.10, "100_FLY": 60.40, "200_IM": 131.70,
}

SAMPLE_POSTS = [
    {
        "program_name": "Lakeshore State University Men's Swimming",
        "division": "NCAA D1",
        "course": "SCY",
        "grad_year": 2027,
        "recruiting_events": ["50_FREE", "100_FREE", "100_FLY"],
        "target_times": {"50_FREE": 20.40, "100_FREE": 44.60, "100_FLY": 48.10},
        "message": "We're building our sprint group for the class of 2027. Looking for athletes who can "
                   "contribute on relays right away and who want a strong engineering or business program. "
                   "Send us your best times and your most recent meet results.",
    },
    {
        "program_name": "Lakeshore State University Men's Swimming",
        "division": "NCAA D1",
        "course": "SCY",
        "grad_year": 2028,
        "recruiting_events": ["500_FREE", "200_FREE", "200_IM"],
        "target_times": {"500_FREE": 263.50, "200_FREE": 97.80, "200_IM": 108.90},
        "message": "Our distance group is one of the best in the conference. For 2028 we want mid-distance "
                   "and distance freestylers who love aerobic work and are still improving quickly.",
    },
    {
        "program_name": "Lakeshore State University Men's Swimming - Summer Long Course",
        "division": "NCAA D1",
        "course": "LCM",
        "grad_year": 2027,
        "recruiting_events": ["100_BACK", "100_BREAST"],
        "target_times": {"100_BACK": 56.50, "100_BREAST": 63.20},
        "message": "Stroke specialists: we evaluate long course times too. If your best swims came this "
                   "summer, post them in LCM and we'll take a look.",
    },
]


FIXTURE_POSTS = [
    {
        "program_name": "Carolina Pines College Men's Swimming", "division": "NCAA D2",
        "course": "SCY", "grad_year": 2028, "recruiting_events": ["100_BACK", "200_IM"],
        "target_times": {"100_BACK": 51.27, "200_IM": 114.89},
        "message": "Seeking backstroke and IM swimmers who value small classes and team leadership.",
    },
    {
        "program_name": "Northwoods College Men's Swimming", "division": "NCAA D3",
        "course": "SCY", "grad_year": 2027, "recruiting_events": ["200_FREE", "500_FREE"],
        "target_times": {"200_FREE": 108.56, "500_FREE": 292.49},
        "message": "Distance swimmers: tell us about your training and academic interests.",
    },
    {
        "program_name": "Bluegrass Christian College Men's Swimming - Summer Recruiting", "division": "NAIA",
        "course": "LCM", "grad_year": 2029, "recruiting_events": ["50_FREE", "100_FLY"],
        "target_times": {"50_FREE": 24.50, "100_FLY": 58.00},
        "message": "We welcome long-course results from sprint freestyle and butterfly prospects.",
    },
]


# Previous fixture values allow existing boards to upgrade in place and keep QA edits.
PREVIOUS_POST_FIELDS = {
    "demo-dana-3": {"program_name": "Lakeshore State University Summer Long Course"},
    "fixture-morgan-1": {
        "program_name": "Carolina Pines College Women's Swimming",
        "target_times": {"100_BACK": 58.00, "200_IM": 130.00},
    },
    "fixture-morgan-2": {
        "program_name": "Northwoods College Women's Swimming",
        "target_times": {"200_FREE": 118.00, "500_FREE": 320.00},
    },
    "fixture-morgan-3": {
        "program_name": "Bluegrass Christian College Summer Recruiting",
        "target_times": {"50_FREE": 28.00, "100_FLY": 66.00},
    },
}


def _seed_demo_user(data, role):
    """Reuse a known demo login, or skip an email already held by another account."""
    user = db.session.scalar(select(User).where(User.email == data["email"]))
    if user is None:
        user = User(name=data["name"], email=data["email"], role=role)
        user.set_password(data["password"])
        db.session.add(user)
        db.session.flush()
    elif user.role != role or user.name != data["name"] or not user.check_password(data["password"]):
        # The email may have been registered before demo seeding was enabled.
        current_app.logger.warning("Skipping demo seed for %s because the address is already in use.", data["email"])
        return None
    return user


def _seed_posts(coach, prefix, fixtures, *, adopt_legacy=False):
    fixtures_by_key = {f"{prefix}-{index}": data for index, data in enumerate(fixtures, start=1)}
    keyed_posts = {
        post.seed_key: post for post in db.session.scalars(select(Post).where(Post.seed_key.in_(fixtures_by_key)))
    }
    legacy_posts = []
    if adopt_legacy:
        legacy_posts = db.session.scalars(
            select(Post).where(Post.coach_id == coach.id, Post.seed_key.is_(None)).order_by(Post.id)
        ).all()

    missing = {}
    for seed_key, data in fixtures_by_key.items():
        previous = PREVIOUS_POST_FIELDS.get(seed_key, {})
        post = keyed_posts.get(seed_key)
        changes = {}
        if post is None:
            # Untagged originals can match either version of the shipped fixture.
            for candidate in legacy_posts:
                fields = {field: getattr(candidate, field) for field in data}
                if fields == data or fields == {**data, **previous}:
                    post = candidate
                    break
            if post is None:
                missing[seed_key] = data
                continue
            legacy_posts.remove(post)
            changes["seed_key"] = seed_key
        if post.coach_id != coach.id:
            continue
        for field, old_value in previous.items():
            if getattr(post, field) == old_value:
                changes[field] = data[field]
        if changes:
            # Retain the coach's modification timestamp when refreshing fixture data.
            db.session.execute(
                update(Post).where(Post.id == post.id).values(**changes, updated_at=Post.updated_at)
            )

    if legacy_posts and missing:
        # The original seed stored no identifier. An unmatched post could be an edited fixture.
        current_app.logger.warning("Skipping unmatched original demo posts to preserve existing QA posts.")
        return
    db.session.add_all(Post(coach_id=coach.id, seed_key=key, **data) for key, data in missing.items())


def seed_demo_coach_and_posts():
    """Seed missing demo posts when they can be identified without duplicating existing ones."""
    coach = _seed_demo_user(DEMO_COACH, ROLE_COACH)
    if coach is not None:
        _seed_posts(coach, "demo-dana", SAMPLE_POSTS, adopt_legacy=True)
    fixture_coach = _seed_demo_user(FIXTURE_COACH, ROLE_COACH)
    if fixture_coach is not None:
        _seed_posts(fixture_coach, "fixture-morgan", FIXTURE_POSTS)
    db.session.commit()


def seed_demo_swimmer():
    """Create Avery's account and owned profile if missing, preserving existing QA edits."""
    user = _seed_demo_user(DEMO_SWIMMER, ROLE_SWIMMER)
    if user is None:
        return
    profile = db.session.execute(select(Swimmer).where(Swimmer.user_id == user.id)).scalars().first()
    if profile is None:
        profile = Swimmer(user_id=user.id, **DEMO_SWIMMER_PROFILE)
        for event, seconds in DEMO_SWIMMER_TIMES.items():
            profile.event_times.append(SwimmerEventTime(
                event=event, time_seconds=seconds, course="SCY",
                meet_name="Spring Invitational (sample)", swum_on=date(2026, 4, 18),
            ))
        db.session.add(profile)
    db.session.commit()
