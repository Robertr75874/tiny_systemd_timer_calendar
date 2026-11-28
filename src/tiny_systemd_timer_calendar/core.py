"""Core parsing of systemd OnCalendar expressions.

We support the common subset of systemd calendar events that appears in
practice: weekday ranges, month/day/time fields, and the special ``*`` and
``*-*-*`` forms.  We deliberately do not implement the full systemd grammar
(``~``, ``/`` step syntax, timezone suffixes, ``minutely``/``hourly`` aliases);
supporting them would require a much larger parser and is not needed for the
stated purpose of producing comparable, iterable datetimes.

The parser is intentionally lenient about whitespace and accepts both a bare
time (``09:00``) and a full date-time.  Missing date fields default to ``*``.
"""

from __future__ import annotations

import calendar as _calendar
import datetime as _dt
import re
from typing import Iterable, Iterator, List, Optional, Sequence, Tuple


__all__ = ["CalendarSpec", "parse", "parse_many", "iter_between"]


_WEEKDAYS = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}


class CalendarSpec:
    """A parsed systemd OnCalendar expression.

    The specification is stored as a set of integer fields.  ``None`` means
    "any value" (the ``*`` wildcard).  Weekdays are stored as a sorted tuple of
    integers where Monday is 0 and Sunday is 6.

    The object is immutable and hashable, so it can be compared and used as a
    dictionary key.
    """

    __slots__ = ("weekdays", "month", "day", "hour", "minute", "second")

    def __init__(
        self,
        weekdays: Optional[Tuple[int, ...]],
        month: Optional[int],
        day: Optional[int],
        hour: Optional[int],
        minute: Optional[int],
        second: Optional[int],
    ) -> None:
        object.__setattr__(self, "weekdays", weekdays)
        object.__setattr__(self, "month", month)
        object.__setattr__(self, "day", day)
        object.__setattr__(self, "hour", hour)
        object.__setattr__(self, "minute", minute)
        object.__setattr__(self, "second", second)

    def __setattr__(self, name: str, value: object) -> None:  # pragma: no cover
        raise AttributeError("CalendarSpec is immutable")

    def __repr__(self) -> str:
        return (
            "CalendarSpec(weekdays={!r}, month={!r}, day={!r}, "
            "hour={!r}, minute={!r}, second={!r})"
        ).format(
            self.weekdays,
            self.month,
            self.day,
            self.hour,
            self.minute,
            self.second,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CalendarSpec):
            return NotImplemented
        return (
            self.weekdays == other.weekdays
            and self.month == other.month
            and self.day == other.day
            and self.hour == other.hour
            and self.minute == other.minute
            and self.second == other.second
        )

    def __hash__(self) -> int:
        return hash(
            (
                self.weekdays,
                self.month,
                self.day,
                self.hour,
                self.minute,
                self.second,
            )
        )

    def matches(self, when: _dt.datetime) -> bool:
        """Return True if *when* satisfies every field of this spec."""
        if self.weekdays is not None and when.weekday() not in self.weekdays:
            return False
        if self.month is not None and when.month != self.month:
            return False
        if self.day is not None and when.day != self.day:
            return False
        if self.hour is not None and when.hour != self.hour:
            return False
        if self.minute is not None and when.minute != self.minute:
            return False
        if self.second is not None and when.second != self.second:
            return False
        return True

    def __iter__(self) -> Iterator[_dt.datetime]:
        """Iterate over matching datetimes starting from ``datetime.min``.

        This is unbounded; callers should use :func:`iter_between` for a
        bounded range.
        """
        return iter_between(self, _dt.datetime.min, None)


_DAY_RANGE_RE = re.compile(r"^([a-z]{3})(?:\.\.([a-z]{3}))?$")


def _parse_weekday(token: str) -> Optional[Tuple[int, ...]]:
    """Parse a weekday token such as ``mon`` or ``mon..fri``.

    Returns ``None`` for ``*`` and raises ``ValueError`` for anything else.
    """
    if token == "*":
        return None
    match = _DAY_RANGE_RE.match(token.lower())
    if not match:
        raise ValueError("invalid weekday token: {!r}".format(token))
    start_name, end_name = match.group(1), match.group(2)
    try:
        start = _WEEKDAYS[start_name]
    except KeyError:
        raise ValueError("unknown weekday: {!r}".format(start_name))
    if end_name is None:
        return (start,)
    try:
        end = _WEEKDAYS[end_name]
    except KeyError:
        raise ValueError("unknown weekday: {!r}".format(end_name))
    if start <= end:
        return tuple(range(start, end + 1))
    # Wrap-around range, e.g. ``fri..mon``.
    return tuple(list(range(start, 7)) + list(range(0, end + 1)))


def _parse_int_field(token: str, low: int, high: int, name: str) -> Optional[int]:
    if token == "*":
        return None
    try:
        value = int(token)
    except ValueError:
        raise ValueError("invalid {} field: {!r}".format(name, token))
    if not (low <= value <= high):
        raise ValueError(
            "{} field out of range: {!r} (expected {}..{})".format(
                name, token, low, high
            )
        )
    return value


