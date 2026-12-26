"""Order simulator: status is a pure function of time, so no background worker is needed."""

from datetime import datetime

# (status, seconds after placing at SIM_SPEED=1)
TIMELINE = [
    ("PLACED", 0),
    ("ACCEPTED", 20),
    ("PREPARING", 60),
    ("OUT_FOR_DELIVERY", 150),
    ("DELIVERED", 300),
]
CANCELLED = "CANCELLED"
CANCELLABLE = ("PLACED", "ACCEPTED")
FINAL = ("DELIVERED", CANCELLED)


def status_at(placed_at: datetime, now: datetime, sim_speed: float) -> str:
    elapsed = (now - placed_at).total_seconds() * sim_speed
    return [status for status, after in TIMELINE if elapsed >= after or after == 0][-1]


def steps_between(old: str, new: str) -> list[str]:
    """Statuses passed through when moving from old to new, for the history table."""
    names = [status for status, _ in TIMELINE]
    return names[names.index(old) + 1 : names.index(new) + 1]
