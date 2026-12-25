from datetime import date, datetime, timedelta, timezone
import unittest

from alarm_logic import MAX_ALARMS, add_event_alarms, build_desired_alarms
from alarm_models import AlarmEntry, AlarmSettings
from event_utils import (
    calendar_lines,
    delete_occurrence, describe_event, edit_event, events_on, make_event, normalize_events,
    occurs_on, parse_date_input, parse_time_input, without_work_duplicates,
)

KST = timezone(timedelta(hours=9))


def days_of(event, start, count):
    first = date.fromisoformat(start)
    days = (first + timedelta(days=n) for n in range(count))
    return [day.isoformat() for day in days if occurs_on(event, day)]


class RepeatTests(unittest.TestCase):
    def test_each_repeat_kind(self):
        expected = {
            "none": ["2026-12-22"],
            "daily": [f"2026-12-{day}" for day in range(22, 32)],
            "weekly": ["2026-12-22", "2026-12-29"],
            "biweekly": ["2026-12-22"],
        }
        for repeat, days in expected.items():
            with self.subTest(repeat):
                event = make_event(title="t", start="20261222", repeat=repeat)
                self.assertEqual(days_of(event, "2026-12-15", 17), days)
        biweekly = make_event(title="t", start="20261222", repeat="biweekly")
        self.assertEqual(days_of(biweekly, "2026-12-22", 40), ["2026-12-22", "2027-01-05", "2027-01-19"])

    def test_month_end_and_leap_day_move_to_last_day(self):
        monthly = make_event(title="카드값", start="20270131", repeat="monthly")
        self.assertEqual(days_of(monthly, "2027-01-01", 120), ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"])
        yearly = make_event(title="기념일", start="20280229", repeat="yearly")
        self.assertEqual(days_of(yearly, "2028-01-01", 366 * 5),
                         ["2028-02-29", "2029-02-28", "2030-02-28", "2031-02-28", "2032-02-29"])

    def test_end_date_is_included(self):
        event = make_event(title="t", start="20261222", repeat="weekly", until="20270105")
        self.assertEqual(days_of(event, "2026-12-01", 90), ["2026-12-22", "2026-12-29", "2027-01-05"])

    def test_delete_one_day_only(self):
        weekly = make_event(title="t", start="20261222", repeat="weekly", until="20270105")
        other = make_event(title="other", start="20261229")
        events = delete_occurrence([weekly, other], weekly["id"], "2026-12-29")
        self.assertEqual(days_of(events[0], "2026-12-01", 90), ["2026-12-22", "2027-01-05"])
        self.assertEqual(events[1], other)
        for day in ("2026-12-22", "2027-01-05"):
            events = delete_occurrence(events, weekly["id"], day)
        self.assertEqual(events, [other])

    def test_sorted_with_all_day_first(self):
        events = [make_event(title=t, start="20261222", time=time)
                  for t, time in (("b", "1400"), ("a", "0900"), ("종일", ""))]
        self.assertEqual([e["title"] for e in events_on(events, date(2026, 12, 22))], ["종일", "a", "b"])

    def test_google_event_named_like_the_shift_is_hidden_in_the_cell(self):
        google = {"title": "휴무", "google": True}
        other = {"title": "휴무 여행", "google": True}
        own = {"title": "휴무"}
        self.assertEqual(without_work_duplicates([google, other, own], "휴무"), [other, own])
        self.assertEqual(without_work_duplicates([google], "오전"), [google])
        self.assertEqual(without_work_duplicates([google], ""), [google])

    def test_calendar_lines_puts_daily_events_last(self):
        events = [{"title": "약", "repeat": "daily"}, {"title": "치과", "repeat": "none"},
                  {"title": "동호회", "repeat": "biweekly"}]
        self.assertEqual(calendar_lines(events, 1), (events[1:2], 2))
        self.assertEqual(calendar_lines(events, 3), ([events[1], events[2], events[0]], 0))
        self.assertEqual(calendar_lines([], 1), ([], 0))


class InputTests(unittest.TestCase):
    def test_date_and_time_input(self):
        self.assertEqual(parse_date_input("2026-12-25"), "2026-12-25")
        self.assertEqual([parse_time_input(v) for v in ("", "930", "1430", "09:05")], ["", "09:30", "14:30", "09:05"])
        for bad in ("", "2026122", "20260231"):
            with self.subTest(bad), self.assertRaises(ValueError):
                parse_date_input(bad)
        for bad in ("9", "2460", "2400", "오후2시"):
            with self.subTest(bad), self.assertRaises(ValueError):
                parse_time_input(bad)

    def test_bad_events_are_refused_with_message(self):
        good = dict(title="t", start="20261222")
        for change, message in (
            ({"title": "  "}, "제목"), ({"alarm": 10}, "시간을 입력"),
            ({"repeat": "daily", "until": "20261221"}, "끝나는 날"), ({"repeat": "hourly"}, "반복"),
        ):
            with self.subTest(change), self.assertRaisesRegex(ValueError, message):
                make_event(**{**good, **change})

    def test_edit_keeps_deleted_days_unless_dates_change(self):
        event = make_event(title="t", start="20261222", repeat="weekly", exdates=["2026-12-29"])
        same = edit_event(event, title="new", start="20261222", repeat="weekly")
        self.assertEqual((same["id"], same["title"], same["exdates"]), (event["id"], "new", ["2026-12-29"]))
        self.assertEqual(edit_event(event, title="t", start="20261223", repeat="weekly")["exdates"], [])

    def test_normalize_round_trip_and_drops_broken(self):
        good = make_event(title="병원", start="20261222", time="1400", repeat="monthly", until="20271231",
                          alarm=30, memo="m", exdates=["2027-01-22"])
        self.assertEqual(normalize_events([good]), [good])
        broken = [None, {}, {**good, "id": ""}, {**good, "id": "x", "date": "내일"},
                  {**good, "id": "y", "exdates": None}, {**good, "id": "z", "alarm": "30"}, good]
        self.assertEqual(normalize_events([good, *broken]), [good])
        self.assertEqual(normalize_events({"a": 1}), [])

    def test_description(self):
        event = make_event(title="t", start="20261222", time="1400", repeat="weekly", until="20270105", alarm=30)
        self.assertEqual(describe_event(event), "🔁 매주 (2027.01.05까지)  ⏰ 30분 전")
        self.assertEqual(describe_event(make_event(title="t", start="20261222")), "")


class EventAlarmTests(unittest.TestCase):
    now = datetime(2026, 12, 22, 9, 0, tzinfo=KST)

    def alarms(self, events, work=(), enabled=False, days=90):
        return add_event_alarms(work, events, start_date=self.now.date(), days=days,
                                settings=AlarmSettings(enabled=enabled), timezone=KST, now=self.now)

    def times(self, alarms):
        return [datetime.fromtimestamp(a.trigger_at / 1000, KST).strftime("%m-%d %H:%M") for a in alarms]

    def test_repeating_alarm_works_without_work_alarm(self):
        event = make_event(title="병원", start="20261215", time="1400", repeat="weekly", alarm=30, memo="신분증")
        alarms = self.alarms([event], days=14)
        self.assertEqual(self.times(alarms), ["12-22 13:30", "12-29 13:30"])
        first = alarms[0]
        self.assertEqual((first.title, first.status, first.date, first.memo, first.first_trip),
                         ("병원", "14:00", "2026-12-22", "신분증", ""))
        self.assertEqual(AlarmEntry.from_dict(first.to_dict()), first)

    def test_past_silent_and_deleted_days_do_not_ring(self):
        events = [make_event(title="지남", start="20261222", time="0900", alarm=0),
                  make_event(title="조용", start="20261222", time="1400"),
                  make_event(title="삭제", start="20261222", time="1400", repeat="daily", until="20261223",
                             alarm=0, exdates=["2026-12-22"])]
        self.assertEqual(self.times(self.alarms(events)), ["12-23 14:00"])

    def test_day_before_alarm(self):
        event = make_event(title="t", start="20261224", time="0800", alarm=1440)
        alarm, = self.alarms([event])
        self.assertEqual(self.times([alarm]), ["12-23 08:00"])
        self.assertEqual((alarm.date, alarm.message), ("2026-12-24", "12월 24일 08:00 일정"))

    def test_same_minute_alarms_are_merged(self):
        events = [make_event(title="약", start="20261223", time="0530", alarm=0),
                  make_event(title="전화", start="20261223", time="0600", alarm=30)]
        merged, = self.alarms(events)
        self.assertEqual((merged.title, merged.memo), ("일정 2개", "05:30 약\n06:00 전화"))

        work = build_desired_alarms(
            start_date=date(2026, 12, 23), days=1, timezone=KST, now=self.now,
            settings=AlarmSettings(enabled=True), get_day_info=lambda key: {"status": "오전", "memo": "교대"})
        both, = self.alarms(events, work)
        self.assertEqual((both.alarm_id, both.title), (work[0].alarm_id, "오전근무 알람"))
        self.assertEqual(both.memo, "교대\n일정 05:30 약\n일정 06:00 전화")

    def test_ids_are_unique_and_count_is_capped(self):
        events = [make_event(title=str(n), start="20261222", time=f"{10 + n}00", repeat="daily", alarm=0) for n in range(6)]
        work = build_desired_alarms(
            start_date=self.now.date(), timezone=KST, now=self.now,
            settings=AlarmSettings(enabled=True), get_day_info=lambda key: {"status": "오전"})
        alarms = self.alarms(events, work)
        self.assertEqual(len(alarms), MAX_ALARMS)
        self.assertEqual(alarms, sorted(alarms, key=lambda a: a.trigger_at))
        for field in ("alarm_id", "request_code"):
            self.assertEqual(len({getattr(a, field) for a in alarms}), MAX_ALARMS)
        self.assertTrue(all(0 < a.request_code < 2 ** 31 for a in alarms))


if __name__ == "__main__":
    unittest.main()
