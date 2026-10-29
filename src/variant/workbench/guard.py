"""Access and rate limits for a workbench shared beyond one laptop (Plan 08, item 6).

Access is off unless a token is given (VARIANT_ACCESS_TOKEN). With one, every /api request needs a
session cookie, obtained by entering the token once. The cookie holds a keyed hash of the token,
never the token, and the key is new each time the server starts, so a restart signs everyone out.

Rate limits are always on and apply per client (the session, else the address): agent runs per
hour, agent runs in progress at once, and requests per minute. Polling a job's progress doesn't
count, so watching a slow agent run can't use up the allowance. Limits live in memory: they reset
on restart, which is fine for one process and is not meant for several.
"""

import hashlib
import hmac
import math
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Request

COOKIE = "variant_session"


@dataclass(frozen=True)
class Limits:
    agent_per_hour: int = 6
    agent_at_once: int = 2
    requests_per_minute: int = 120


class Window:
    """A sliding-window counter: at most `n` hits per `seconds` for each key."""

    def __init__(self, n: int, seconds: float):
        self.n, self.seconds = n, seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def retry_after(self, key: str, now: float) -> float | None:
        """Record a hit and return None, or return the seconds to wait if the key is over."""
        q = self.hits[key]
        while q and now - q[0] >= self.seconds:
            q.popleft()
        if len(q) >= self.n:
            return self.seconds - (now - q[0])
        q.append(now)
        return None


class Refused(Exception):
    def __init__(self, status: int, detail: str, retry_after: float | None = None):
        super().__init__(detail)
        self.status, self.detail, self.retry_after = status, detail, retry_after

    @property
    def headers(self) -> dict[str, str]:
        return {"Retry-After": str(math.ceil(self.retry_after))} if self.retry_after else {}


class Guard:
    def __init__(
        self, token: str | None = None, limits: Limits | None = None, clock=time.monotonic
    ):
        self.token = token or None
        self.limits = limits or Limits()
        self.clock = clock
        self._key = secrets.token_bytes(16)
        self._requests = Window(self.limits.requests_per_minute, 60)
        self._agent = Window(self.limits.agent_per_hour, 3600)
        self._running: dict[str, set[str]] = defaultdict(set)
        self._lock = threading.Lock()

    # Access

    @property
    def required(self) -> bool:
        return self.token is not None

    def session(self) -> str:
        return hmac.new(self._key, (self.token or "").encode(), hashlib.sha256).hexdigest()

    def signed_in(self, request: Request) -> bool:
        return not self.required or hmac.compare_digest(
            request.cookies.get(COOKIE, ""), self.session()
        )

    def sign_in(self, token: str) -> bool:
        return self.required and hmac.compare_digest(token.encode(), (self.token or "").encode())

    @staticmethod
    def client(request: Request) -> str:
        return request.cookies.get(COOKIE) or (request.client.host if request.client else "local")

    # Limits

    def check_request(self, request: Request) -> None:
        """Called for every /api request; raises Refused when the client must sign in or wait."""
        path = request.url.path
        if path == "/api/session":
            if request.method == "POST":  # sign-in attempts count, so a token can't be guessed fast
                self._count(self._requests, self.client(request), "Too many requests")
            return
        if not self.signed_in(request):
            raise Refused(401, "Sign in with the workbench access token.")
        if not path.startswith("/api/jobs/"):
            self._count(self._requests, self.client(request), "Too many requests")

    def start_agent(self, client: str, job_id: str) -> None:
        """Called before an agent job starts; raises Refused over the hourly or concurrent limit."""
        with self._lock:
            if len(self._running[client]) >= self.limits.agent_at_once:
                raise Refused(
                    429,
                    f"{self.limits.agent_at_once} agent runs are already in progress for you. "
                    "Wait for one to finish.",
                    5,
                )
            wait = self._agent.retry_after(client, self.clock())
            if wait is not None:
                raise Refused(
                    429,
                    f"The agent runs at most {self.limits.agent_per_hour} times an hour per user. "
                    f"Try again in {math.ceil(wait / 60)} min, or use the rules.",
                    wait,
                )
            self._running[client].add(job_id)

    def end_agent(self, client: str, job_id: str) -> None:
        with self._lock:
            self._running[client].discard(job_id)

    def _count(self, window: Window, client: str, what: str) -> None:
        with self._lock:
            wait = window.retry_after(client, self.clock())
        if wait is not None:
            raise Refused(429, f"{what}: wait {math.ceil(wait)} s and try again.", wait)
