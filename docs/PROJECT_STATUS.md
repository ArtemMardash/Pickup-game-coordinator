# Pickup Game Coordinator: project status

Last updated: 2026-12-07. Based on the project plan (Google Doc), the code on
`main`, and the checks listed in section 7.

This file answers three questions: how does it work today, what is done, and
what is left. Setup and run commands live in [README.md](../README.md) and
[backend/README.md](../backend/README.md); the full endpoint reference is
[src/lib/endpoints.ts](../src/lib/endpoints.ts).

---

## 1. How it runs

| Part | Tech | Where | Notes |
| --- | --- | --- | --- |
| Database | PostgreSQL 17 in Docker | `backend/docker-compose.yml`, `127.0.0.1:5432` | Needs Docker Desktop running |
| Backend | FastAPI + SQLAlchemy + Alembic | `backend/`, http://localhost:8000 | API docs at `/docs` |
| Frontend | React + Vite + TypeScript | repo root, http://localhost:5173 | Calls the backend; CORS allows port 5173 |

Secrets (`DB_PASSWORD`, `JWT_SECRET_KEY`) are never stored in the repo. Each
developer generates their own into the gitignored `backend/.env`.

Work split: BE1 owns accounts (`models/user.py`, `routers/auth.py`,
`routers/users.py`, `deps.py`, `services/email.py`, `services/geocode.py`);
BE2 owns games (`models/game.py`, `routers/games.py`, `schemas/game.py`).

---

## 2. How it works today

### 2.1 Accounts and sign-in

1. **Register** (`POST /api/auth/register`): username (3-50 chars), email,
   password (8+ chars, at most 72 bytes). Usernames and emails are unique,
   ignoring case. Passwords are hashed with bcrypt. Registering does not sign
   you in.
2. **Log in** (`POST /api/auth/login`): returns a signed token (JWT) valid for
   30 minutes by default (`ACCESS_TOKEN_EXPIRE_MINUTES`).
3. The frontend saves the token in the browser (`localStorage`, key
   `pickup.auth`) and sends it as `Authorization: Bearer <token>` on every
   request. After registering it logs in automatically.
4. Any `401` from the server signs the user out in the UI. Logging out clears
   the token in the browser; the server does not revoke tokens, so an old token
   stays valid until it expires.
5. **Profile** (`GET` / `PATCH /api/users/me`): change email. The UI for it is
   the Settings modal (avatar menu, then Settings); see section 4. The
   `notify_non_critical` field still exists in the API but is unused (see
   "Emails to players").

### 2.2 Games

A game is a post made by one user, the **organizer**. The organizer is added
to the player list automatically and counts toward `capacity`.

Rules the server enforces (the browser only mirrors them):

| Rule | Detail |
| --- | --- |
| Who can do what | Anyone signed in can browse, create, join, leave. Only the organizer can edit, delete, or remove another player |
| Length | End after start, at most 6 hours |
| Not ended | `end_time` must be in the future |
| Timezone | Times must include a timezone offset |
| Capacity | 1 to 1000, includes the organizer, can never go below the players already joined |
| Skill level | `beginner`, `intermediate`, `advanced` |
| Last spot | Joining locks the game row in the database, so when two people tap Join for the last spot exactly one gets in |
| Organizer can't leave | They end the game by deleting it |
| Ended games | Never returned by the API; deleted with their player list the next time the list is loaded |
| Editing location | If `location` changes without new coordinates, the old coordinates are cleared so a pin never points at the wrong place |

Fields: title, game_name (the sport), start_time, end_time, location, skill_level,
capacity are required. language (default English), is_online, latitude, longitude,
description, equipment_notes and tags are optional.

### 2.3 Finding games (list, filters, sort)

`GET /api/games` is the one query behind the list and the map. Every selected
filter must match; repeating a parameter means "any of these".

- **Filters:** `game_name`, `skill_level`, `language`, `q` (text inside the
  location), `lat` + `lng` + `radius_km` (distance, all three together),
  `is_online`, `has_spots`, `joined` (only games I am on).
