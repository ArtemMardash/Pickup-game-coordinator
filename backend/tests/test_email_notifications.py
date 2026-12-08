"""Tests for email sending and the game cancelled / game changed emails.

Nothing here sends real mail: the sender is replaced by an in-memory outbox,
and the Gmail (SMTP) sender is tested against a fake SMTP connection.
"""

import asyncio
import smtplib
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.services import email as email_service
from app.services.email import (
    MAX_CONCURRENT_SENDS,
    ConsoleSender,
    Email,
    SmtpSender,
    is_transient,
    send_email,
    send_emails,
)
from app.services.notifications import one_line

real_get_sender = email_service.get_sender  # conftest swaps the module attribute
from tests.test_games import (  # noqa: F401  (ctx is a fixture)
    HOUR,
    auth,
    create_game,
    ctx,
    insert_game,
    make_user,
    now,
)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


class Outbox:
    """Stands in for the mail server: remembers what would have been sent."""

    def __init__(self) -> None:
        self.sent: list[Email] = []
        self.lock = threading.Lock()

    def send(self, email: Email) -> None:
        with self.lock:
            self.sent.append(email)

    def to(self) -> set[str]:
        return {e.to for e in self.sent}


@pytest.fixture
def outbox(monkeypatch):
    box = Outbox()
    monkeypatch.setattr(email_service, "get_sender", lambda: box)
    return box


