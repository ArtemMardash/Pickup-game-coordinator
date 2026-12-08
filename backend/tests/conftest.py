import pytest

from app.services import email as email_service


class NullSender:
    """Accepts every email and sends nothing."""

    def send(self, email) -> None:
        pass


@pytest.fixture(autouse=True)
def never_send_real_email(monkeypatch):
    """Tests must never send real email, whatever backend/.env says.

    A developer may have EMAIL_BACKEND=smtp with real Gmail credentials in
    backend/.env. Without this, every test that joins, edits or deletes a game
    would email its fake users through that account.

    Tests that check emails replace this with their own recording sender.
    """
    monkeypatch.setattr(email_service, "get_sender", lambda: NullSender())
