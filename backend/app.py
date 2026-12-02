"""Flask application factory for SwimMatch."""
import os
from datetime import date

from flask import Flask, render_template

from backend.models import EVENTS, EVENT_LABELS, db

BACKEND_DIR = os.path.abspath(os.path.dirname(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)


def format_swim_time(seconds):
    """Render a time in seconds as a swim-meet string, e.g. 101.8 -> '1:41.80'."""
    if seconds is None:
        return "—"
    minutes, secs = divmod(round(seconds, 2), 60)
    if minutes:
        return f"{int(minutes)}:{secs:05.2f}"
    return f"{secs:.2f}"


def format_time_gap(seconds):
    """Render a signed difference in seconds, e.g. -0.42 or +1.10."""
    if seconds is None:
        return "—"
    return f"{seconds:+.2f}"


def _database_uri():
    db_path = os.environ.get("SWIMMATCH_DB_PATH", "swim.db")
    if not os.path.isabs(db_path):
        db_path = os.path.join(PROJECT_ROOT, db_path)
    return f"sqlite:///{db_path}"


def create_app(test_config=None):
    app = Flask(
        __name__,
        template_folder="../frontend/pages",
        static_folder="../frontend/static",
        static_url_path="/static",
    )
    app.config.from_mapping(
        # Local-only default; nothing here is sensitive. Override via .env if you like.
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-not-secret"),
        SQLALCHEMY_DATABASE_URI=_database_uri(),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        # Seed the demo coach account + sample posts on an empty DB. Turn off outside local dev.
        SEED_DEMO_ACCOUNTS=os.environ.get("SWIMMATCH_SEED_DEMO", "1") == "1",
        # Failed-login throttle: this many failures per IP + email within the window -> 429.
        LOGIN_MAX_FAILURES=int(os.environ.get("SWIMMATCH_LOGIN_MAX_FAILURES", "5")),
        LOGIN_WINDOW_SECONDS=int(os.environ.get("SWIMMATCH_LOGIN_WINDOW_SECONDS", "900")),
        # Patriot AI API project (see backend/services/ai_client.py). Unset = assistant shows "not set up".
        PATRIOT_AI_BASE_URL=os.environ.get("PATRIOT_AI_BASE_URL", ""),
        PATRIOT_AI_API_KEY=os.environ.get("PATRIOT_AI_API_KEY", ""),
        PATRIOT_AI_MODEL=os.environ.get("PATRIOT_AI_MODEL", ""),
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    from backend.security import init_security

    init_security(app)

    from backend.routes import register_blueprints

    register_blueprints(app)

    app.add_template_filter(format_swim_time, "swimtime")
    app.add_template_filter(format_time_gap, "timegap")

    @app.context_processor
    def inject_globals():
        return {
            "EVENTS": EVENTS,
            "EVENT_LABELS": EVENT_LABELS,
            "current_year": date.today().year,
        }

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("403.html"), 403

    with app.app_context():
        db.create_all()
        from backend.profiles import backfill_swimmer_profiles, upgrade_profile_schema
        from backend.seed import seed_if_empty

        upgrade_profile_schema()
        seed_if_empty()
        backfill_swimmer_profiles()

    return app
