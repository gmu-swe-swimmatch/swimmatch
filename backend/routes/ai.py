"""AI assistant endpoint: the "Ask AI" overlay on a post page sends questions here."""
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from backend.models import Post, db
from backend.services.ai_assistant import ask_about_post, draft_first_message

ai_bp = Blueprint("ai", __name__, url_prefix="/posts")


@ai_bp.post("/<int:post_id>/ask-ai")
@login_required
def ask_ai(post_id):
    if not current_user.is_swimmer:
        return jsonify(error="Only swimmers can ask AI about recruiting posts."), 403

    post = db.session.get(Post, post_id)
    if post is None:
        return jsonify(error="That post no longer exists."), 404

    payload = request.get_json(silent=True) or {}
    record, error = ask_about_post(post, current_user, payload.get("question", ""))
    if error:
        return jsonify(error=error), 400
    return jsonify(record.to_dict())


@ai_bp.post("/<int:post_id>/draft-message")
@login_required
def draft_message(post_id):
    """"Help me write this" on the new-message form: returns a first-message draft for a swimmer."""
    post = db.session.get(Post, post_id)
    if post is None:
        return jsonify(error="That post no longer exists."), 404
    if not current_user.is_swimmer:
        return jsonify(error="Only swimmers can start a conversation with a coach."), 403

    payload = request.get_json(silent=True) or {}
    draft, error = draft_first_message(post, current_user, payload.get("notes", ""))
    if error:
        return jsonify(error=error), 400
    return jsonify(draft=draft)
