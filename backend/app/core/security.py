"""Passwords, sessions and rate limiting.

- Passwords are hashed with Argon2 (the current OWASP recommendation); the plain password is
  never stored.
- A session is a short-lived signed token (JWT) kept in an httpOnly cookie, so JavaScript in
  the browser cannot read it.
"""

import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

SESSION_COOKIE = "nora_session"
_ALGORITHM = "HS256"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# A real hash of a random value: used to spend the same time when the e-mail does not exist,
# so response time does not reveal which e-mails are registered.
DUMMY_HASH = hash_password("nora-timing-equalizer")


def create_session_token(user_id: str, secret: str, hours: int) -> str:
    now = datetime.now(UTC)
    payload = {"sub": user_id, "iat": now, "exp": now + timedelta(hours=hours)}
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def read_session_token(token: str, secret: str) -> str | None:
    """Return the user id inside a valid token, or None if invalid/expired."""
    try:
        payload = jwt.decode(token, secret, algorithms=[_ALGORITHM])
    except jwt.PyJWTError:
        return None
    sub = payload.get("sub")
    return sub if isinstance(sub, str) else None


class RateLimiter:
    """Sliding-window limiter kept in memory.

    Good enough for a single process. With several processes, move this to Redis.
    """

    def __init__(self, max_calls: int, per_seconds: float = 60.0) -> None:
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self._calls: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            calls = self._calls[key]
            while calls and now - calls[0] > self.per_seconds:
                calls.popleft()
            if len(calls) >= self.max_calls:
                return False
            calls.append(now)
            return True
