# SwimMatch

SwimMatch is a two-sided college swimming recruiting platform. **Coaches** post what their
program is recruiting for (events, target times, course and graduation year), and **swimmers
and visitors** can search posts by event (e.g. `200 free`), post title or coach name, and narrow
the results by division, course and graduation year.

The original swimmer-side matching scaffold is still here: program search, school detail and
the swimmer profile. It models each athlete as a **set of event times** (50 Free, 100 Free,
200 Free, 500 Free, 100 Back, 100 Breast, 100 Fly, 200 IM) and compares them against each
program's **per-event recruiting standards**.

> **Status:** Accounts, coach recruiting posts, and swimmer profile edits are working.
> Match scoring is still hardcoded in `backend/routes/schools.py`.

## Running locally

Requires Python 3.10+.

```bash
python -m venv venv
venv\Scripts\activate        # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
python run.py
```

Then open <http://127.0.0.1:5000>.

On first start the app creates `swim.db` (SQLite) in the project root. New tables are created
by `db.create_all()`. Startup also applies an idempotent SQLite upgrade for profile ownership
and demo-post identifiers, preserving existing rows, then creates missing account profiles.
On an empty database it seeds 8 sample programs. With demo seeding enabled it also creates
the QA accounts, Avery's linked profile with eight sample event times, and 6 men’s swimming recruiting posts,
including additional posts under a separate fixture account. Delete `swim.db` and restart only
to intentionally reset all local data.

Optional config lives in `.env`. Copy `.env.example` to see the available settings. No API
keys or external services are needed.

### Demo logins (local development / QA only)

| Name                  | Email                     | Password           | Role    |
|-----------------------|---------------------------|--------------------|---------|
| Coach Dana Whitfield  | `coach@swimmatch.test`     | `SwimCoach2026!`   | coach   |
| Avery Bennett         | `swimmer@swimmatch.test`   | `SwimSwimmer2026!` | swimmer |

The demo accounts and sample posts are created only when `SWIMMATCH_SEED_DEMO=1` (the default).
Additional demo posts are created under a separate fixture account for testing post ownership.
If another account already uses a demo email, startup skips that login and its demo data without
changing the existing account or blocking the other demo logins.

Restarting preserves edits to posts with fixture IDs. On older databases, unchanged demo posts
receive IDs. When an untagged post could be an edited original, startup keeps it as-is and skips
uncertain replacements rather than creating duplicate posts.

Set `SWIMMATCH_SEED_DEMO=0` for any shared or deployed environment. Create additional accounts
at `/register`. Each swimmer account owns a separate profile: Avery has fictional pre-filled
stats, while registered swimmers start with empty stats. Existing swimmer accounts receive
missing profiles automatically.

## Routes

### Accounts

| Method   | Path        | Access         | Purpose                                     |
|----------|-------------|----------------|---------------------------------------------|
| GET/POST | `/register` | logged out     | Create an account and choose coach or swimmer |
| GET/POST | `/login`    | logged out     | Log in (supports a same-site `?next=`)      |
| POST     | `/logout`   | logged in      | Log out                                     |

### Coach recruiting posts

| Method   | Path                    | Access              | Purpose                    |
|----------|-------------------------|---------------------|----------------------------|
| GET      | `/posts/`               | anyone              | Browse all posts, newest first |
| GET      | `/posts/<id>`           | anyone              | View a post's full details |
| GET/POST | `/posts/new`            | coach               | Create a post              |
| GET/POST | `/posts/<id>/edit`      | the coach who owns the post | Edit a post        |
| POST     | `/posts/<id>/delete`    | the coach who owns the post | Delete a post      |

Visitors who hit a coach-only route are sent to the login page. A logged-in swimmer, or a coach
who doesn't own the post, gets **403 Forbidden**.

### Messaging (Feature 1C)

| Method   | Path                        | Access                         | Purpose                                    |
|----------|-----------------------------|--------------------------------|--------------------------------------------|
| GET      | `/messages/`                | logged in                      | Inbox: your conversations, newest first    |
| GET/POST | `/messages/new/<post_id>`   | swimmer                        | Message the coach who made a post          |
| GET      | `/messages/<id>/swimmer-profile` | the coach in the conversation | View the swimmer’s read-only profile and best times |
| GET/POST | `/messages/<id>`            | the swimmer and coach in it    | View a conversation and reply              |

Swimmers start conversations from a post's "Message coach" button. Each swimmer gets one
conversation per post, so contacting the same post again reopens that thread. Coaches read and
reply from their inbox. Opening a thread marks the other person's messages as read, and the nav
shows an unread count. Anyone else who opens a conversation gets **403**, and visitors are sent
to the login page. If a coach deletes a post, its conversations stay (marked "post removed").

