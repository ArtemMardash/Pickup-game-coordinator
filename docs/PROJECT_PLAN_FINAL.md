# Pickup Game: Project Plan (Final Version)

Version: final, 2026-12-08. This replaces the MVP plan
([Google Doc](https://docs.google.com/document/d/17FfyVo5gYkksJiHXjv3-QyuwrduEbH0KCfEgiIs763k/edit?tab=t.0)).
The purpose, stack and architecture are unchanged. What is new is the record of
what was actually built, what differs from the MVP plan, and what is left.

For day-to-day detail see [PROJECT_STATUS.md](PROJECT_STATUS.md). For setup and
run commands see [../README.md](../README.md) and [../backend/README.md](../backend/README.md).

---

## What We're Doing

Pickup Game is a web app that lets everyday recreational players find, organize,
and join local pickup games. Organizers list game details, such as sport, time,
location, skill level, and capacity, and participants use a map view or search
filters to find games and claim a spot in the lobby.

The MVP covered the core essentials: user accounts, post creation and editing,
list and filter discovery, and join/leave lobby rosters. The final version adds
the three pieces that separate it from the MVP:

1. **Settings and profile**: players can see and update their account details.
2. **Notifications**: players get email when they join a game and when a game
   they joined is cancelled or moved.
3. **The map**: games appear as pins on a Google map, with previews, address
   search, and a radius view.

At the end of this work, an organizer can post a game, a player can find it on
the map, claim an open spot, and get email updates if the time or venue changes.

## Why We're Doing It

Right now, getting a pickup game together depends almost entirely on personal
networks: calling friends, texting group chats, or hoping someone you know
happens to be free. Other recreational platforms focus on broad league
registrations, paid tournaments, or static message boards, but none of them make
casual, same-day matchmaking easy. No one is serving solo players, newcomers
trying a sport without an existing network, or hosts who end up with empty fields
or mismatched teams simply because their social circle falls a couple of people
short. Having repeatedly run into that exact frustration ourselves on the field,
our team built this to remove that social barrier. We handle the local discovery,
real-time player counts, and skill matching so players can just show up and play.

This project builds on our initial
[Software Pitch](https://docs.google.com/document/d/1xiuAgiDI5zxtQtG2B_4xygOb7vs2OKQkI2_DjiBpLvU/edit?tab=t.0),
which defined our target demographic and value proposition, and our
[Requirements Document](https://docs.google.com/document/d/1ezYDiyIOkd12GJmIgpGkJj99pwHw5n2kuOZoJqKps70/edit?usp=sharing),
which details our core feature specifications and system constraints.

---

## What changed between the MVP plan and the final version

### The three planned differences

| Area | MVP plan | Final version |
| --- | --- | --- |
| **Settings + profile** (wireframe A.6) | A profile page for email and notification settings | A **Settings modal** opened from the avatar menu. Shows the username (read-only) and an editable email, with "email already in use" and "invalid email" errors next to the field, and a note explaining which emails are sent. Sign out is in the same menu. No notification toggle (see below). |
| **Notifications** (F2) | Cancel and time/location emails with retries, plus organizer emails on join/leave, with a non-essential opt-out | **Three emails, no opt-out**: game cancelled and game changed (time or location) go to every joined player; "You joined" goes to the player who joined. Sent in the background with retries. Console sender by default, Gmail SMTP when configured. |
| **Map** (F7-F9) | Pins, quick preview, area search, list fallback | Built on the Google Maps JavaScript, Places (New) and Geocoding APIs: pins, preview with several games at one place, area search with "not found" and "no games here" messages, an expanded map, a radius view, and "click a game to jump to its pin". Create/edit form picks a place from suggestions and sends its coordinates. Without a key the map shows a placeholder and the list still works. |

### Other differences worth knowing

| Topic | MVP plan | What exists |
| --- | --- | --- |
| Frontend language | React with Vite (JavaScript) | React with Vite in **TypeScript** |
| Game ids | UUID | **Integer** ids for games; users keep UUIDs |
| Coordinates | Required, geocoded by the server when the post is saved | **Optional**. The browser geocodes and sends them. There is no server-side geocoding (`services/geocode.py` was not written) |
| Error format | `{"status": "error", "reason": ...}` | Same reasons, nested under FastAPI's `detail` key |
| Email queue | `Email` table with status, attempts and next attempt | **No table.** Retries run in memory (30 s, 1, 2, then every 5 min, up to 1 hour). A server restart drops pending retries |
| Organizer emails on join/leave | Yes, following the organizer's preference | **Not built.** Replaced by a confirmation email to the player who joined |
| `notify_non_critical` preference | Read by later milestones | Column and API field still exist but **nothing reads them**. Every email goes to everyone |
| Locked start time after a game starts | Required | **Not enforced**: the plan contradicts itself, since time-change emails are required |
| Start time must be in the future | On create | **Not enforced**. Only `end_time` must be in the future, so a game already underway can be posted. Deferred |
| Temporary lockout after failed sign-ins | Required (M1 Security) | **Cut** (2026-11-19) |
| Phone / responsive layout | One app for phone and desktop | **Cut**: desktop web app for now (2026-11-19) |
| Ended games removed automatically | At the scheduled end time | Hidden at once and **deleted the next time the list is loaded** (no scheduled job) |
| Change username or password | Not in the plan | Not available: no API for either |

---

## How We're Doing It

### Stack

| Layer | Choice | Why |
| --- | --- | --- |
| Frontend | React with Vite, TypeScript | The standard way to start a React project; desktop web app |
| Backend | Python + FastAPI | Pydantic validation for the game rules; built-in background tasks for email retries |
| Map and geocoding | Google Maps JavaScript API, Geocoding API, Places API (New) | One provider for pins, address lookup, and area search |
| Database | PostgreSQL 17 with SQLAlchemy; Alembic for schema changes | Row locks protect the last open spot; Alembic keeps every database in sync |
| Auth | JWT, with bcrypt password hashing | Stateless login that FastAPI supports out of the box |
| Email | Gmail SMTP (app password), console sender for development | Free, no domain needed, about 500 recipients/day; easy to swap for a dedicated email service later |

### Architecture

```
 Browser (React + Vite, http://localhost:5173)
   |  - sign in / sign up, Explore, My Games, game detail, create/edit, Settings
   |  - Google Maps JS API: map, pins, Places autocomplete, geocoding (needs a key)
   |
   |  HTTPS-ready REST + JSON, "Authorization: Bearer <JWT>"
   v
 FastAPI backend (http://localhost:8000)
   routers:   auth, users, games
   services:  email (send_email, SMTP/console sender), notifications (message text)
   |                                   |
   |  SQLAlchemy / Alembic             |  background task after the response
   v                                   v
 PostgreSQL (Docker)               Gmail SMTP  (or console print in development)
   users, games, game_participants
```

- **One query behind the list and the map.** `GET /api/games` feeds both, so
  they always show the same games in the same order.
- **Rules live on the server.** The browser mirrors them only to give faster
  feedback.
- **Emails never block a request.** Handlers schedule them as background tasks
  after the database commit, so a mail outage cannot break joining, editing or
  deleting.
- **Secrets stay out of git.** `DB_PASSWORD`, `JWT_SECRET_KEY`, the Gmail app
  password and the Google Maps key live in gitignored `.env` files.

### Buckets of work

1. **Signing up and logging in (F3), plus Settings.** Sign-up and login through
   to the JWT, then the Settings modal for viewing and updating your own email.
   Lowest-risk bucket, and everything else depends on it.
2. **Creating and joining a pickup game (F1, F4-F6).** Posting, editing,
   cancelling, joining and leaving. The server enforces every rule (time limit,
   capacity, organizer-only actions), and each is unit tested. Two players taking
   the last spot at once cannot overfill a game.
3. **Finding games on the list and the map (F7-F11).** The main page: a list of
   games beside a Google map of pins, with filters, sorting, area search and a
   radius view. The biggest piece of frontend work and the one with the most
   unknowns, since none of us had used the Google Maps APIs.
4. **Emailing players when a game changes (F2).** One `send_email()` function
   that sends through Gmail in the background and retries critical emails for up
   to an hour. A console sender prints emails when no mail account is set up, so
   nobody was blocked waiting on credentials.

---

## Milestones: what was planned and what was delivered

### Milestone 1: Players can create and manage accounts. Delivered.

- Registration with duplicate prevention (case-insensitive username and email),
  login with a clear "wrong details" message, bcrypt-hashed passwords, 30-minute
  JWTs.
- Profile: `GET` and `PATCH /api/users/me`, surfaced in the **Settings modal**.
  Changing the email does not change the user's id or game ownership. The new
  email is used at the next sign-in.
- Permissions: only signed-in players can post or join, and nobody can change
  another person's account.
- **Not done:** temporary lockout after failed sign-ins (cut), changing the
  username or password (no API).

### Milestone 2: Organizers can create and manage games. Delivered.

- Create with game name, title, start and end, location, skill level and spots;
  description, equipment notes and tags are optional in the API. Games last at
  most six hours. The organizer is added to the player list automatically and
  counts toward capacity.
- Only the organizer can edit or delete. Deleting asks for confirmation.
  Changing the start time, end time or location emails the joined players.
  Deleting emails them the cancellation.
- **Gaps:** the form has no fields for equipment notes, tags or online games;
  past start times are not rejected; ended games are deleted lazily.

### Milestone 3: Players can discover upcoming games. Delivered, with a key needed for the map.

- Pins for upcoming in-person games, with a preview showing name, start time,
  skill level and open spots, and a link to the full post. Games at the same
  place are grouped ("N games at this location"). Clicking a game in the list
  jumps the map to its pin.
- Area search by city, neighborhood or address, with a clear message when a place
  is not found or when no games are nearby. The radius slider (1 to 25 miles)
  draws a circle around the last searched area and zooms to it. It is a view
  control: games outside the circle are not hidden.
- Risk handling: with no key or a failed map, the map area shows a placeholder
  and the game list still works.
- **Gaps:** no live refresh (the list updates after your own actions or a page
  reload); no automated browser test of the map.

### Milestone 4: Players can join games. Delivered, except the organizer emails.

- Join and leave within the rules (not full, not ended, no double join). The
  last-spot case is handled with a row lock and covered by a threaded test.
- The player list shows who joined and how many spots remain. The organizer
  can remove a player through the API.
- **Gaps:** no "remove player" button in the UI; the lobby view shows an avatar
  stack with names only on hover; the organizer is **not** emailed when someone
  joins or leaves (the player gets a confirmation instead).

### Milestone 5: Players can filter and sort games. Delivered.

- Filters: game, skill level, language, location text, distance (`lat`, `lng`,
  `radius_km`), online, has-spots and "games I joined". A game must match every
  selected filter. Sorting by start time (default), game name, or skill level,
  with ties broken by start time.
- The UI uses sport, skill level, language and sort. The other filters are built
  and tested on the server but have no control in the UI.

### Emails, across milestones

| Email | Goes to | When | Retried |
| --- | --- | --- | --- |
| Game cancelled | Every joined player except the organizer | The organizer deletes the game | Up to 1 hour |
| Game updated | Every joined player except the organizer | The start time, end time or location changes (one email listing every change) | Up to 1 hour |
| You joined | The player who joined | A join succeeds | No, tried once |

Nothing is sent for edits to the title, description, skill level or capacity,
for leaving, for being removed, or when a game ends by itself. Times in emails
are in UTC.

---

## Timeline

The MVP plan estimated eight weeks. What actually happened, from the repository
history:

| Date | Work |
| --- | --- |
| 2026-11-03 | Frontend started (React + Vite + TypeScript, Explore dashboard) |
| 2026-11-04 | Backend scaffold; accounts (BE1) landed soon after |
| 2026-11-10 | Games backend (BE2), Google Maps pull request merged, endpoints file for the frontend, documentation |
| 2026-12-01 | Settings modal; clicking a game jumps the map to its pin |
| 2026-12-05 | Expanded map; location filter replaced by the radius view |
| 2026-12-07 | Email notifications built and verified with real Gmail delivery; Google Maps key added |
| 2026-12-08 | This plan; everything pushed to `main` |

---

## Risks

- **The map service fails to render.** If the mapping API hits quota limits, an
  outage, or a missing or misconfigured key, the map shows a placeholder and the
  searchable game list keeps working. The key is restricted to the app's origins
  and the three APIs it needs; set a billing budget alert and low daily quotas.
  Google requires a billing account with a card, even though normal usage for
  this project falls inside the free monthly allowances.
- **The email service drops critical emails.** Cancellations and time or
  location changes are retried for up to an hour. Retries live in memory, so a
  server restart during that hour loses them; a persistent queue (the
  `email_jobs` table in the MVP plan) would remove that limit and was left out
  to avoid a background job runner. A permanent failure, such as a wrong
  password, is logged and not retried.
- **The demo mailbox.** Emails currently go out from a developer's own Gmail
  account. Before a demo or deployment, create a dedicated Gmail account with
  2-step verification and an app password, and keep it only in `backend/.env`.
- **Scope creep.** Chat, direct messaging and reviews stay out of scope. Host
  emails, the "not enough players" reminder, and notification preferences were
  deliberately dropped to keep the work finished.

---

## What is not in the final version

| Item | Status |
| --- | --- |
| Temporary lockout after failed sign-ins | Cut |
| Phone and responsive layout | Cut |
| Emails to the organizer on join, leave or full game; "not enough players" reminder | Not built |
| Opt-out for non-essential emails | Dropped; the `notify_non_critical` field is unused and can be removed with a migration |
| Persistent email queue and a scheduled job to delete ended games | Not built |
| Server-side geocoding; requiring a real Google place for in-person games | Deferred |
| Reject game start times in the past | Deferred |
| Remove-player button; readable lobby list; live updates | Deferred |
| Equipment notes, tags and online-game fields in the create form | Deferred |
| Date and time picker improvements; end time follows start | Deferred |
| Change username or password; delete account | Not available |
| HTTPS, hosting and a production database | Not set up; development uses plain HTTP |
| Automated checks on every push (CI) | None; tests run by hand |

---

## How the final version was checked

- **Backend tests:** 163 automated tests against a real PostgreSQL in Docker: 64
  for games, 59 for emails, the rest for accounts. They cover permissions, every
  filter and sort, limits, join and leave rules, a threaded test where six people
  take the last spot at once, and who gets which email and when none is sent.
  Several tests were checked by breaking the code on purpose and confirming they
  fail. The suite never sends real email, even when Gmail credentials are set.
- **Real email:** a test message, a join confirmation, a location-change email and
  a cancellation email were delivered through Gmail to a real inbox.
- **Live run:** two accounts registered, created a game, joined, were refused
  when editing someone else's game, and deleted their own, all over HTTP against
  the running server with the browser's origin and headers.
- **Frontend:** `npm run build` and `npm run lint` pass (0 errors; a few lint
  warnings from the map code remain).
- **Manual check:** the app was run with a real Google Maps key and reported
  working. There is no automated browser test.

---

## References

- [Project pitch](https://docs.google.com/document/d/1xiuAgiDI5zxtQtG2B_4xygOb7vs2OKQkI2_DjiBpLvU/edit?tab=t.0#heading=h.z3g94gon5s0r)
- [Requirements doc](https://docs.google.com/document/u/0/d/1QS5gVNpGUDebYQ-WwzS1adY9Da9CpmvDXCB8ohCRjro/edit)
- [Google Maps API](https://developers.google.com/maps/documentation/javascript)
- [Google Geocoding API](https://developers.google.com/maps/documentation/geocoding)
- [FastAPI documentation](https://fastapi.tiangolo.com/)
- [React documentation](https://react.dev/learn)

---

## Appendix A: UI screens

The original wireframes are in the MVP plan document. Where each one lives in the
app:

| Wireframe | Screen in the app |
| --- | --- |
| A.1 Login / Sign up | `AuthGate` |
| A.2 Map view (Game discovery) | Explore tab: filter bar, list, Google map, area search, radius view |
| A.3 Game details | Game detail view, with Join, Leave, Full or Delete depending on your role |
| A.4 Creating / editing a post | `GameModal`, one modal for both, with place suggestions |
| A.5 Lobby (player list) | Part of the game detail: avatar stack and count (a readable list is deferred) |
| A.6 Profile page | Settings modal (avatar menu, then Settings) |

The app also has a **My Games** tab: games you host, with edit and delete.
Explore does not list your own games.

---

## Appendix B: Data schemas

### B.1 Database tables

**Table: users**

| Column | Type | Constraints / description |
| --- | --- | --- |
| id | UUID | Primary key, generated |
| username | VARCHAR(50) | Required, unique, case-insensitive |
| email | VARCHAR(255) | Required, unique, case-insensitive |
| password_hash | VARCHAR(255) | Required, bcrypt hash |
| notify_non_critical | BOOLEAN | Required, default TRUE. **Unused**: every email is sent to everyone |
| created_at | TIMESTAMPTZ | Required, default now |

**Table: games**

| Column | Type | Constraints / description |
| --- | --- | --- |
| id | INTEGER | Primary key, generated. *(UUID in the MVP plan.)* |
| organizer_id | UUID | Required, foreign key to users.id |
| game_name | VARCHAR(60) | Required, the sport or game |
| title | VARCHAR(120) | Required |
| description | TEXT | Optional |
| start_time | TIMESTAMPTZ | Required, must include a timezone |
| end_time | TIMESTAMPTZ | Required, after start_time, at most 6 hours, must be in the future |
| location | VARCHAR(255) | Required |
| latitude, longitude | DOUBLE PRECISION | **Optional.** Sent by the browser after geocoding. Cleared if the location changes without new coordinates |
| is_online | BOOLEAN | Required, default false |
| skill_level | VARCHAR(12) | Required: `beginner`, `intermediate` or `advanced` |
| language | VARCHAR(40) | Default English; one language per game |
| capacity | INTEGER | Required, 1 to 1000, includes the organizer, cannot go below players already joined |
| equipment_notes | TEXT | Optional |
| tags | VARCHAR(30)[] | Optional, default empty array |
| created_at | TIMESTAMPTZ | Required, default now |

**Table: game_participants**

| Column | Type | Constraints / description |
| --- | --- | --- |
| game_id | INTEGER | Foreign key to games.id, part of the primary key |
| user_id | UUID | Foreign key to users.id, part of the primary key |
| joined_at | TIMESTAMPTZ | Required, default now |

**Table: email**: **not built.** Emails are built and sent in memory by
`services/email.py` and `services/notifications.py`; failed critical emails are
retried in memory for up to an hour.

### B.2 Relationships and constraints

| Relationship | Description |
| --- | --- |
| users to games | One user can organize many games; each game has exactly one organizer |
| users and games through game_participants | Many to many; a user cannot join the same game twice |

- **Capacity** includes the organizer, who is added to the player list when the
  game is created.
- **Scheduling:** end after start, at most 6 hours; stored as TIMESTAMPTZ in UTC.
  These are also enforced by CHECK constraints in the database.
- **Last spot:** joining runs in a transaction that locks the game row, so two
  simultaneous joins cannot overfill it.
- **Ended games** are never returned by the API; their rows and player lists are
  deleted the next time the list is loaded. Nothing is archived.
- **Account email changes** keep the user's id, so game ownership and rosters are
  unaffected.

### Game status

| State | Description |
| --- | --- |
| upcoming | Has not reached its start time |
| active | Started, not yet at its end time |
| terminated | Reached its end time; removed |
| cancelled | Deleted by the organizer; removed |

Only `upcoming` and `active` are ever returned by the API.

### B.3 API endpoints

| Action | Method and path | Who can send it |
| --- | --- | --- |
| Register | `POST /api/auth/register` | Anyone |
| Log in | `POST /api/auth/login` | Registered user |
| View my account | `GET /api/users/me` | Signed in |
| Update profile (email) | `PATCH /api/users/me` | Account owner |
| List games | `GET /api/games` | Signed in |
| Create game | `POST /api/games` | Signed in |
| View game | `GET /api/games/{id}` | Signed in |
| Edit game | `PATCH /api/games/{id}` | Organizer |
| Delete (cancel) game | `DELETE /api/games/{id}` | Organizer |
| Join | `POST /api/games/{id}/join` | Signed in |
| Leave | `DELETE /api/games/{id}/participants/me` | Joined player |
| Remove a player | `DELETE /api/games/{id}/participants/{user_id}` | Organizer |
| View players | `GET /api/games/{id}/players` | Signed in |

`GET /api/games` accepts `game_name`, `skill_level`, `language` (repeat for "any
of"), `q`, `lat` + `lng` + `radius_km`, `is_online`, `has_spots`, `joined`,
`sort` (`start_time`, `game_name`, `skill_level`), `limit` (default 50, maximum
200) and `offset`. Call it without a trailing slash. The full reference with types
is [../src/lib/endpoints.ts](../src/lib/endpoints.ts).

### B.4 Messages

Create a game:

```json
{ "title": "Basketball at Central Park", "game_name": "Basketball",
  "start_time": "2026-12-20T17:00:00-05:00", "end_time": "2026-12-20T19:00:00-05:00",
  "location": "Central Park, New York", "latitude": 40.7829, "longitude": -73.9654,
  "skill_level": "beginner", "capacity": 10 }
```

Update profile: `{ "email": "newemail@example.com" }`

Errors from the games endpoints:

```json
{ "detail": { "status": "error", "reason": "gameFull", "message": "..." } }
```

Reasons: `gameNotFound` (404), `gameTerminated` (410), `notOrganizer` (403),
`invalidGameDetails` and `invalidFilter` (422), and `gameFull`, `alreadyJoined`,
`notJoined`, `organizerCannotLeave` (409). Account endpoints return a plain
`{"detail": "Email is already in use"}`. Invalid input anywhere returns 422 with a
list of problems.

---

## Appendix C: Physical security

Pickup matches happen in the physical world, so public rosters, venue pins and
game schedules create real safety risks if someone uses them to track people's
routines. How the mitigations in the MVP plan stand:

| Mitigation | Status |
| --- | --- |
| Require sign-in to browse games and lobbies | Done: every games endpoint needs a token |
| No live location tracking | Done: none exists; users only type a place to search |
| Store only usernames and general areas | Done: rosters show usernames, never emails; emails are used only to notify affected players |
| Hosts can remove players | API done; no button in the UI yet |
| Delete ended games and rosters | Done lazily, the next time the list is loaded |

If an account compromise or harassment report occurs, the full development team
and affected users need to hear about it immediately.
