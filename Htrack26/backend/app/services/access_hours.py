"""Weekly access hours: is a schedule open right now, and when does that change?

Pure functions (no database), so they are easy to test with fixed times.
A window is ``{"day": 0-6 (Monday=0), "start": "HH:MM", "end": "HH:MM"}``,
read in the schedule's time zone. ``end`` may be "24:00" (midnight at the
end of that day). Back-to-back windows, such as Mon 22:00-24:00 followed by
Tue 00:00-06:00, are treated as one continuous opening.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MINUTES_PER_DAY = 24 * 60


def parse_hhmm(value: str, *, allow_end_of_day: bool = False) -> int:
    """"09:30" -> 570 minutes after midnight. Raises ValueError for bad input."""
    try:
        hours_text, minutes_text = value.strip().split(":")
        hours, minutes = int(hours_text), int(minutes_text)
    except (AttributeError, ValueError):
        raise ValueError(f'"{value}" is not a time in HH:MM format.') from None
    if allow_end_of_day and (hours, minutes) == (24, 0):
        return MINUTES_PER_DAY
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError(f'"{value}" is not a valid time of day.')
    return hours * 60 + minutes


def format_minutes(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def is_valid_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


@lru_cache(maxsize=1)
def timezone_names() -> list[str]:
    return sorted(available_timezones())


@dataclass(frozen=True)
class Window:
    day: int
    start: int  # minutes after midnight
    end: int  # minutes after midnight, up to 1440

    @classmethod
    def from_dict(cls, data: dict) -> "Window":
        return cls(
            day=int(data["day"]),
            start=parse_hhmm(data["start"]),
            end=parse_hhmm(data["end"], allow_end_of_day=True),
        )

    def to_dict(self) -> dict:
        return {"day": self.day, "start": format_minutes(self.start), "end": format_minutes(self.end)}


def normalize_windows(raw: list[dict]) -> list[dict]:
    """Validate windows and return them sorted. Raises ValueError with a readable message."""
    windows = sorted((Window.from_dict(item) for item in raw), key=lambda w: (w.day, w.start))
    for window in windows:
        if not 0 <= window.day <= 6:
            raise ValueError("Day must be between 0 (Monday) and 6 (Sunday).")
        if window.start >= window.end:
            raise ValueError(
                f"{DAY_NAMES[window.day]}: the end time must be later than the start time "
                f"({format_minutes(window.start)}–{format_minutes(window.end)})."
            )
    for previous, current in zip(windows, windows[1:]):
        if previous.day == current.day and current.start < previous.end:
            raise ValueError(f"{DAY_NAMES[current.day]}: two time windows overlap.")
    return [w.to_dict() for w in windows]


def describe(raw: list[dict]) -> str:
    """Short human summary, e.g. "Mon–Fri 09:00–17:00 · Sat 10:00–13:00"."""
    windows = [Window.from_dict(item) for item in raw]
    if not windows:
        return "No hours set"

    by_day: dict[int, str] = {}
    for day in range(7):
        ranges = sorted((w.start, w.end) for w in windows if w.day == day)
        if ranges:
            by_day[day] = ", ".join(f"{format_minutes(s)}–{format_minutes(e)}" for s, e in ranges)

    if len(by_day) == 7 and len(set(by_day.values())) == 1:
        hours = next(iter(by_day.values()))
        return "Every day, all day" if hours == "00:00–24:00" else f"Every day {hours}"

    parts: list[str] = []
    day = 0
    while day < 7:
        if day not in by_day:
            day += 1
            continue
        run_end = day
        while run_end + 1 < 7 and by_day.get(run_end + 1) == by_day[day]:
            run_end += 1
        if run_end == day:
            label = DAY_NAMES[day]
        elif run_end == day + 1:
            label = f"{DAY_NAMES[day]}, {DAY_NAMES[run_end]}"
        else:
            label = f"{DAY_NAMES[day]}–{DAY_NAMES[run_end]}"
        parts.append(f"{label} {by_day[day]}")
        day = run_end + 1
    return " · ".join(parts)


@dataclass(frozen=True)
class OpenState:
    open_now: bool
    # When the current opening ends (if open) or the next one starts (if closed).
    # None when there is no such moment within the next week.
    closes_at: datetime | None
    opens_at: datetime | None


def _local_intervals(windows: list[Window], zone: ZoneInfo, first_day: date) -> list[tuple[datetime, datetime]]:
    """Concrete, merged openings from the day before ``first_day`` for 9 days."""
    intervals: list[tuple[datetime, datetime]] = []
    for offset in range(-1, 8):
        day = first_day + timedelta(days=offset)
        for w in windows:
            if w.day != day.weekday():
                continue
            start = datetime.combine(day, time()) + timedelta(minutes=w.start)
            end = datetime.combine(day, time()) + timedelta(minutes=w.end)
            intervals.append((start.replace(tzinfo=zone), end.replace(tzinfo=zone)))
    intervals.sort()

    merged: list[tuple[datetime, datetime]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def open_state(raw: list[dict], timezone: str, now: datetime, *, enabled: bool = True) -> OpenState:
    """Is the schedule open at ``now`` (an aware datetime), and when does that change?"""
    if not enabled or not raw:
        return OpenState(open_now=False, closes_at=None, opens_at=None)
    zone = ZoneInfo(timezone)
    local_now = now.astimezone(zone)
    windows = [Window.from_dict(item) for item in raw]

    horizon = datetime.combine(local_now.date() + timedelta(days=8), time()).replace(tzinfo=zone)
    for start, end in _local_intervals(windows, zone, local_now.date()):
        if start <= local_now < end:
            # An opening that runs past the horizon (e.g. 24/7) never closes.
            return OpenState(open_now=True, closes_at=end if end < horizon else None, opens_at=None)
        if start > local_now:
            return OpenState(open_now=False, closes_at=None, opens_at=start)
    return OpenState(open_now=False, closes_at=None, opens_at=None)
