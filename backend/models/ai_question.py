"""Questions users ask the AI assistant about a recruiting post, with the answer they got.

Every question is saved so a user can see their earlier questions about a post when they reopen
the assistant, and so the team can review which questions are being asked.
"""
from datetime import datetime, timezone

from backend.models import db


def _utcnow():
    return datetime.now(timezone.utc)


class AIQuestion(db.Model):
    __tablename__ = "ai_questions"

    id = db.Column(db.Integer, primary_key=True)
    post_id = db.Column(db.Integer, db.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    question = db.Column(db.String(300), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=_utcnow, index=True)

    post = db.relationship("Post", back_populates="ai_questions")
    user = db.relationship("User")

    def to_dict(self):
        return {"id": self.id, "question": self.question, "answer": self.answer}

    def __repr__(self):
        return f"<AIQuestion {self.id} post={self.post_id}>"
