# Backend

FastAPI service for Pickup Game Coordinator. For the full-stack setup (database,
backend, and frontend together), see the [root README](../README.md).

## Getting started

Run from the `backend` directory. Local development uses Python 3.13 and
PostgreSQL 17 (via Docker).

```powershell
Copy-Item .env.example .env       # macOS/Linux: cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(16))"
                                  # paste the output as DB_PASSWORD in .env
python -c "import secrets; print(secrets.token_hex(32))"
                                  # paste the output as JWT_SECRET_KEY in .env
docker compose up -d              # PostgreSQL on 127.0.0.1:5432
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
fastapi dev app/main.py
```

Runs at http://localhost:8000. Interactive docs at http://localhost:8000/docs.

| Command | Description |
| --- | --- |
| `fastapi dev app/main.py` | Dev server with auto-reload |
| `alembic upgrade head` | Apply database migrations |
| `alembic check` | Verify models and migrations are in sync |
| `pytest` | Run tests |
| `docker compose stop` | Stop the database (data is kept) |

Use the `alembic` command directly. `python -m alembic` does not work.

## Configuration

Settings are read from `backend/.env` (see `.env.example`). Never commit `.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `DB_HOST` | `127.0.0.1` | Database host. Prefer the IP over `localhost`, which can resolve to IPv6 and hang against Docker's IPv4-only port |
| `DB_PORT` | `5432` | Database port (also the host port Docker publishes) |
| `DB_NAME` | `pug` | Database name |
| `DB_USER` | `pug_app` | Database login |
| `DB_PASSWORD` | none (required) | Database password. Choose your own; it is never stored in the repo |
| `JWT_SECRET_KEY` | none (required) | Signing key, at least 32 characters (see "Login" below) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | JWT lifetime |
| `EMAIL_BACKEND` | `console` | `console` prints emails in the terminal; `smtp` sends them through Gmail |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | none | Required when `EMAIL_BACKEND=smtp`. For Gmail the password is an app password, not the account password |
| `SMTP_HOST`, `SMTP_PORT`, `EMAIL_FROM` | `smtp.gmail.com`, `587`, the username | Optional mail server and sender address |
| `EMAIL_RETRY_WINDOW_SECONDS` | `3600` | How long a failed email keeps being retried |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated frontend origins |

`docker compose` creates the `pug_app` login and the `pug` database from these
values the first time it starts. The password is only applied at that point; if
you change it later, either update it inside Postgres or reset with
`docker compose down -v` (deletes local data).

Using your own PostgreSQL instead of Docker: create a login named `pug_app`
and a database named `pug` owned by that login, and put its credentials in
`.env`.

## Structure

```
app/main.py            FastAPI app, CORS, routers
app/config.py          Settings loaded from .env
app/database.py        Engine, session, Base, get_db
app/deps.py            get_current_user / CurrentUser
app/models/            User, Game, GameParticipant
app/routers/           auth, users, games
app/schemas/           Request / response models
alembic/               Migrations
docker-compose.yml     Local PostgreSQL
tests/                 pytest tests
```

## Migrations

Database models share `Base` from `app.database`. Routes use `get_db` from the
same module to obtain a database session.

Import new models in `alembic/env.py` before generating migrations:

```powershell
alembic revision --autogenerate -m "Describe the schema change"
```

Review the generated migration before applying it:

```powershell
alembic upgrade head
alembic check
pytest
```

The users table stores a UUID, username, email, password hash,
non-critical notification preference, and creation timestamp.
Usernames and emails are case-insensitively unique.

Temporary login lockout is excluded from the MVP.

## Registration

`POST /api/auth/register` accepts JSON:

```json
{
  "username": "example_player",
  "email": "player@example.com",
  "password": "ExamplePass123!"
}
```

- Username: 3–50 characters after trimming surrounding whitespace.
- Email: valid format, up to 254 characters.
- Password: at least 8 characters and no more than 72 UTF-8 bytes.
- Usernames and emails are case-insensitively unique.
- Passwords are hashed with bcrypt.

Responses:
- `201`: account created; returns ID, username, email, notification
  preference, and creation timestamp.
- `409`: username or email already in use.
- `422`: invalid input.

Responses exclude passwords and password hashes. Validation errors omit
submitted input values. Registration does not log the user in.

### Tests

With PostgreSQL running, `.env` configured, and migrations applied:

```powershell
python -m pytest -v
```

Registration tests use the configured local database and roll back their
changes after each test.

## Login and authenticated requests

Configure these values in your local `.env`:

```dotenv
JWT_SECRET_KEY=your-generated-secret
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Generate a signing key with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Never commit the signing key. Each developer uses their own local key.

