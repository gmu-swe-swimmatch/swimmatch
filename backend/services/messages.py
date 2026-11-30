"""Business logic for swimmer <-> coach messaging (Feature 1C)."""
from datetime import datetime, timezone

from sqlalchemy import func, or_, select

from backend.models import Conversation, Message, User, db
from backend.validation import validate_message


def _utcnow():
    return datetime.now(timezone.utc)


def conversations_for(user):
    """All conversations the user is part of, most recently active first."""
    stmt = (
        select(Conversation)
        .where(or_(Conversation.swimmer_id == user.id, Conversation.coach_id == user.id))
        .order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
    )
    return db.session.execute(stmt).scalars().all()


# ---- Inbox search, filters and views (final sprint UX: Search + Complementary view) ---------

INBOX_VIEWS = ("list", "by-post")
SEARCH_MAX_LENGTH = 100


def parse_inbox_filters(q="", unread="", post="", view=""):
    """Turn the inbox's URL values into clean filters. Unknown values fall back to the defaults.

    Returns {"q": str, "unread": bool, "post_id": int | None, "view": "list" | "by-post"}.
    """
    q = " ".join((q or "").split())[:SEARCH_MAX_LENGTH]
    post = (post or "").strip()
    view = (view or "").strip()
    return {
        "q": q,
        "unread": (unread or "").strip().lower() in ("1", "on", "true", "yes"),
        "post_id": int(post) if post.isdigit() else None,
        "view": view if view in INBOX_VIEWS else "list",
    }


def count_active_inbox_filters(filters):
    """How many of the search/filter controls are in use (the view choice is not a filter)."""
    return sum(1 for key in ("q", "unread", "post_id") if filters.get(key))


def search_conversations(user, filters):
    """The user's conversations that match the search text and filters, most recent first.

    The search text matches the other person's name, the subject (the post's program) or any
    message in the conversation, ignoring upper/lower case.
    """
    is_mine = or_(Conversation.swimmer_id == user.id, Conversation.coach_id == user.id)
    stmt = select(Conversation).where(is_mine)

    if filters.get("q"):
        pattern = f"%{filters['q'].lower()}%"
        other_id = Conversation.swimmer_id if user.is_coach else Conversation.coach_id
        other_name_matches = (
            select(User.id).where(User.id == other_id, func.lower(User.name).like(pattern)).exists()
        )
        message_matches = (
            select(Message.id)
            .where(Message.conversation_id == Conversation.id, func.lower(Message.body).like(pattern))
            .exists()
        )
        stmt = stmt.where(or_(func.lower(Conversation.subject).like(pattern), other_name_matches, message_matches))

    if filters.get("unread"):
        has_unread = (
            select(Message.id)
            .where(
                Message.conversation_id == Conversation.id,
                Message.sender_id != user.id,
                Message.read_at.is_(None),
            )
            .exists()
        )
        stmt = stmt.where(has_unread)

    if filters.get("post_id"):
        stmt = stmt.where(Conversation.post_id == filters["post_id"])

    stmt = stmt.order_by(Conversation.last_message_at.desc(), Conversation.id.desc())
    return db.session.execute(stmt).scalars().all()


def inbox_post_options(user):
    """Recruiting posts the user has conversations about, for the "Recruiting post" filter.

    Returns [(post_id, label)] sorted by program name, without duplicates.
    """
    options = {}
    for convo in conversations_for(user):
        if convo.post is not None:
            options[convo.post.id] = f"{convo.post.program_name} · Class of {convo.post.grad_year}"
    return sorted(options.items(), key=lambda item: item[1].lower())


def group_by_post(conversations, user):
    """The "By recruiting post" view: conversations grouped under the post they are about.

    Groups keep the order of the newest conversation in each, so the most active post is first.
    Conversations whose post was deleted go into one group with post=None.
    Returns [{"post": Post | None, "conversations": [...], "unread": int}].
    """
    groups = {}
    for convo in conversations:
        group = groups.setdefault(convo.post_id, {"post": convo.post, "conversations": [], "unread": 0})
        group["conversations"].append(convo)
        group["unread"] += convo.unread_count_for(user)
    return list(groups.values())


def find_conversation(swimmer_id, post_id):
    """The swimmer's existing conversation about a post, or None."""
    stmt = select(Conversation).where(
        Conversation.swimmer_id == swimmer_id, Conversation.post_id == post_id
    )
    return db.session.execute(stmt).scalars().first()


def start_conversation(swimmer, post, form_data):
    """Swimmer messages the coach who wrote `post`. Returns (conversation, errors).

    If the swimmer already has a conversation about this post, the message is added to it.
    """
    data, errors = validate_message(form_data)
    if errors:
        return None, errors

    conversation = find_conversation(swimmer.id, post.id)
    if conversation is None:
        conversation = Conversation(
            swimmer_id=swimmer.id,
            coach_id=post.coach_id,
            post_id=post.id,
            subject=post.program_name,
        )
        db.session.add(conversation)

    _add_message(conversation, swimmer, data["body"])
    db.session.commit()
    return conversation, {}


def send_reply(conversation, sender, form_data):
    """Add a reply from either participant. Returns (message, errors).

    The route has already checked that `sender` belongs to this conversation.
    """
    data, errors = validate_message(form_data)
    if errors:
        return None, errors
    message = _add_message(conversation, sender, data["body"])
    db.session.commit()
    return message, {}


def mark_read(conversation, user):
    """Mark every message the other person sent in this conversation as read by `user`."""
    now = _utcnow()
    changed = False
    for message in conversation.messages:
        if message.sender_id != user.id and message.read_at is None:
            message.read_at = now
            changed = True
    if changed:
        db.session.commit()


def unread_count(user):
    """Total unread messages sent to `user`, across all their conversations (nav badge)."""
    stmt = (
        select(func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            or_(Conversation.swimmer_id == user.id, Conversation.coach_id == user.id),
            Message.sender_id != user.id,
            Message.read_at.is_(None),
        )
    )
    return db.session.execute(stmt).scalar() or 0


def _add_message(conversation, sender, body):
    now = _utcnow()
    message = Message(sender_id=sender.id, body=body, created_at=now)
    conversation.messages.append(message)
    conversation.last_message_at = now
    return message