def _parse_time_part(part: str) -> Tuple[int, int, int]:
    """Parse ``HH:MM`` or ``HH:MM:SS`` into three integers."""
    pieces = part.split(":")
    if len(pieces) == 2:
        hour_s, minute_s = pieces
        second_s = "0"
    elif len(pieces) == 3:
        hour_s, minute_s, second_s = pieces
    else:
        raise ValueError("invalid time field: {!r}".format(part))
    hour = _parse_int_field(hour_s, 0, 23, "hour")
    minute = _parse_int_field(minute_s, 0, 59, "minute")
    second = _parse_int_field(second_s, 0, 59, "second")
    return (hour, minute, second)  # type: ignore[return-value]


def parse(expr: str) -> CalendarSpec:
    """Parse a single OnCalendar expression into a :class:`CalendarSpec`.

    The accepted grammar is::

        [WEEKDAY] [DATE] TIME

    where ``DATE`` is ``YYYY-MM-DD`` or ``*-*-*`` (both only in the wildcard
    sense; concrete years are not supported) and ``TIME`` is ``HH:MM`` or
    ``HH:MM:SS``.  Weekdays may be a single day (``mon``) or a range
    (``mon..fri``).  A bare time such as ``09:00`` is also accepted and is
    treated as ``*-*-* 09:00:00``.
    """
    if not isinstance(expr, str):
        raise TypeError("expression must be a string")
    tokens = expr.strip().split()
    if not tokens:
        raise ValueError("empty calendar expression")

    weekdays: Optional[Tuple[int, ...]] = None
    month: Optional[int] = None
    day: Optional[int] = None
    hour: Optional[int] = None
    minute: Optional[int] = None
    second: Optional[int] = None

    idx = 0
    if idx < len(tokens) and tokens[idx] != "*" and ".." in tokens[idx]:
        weekdays = _parse_weekday(tokens[idx])
        idx += 1
    elif idx < len(tokens) and tokens[idx].lower() in _WEEKDAYS:
        weekdays = _parse_weekday(tokens[idx])
        idx += 1

    date_tokens: List[str] = []
    while idx < len(tokens) and ":" not in tokens[idx]:
        date_tokens.append(tokens[idx])
        idx += 1

    if date_tokens:
        if len(date_tokens) != 1:
            raise ValueError("unexpected date tokens: {!r}".format(date_tokens))
        date_token = date_tokens[0]
        if date_token == "*" or date_token == "*-*-*":
            pass
        else:
            parts = date_token.split("-")
            if len(parts) != 3:
                raise ValueError("invalid date field: {!r}".format(date_token))
            year_s, month_s, day_s = parts
            if year_s != "*":
                raise ValueError(
                    "concrete years are not supported: {!r}".format(date_token)
                )
            month = _parse_int_field(month_s, 1, 12, "month")
            day = _parse_int_field(day_s, 1, 31, "day")

    if idx >= len(tokens):
        raise ValueError("missing time field in {!r}".format(expr))

    time_token = tokens[idx]
    idx += 1
    if idx != len(tokens):
        raise ValueError("unexpected trailing tokens in {!r}".format(expr))

    hour, minute, second = _parse_time_part(time_token)

    return CalendarSpec(weekdays, month, day, hour, minute, second)


def parse_many(exprs: Iterable[str]) -> List[CalendarSpec]:
    """Parse several expressions, preserving order."""
    return [parse(expr) for expr in exprs]


def iter_between(
    spec: CalendarSpec,
    start: _dt.datetime,
    end: Optional[_dt.datetime],
) -> Iterator[_dt.datetime]:
    """Yield datetimes matching *spec* in ``[start, end)``.

    If *end* is ``None`` the iterator is unbounded.  The implementation
    advances minute by minute when the spec has no second constraint, and
    second by second otherwise.  This is simple and predictable; it is not
    the fastest possible approach, but it keeps the semantics obvious.
    """
    if end is not None and end <= start:
        return

    step = _dt.timedelta(seconds=1) if spec.second is not None else _dt.timedelta(minutes=1)
    current = start.replace(microsecond=0)
    if spec.second is None:
        # Align to the next whole minute so we do not skip a match that starts
        # exactly at ``start``.
        if current.second or current.microsecond:
            current = current.replace(second=0, microsecond=0) + _dt.timedelta(minutes=1)

    while end is None or current < end:
        if spec.matches(current):
            yield current
        current += step


def _days_in_month(year: int, month: int) -> int:
    return _calendar.monthrange(year, month)[1]


def _validate_day(spec: CalendarSpec, when: _dt.datetime) -> bool:
    """Return True if the day field is consistent with the month.

    ``matches`` already checks equality; this helper exists so callers can
    distinguish "the spec says day 31 but the month has 30 days" from a plain
    mismatch.  It is used by the tests to document the chosen behaviour.
    """
    if spec.day is None:
        return True
    if spec.month is None:
        return 1 <= spec.day <= 31
    return spec.day <= _days_in_month(when.year, spec.month)