- **Sort:** `start_time` (default, soonest first), `game_name` (A-Z),
  `skill_level` (lowest first). Ties are broken by start time, then id, so list
  and map always show the same order.
- **Paging:** `limit` (default 50, max 200) and `offset`; the response includes
  `total`.
- **Used by the frontend today:** sport, skill level, language, sort, and
  `limit: 200` (the API maximum, so pins are not silently dropped; beyond 200
  games the list would be cut). The map's radius filter only zooms the map and
  does not send `lat`/`lng`/`radius_km`, so those server filters are tested but
  unused by the UI. `has_spots`, `q`, `is_online` and `joined` also have no
  control in the UI.

### 2.4 Errors

- Games endpoints: `{"detail": {"status": "error", "reason": "gameFull", "message": "..."}}`.
  Reasons: `gameNotFound` 404, `gameTerminated` 410, `notOrganizer` 403,
  `invalidGameDetails` / `invalidFilter` 422, `gameFull`, `alreadyJoined`,
  `notJoined`, `organizerCannotLeave` 409.
- Account endpoints: `{"detail": "Email is already in use"}` (plain text).
- Invalid input anywhere: `422` with a list of problems.
- The frontend turns all three shapes into one message (`describeApiError`).

### 2.5 The frontend

- `AuthGate` shows sign-in / sign-up until you are signed in.
- Two tabs. **Explore** lists games hosted by *other* people (including ones you
  have joined, marked as joined), with the filter bar. **My Games** lists only
  the games *you host*, with edit and delete, and no filter bar. Your own game
  does not appear in Explore. There is no separate view for "games I joined";
  they stay in Explore with a joined mark.
- Clicking a card opens the **game detail** view: details, player list, and a
  button that changes with your role: Join, Leave, Full, or Delete (organizer).
- **Create / edit** is one modal (`GameModal`). It checks the same limits as the
  server before sending.
- Deleting asks for confirmation on the card.
- Data comes from `src/state/useGames.ts`; all paths and types from
  `src/lib/endpoints.ts`.
- Map and location features (Google Maps pins, previews, address search,
  radius filter, an expanded map, and clicking a game jumps the map to its pin)
  are built but need `VITE_GOOGLE_MAPS_API_KEY`. Without a key the map shows a
  placeholder. Authors: Namira7861 (map, radius filter), Jerry Jiang (settings
  modal, jump to pin). Not verified in a browser with a real key.

---

## 3. Status against the plan

| Milestone | Backend | Frontend | Overall |
| --- | --- | --- | --- |
| M1 Discover games (list, map, preview, area search) | Done (filters, `lat`/`lng`/radius, coordinates stored) | List and detail done; map built but needs a key and is v2 | Mostly done |
| M2 Accounts (register, login, profile, permissions) | Done (temporary lockout is cut from the MVP, see section 5) | Sign-in/up and Settings modal done | Mostly done |
| M3 Post and join (create, edit, cancel, roster, last-spot) | Done and tested | Create, edit, delete, join, leave done; organizer cannot remove a player from the UI | Mostly done |
| M4 Filter and sort | Done | Done | Done |
| M5 Email notifications | Built, tested, real Gmail delivery verified | Settings modal has an info note; nothing else needed | Done (use a dedicated Gmail account for the demo) |
| Final week: end-to-end testing, demo build | n/a | n/a | Not started |

---

## 4. What is left

Ordered by what to do first. Items 1-4 come from the latest review.

### Profile and settings (wireframe A.6): done as a Settings modal

Status: built by Jerry Jiang (commit `c38647e`, 2026-12-01). Opened from the
avatar menu, then **Settings**. It shows the username (read-only), an editable
email, and a short note about which emails are sent, and handles the "email
already in use" and invalid-email errors next to the field. This covers
dashboard items 3 and 4. The notification toggle it originally had (item 7) was
removed on 2026-12-07 because every email now goes to everyone. It has not been
clicked through in a browser by me; I only checked that it builds and that it
calls `PATCH /api/users/me`.

