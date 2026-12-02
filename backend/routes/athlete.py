"""Swimmer profile CRUD — stubbed for the scaffold."""
from flask import Blueprint, flash, jsonify, redirect, url_for

from backend.profiles import owned_swimmer_or_404, swimmer_required

athlete_bp = Blueprint("athlete", __name__, url_prefix="/athlete")


@athlete_bp.get("/api/<int:swimmer_id>")
@swimmer_required
def get_swimmer(swimmer_id):
    swimmer = owned_swimmer_or_404(swimmer_id)
    return jsonify(swimmer.to_dict())


@athlete_bp.post("/<int:swimmer_id>/update")
@swimmer_required
def update_swimmer(swimmer_id):
    """Handle the profile edit form.

    TODO: validate form fields, parse times like "1:41.80" into seconds,
    upsert SwimmerEventTime rows (SCY), and commit.
    """
    owned_swimmer_or_404(swimmer_id)
    flash("Saving profiles isn't wired up yet — this form is a placeholder.", "info")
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
