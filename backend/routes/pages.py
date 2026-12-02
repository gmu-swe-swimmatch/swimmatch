"""Server-rendered page routes."""
from flask import Blueprint, render_template, request
from flask_login import current_user
from sqlalchemy import select

from backend.models import Post, School, db
from backend.profiles import swimmer_required
from backend.routes.schools import (
    DIVISIONS,
    available_states,
    compute_match_score,
    search_schools,
)

pages_bp = Blueprint("pages", __name__)


def current_swimmer():
    if not current_user.is_authenticated or not current_user.is_swimmer:
        return None
    return current_user.swimmer_profile


@pages_bp.get("/")
def index():
    swimmer = current_swimmer()
    featured = search_schools()[:3]
    results = [{"school": s, "score": compute_match_score(swimmer, s)} for s in featured]
    recent_posts = db.session.execute(
        select(Post).order_by(Post.created_at.desc(), Post.id.desc()).limit(3)
    ).scalars().all()
    return render_template(
        "index.html", featured=results, school_count=len(search_schools()), recent_posts=recent_posts
    )


@pages_bp.get("/profile")
@swimmer_required
def profile():
    return render_template("profile.html", swimmer=current_swimmer())


@pages_bp.get("/schools")
def schools():
    filters = {
        "q": request.args.get("q", ""),
        "division": request.args.get("division", ""),
        "state": request.args.get("state", ""),
    }
    swimmer = current_swimmer()
    matches = search_schools(filters["q"], filters["division"], filters["state"])
    results = [{"school": s, "score": compute_match_score(swimmer, s)} for s in matches]
    return render_template(
        "schools.html",
        results=results,
        filters=filters,
        divisions=DIVISIONS,
        states=available_states(),
    )


@pages_bp.get("/schools/<int:school_id>")
def school_detail(school_id):
    school = db.get_or_404(School, school_id)
    swimmer = current_swimmer()
    my_times = swimmer.times_by_event() if swimmer else {}
    gender = swimmer.gender if swimmer else "M"

    rows = []
    for code, label, standard in school.ordered_standards(gender):
        mine = my_times.get(code)
        gap = round(mine - standard.recruit_time, 2) if (mine and standard) else None
        rows.append({"label": label, "mine": mine, "standard": standard, "gap": gap})

    return render_template(
        "school_detail.html",
        school=school,
        swimmer=swimmer,
        rows=rows,
        score=compute_match_score(swimmer, school),
    )