### Login

`POST /api/auth/login` accepts JSON:

```json
{
  "email": "player@example.com",
  "password": "ExamplePass123!"
}
```

Successful login returns `200` with:
- `access_token`: signed JWT
- `token_type`: `bearer`
- `expires_in`: token lifetime in seconds

Email matching is case-insensitive. Incorrect credentials return `401`.
Temporary login lockout is excluded from the MVP.

### Current profile

`GET /api/users/me` requires:

```http
Authorization: Bearer <access_token>
```

Returns the authenticated user's profile without a password or hash.
Missing, invalid, or expired tokens return `401`.

In Swagger's Authorize dialog, paste only the token value.

### Backend integration

Protected routes can import `CurrentUser` from `app.deps` and declare
a `current_user: CurrentUser` parameter. This provides the authenticated
User model; `current_user.id` is its UUID.

Game routes must separately enforce ownership and participation rules.

### Logout behavior

The client logs out by clearing its token and stopping authenticated
requests. Previously issued tokens remain valid until expiration;
server-side token revocation and refresh tokens are not implemented.

## Games

All game endpoints require `Authorization: Bearer <token>`.

| Method and path | Who | Description |
| --- | --- | --- |
| `GET /api/games` | any user | Upcoming and in-progress games (list and map share this query) |
| `POST /api/games` | any user | Create a game; the creator becomes the organizer and is added to the roster |
| `GET /api/games/{id}` | any user | Game details with participants |
| `PATCH /api/games/{id}` | organizer | Edit; only the fields sent change |
| `DELETE /api/games/{id}` | organizer | Cancel / end the game; the roster is deleted with it |
| `POST /api/games/{id}/join` | any user | Take a spot |
| `DELETE /api/games/{id}/participants/me` | player | Leave (the organizer cannot leave; delete the game instead) |
| `DELETE /api/games/{id}/participants/{user_id}` | organizer | Remove another player |
| `GET /api/games/{id}/players` | any user | Roster |

Rules: a game lasts at most 6 hours, `end_time` must be after `start_time` and
in the future, timestamps need a timezone offset, and `capacity` (which includes
the organizer) can never be lower than the players already joined. Joining locks
the game row (`SELECT ... FOR UPDATE`), so when two people tap Join for the last
spot exactly one gets in.

`GET /api/games` query parameters (every selected filter must match; repeat a
parameter to allow several values, e.g. `skill_level=beginner&skill_level=advanced`):
`game_name`, `skill_level`, `language`, `q` (text in the location),
`lat` + `lng` + `radius_km` (distance; needs all three), `is_online`,
`has_spots`, `joined` (only my games), `sort` (`start_time` default, `game_name`,
`skill_level`), `limit`, `offset`. Ties are broken by start time, then id.
Ended games are never returned and are deleted the next time the list is read.

Errors look like `{"detail": {"status": "error", "reason": "gameFull", "message": "..."}}`.
Reasons: `gameNotFound` (404), `gameTerminated` (410), `notOrganizer` (403),
`invalidGameDetails` / `invalidFilter` (422), `gameFull`, `alreadyJoined`,
`notJoined`, `organizerCannotLeave` (409). Request validation errors from
FastAPI itself (wrong types, missing fields) use the standard 422 `detail` list.

Do not add a trailing slash (`/api/games/`): the server redirects it and
browsers drop the `Authorization` header on the redirect.