### Profiles and program browsing

`/profile` shows the logged-in swimmer's own profile. Athlete API reads and updates,
and personalized match requests require swimmer login and profile ownership.
`POST /athlete/<id>/update` saves profile names, graduation year, GPA, club team, high
school, intended major, and best SCY times. Enter times as seconds (`24.80`) or
minutes and seconds (`1:41.80`). Clearing an optional field or time removes its value;
omitted fields and other courses are unchanged. If any entry is invalid, nothing is saved.
Editing the profile does not change the login account.
`/schools`, `/schools/<id>`, `/api/schools/`, and `/api/schools/<id>` remain public;
program-discovery and profile links are hidden from coaches throughout navigation and the homepage.

The post's Ask AI interface is available to swimmers. Coach requests to
`/posts/<id>/ask-ai` return **403**, regardless of post ownership.

## Security notes

- Passwords are hashed with `werkzeug.security` and stored only as hashes. There is no plaintext column.
- Sessions are handled by Flask-Login. Session cookies are `HttpOnly` and `SameSite=Lax`.
- All recruiting-post create/edit/delete routes require login and the coach role (`coach_required`).
  Every edit and delete also re-checks server-side that the post's `coach_id` matches the
  current user (`_get_owned_post_or_403` in `backend/routes/posts.py`).
- All form input is validated on the server (`backend/validation.py`): required fields, allowed
  divisions/courses/grad years, length limits, and target-time format (`46.50` / `1:41.80`)
  checked against realistic per-event ranges.
- Every POST carries a per-session CSRF token (`backend/security.py`, rendered with `{{ csrf_field() }}`).
- Login uses a generic error message, and `?next=` only accepts same-site paths.

## Project structure

```
run.py                  # entry point — calls create_app()
requirements.txt
.env.example            # documents optional config
backend/
  app.py                # create_app(): config, SQLite, security, blueprints, filters, db.create_all()
  security.py           # Flask-Login setup, coach_required, CSRF check, safe-redirect helper
  validation.py         # server-side form validation and swim-time parsing
  seed.py               # fictional sample programs, linked QA profile, accounts + posts
  profiles.py           # profile ownership, SQLite upgrades, missing-profile backfill
  models/
    __init__.py         # db instance + canonical EVENTS list
    user.py             # User (coach | swimmer), password hashing
    post.py             # Post: coach recruiting post (events/target times as JSON)
    message.py          # Conversation + Message (swimmer <-> coach messaging)
    swimmer.py          # Swimmer + SwimmerEventTime (one row per event)
    school.py           # School + SchoolEventStandard (recruit / walk-on per event)
  routes/
    auth.py             # /register, /login, /logout
    posts.py            # /posts/... browse, view, create, edit, delete
    messages.py         # /messages/... inbox, new message, conversation thread + reply
    pages.py            # HTML pages: /, /profile, /schools, /schools/<id>
    athlete.py          # account-owned athlete access
    schools.py          # search, match-score stub, JSON API under /api/schools
  services/
    __init__.py         # service layer package
    posts.py            # business logic for creating recruiting posts
    messages.py         # business logic for conversations, replies, unread counts
frontend/
  pages/                # Jinja templates (base layout, pages, partials)
    auth/               # login, register
    posts/              # list, detail, form, _post_card
    messages/           # inbox, new, thread
  static/css/main.css   # design system: navy + teal, Syne / Lora
  static/js/main.js     # mobile nav, flash dismiss, filter auto-submit, delete confirm
```

### Data model

- `users`: id, name, email (unique, stored lowercased), password_hash, role, created_at.
- `posts`: id, seed_key (unique nullable demo-fixture identifier), coach_id → users.id, program_name, division, recruiting_events (JSON list of
  event codes), target_times (JSON `{event: seconds}`), course (`SCY`/`LCM`), grad_year, message,
  created_at, updated_at. Board search matches event labels against the codes in each post’s JSON list.
- `conversations`: id, swimmer_id → users.id, coach_id → users.id, post_id → posts.id (nullable,
  set to NULL if the post is deleted), subject (program name copy), created_at, last_message_at.
  Unique on (swimmer_id, post_id).
- `messages`: id, conversation_id → conversations.id, sender_id → users.id, body, created_at,
  read_at (NULL until the recipient opens the thread).
- `swimmers.user_id` uniquely links a profile to its account; each swimmer account has its own profile.
- Swimmer times and school standards use related tables (`swimmer_event_times`,
  `school_event_standards`), so matching can join on `event`. All times are stored as seconds (float).

## Next steps / out of scope for now

- Bookmarking posts
- Multi-event match scoring in `compute_match_score`
- Women's standards and LCM → SCY conversion
