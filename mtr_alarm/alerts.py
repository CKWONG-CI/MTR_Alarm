"""Warning and completion decisions from fresh estimates only."""

from __future__ import annotations

from datetime import timedelta

from .tracking import Estimate

# The warning fires strictly below this remaining time.
WARNING_THRESHOLD = timedelta(minutes=2)
# The exceptional destination refetch is made this many seconds before estimated arrival.
REFETCH_LEAD_SECONDS = 20.0


class ArrivalMonitor:
    """Tracks the once-only warning, the single exceptional refetch and estimated completion.

    Times are on the controller's local clock. Every method consumes a fresh matched estimate;
    a failure or no match must be followed by :meth:`cancel`, after which nothing is scheduled.
    """

    def __init__(self) -> None:
        self.warning_issued = False
        self.refetch_at: float | None = None
        self.completion_at: float | None = None
        self._refetched = False
        self._cancelled = False

    @property
    def waiting_for_arrival(self) -> bool:
        return self.completion_at is not None

    def on_routine(self, estimate: Estimate) -> bool:
        """Process a routine estimate. Returns True when the warning should be shown now.

        While the destination is next, the refetch time follows the latest estimate. After the
        refetch, the latest fresh estimate replaces the pending completion time.
        """
        if self._cancelled:
            return False
        if not estimate.is_destination:
            self.refetch_at = None
            return False
        if self._refetched:
            self.completion_at = estimate.arrival_local
        else:
            self.refetch_at = estimate.arrival_local - REFETCH_LEAD_SECONDS
        return self._should_warn(estimate)

    def on_refetch(self, estimate: Estimate) -> bool:
        """Process the exceptional refetch: its arrival timestamp sets the completion time."""
        if self._cancelled or not estimate.is_destination:
            return False
        self._refetched = True
        self.refetch_at = None
        self.completion_at = estimate.arrival_local
        return self._should_warn(estimate)

    def cancel(self) -> None:
        self._cancelled = True
        self.refetch_at = None
        self.completion_at = None

    def _should_warn(self, estimate: Estimate) -> bool:
        if self.warning_issued or estimate.remaining >= WARNING_THRESHOLD:
            return False
        self.warning_issued = True
        return True