class Sleeps:
    """A fake asyncio.sleep that records the waits instead of waiting."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


class FlakySender:
    """Fails with the given errors in order, then succeeds."""

    def __init__(self, errors: list[Exception]) -> None:
        self.errors = list(errors)
        self.attempts = 0
        self.sent: list[Email] = []

    def send(self, email: Email) -> None:
        self.attempts += 1
        if self.errors:
            raise self.errors.pop(0)
        self.sent.append(email)


MAIL = Email(to="p@example.com", subject="Hello", body="Body")


# --------------------------------------------------------------------------
# Senders
# --------------------------------------------------------------------------


def test_console_sender_prints_instead_of_sending(capsys):
    ConsoleSender().send(MAIL)
    out = capsys.readouterr().out
    assert "p@example.com" in out and "Hello" in out and "Body" in out
    assert "not actually sent" in out


def test_smtp_sender_uses_tls_login_then_sends(monkeypatch):
    class FakeSMTP:
        instances: list["FakeSMTP"] = []

        def __init__(self, host, port, timeout=None):
            self.host, self.port, self.calls = host, port, []
            FakeSMTP.instances.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self, context=None):
            self.calls.append("starttls")

        def login(self, user, password):
            self.calls.append(("login", user, password))

        def send_message(self, message):
            self.calls.append(("send", message))

    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    SmtpSender("smtp.example.com", 587, "bot@example.com", "app-pass", "Pickup <bot@example.com>").send(MAIL)

    (conn,) = FakeSMTP.instances
    assert (conn.host, conn.port) == ("smtp.example.com", 587)
    # Encrypt before sending the password.
    assert [c if isinstance(c, str) else c[0] for c in conn.calls] == ["starttls", "login", "send"]
    assert conn.calls[1] == ("login", "bot@example.com", "app-pass")
    message = conn.calls[2][1]
    assert message["From"] == "Pickup <bot@example.com>"
    assert message["To"] == "p@example.com"
    assert message["Subject"] == "Hello"
    assert "Body" in message.get_content()


def test_default_backend_is_console_and_needs_no_credentials():
    settings = Settings(_env_file=None, db_password="x", jwt_secret_key="k" * 32)
    assert settings.email_backend == "console"
    # Gmail's server is the default, so only the account details are needed.
    assert Settings.model_fields["smtp_host"].default == "smtp.gmail.com"
    assert Settings.model_fields["smtp_port"].default == 587


def test_the_sender_follows_the_email_backend_setting(monkeypatch):
    base = dict(_env_file=None, db_password="x", jwt_secret_key="k" * 32)

    monkeypatch.setattr(email_service, "settings", Settings(**base))
    assert isinstance(real_get_sender(), ConsoleSender)

    smtp = Settings(
        **base,
        email_backend="smtp",
        smtp_username="bot@example.com",
        smtp_password="pw",
        smtp_host="smtp.example.com",
        smtp_port=2525,
        email_from="Pickup Game <bot@example.com>",
    )
    monkeypatch.setattr(email_service, "settings", smtp)
    sender = real_get_sender()
    assert isinstance(sender, SmtpSender)
    assert (sender.host, sender.port) == ("smtp.example.com", 2525)
    assert sender.sender == "Pickup Game <bot@example.com>"

    # With no explicit From, the account address is used.
    monkeypatch.setattr(
        email_service,
        "settings",
        Settings(**base, email_backend="smtp", smtp_username="bot@example.com", smtp_password="pw"),
    )
    assert real_get_sender().sender == "bot@example.com"


def test_tests_never_use_a_real_sender():
    """The autouse safeguard in conftest.py must be active."""
    assert type(email_service.get_sender()).__name__ == "NullSender"


def test_smtp_backend_requires_credentials():
    base = dict(_env_file=None, db_password="x", jwt_secret_key="k" * 32, email_backend="smtp")
    with pytest.raises(ValidationError):
        Settings(**base)
    with pytest.raises(ValidationError):
        Settings(**base, smtp_username="bot@example.com")  # password missing
    assert Settings(**base, smtp_username="bot@example.com", smtp_password="pw").email_backend == "smtp"


# --------------------------------------------------------------------------
# Retries
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "error,transient",
    [
        (ConnectionRefusedError(), True),
        (TimeoutError(), True),
        (smtplib.SMTPServerDisconnected("gone"), True),
        (smtplib.SMTPResponseException(451, b"try again later"), True),
        (smtplib.SMTPResponseException(421, b"service not available"), True),
        (smtplib.SMTPAuthenticationError(535, b"bad password"), False),
        (smtplib.SMTPResponseException(550, b"mailbox unavailable"), False),
        (smtplib.SMTPRecipientsRefused({}), False),
        (ValueError("bug"), False),
    ],
)
def test_which_failures_are_worth_retrying(error, transient):
    assert is_transient(error) is transient


def test_temporary_failure_is_retried_until_it_works(monkeypatch):
    sender = FlakySender([ConnectionRefusedError(), smtplib.SMTPServerDisconnected("x"), TimeoutError()])
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    sleeps = Sleeps()

    assert asyncio.run(send_email(MAIL, retry_window=3600, sleep=sleeps)) is True
    assert sender.attempts == 4 and sender.sent == [MAIL]
    assert sleeps.calls == [30, 60, 120]  # waits grow


def test_retry_wait_stops_growing_at_five_minutes(monkeypatch):
    sender = FlakySender([OSError()] * 6)
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    sleeps = Sleeps()
    assert asyncio.run(send_email(MAIL, retry_window=3600, sleep=sleeps)) is True
    assert sleeps.calls == [30, 60, 120, 300, 300, 300]


def test_gives_up_when_the_retry_window_is_used_up(monkeypatch):
    sender = FlakySender([OSError()] * 100)
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    sleeps = Sleeps()

    # Window of 100 s: waits of 30 and 60 fit, the next one (120 s) would not.
    assert asyncio.run(send_email(MAIL, retry_window=100, sleep=sleeps)) is False
    assert sleeps.calls == [30, 60]
    assert sender.attempts == 3 and sender.sent == []


def test_zero_window_means_a_single_attempt(monkeypatch):
    sender = FlakySender([OSError()] * 5)
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    sleeps = Sleeps()
    assert asyncio.run(send_email(MAIL, retry_window=0, sleep=sleeps)) is False
    assert sender.attempts == 1 and sleeps.calls == []


def test_permanent_failure_is_not_retried(monkeypatch):
    sender = FlakySender([smtplib.SMTPAuthenticationError(535, b"bad password")] * 5)
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    sleeps = Sleeps()
    assert asyncio.run(send_email(MAIL, retry_window=3600, sleep=sleeps)) is False
    assert sender.attempts == 1 and sleeps.calls == []


def test_one_failing_email_does_not_hold_up_the_others(monkeypatch):
    class PickySender:
        def __init__(self):
            self.sent = []

        def send(self, email):
            if email.to == "bad@example.com":
                raise ValueError("rejected")
            self.sent.append(email.to)

    sender = PickySender()
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    emails = [Email(to=t, subject="s", body="b") for t in ("a@x.com", "bad@example.com", "c@x.com")]

    assert asyncio.run(send_emails(emails, retry_window=0, sleep=Sleeps())) == 2
    assert sorted(sender.sent) == ["a@x.com", "c@x.com"]


def test_a_retrying_email_does_not_block_the_rest(monkeypatch):
    """Retry waits must not hold one of the limited sending slots.

    More emails are failing (and waiting to retry) than there are sending
    slots. If waiting emails kept their slot, the healthy email could not be
    sent until they gave up.
    """

    class StuckSender:
        def __init__(self):
            self.sent = []

        def send(self, email):
            if email.to.startswith("down"):
                raise ConnectionRefusedError()
            self.sent.append(email.to)

    sender = StuckSender()
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    emails = [Email(to=f"down{i}@x.com", subject="s", body="b") for i in range(MAX_CONCURRENT_SENDS + 2)]
    emails += [Email(to="ok@x.com", subject="s", body="b")]

    real_sleep = asyncio.sleep

    async def wait_for_the_healthy_email(_seconds):
        # Each failing email "waits to retry" until the healthy one has gone
        # out (or 3 s pass, so a bug fails the test instead of hanging it).
        deadline = time.monotonic() + 3
        while "ok@x.com" not in sender.sent and time.monotonic() < deadline:
            await real_sleep(0.01)

    started = time.monotonic()
    sent = asyncio.run(send_emails(emails, retry_window=100, sleep=wait_for_the_healthy_email))

    assert sent == 1 and sender.sent == ["ok@x.com"]
    assert time.monotonic() - started < 2, "healthy email was held up by retrying ones"


def test_sends_are_capped_to_a_few_at_a_time(monkeypatch):
    class CountingSender:
        def __init__(self):
            self.active = 0
            self.peak = 0
            self.lock = threading.Lock()

        def send(self, email):
            with self.lock:
                self.active += 1
                self.peak = max(self.peak, self.active)
            time.sleep(0.03)
            with self.lock:
                self.active -= 1

    sender = CountingSender()
    monkeypatch.setattr(email_service, "get_sender", lambda: sender)
    emails = [Email(to=f"p{i}@x.com", subject="s", body="b") for i in range(20)]

    assert asyncio.run(send_emails(emails, retry_window=0)) == 20
    assert sender.peak <= MAX_CONCURRENT_SENDS


def test_subject_lines_cannot_contain_line_breaks():
    assert one_line("Hello\r\nBcc: evil@example.com") == "Hello Bcc: evil@example.com"


# --------------------------------------------------------------------------
# Cancellation email (organizer deletes the game)
# --------------------------------------------------------------------------


def join(client, game_id, user):
    assert client.post(f"/api/games/{game_id}/join", headers=auth(user)).status_code == 200


def test_cancelling_emails_every_joined_player_but_not_the_organizer(ctx, outbox):
    client, session = ctx
    alex, jordan, taylor = (make_user(session) for _ in range(3))
    game_id = create_game(client, alex, title="Basketball at Central Park", location="Central Park")
    join(client, game_id, jordan)
    join(client, game_id, taylor)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step

    assert client.delete(f"/api/games/{game_id}", headers=auth(alex)).status_code == 200

    assert outbox.to() == {jordan.email, taylor.email}
    assert len(outbox.sent) == 2
    mail = next(e for e in outbox.sent if e.to == jordan.email)
    assert mail.subject == "Game cancelled: Basketball at Central Park"
    assert jordan.username in mail.body  # greets the player by name
    assert alex.username in mail.body  # says who cancelled
    assert "Central Park" in mail.body
    assert "UTC" in mail.body


def test_cancelling_a_game_nobody_joined_sends_nothing(ctx, outbox):
    client, session = ctx
    alex = make_user(session)
    game_id = create_game(client, alex)
    assert client.delete(f"/api/games/{game_id}", headers=auth(alex)).status_code == 200
    assert outbox.sent == []


def test_a_player_who_left_is_not_emailed(ctx, outbox):
    client, session = ctx
    alex, jordan, taylor = (make_user(session) for _ in range(3))
    game_id = create_game(client, alex)
    join(client, game_id, jordan)
    join(client, game_id, taylor)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step
    client.delete(f"/api/games/{game_id}/participants/me", headers=auth(jordan))

    client.delete(f"/api/games/{game_id}", headers=auth(alex))
    assert outbox.to() == {taylor.email}


def test_failed_delete_sends_no_email(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex)
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step

    # Not the organizer: rejected, game stays, nobody is told anything.
    assert client.delete(f"/api/games/{game_id}", headers=auth(jordan)).status_code == 403
    assert client.get(f"/api/games/{game_id}", headers=auth(alex)).status_code == 200
    assert outbox.sent == []


def test_cancellation_subject_cannot_be_used_to_inject_headers(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex, title="Evening game\nBcc: evil@example.com")
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step

    assert client.delete(f"/api/games/{game_id}", headers=auth(alex)).status_code == 200
    (mail,) = outbox.sent
    assert "\n" not in mail.subject and "\r" not in mail.subject


def test_mail_trouble_never_breaks_the_request(ctx, monkeypatch):
    client, session = ctx

    class BrokenSender:
        def send(self, email):
            raise ValueError("mail server rejected everything")

    monkeypatch.setattr(email_service, "get_sender", lambda: BrokenSender())
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex)
    join(client, game_id, jordan)

    assert client.delete(f"/api/games/{game_id}", headers=auth(alex)).status_code == 200
    assert client.get(f"/api/games/{game_id}", headers=auth(alex)).status_code == 404


# --------------------------------------------------------------------------
# Changed email (organizer edits time or location)
# --------------------------------------------------------------------------


def detail(client, user, game_id):
    return client.get(f"/api/games/{game_id}", headers=auth(user)).json()


def shifted(iso: str, hours: float) -> str:
    return (datetime.fromisoformat(iso) + timedelta(hours=hours)).isoformat()


def test_changing_the_time_emails_joined_players(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex, title="Soccer night")
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step
    before = detail(client, alex, game_id)

    response = client.patch(
        f"/api/games/{game_id}",
        json={"start_time": shifted(before["start_time"], 1), "end_time": shifted(before["end_time"], 1)},
        headers=auth(alex),
    )
    assert response.status_code == 200

    (mail,) = outbox.sent
    assert mail.to == jordan.email
    assert mail.subject == "Game updated: Soccer night"
    assert "Start time:" in mail.body and "End time:" in mail.body
    assert "Location:" not in mail.body.split("Current details")[0]  # location did not change
    assert alex.username in mail.body


def test_changing_the_location_emails_joined_players(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex, location="Central Park")
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step

    client.patch(f"/api/games/{game_id}", json={"location": "Brooklyn Bridge Park"}, headers=auth(alex))

    (mail,) = outbox.sent
    assert "Location: Central Park -> Brooklyn Bridge Park" in mail.body
    assert "Start time:" not in mail.body.split("Current details")[0]
    assert "Where: Brooklyn Bridge Park" in mail.body


def test_a_single_edit_sends_one_email_per_player_listing_everything(ctx, outbox):
    client, session = ctx
    alex, jordan, taylor = (make_user(session) for _ in range(3))
    game_id = create_game(client, alex, location="Central Park")
    join(client, game_id, jordan)
    join(client, game_id, taylor)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step
    before = detail(client, alex, game_id)

    client.patch(
        f"/api/games/{game_id}",
        json={
            "location": "Prospect Park",
            "start_time": shifted(before["start_time"], 2),
            "end_time": shifted(before["end_time"], 2),
        },
        headers=auth(alex),
    )

    assert len(outbox.sent) == 2  # not 6
    assert outbox.to() == {jordan.email, taylor.email}
    for mail in outbox.sent:
        changed = mail.body.split("Current details")[0]
        assert "Start time:" in changed and "End time:" in changed and "Location:" in changed


def test_changing_only_the_end_time_counts_as_a_time_change(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex)
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step
    before = detail(client, alex, game_id)

    client.patch(
        f"/api/games/{game_id}",
        json={"end_time": shifted(before["end_time"], 1)},
        headers=auth(alex),
    )
    (mail,) = outbox.sent
    changed = mail.body.split("Current details")[0]
    assert "End time:" in changed and "Start time:" not in changed


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "A new title"},
        {"description": "Bring a friend"},
        {"equipment_notes": "Bring water"},
        {"skill_level": "advanced"},
        {"capacity": 20},
        {"language": "Spanish"},
        {"tags": ["outdoor"]},
        {"game_name": "Soccer"},
    ],
)
def test_other_edits_send_no_email(ctx, outbox, changes):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex)
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step

    assert client.patch(f"/api/games/{game_id}", json=changes, headers=auth(alex)).status_code == 200
    assert outbox.sent == []


def test_saving_the_same_time_and_place_sends_no_email(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex, location="Central Park")
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step
    before = detail(client, alex, game_id)

    # The same moment written with a different timezone offset is not a change.
    same_moment = (
        datetime.fromisoformat(before["start_time"]).astimezone(timezone(timedelta(hours=-5))).isoformat()
    )
    response = client.patch(
        f"/api/games/{game_id}",
        json={"start_time": same_moment, "location": "Central Park"},
        headers=auth(alex),
    )
    assert response.status_code == 200
    assert outbox.sent == []


def test_a_game_with_no_other_players_sends_no_change_email(ctx, outbox):
    client, session = ctx
    alex = make_user(session)
    game_id = create_game(client, alex)
    client.patch(f"/api/games/{game_id}", json={"location": "Somewhere else"}, headers=auth(alex))
    assert outbox.sent == []


def test_rejected_edits_send_no_email_and_change_nothing(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex, location="Central Park")
    join(client, game_id, jordan)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step

    # Not the organizer.
    r = client.patch(f"/api/games/{game_id}", json={"location": "Hijacked"}, headers=auth(jordan))
    assert r.status_code == 403
    # Invalid change (capacity below the players already joined).
    r = client.patch(
        f"/api/games/{game_id}", json={"location": "Elsewhere", "capacity": 1}, headers=auth(alex)
    )
    assert r.status_code == 422

    assert outbox.sent == []
    assert detail(client, alex, game_id)["location"] == "Central Park"


def test_a_removed_player_is_not_emailed_about_later_changes(ctx, outbox):
    client, session = ctx
    alex, jordan, taylor = (make_user(session) for _ in range(3))
    game_id = create_game(client, alex)
    join(client, game_id, jordan)
    join(client, game_id, taylor)
    outbox.sent.clear()  # ignore the join confirmations; this test is about the next step
    client.delete(f"/api/games/{game_id}/participants/{jordan.id}", headers=auth(alex))

    client.patch(f"/api/games/{game_id}", json={"location": "New place"}, headers=auth(alex))
    assert outbox.to() == {taylor.email}


# --------------------------------------------------------------------------
# Join confirmation (to the player who joined)
# --------------------------------------------------------------------------


def opt_out(session, user):
    user.notify_non_critical = False
    session.flush()


def test_joining_emails_a_confirmation_to_the_player_who_joined(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(
        client, alex, title="Basketball at Central Park", location="Central Park", capacity=10
    )

    join(client, game_id, jordan)

    (mail,) = outbox.sent
    assert mail.to == jordan.email  # only the player who joined
    assert mail.subject == "You joined: Basketball at Central Park"
    assert jordan.username in mail.body and alex.username in mail.body
    assert "Central Park" in mail.body
    assert "Players: 2 of 10 (8 spots left)" in mail.body
    assert "Settings" not in mail.body  # there is nothing to turn off
    assert mail.critical is False


def test_each_join_emails_only_that_player(ctx, outbox):
    client, session = ctx
    alex, jordan, taylor = (make_user(session) for _ in range(3))
    game_id = create_game(client, alex, capacity=3)

    join(client, game_id, jordan)
    join(client, game_id, taylor)

    assert [e.to for e in outbox.sent] == [jordan.email, taylor.email]
    assert "Players: 3 of 3 (0 spots left)" in outbox.sent[1].body
    assert alex.email not in outbox.to()  # the organizer is not emailed


def test_confirmation_uses_the_singular_for_one_spot(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex, capacity=3)
    join(client, game_id, jordan)
    assert "Players: 2 of 3 (1 spot left)" in outbox.sent[0].body


def test_the_old_opt_out_flag_is_ignored_for_the_join_confirmation(ctx, outbox):
    """There is no opt-out any more; a stored flag must not silence anything."""
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    opt_out(session, jordan)
    game_id = create_game(client, alex)

    join(client, game_id, jordan)

    assert [e.to for e in outbox.sent] == [jordan.email]
    players = client.get(f"/api/games/{game_id}/players", headers=auth(alex)).json()
    assert jordan.username in {p["username"] for p in players["players"]}


def test_every_email_reaches_a_player_even_with_the_old_opt_out_flag(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    opt_out(session, jordan)
    game_id = create_game(client, alex, location="Central Park")

    join(client, game_id, jordan)
    client.patch(f"/api/games/{game_id}", json={"location": "Prospect Park"}, headers=auth(alex))
    client.delete(f"/api/games/{game_id}", headers=auth(alex))

    assert [e.subject.split(":")[0] for e in outbox.sent] == [
        "You joined",
        "Game updated",
        "Game cancelled",
    ]
    assert all(e.to == jordan.email for e in outbox.sent)


@pytest.mark.parametrize("failure", ["full", "again", "organizer", "ended", "missing"])
def test_a_join_that_fails_sends_no_email(ctx, outbox, failure):
    client, session = ctx
    alex, jordan, taylor = (make_user(session) for _ in range(3))
    game_id = create_game(client, alex, capacity=2)
    join(client, game_id, jordan)
    outbox.sent.clear()

    if failure == "full":
        who, target = taylor, game_id
    elif failure == "again":
        who, target = jordan, game_id
    elif failure == "organizer":
        who, target = alex, game_id
    elif failure == "ended":
        ended = insert_game(session, alex, start_time=now() - 3 * HOUR, end_time=now() - HOUR)
        who, target = taylor, ended.id
    else:
        who, target = taylor, 99999999

    assert client.post(f"/api/games/{target}/join", headers=auth(who)).status_code in (404, 409, 410)
    assert outbox.sent == []


def test_the_join_confirmation_is_tried_once_but_critical_emails_are_retried(monkeypatch):
    sleeps = Sleeps()

    confirmation_sender = FlakySender([OSError(), OSError()])
    monkeypatch.setattr(email_service, "get_sender", lambda: confirmation_sender)
    mail = Email(to="p@example.com", subject="s", body="b", critical=False)
    assert asyncio.run(send_email(mail, sleep=sleeps)) is False
    assert confirmation_sender.attempts == 1 and sleeps.calls == []

    critical = FlakySender([OSError(), OSError()])
    monkeypatch.setattr(email_service, "get_sender", lambda: critical)
    assert asyncio.run(send_email(MAIL, sleep=sleeps)) is True  # critical by default
    assert critical.attempts == 3 and sleeps.calls == [30, 60]


# --------------------------------------------------------------------------
# Things that must NOT send email
# --------------------------------------------------------------------------


def test_leaving_and_being_removed_send_no_email(ctx, outbox):
    client, session = ctx
    alex, jordan = make_user(session), make_user(session)
    game_id = create_game(client, alex)
    join(client, game_id, jordan)
    outbox.sent.clear()

    client.delete(f"/api/games/{game_id}/participants/me", headers=auth(jordan))
    join(client, game_id, jordan)
    outbox.sent.clear()
    client.delete(f"/api/games/{game_id}/participants/{jordan.id}", headers=auth(alex))
    assert outbox.sent == []


def test_a_game_that_ends_by_itself_sends_no_email(ctx, outbox):
    client, session = ctx
    alex = make_user(session)
    ended = insert_game(session, alex, start_time=now() - 3 * HOUR, end_time=now() - HOUR)
    jordan = make_user(session)
    session.add(type(ended.participants[0])(game_id=ended.id, user_id=jordan.id))
    session.flush()

    # Listing games removes ended ones (and their rosters), without any email.
    assert client.get("/api/games", headers=auth(alex)).status_code == 200
    assert outbox.sent == []
