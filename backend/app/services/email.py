"""Sending email (plan F2).

All email goes through ``send_email()``. Switching from Gmail to another
provider means changing only the sender class below.

Two senders:

* ``ConsoleSender`` (default) prints the email to the terminal. Nothing is
  sent, so development and tests need no mail account.
* ``SmtpSender`` sends through an SMTP server (Gmail by default).

Emails are sent from FastAPI background tasks, so a request never waits for
mail. If the mail server is temporarily unavailable, ``send_email()`` keeps
retrying critical emails for up to ``EMAIL_RETRY_WINDOW_SECONDS`` (one hour by
default). Other emails (the join confirmation) are tried once.
Retries live in memory only: restarting the server drops any that are pending.
"""

import asyncio
import contextlib
import logging
import smtplib
import ssl
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from email.message import EmailMessage as MimeMessage
from typing import Protocol

from ..config import settings

logger = logging.getLogger("pug.email")

# Seconds to wait before each retry; the last value repeats until the window ends.
RETRY_DELAYS = (30, 60, 120, 300)

# Emails sent at the same time. Keeps a big roster from opening hundreds of
# connections to the mail server at once.
MAX_CONCURRENT_SENDS = 5

Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str
    # Critical emails (cancellations, time and location changes) are retried
    # for up to an hour. Others (the join confirmation) are tried once.
    critical: bool = True


class EmailSender(Protocol):
    def send(self, email: Email) -> None:
        """Send one email. Raise on failure."""


class ConsoleSender:
    """Prints emails instead of sending them."""

    def send(self, email: Email) -> None:
        print(
            "\n----- EMAIL (console sender, not actually sent) -----\n"
            f"To:      {email.to}\n"
            f"Subject: {email.subject}\n\n"
            f"{email.body}\n"
            "-----------------------------------------------------",
            flush=True,
        )


class SmtpSender:
    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        sender: str,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.sender = sender

    def send(self, email: Email) -> None:
        message = MimeMessage()
        message["From"] = self.sender
        message["To"] = email.to
        message["Subject"] = email.subject
        message.set_content(email.body)

        with smtplib.SMTP(self.host, self.port, timeout=30) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(self.username, self.password)
            smtp.send_message(message)


def get_sender() -> EmailSender:
    if settings.email_backend == "smtp":
        assert settings.smtp_username and settings.smtp_password  # checked at startup
        return SmtpSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            sender=settings.email_from or settings.smtp_username,
        )
    return ConsoleSender()


def is_transient(exc: BaseException) -> bool:
    """True if trying again later could succeed (server down, busy, timeout)."""
    if isinstance(exc, smtplib.SMTPResponseException):
        # 4xx = "try again later". 5xx (bad password, rejected address) is final.
        return 400 <= exc.smtp_code < 500
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return True
    if isinstance(exc, smtplib.SMTPException):
        return False
    return isinstance(exc, OSError)  # connection refused, DNS, timeout, TLS


async def send_email(
    email: Email,
    *,
    retry_window: float | None = None,
    sleep: Sleep = asyncio.sleep,
    limit: asyncio.Semaphore | None = None,
) -> bool:
    """Send one email, retrying temporary failures. Never raises.

    ``limit`` caps simultaneous sends. It is held only while an attempt is
    running, never while waiting to retry, so failing emails do not block others.

    Returns True if the email was sent, False if it was given up on.
    """
    if retry_window is None:
        retry_window = settings.email_retry_window_seconds if email.critical else 0
    window = retry_window
    deadline = time.monotonic() + window
    attempt = 0

    while True:
        try:
            async with limit or contextlib.nullcontext():
                await asyncio.to_thread(get_sender().send, email)
            return True
        except Exception as exc:  # noqa: BLE001 - a background task must not crash
            if not is_transient(exc):
                logger.error(
                    "Email %r not sent, not retrying: %s: %s",
                    email.subject,
                    type(exc).__name__,
                    exc,
                )
                return False

            delay = RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)]
            attempt += 1
            if time.monotonic() + delay > deadline:
                logger.error(
                    "Email %r not sent after %d attempts, giving up: %s",
                    email.subject,
                    attempt,
                    type(exc).__name__,
                )
                return False

            logger.warning(
                "Email %r failed (%s), retrying in %ds (attempt %d)",
                email.subject,
                type(exc).__name__,
                delay,
                attempt,
            )
            await sleep(delay)


async def send_emails(
    emails: list[Email],
    *,
    retry_window: float | None = None,
    sleep: Sleep = asyncio.sleep,
) -> int:
    """Send several emails independently: one failing does not hold up the rest.

    This is what request handlers schedule as a background task. Returns how
    many were sent.
    """
    limit = asyncio.Semaphore(MAX_CONCURRENT_SENDS)

    results = await asyncio.gather(
        *(
            send_email(email, retry_window=retry_window, sleep=sleep, limit=limit)
            for email in emails
        )
    )
    return sum(results)