The frontend's typed copy of these endpoints is `../src/lib/endpoints.ts`;
update it whenever an endpoint or response changes.

Coordinates (`latitude`, `longitude`) are optional on create and are sent by the
client (e.g. from Google Places). Changing `location` without new coordinates
clears the old ones so the pin never points at the wrong place.

## Profile updates and notification preferences

`PATCH /api/users/me` requires a bearer token and accepts either or both:

```json
{
  "email": "updated@example.com",
  "notify_non_critical": false
}
```

- Only the authenticated account is updated.
- Omitted fields remain unchanged.
- Email changes preserve the account UUID.
- Existing tokens remain valid; future logins use the updated email.
- Notification preferences require JSON booleans (`true` or `false`).
- Empty updates, null values, and unsupported fields return `422`.
- An email belonging to another account returns `409`, with neither
  field changed.
- Successful updates return `200` with the updated profile.

The notification preference applies to optional notifications.
Critical cancellation, time-change, and location-change emails will
remain mandatory when the email service is implemented.

## Emails

Three emails exist:

| Event | Who gets it | If the mail server is down |
| --- | --- | --- |
| The organizer deletes (cancels) a game | Everyone on the roster except the organizer | Retried for up to an hour |
| The organizer changes the start time, end time or location | Everyone on the roster except the organizer | Retried for up to an hour |
| A player joins a game | The player who joined (a confirmation) | Tried once |

There is no opt-out: every email goes to everyone it applies to. Nothing else
sends email: edits to the title, description,
skill level, capacity and so on, leaving, being removed, and games that end by
themselves are silent. One edit sends one email per player, listing everything
that changed (an edit that changes nothing sends none). Times in emails are in UTC.

How it works (`app/services/`):

- `email.py` has the single `send_email()` function. It runs as a FastAPI
  background task after the response, so requests never wait for mail.
- By default (`EMAIL_BACKEND=console`) emails are printed in the backend
  terminal and nothing is sent. Set `EMAIL_BACKEND=smtp` plus `SMTP_USERNAME` and
  `SMTP_PASSWORD` to send through Gmail (limit about 500 recipients a day). The
  backend refuses to start if `smtp` is chosen without credentials.
- If the mail server is temporarily unavailable, a critical email is retried
  (after 30 s, 1 min, 2 min, then every 5 min) for up to
  `EMAIL_RETRY_WINDOW_SECONDS`. The join confirmation is tried once.
  Permanent failures such as a wrong password are logged and not retried. A
  failing email never makes the API request fail.
- Retries live in memory only: restarting the server drops any that are
  pending. There is no job queue.
- `notifications.py` builds the messages and decides who gets them.
- Tests never send real email, even if `backend/.env` has Gmail credentials:
  `tests/conftest.py` swaps in a sender that does nothing.

The `notify_non_critical` field on users (and in `PATCH /api/users/me`) is still
stored but is no longer used: the frontend has no toggle for it and no email
checks it. It can be dropped later with a migration.

### Username updates

`PATCH /api/users/me` also accepts `username`.

Usernames must contain 3–50 characters after trimming surrounding
whitespace and must be unique regardless of capitalization.
A taken username returns `409` with "Username is already in use".

Username changes preserve the account UUID and game ownership.
Login continues to use email and password.
If any field conflicts, the entire profile update is rolled back.

### Password changes

`POST /api/users/me/password` requires a bearer token and JSON:

```json
{
  "current_password": "ExamplePass123!",
  "new_password": "UpdatedPassword456!"
}
```

The current password must be correct. New passwords require at least
8 characters and at most 72 UTF-8 bytes. Passwords are not trimmed.

Responses:
- `204`: password changed; no response body.
- `403`: current password is incorrect.
- `401`: missing or invalid authentication.
- `422`: invalid request.

Only the authenticated account is updated. The new password is stored
as a bcrypt hash. Existing JWTs remain valid until expiration.

Settings provides a separate password-change form with confirmation.
Password fields clear after a successful change.