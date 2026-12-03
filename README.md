# tiny_systemd_timer_calendar

Parses systemd's `OnCalendar` time expressions (for example `Mon..Fri 09:00` or `*-*-* 02:00:00`) into comparable, iterable `datetime` objects.

```python
from datetime import datetime
from tiny_systemd_timer_calendar import parse, iter_between

spec = parse("Mon..Fri 09:00")
assert spec.matches(datetime(2024, 1, 1, 9, 0))  # Monday

start = datetime(2024, 1, 1, 8, 59)
end = datetime(2024, 1, 1, 9, 1)
print(list(iter_between(spec, start, end)))
# [datetime.datetime(2024, 1, 1, 9, 0)]
```

The exported names are `CalendarSpec`, `parse`, `parse_many`, and `iter_between`.

## Why this exists

Systemd timer expressions are compact and human-friendly, but they are not Python values. This library turns them into a small immutable `CalendarSpec` that you can compare, hash, and iterate over. The trade-off is scope: the parser handles the common subset (`Mon..Fri`, `*-*-* HH:MM`, and `HH:MM:SS`) and deliberately rejects concrete years and step syntax such as `*/5`. That keeps the code small and the semantics unambiguous, at the cost of not covering every corner of systemd's grammar.

## The awkward edge

Weekday ranges wrap around. `fri..mon` means Friday, Saturday, Sunday, and Monday, not an empty set. The parser expands wrap-around ranges into the corresponding integer tuple, and the tests pin that behaviour down.

A second edge: a spec with no second field iterates minute by minute, while a spec with an explicit second iterates second by second. This is a deliberate choice to avoid yielding 60 times more datetimes than the caller asked for when the seconds are not constrained.

## Design notes

The window stores values eagerly rather than keeping running aggregates. Running
sums drift with floating point over long streams, and recomputing from a small
buffer is cheap enough that the drift is not worth the speed.

