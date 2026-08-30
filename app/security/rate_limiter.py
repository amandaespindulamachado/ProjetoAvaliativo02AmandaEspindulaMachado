"""Sliding-window rate limiter for destructive actions."""
from __future__ import annotations

import time
from collections import deque
from threading import Lock


class DestructiveActionRateLimiter:
    """Allow at most MAX_ACTIONS destructive actions in WINDOW_SECONDS.

    Thread-safe via Lock.
    """

    MAX_ACTIONS: int = 3
    WINDOW_SECONDS: int = 60

    def __init__(
        self,
        max_actions: int | None = None,
        window_seconds: int | None = None,
    ) -> None:
        self._max = max_actions if max_actions is not None else self.MAX_ACTIONS
        self._window = window_seconds if window_seconds is not None else self.WINDOW_SECONDS
        self._timestamps: deque[float] = deque()
        self._lock = Lock()

    def check_and_record(self) -> tuple[bool, int]:
        """Check if a new action is allowed and record it if so.

        Returns:
            (allowed, retry_after_seconds)
            If allowed=False, retry_after_seconds > 0 indicates when to retry.
        """
        now = time.time()
        with self._lock:
            # Evict timestamps outside the sliding window
            while self._timestamps and now - self._timestamps[0] > self._window:
                self._timestamps.popleft()

            if len(self._timestamps) >= self._max:
                oldest = self._timestamps[0]
                retry_at = int(self._window - (now - oldest)) + 1
                return False, retry_at

            self._timestamps.append(now)
            return True, 0

    def current_count(self) -> int:
        """Return current number of actions in the window (for monitoring)."""
        now = time.time()
        with self._lock:
            while self._timestamps and now - self._timestamps[0] > self._window:
                self._timestamps.popleft()
            return len(self._timestamps)


# Singleton instance used by action_executor
_rate_limiter = DestructiveActionRateLimiter()


def get_rate_limiter() -> DestructiveActionRateLimiter:
    return _rate_limiter