What it does not do (no API for it): change the username or password, or delete
the account. If the team wants a full-page profile instead of a modal, the spec
below still applies.

Original spec, kept for reference:

- **Where it lives today:** the top bar shows the user's initials (display only)
  and a "Sign out" button. There is no profile screen.
- **Entry point:** make the avatar / username in the top bar open the profile
  page. Keep "Sign out" reachable from it.
- **What it shows:**
  - Username (read-only; the API does not allow changing it).
  - Email (editable).
  - A toggle for "non-critical emails" (`notify_non_critical`). Say clearly that
    cancellation, time-change and location-change emails are always sent
    regardless of this setting.
  - Optionally, the join date (`created_at`).
- **API (already built):** `GET /api/users/me` and `PATCH /api/users/me`. Types
  and path are in `src/lib/endpoints.ts` (`endpoints.users.updateMe`,
  `UpdateProfileRequest`, `UserProfile`). Send only the fields that changed;
  an empty update or a `null` value is rejected with 422.
- **Behavior to handle:**
  - `409 "Email is already in use"`: show it next to the email field.
  - `422` for an invalid email: show the message.
  - On success, update the saved session (`AuthProvider` and the `pickup.auth`
    entry in `localStorage` hold a copy of the user), or the old email will keep
    showing until the next sign-in.
  - The token stays valid after an email change, so the user is not signed out.
    The new email is used the next time they sign in.
- **Not included (no API for it):** changing the username or password, deleting
  the account. Add these to the backend first if they are wanted.
- **Done when:** a signed-in user can change their email and the notification
  preference, sees a confirmation or a clear error, the change survives a page
  refresh, and the top bar and any other place showing the email stay in sync.

### 1. Games must not start in the past (backend + form)

Status: deferred; not implemented.

- **Now:** only `end_time` must be in the future, so a game that already
  started can be posted (the server calls it `active`).
- **Change:** on create, require `start_time` to be at or after "now" (allow a
  small grace of about a minute so a game posted for "now" is not rejected by
  clock drift). On edit, only check `start_time` when it is being changed, so an
  organizer can still fix the title of a game that is already underway.
- **Also:** the form should block past start times (a `min` on the date picker
  plus a clear message), mirroring the server.
- **Side effects:** the test `test_create_game_starts_active_when_already_started`
  and the `active` status need rethinking. After this change `active` only
  describes games that started after being posted.
- **Open question:** may an organizer move an existing game's start time into the
  past? Suggest no.

### 2. Location tied to a real place (v2)

- **Now:** `location` is free text. The browser geocodes it (when a Google key
  is set) and sends latitude and longitude. If geocoding fails, the post still
  saves, just without a pin. Nothing checks that the address is real.
- **Wanted:** the user picks a specific place from Google's suggestions, and the
  post stores it.
- **Suggested:** store the place's formatted address and its Google place id
  next to the coordinates; require coordinates for in-person games (reject a post
  that has none); keep `is_online` games exempt. Decide whether geocoding is
  re-checked on the server (needs a server-side key and `services/geocode.py`)
  or trusted from the browser. The browser route is already built.
- **Needs:** a Google Maps key with HTTP-referrer restrictions.

### 3. Emails to players

Status: built, tested, and verified with real Gmail delivery on 2026-12-07 (join, location change and cancellation emails all arrived).

Scope decided 2026-12-07: the two mandatory emails from the plan plus a
confirmation to the player who joins a game. Every email goes to everyone it
applies to; there is no opt-out and no toggle (dashboard item 7 was dropped).
No background job runner. Host emails ("someone joined", "game is full") and
the "not enough players" reminder are not built.

- **What is sent:** to everyone on the roster except the organizer, when the
  organizer (1) deletes the game, or (2) changes the start time, end time or
  location. One edit sends one email per player listing every change. Edits to
  anything else, leaving, being removed, and games that end by themselves send
  nothing.
