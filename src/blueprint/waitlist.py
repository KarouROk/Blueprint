"""People who asked to hear about the hosted version, from the landing page.

Entries are kept in a JSON Lines file in the data folder (or in Postgres when a
database is configured). Each email address is stored once; signing up again
updates nothing and reveals nothing about who is already on the list.
"""

from __future__ import annotations

import os
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, EmailStr, Field, StringConstraints

Role = Literal["engineer", "engineering_lead", "product", "founder", "other"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class WaitlistSignup(BaseModel):
    """What the landing page form sends."""

    email: EmailStr
    company: Text = ""
    role: Role = "other"
    use_case: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    # A field people never see. Bots that fill every input reveal themselves here.
    website: str = Field(default="", max_length=200)


class WaitlistEntry(BaseModel):
    email: str
    company: str = ""
    role: Role = "other"
    use_case: str = ""
    created_at: datetime


class WaitlistStore(Protocol):
    def add(self, entry: WaitlistEntry) -> bool:
        """Store ``entry``; False if the email address was already on the list."""

    def entries(self) -> list[WaitlistEntry]: ...


def entry_from(signup: WaitlistSignup) -> WaitlistEntry:
    return WaitlistEntry(
        email=signup.email.lower(),
        company=signup.company,
        role=signup.role,
        use_case=signup.use_case,
        created_at=datetime.now(UTC),
    )


class FileWaitlist:
    """Append-only JSON Lines file; fine for a single server process."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def entries(self) -> list[WaitlistEntry]:
        if not self.path.is_file():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [WaitlistEntry.model_validate_json(line) for line in lines if line.strip()]

    def add(self, entry: WaitlistEntry) -> bool:
        with self._lock:
            if any(existing.email == entry.email for existing in self.entries()):
                return False
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(entry.model_dump_json() + "\n")
                file.flush()
                os.fsync(file.fileno())
            return True


class RateLimiter:
    """At most ``limit`` calls per ``window`` seconds for each client address."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit, self.window = limit, window
        self.calls: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        recent = [t for t in self.calls.get(key, []) if now - t < self.window]
        if len(self.calls) > 10_000:  # keep memory bounded under a flood of addresses
            self.calls.clear()
        allowed = len(recent) < self.limit
        self.calls[key] = [*recent, now] if allowed else recent
        return allowed


def to_csv_rows(entries: list[WaitlistEntry]) -> list[list[str]]:
    rows = [["email", "company", "role", "use_case", "created_at"]]
    rows += [[e.email, e.company, e.role, e.use_case, e.created_at.isoformat()] for e in entries]
    return rows


__all__ = [
    "FileWaitlist",
    "RateLimiter",
    "WaitlistEntry",
    "WaitlistSignup",
    "WaitlistStore",
    "entry_from",
    "to_csv_rows",
]
