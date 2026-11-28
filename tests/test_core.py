import datetime as dt
import unittest

from tiny_systemd_timer_calendar import (
    CalendarSpec,
    iter_between,
    parse,
    parse_many,
)


class ParseTests(unittest.TestCase):
    def test_bare_time(self):
        spec = parse("09:00")
        self.assertEqual(
            spec,
            CalendarSpec(None, None, None, 9, 0, 0),
        )

    def test_full_wildcard_datetime(self):
        spec = parse("*-*-* 02:00:00")
        self.assertEqual(
            spec,
            CalendarSpec(None, None, None, 2, 0, 0),
        )

    def test_weekday_range(self):
        spec = parse("Mon..Fri 09:00")
        self.assertEqual(spec.weekdays, (0, 1, 2, 3, 4))
        self.assertEqual(spec.hour, 9)
        self.assertEqual(spec.minute, 0)
        self.assertEqual(spec.second, 0)

    def test_single_weekday(self):
        spec = parse("sun 23:59:59")
        self.assertEqual(spec.weekdays, (6,))
        self.assertEqual(spec.second, 59)

    def test_explicit_month_and_day(self):
        spec = parse("*-12-25 00:00")
        self.assertEqual(spec.month, 12)
        self.assertEqual(spec.day, 25)

    def test_reject_concrete_year(self):
        with self.assertRaises(ValueError):
            parse("2024-01-01 00:00")

    def test_reject_out_of_range(self):
        with self.assertRaises(ValueError):
            parse("25:00")
        with self.assertRaises(ValueError):
            parse("*-13-01 00:00")

    def test_reject_empty(self):
        with self.assertRaises(ValueError):
            parse("   ")

    def test_parse_many_preserves_order(self):
        specs = parse_many(["09:00", "Mon 10:00"])
        self.assertEqual(specs[0].hour, 9)
        self.assertEqual(specs[1].weekdays, (0,))


class MatchTests(unittest.TestCase):
    def test_matches_weekday_and_time(self):
        spec = parse("Mon..Fri 09:00")
        monday = dt.datetime(2024, 1, 1, 9, 0, 0)  # 2024-01-01 is a Monday.
        saturday = dt.datetime(2024, 1, 6, 9, 0, 0)
        self.assertTrue(spec.matches(monday))
        self.assertFalse(spec.matches(saturday))

    def test_matches_second(self):
        spec = parse("*-*-* 02:00:30")
        self.assertTrue(spec.matches(dt.datetime(2024, 3, 4, 2, 0, 30)))
        self.assertFalse(spec.matches(dt.datetime(2024, 3, 4, 2, 0, 0)))


class IterTests(unittest.TestCase):
    def test_iter_between_minute_step(self):
        spec = parse("09:00")
        start = dt.datetime(2024, 1, 1, 8, 59)
        end = dt.datetime(2024, 1, 1, 9, 1)
        got = list(iter_between(spec, start, end))
        self.assertEqual(got, [dt.datetime(2024, 1, 1, 9, 0)])

    def test_iter_between_second_step(self):
        spec = parse("*-*-* 02:00:30")
        start = dt.datetime(2024, 1, 1, 2, 0, 29)
        end = dt.datetime(2024, 1, 1, 2, 0, 31)
        got = list(iter_between(spec, start, end))
        self.assertEqual(got, [dt.datetime(2024, 1, 1, 2, 0, 30)])

    def test_iter_between_empty_range(self):
        spec = parse("09:00")
        start = dt.datetime(2024, 1, 1, 10, 0)
        end = dt.datetime(2024, 1, 1, 9, 0)
        self.assertEqual(list(iter_between(spec, start, end)), [])

    def test_calendar_spec_iter_is_unbounded(self):
        # The iterator is unbounded; take a few elements and stop.
        spec = parse("*-*-* 00:00:00")
        it = iter(spec)
        first = next(it)
        self.assertEqual(first, dt.datetime.min)
        second = next(it)
        self.assertEqual(second, dt.datetime.min + dt.timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