- **Join confirmation:** the player who joins gets "You joined <game>" with
  time, place, organizer and spots left. It is tried once (not retried). The
  organizer joining their own game cannot happen, so they get none.
- **How:** `backend/app/services/email.py` has the single `send_email()`; it runs
  as a FastAPI background task, so requests never wait. `notifications.py` builds
  the messages. See "Emails" in `backend/README.md`.
- **Console sender (default):** emails are printed in the backend terminal. No
  mail account is needed. Real sending is on only for whoever sets
  `EMAIL_BACKEND=smtp` and credentials in their own `backend/.env`. Checked on the real server: a title-only edit printed
  nothing; a location edit and a cancel each printed the right email.
- **Retries:** a failed email retries after 30 s, 1 min, 2 min, then every 5 min
  for up to one hour; permanent failures (wrong password) are logged and not
  retried. Retries live in memory, so a server restart drops pending ones (no
  `email_jobs` table).
- **Tests never send real email:** `backend/tests/conftest.py` replaces the
  sender for every test, so having Gmail credentials in `backend/.env` cannot
  make the test suite email anyone. (Verified with a dead SMTP port as a
  tripwire: no test reached the real sender.)
- **Tests:** 59 new (163 in total), including that retrying emails do not hold up
  healthy ones, that the organizer is never emailed, that a leftover
  `notify_non_critical = false` silences nothing, and that failed joins send
  nothing.
