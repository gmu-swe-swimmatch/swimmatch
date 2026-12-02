"""Account-owned swimmer profiles and additive upgrades for local SQLite databases."""
from functools import wraps

from flask import abort
from flask_login import current_user, login_required
from sqlalchemy import inspect, select, text

from backend.models import Swimmer, User, db


def upgrade_profile_schema():
    """Add ownership/fixture columns before any ORM reads of existing SQLite tables.

    create_all handles new databases, but never alters existing tables. Nullable
    columns preserve unowned legacy fixtures; unique indexes permit many NULLs.
    """
    if db.engine.dialect.name != "sqlite":
        return
    with db.engine.begin() as connection:
        inspector = inspect(connection)
        for table, column, declaration, index in (
            ("swimmers", "user_id", "INTEGER REFERENCES users(id)", "uq_swimmers_user_id"),
            ("posts", "seed_key", "VARCHAR(80)", "uq_posts_seed_key"),
        ):
            if not inspector.has_table(table):
                continue
            columns = {item["name"] for item in inspector.get_columns(table)}
            if column not in columns:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}"))
            connection.execute(text(f"CREATE UNIQUE INDEX IF NOT EXISTS {index} ON {table} ({column})"))


def new_swimmer_profile(user):
    """Return an unsaved, empty profile linked to a swimmer account.

    Callers own the transaction. Do not match profile emails or claim legacy
    rows: account names supply display names only, and all stats stay unset.
    """
    if not user.is_swimmer:
        raise ValueError("Only swimmer accounts can have swimmer profiles")
    parts = user.name.strip().split(maxsplit=1)
    return Swimmer(
        user=user,
        first_name=parts[0] if parts else "",
        last_name=parts[1] if len(parts) > 1 else "",
    )


def backfill_swimmer_profiles():
    """Create missing profiles after seeding, preserving explicitly linked stats."""
    users = db.session.scalars(
        select(User).where(User.role == "swimmer", ~User.swimmer_profile.has())
    ).all()
    for user in users:
        db.session.add(new_swimmer_profile(user))
    db.session.commit()


def swimmer_required(view):
    """Require login and swimmer role, including routes that remain stubs."""
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_swimmer:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def owned_swimmer_or_404(swimmer_id):
    """Resolve only the current account's profile; hide other profiles' IDs."""
    swimmer = db.session.scalar(
        select(Swimmer).where(Swimmer.id == swimmer_id, Swimmer.user_id == current_user.id)
    )
    if swimmer is None:
        abort(404)
    return swimmer
