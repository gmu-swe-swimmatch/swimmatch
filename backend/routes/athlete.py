"""Account-owned swimmer profile routes."""
from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from backend.models import SwimmerEventTime, db
from backend.profiles import owned_swimmer_or_404, swimmer_required
from backend.validation import validate_profile

athlete_bp = Blueprint("athlete", __name__, url_prefix="/athlete")


@athlete_bp.get("/api/<int:swimmer_id>")
@swimmer_required
def get_swimmer(swimmer_id):
    swimmer = owned_swimmer_or_404(swimmer_id)
    return jsonify(swimmer.to_dict())


@athlete_bp.post("/<int:swimmer_id>/update")
@swimmer_required
def update_swimmer(swimmer_id):
    swimmer = owned_swimmer_or_404(swimmer_id)
    data, errors = validate_profile(request.form)
    if errors:
        return render_template("profile.html", swimmer=swimmer, values=request.form, errors=errors), 400

    for code, _, row in swimmer.ordered_times():
        if code not in data["times"]:
            continue
        seconds = data["times"][code]
        if seconds is None:
            if row is not None:
                swimmer.event_times.remove(row)
        elif row is None:
            swimmer.event_times.append(SwimmerEventTime(event=code, course="SCY", time_seconds=seconds))
        else:
            row.time_seconds = seconds
    for key, value in data["fields"].items():
        setattr(swimmer, key, value)
    db.session.commit()
    flash("Profile saved.", "success")
    return redirect(url_for("pages.profile"))


@athlete_bp.post("/create")
@swimmer_required
def create_swimmer():
    # TODO: support explicit profile setup from validated form/JSON.
    return jsonify({"error": "Not implemented"}), 501


@athlete_bp.post("/<int:swimmer_id>/delete")
@swimmer_required
def delete_swimmer(swimmer_id):
    owned_swimmer_or_404(swimmer_id)
    # TODO: delete swimmer (and cascade event times).
    return jsonify({"error": "Not implemented"}), 501