- **Still to do:**
  1. Gmail is configured on one developer machine using a personal account.
     Before a demo or deployment, create a dedicated Gmail account and a new
     app password, and keep it only in `backend/.env` (never in chat or git).
     Emails then show that account as the sender.
  2. Optional cleanup: the unused `notify_non_critical` column and API field can
     be dropped with a migration (it touches BE1's code and tests).
  3. Emails state times in UTC (the server stores exact moments, not the
     organizer's timezone).

### 4. Create-game form UX (frontend)

What exists: the form uses the browser's `datetime-local` inputs. When a start
is picked and the end is still empty, the end is filled with start + 1 hour.
Language is a single-choice list (English, Spanish, Mandarin, French,
Portuguese, Other).

Decisions (2026-11-10): "the timer" means the start and end date-time pickers.
Games keep a single language. No changes are being made for now; the current
behavior is accepted as is, and the list below is the backlog.

Backlog:

- **Date and time picking.** The native date-time pickers for game start and
  game end are awkward. Options: separate date and time fields with
  15-minute steps, a small custom picker, or quick presets ("Today 6 PM",
  "Tomorrow 10 AM"). Default the start to the next round hour.
- **End follows start.** The end is only auto-set when it is empty. Make it
  follow the start (start + 1 hour) every time the start changes, until the user
  edits the end themselves; after that, leave their value alone. Keep the 6-hour
  limit message friendly.
- **Show the length.** Display "2 h" between the two times so a wrong date is
  obvious.
- **Languages.** Decided: a game has exactly one language, matching the plan's
  example. Multiple languages would change the database (a list instead of a
  single value), the filter (match any overlap) and the cards, so they are out
  of scope. Optional later tweak: let "Other" take a typed value.
- **Smaller wins:** remember the last sport, skill level and capacity; warn
  before closing a half-filled form.
- **Own games hidden in Explore.** Intentional (see section 2.5), but it can
  confuse a new organizer who just posted a game and does not see it in Explore.
  Consider a short "Posted! View it under My Games" message after creating.

### 5. Gaps found while reviewing (not on the list above)

Scope decisions (2026-11-19): this is a desktop web app for now, so phone and
responsive layout are out of scope; temporary lockout is cut; roster visibility
stays as is.

- **Organizer cannot remove a player in the UI.** The endpoint exists
  (`DELETE /api/games/{id}/participants/{user_id}`); the detail view has no
  button. The plan requires it.
- **Profile screen** (wireframe A.6): covered by the Settings modal (see "Profile
  and settings" above). A full-page profile is optional.
- **Temporary lockout after failed sign-ins: cut.** The plan lists it under M2
  "Security", and BE1's README excludes it from the MVP. Decided 2026-11-19: not
  needed.
- **Lobby screen (wireframe A.5) is thin.** The game detail shows an avatar
  stack and a count; names appear only as a hover tooltip. There is no readable
  player list and no remove button beside a name.
- **No live updates.** The plan says the map and player counts update when a
  game is added, moved, cancelled or fills up. Today the list refreshes only
  after the user's own action or a page reload. Polling every 30-60 seconds, or
  refreshing when the tab regains focus, would cover it.
- **Equipment notes, tags and online games have no form fields.** The backend
  supports all three (the plan lists equipment notes and tags as optional), but
  the create/edit form cannot set them, so no game can be marked online from the
  UI.
- **Ended games are deleted lazily**, only when someone loads the list. Until
  then their rosters stay in the database. A background cleanup would match the
  plan's "removed immediately" more strictly.
- **Roster visibility: leave as is.** Every signed-in user can see a game's
  player list (usernames only, no emails). The plan's data table says "users in
  the game", but decided 2026-11-19 that this is not important.
- **Sessions:** tokens last 30 minutes and there is no refresh; users are signed
  out after that. Fine for a demo, probably annoying in real use.
- **HTTPS** for deployment (plan M2) is not set up; local development uses
  plain HTTP.
- **No CI.** Tests only run when someone runs them by hand.
- **Frontend lint warnings** (3, in `PlaceInput.tsx` and `GameMap.tsx`) from the
  map PR.

### 6. Final stretch

End-to-end test of the full flow in a desktop browser, a demo build,
and a deployment plan (hosting, HTTPS, production database, real secrets).

---

## 5. Behaviors worth knowing

- Call `/api/games` without a trailing slash: the server redirects it and
  browsers drop the `Authorization` header on the redirect.
- Game ids are numbers; user ids are UUIDs.
- `capacity` includes the organizer; `players_joined` includes the organizer.
- The frontend sends times as UTC (`toISOString()`), which the server accepts.
- Changing `location` without sending coordinates clears the old coordinates.
  The frontend already re-geocodes on edit to avoid losing a pin.
- Tests run against your local development database. Normal tests roll back;
  the concurrency test commits real rows and removes them afterwards.
- Both dev servers (`npm run dev` and `fastapi dev`) reload automatically when
  you change files.
- Because Explore hides your own games, test the join flow with two accounts:
  one creates the game (see it under My Games), the other finds it in Explore.

---

## 6. Ownership map

```
backend/app/
  models/user.py        BE1      models/game.py        BE2
  routers/auth.py       BE1      routers/games.py      BE2
  routers/users.py      BE1      schemas/game.py       BE2
  deps.py               BE1      services/email.py     BE2 (sender, retries)
  security.py           BE1      services/notifications.py  BE2 (email text); geocode.py not written (browser geocodes)
  main.py               BE1 (BE2 registers the games router)
src/lib/endpoints.ts    API reference for the frontend (keep in sync with backend)
```

---

## 7. How this was verified

- **Automated:** 104 backend tests (64 for games, the rest for accounts) against
  a real PostgreSQL in Docker. They cover permissions, every filter and sort,
  limits, join/leave rules, and a threaded test where 6 people grab the last spot
  at once (checked to fail if the row lock is removed).
- **Live run:** register, log in, create, filter, join, full-game rejection,
  non-organizer edit rejection and delete, all over real HTTP against the
  running server.
- **Browser requests:** CORS preflight for PATCH and DELETE with the
  `Authorization` header from `http://localhost:5173`; other origins get no
  access.
- **Frontend:** `npm run build` and `npm run lint` pass on `main` after the
  stray-file fix (3 lint warnings remain).
- **Not verified:** a full manual click-through in the browser with two
  accounts; the Google map, pins and geocoding (no key yet); heavy load; email.
