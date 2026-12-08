"""The emails players receive about games (plan milestone 5).

Every email goes to everyone it applies to: there is no opt-out.

Critical emails are retried for up to an hour if the mail server is down:

* the organizer cancels (deletes) a game;
* the organizer changes a game's start time, end time or location.

Everyone on the roster except the organizer gets these. Edits to the title,
description, skill level, capacity and so on send nothing.

A confirmation is also sent to a player who joins a game. It is tried once.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from .email import Email

if TYPE_CHECKING:
    from ..models.game import Game
    from ..models.user import User


@dataclass(frozen=True)
class Recipient:
    email: str
    username: str


@dataclass(frozen=True)
class GameSnapshot:
    """The fields whose change players must be told about."""

    start_time: datetime
    end_time: datetime
    location: str

    @classmethod
    def of(cls, game: "Game") -> "GameSnapshot":
        return cls(game.start_time, game.end_time, game.location)


@dataclass(frozen=True)
class Change:
    label: str
    old: str
    new: str


def one_line(text: str) -> str:
    """Collapse whitespace and line breaks; safe to put in an email subject."""
    return " ".join(text.split())


def format_time(value: datetime) -> str:
    """Times are stored as exact moments, so emails state them in UTC."""
    return value.astimezone(timezone.utc).strftime("%a %b %d, %Y %I:%M %p UTC")


def roster_recipients(game: "Game") -> list[Recipient]:
    """Everyone on the roster except the organizer, who made the change."""
    return [
        Recipient(email=p.user.email, username=p.user.username)
        for p in game.participants
        if p.user_id != game.organizer_id
    ]


def detect_changes(before: GameSnapshot, game: "Game") -> list[Change]:
    changes: list[Change] = []
    if game.start_time != before.start_time:
        changes.append(
            Change("Start time", format_time(before.start_time), format_time(game.start_time))
        )
    if game.end_time != before.end_time:
        changes.append(
            Change("End time", format_time(before.end_time), format_time(game.end_time))
        )
    if game.location != before.location:
        changes.append(Change("Location", before.location, game.location))
    return changes


_FOOTER = (
    "You are receiving this email because you joined this game on Pickup Game.\n"
    "Times are shown in UTC."
)


def cancellation_emails(game: "Game", recipients: list[Recipient]) -> list[Email]:
    title = one_line(game.title)
    organizer = game.organizer.username
    emails = []
    for person in recipients:
        body = (
            f"Hi {person.username},\n\n"
            f"{organizer} cancelled a game you joined:\n\n"
            f"  {title} ({one_line(game.game_name)})\n"
            f"  Was scheduled for: {format_time(game.start_time)} to {format_time(game.end_time)}\n"
            f"  Location: {game.location}\n\n"
            "The game and its player list have been removed.\n\n"
            f"{_FOOTER}\n"
        )
        emails.append(
            Email(to=person.email, subject=f"Game cancelled: {title}", body=body)
        )
    return emails


def change_emails(
    game: "Game", changes: list[Change], recipients: list[Recipient]
) -> list[Email]:
    """One email per player listing everything that changed in the edit."""
    title = one_line(game.title)
    organizer = game.organizer.username
    what_changed = "\n".join(f"  - {c.label}: {c.old} -> {c.new}" for c in changes)
    emails = []
    for person in recipients:
        body = (
            f"Hi {person.username},\n\n"
            f"{organizer} changed a game you joined: {title} ({one_line(game.game_name)})\n\n"
            f"What changed:\n{what_changed}\n\n"
            "Current details:\n"
            f"  When: {format_time(game.start_time)} to {format_time(game.end_time)}\n"
            f"  Where: {game.location}\n\n"
            f"{_FOOTER}\n"
        )
        emails.append(
            Email(to=person.email, subject=f"Game updated: {title}", body=body)
        )
    return emails


def join_confirmation_email(
    game: "Game", user: "User", players_joined: int
) -> Email:
    """Confirms to a player that they joined."""
    title = one_line(game.title)
    spots_left = max(game.capacity - players_joined, 0)
    body = (
        f"Hi {user.username},\n\n"
        f"You joined {title} ({one_line(game.game_name)}), organized by "
        f"{game.organizer.username}.\n\n"
        f"  When: {format_time(game.start_time)} to {format_time(game.end_time)}\n"
        f"  Where: {game.location}\n"
        f"  Players: {players_joined} of {game.capacity} "
        f"({spots_left} {'spot' if spots_left == 1 else 'spots'} left)\n\n"
        "If your plans change, open the game and choose Leave Game so someone "
        "else can take your spot.\n\n"
        f"{_FOOTER}\n"
    )
    return Email(
        to=user.email, subject=f"You joined: {title}", body=body, critical=False
    )
