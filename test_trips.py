"""순번별 회차 시간표와 회차 알람 테스트: python -m unittest test_trips"""
import re
import unittest
from datetime import date, datetime, timedelta, timezone

from alarm_logic import add_trip_alarms, build_desired_alarms, build_reconcile_plan
from alarm_models import TRIP_SHIFT, AlarmSettings
from data_utils import normalize_schedules
from route_schedule import (
    ROUTE_SCHEDULES, ROUTE_TRIPS, lookup_schedule, lookup_trips, normalize_trip_times, refresh_company_times, service_or_day,
    trip_key, valid_trips,
)
from widget_utils import build_widget_data

KST = timezone(timedelta(hours=9))


def minutes(value):
    return int(value[:2]) * 60 + int(value[3:])


class TripTableTests(unittest.TestCase):
    def test_every_order_has_trips_that_start_with_the_first_trip(self):
        for route, services in ROUTE_TRIPS.items():
            self.assertEqual(set(services), set(ROUTE_SCHEDULES[route]), route)
            for service, rows in services.items():
                orders = ROUTE_SCHEDULES[route][service]["orders"]
                self.assertEqual(len(rows), len(orders), (route, service))
                for order, item in orders.items():
                    whole = []
                    for status, shift in (("오전", "morning"), ("오후", "afternoon")):
                        trips = lookup_trips(route, service, status, order)
                        self.assertEqual(trips[0], item[shift]["time"], (route, service, order, status))
                        self.assertGreaterEqual(len(trips), 2)
                        whole += trips
                    for time in whole:
                        self.assertRegex(time, r"^([01]\d|2[0-3]):[0-5]\d$")
                    gaps = [minutes(b) - minutes(a) for a, b in zip(whole, whole[1:])]
                    self.assertTrue(all(90 <= gap <= 345 for gap in gaps), (route, service, order, whole))

    def test_route_75_matches_the_trip_count_on_the_timetable(self):
        for service, total in (("weekday", 72), ("saturday", 57), ("sunday_holiday", 50)):
            self.assertEqual(sum(len(re.findall(r"\d\d:\d\d", row)) for row in ROUTE_TRIPS["75"][service]), total)

    def test_route_97_matches_the_trip_count_on_the_timetable(self):
        for service, total in (("weekday", 50), ("saturday", 40), ("sunday_holiday", 35)):
            rows = ROUTE_TRIPS["급행97"][service]
            self.assertEqual(sum(len(re.findall(r"\d\d:\d\d", row)) for row in rows), total)
            # 회차마다 앞 순번과의 간격이 고르다. 옮겨 적다 틀린 숫자가 있으면 여기서 걸린다.
            for column in zip(*(re.findall(r"\d\d:\d\d", row) for row in rows)):
                gaps = [minutes(b) - minutes(a) for a, b in zip(column, column[1:])]
                self.assertTrue(all(17 <= gap <= 32 for gap in gaps), (service, column))

    def test_route_78_matches_the_trip_count_on_the_timetable(self):
        for service, total in (("weekday", 47), ("saturday", 35), ("sunday_holiday", 35)):
            rows = [re.findall(r"\d\d:\d\d", row) for row in ROUTE_TRIPS["78"][service]]
            self.assertEqual(sum(map(len, rows)), total)
            # 마지막 순번은 한 회차 먼저 끝난다. 나머지는 회차마다 앞 순번과의 간격이 고르다.
            self.assertEqual([len(row) for row in rows], [6] * (len(rows) - 1) + [5])
            for index in range(6):
                column = [row[index] for row in rows if len(row) > index]
                gaps = [minutes(b) - minutes(a) for a, b in zip(column, column[1:])]
                self.assertTrue(all(15 <= gap <= 40 for gap in gaps), (service, column))

    def test_route_77_matches_the_timetable_columns(self):
        for service, total in (("weekday", 38), ("saturday", 32), ("sunday_holiday", 32)):
            rows = [re.findall(r"\d\d:\d\d", row) for row in ROUTE_TRIPS["77"][service]]
            self.assertEqual(sum(map(len, rows)), total)
            # 시간표는 7칸이고, 6번 도는 순번은 첫 칸이 비어 있다. 칸마다 간격이 고르다.
            table = [[None] * (7 - len(row)) + row for row in rows]
            for cells in zip(*table):
                column = [cell for cell in cells if cell]
                gaps = [minutes(b) - minutes(a) for a, b in zip(column, column[1:])]
                self.assertTrue(all(10 <= gap <= 45 for gap in gaps), (service, column))

    def test_known_days(self):
        self.assertEqual(lookup_trips("77", "weekday", "오후", "5"), ["13:10", "16:15", "19:35", "22:40"])
        self.assertEqual(lookup_trips("78", "sunday_holiday", "오후", "6"), ["14:05", "17:25", "20:25"])
        self.assertEqual(lookup_trips("76번", "weekday", "오전", "1"), ["04:55", "07:45", "10:55"])
        self.assertEqual(lookup_trips("76", "sunday_holiday", "오후", 5), ["13:40", "16:55", "20:00"])
        self.assertEqual(lookup_trips("12", "weekday", "오전", "10"), ["05:00", "08:00"])
        self.assertEqual(lookup_trips("30", "saturday", "오후", "16"), ["12:10", "17:25"])
        self.assertEqual(lookup_trips("급행97", "weekday", "오후", "4"), ["13:00", "16:25", "20:16"])

    def test_edited_first_trip_and_missing_tables(self):
        self.assertEqual(lookup_trips("76", "weekday", "오전", "1", "05:10"), ["05:10", "07:45", "10:55"])
        self.assertEqual(lookup_trips("76", "weekday", "오전", "1", "08:00"), ["08:00", "10:55"])
        self.assertEqual(lookup_trips("999", "weekday", "오전", "1", "04:50"), ["04:50"])
        self.assertEqual(lookup_trips("76", "weekday", "오전", "", "05:00"), ["05:00"])
        self.assertEqual(lookup_trips("76", "weekday", "오전", "99"), [])
        self.assertEqual(lookup_trips("76", "weekday", "휴무", "1"), [])

    def test_saved_days_follow_a_changed_timetable(self):
        day = dict(route_number="76", service_type="weekday", status="오후", order_no="1", start_time="14:15")
        days = {"2026-12-24": dict(day), "2026-12-28": dict(day), "2026-12-29": dict(day, start_time_override=True)}
        self.assertEqual(refresh_company_times(days, "2026-12-26"), 1)
        self.assertEqual([info["start_time"] for info in days.values()], ["14:15", "14:20", "14:15"])


class ChangedTripTests(unittest.TestCase):
    custom = {"76|weekday|오전|3": ["05:55", "08:40", "11:40"]}

    def test_changed_times_come_before_the_timetable(self):
        self.assertEqual(lookup_trips("76번", "weekday", "오전", 3, custom=self.custom), ["05:55", "08:40", "11:40"])
        self.assertEqual(lookup_schedule("76", "weekday", "오전", "3", self.custom)["time"], "05:55")
        for service, status, order in (("saturday", "오전", "3"), ("weekday", "오후", "3"), ("weekday", "오전", "4")):
            self.assertEqual(lookup_trips("76", service, status, order, custom=self.custom),
                             lookup_trips("76", service, status, order))
        # 그날 첫탕만 고친 날은 나머지 회차가 바꾼 시간을 따른다.
        self.assertEqual(lookup_trips("76", "weekday", "오전", "3", "06:00", self.custom), ["06:00", "08:40", "11:40"])

    def test_route_without_a_timetable_can_have_times(self):
        custom = {trip_key("900", "weekday", "오후", "2"): ["14:00", "17:00"]}
        self.assertEqual(lookup_schedule("900", "weekday", "오후", "2", custom), {"time": "14:00", "departure": ""})
        self.assertIsNone(lookup_schedule("900", "weekday", "오후", "3", custom))
        self.assertEqual(trip_key("", "weekday", "오후", "2"), "")
        self.assertEqual(trip_key("900", "weekday", "휴무", "2"), "")

    def test_own_route_uses_the_day_of_the_week(self):
        self.assertEqual([service_or_day("900", day) for day in ("weekday", "saturday", "sunday")],
                         ["weekday", "saturday", "sunday_holiday"])
        self.assertEqual(service_or_day("900", "sunday", "weekday"), "sunday_holiday")
        self.assertEqual(service_or_day("76", "weekday"), "weekday")

    def test_saved_days_follow_changed_times(self):
        day = dict(route_number="76", service_type="weekday", status="오전", order_no="3", start_time="05:50")
        days = {"2026-12-25": dict(day), "2026-12-28": dict(day), "2026-12-29": dict(day, start_time_override=True)}
        refresh_company_times(days, "2026-12-26", self.custom)
        self.assertEqual([info["start_time"] for info in days.values()], ["05:50", "05:55", "05:50"])

    def test_broken_times_are_dropped(self):
        self.assertEqual(valid_trips(["05:00", "08:00", "11:00", "14:00"]), ["05:00", "08:00", "11:00", "14:00"])
        for bad in (None, [], ["5:00"], ["25:00"], ["08:00", "08:00"], ["08:00", "05:00"], [3], ["05:00"] * 7):
            self.assertEqual(valid_trips(bad), [])
        self.assertEqual(normalize_trip_times({**self.custom, "x": ["05:00"], "76|weekday|오전|a": ["05:00"], 3: []}), self.custom)
        self.assertEqual(normalize_trip_times([]), {})

    def test_one_day_times_survive_saving(self):
        day = dict(status="오전", start_time="05:55", order_no="3", route_number="76", start_time_override=True)
        saved = lambda **more: normalize_schedules({"2026-12-28": {**day, **more}})["2026-12-28"].get("trip_times")
        self.assertEqual(saved(trip_times=["05:55", "08:40"]), ["05:55", "08:40"])
        self.assertIsNone(saved())
        self.assertIsNone(saved(trip_times=["06:00", "08:40"]))
        self.assertIsNone(saved(trip_times=["05:55"], start_time_override=False))


class TripAlarmTests(unittest.TestCase):
    now = datetime(2026, 12, 28, 5, 42, tzinfo=KST)

    def build(self, info, trips, base=(), **settings):
        key = "2026-12-28"
        return add_trip_alarms(
            base, get_day_info=lambda day: info if day == key else {}, get_trips=lambda day: trips if day == key else [],
            start_date=date(2026, 12, 28), settings=AlarmSettings(**settings), timezone=KST, now=self.now)

    def times(self, alarms):
        return [f"{datetime.fromtimestamp(alarm.trigger_at / 1000, KST):%H:%M}" for alarm in alarms]

    def test_each_trip_rings_and_past_ones_are_left_out(self):
        trips = ["05:50", "08:50", "11:50"]
        alarms = self.build({"status": "오전"}, trips, trip_10=True, trip_5=True)
        self.assertEqual(self.times(alarms), ["05:45", "08:40", "08:45", "11:40", "11:45"])
        self.assertEqual({alarm.shift for alarm in alarms}, {TRIP_SHIFT})
        self.assertEqual((alarms[1].title, alarms[1].message), ("2회차 08:50 출발", "10분 뒤 출발합니다."))
        self.assertEqual(len({alarm.request_code for alarm in alarms}), 5)
        self.assertTrue(all(alarm.request_code < 2 ** 31 for alarm in alarms))
        self.assertEqual(self.times(self.build({"status": "오전"}, trips, trip_5=True)), ["05:45", "08:45", "11:45"])

    def test_off_by_default_and_on_days_without_alarm(self):
        self.assertEqual(self.build({"status": "오전"}, ["08:50"]), [])
        self.assertEqual(self.build({"status": "오전", "alarm_mode": "off"}, ["08:50"], trip_5=True), [])
        self.assertEqual(AlarmSettings.from_dict({"trip_5": True}).trip_offsets, (5,))
        self.assertEqual(AlarmSettings.from_dict(AlarmSettings(trip_10=True).to_dict()).trip_offsets, (10,))

    def test_same_minute_joins_the_work_alarm(self):
        info = {"status": "오전", "alarm_mode": "direct", "alarm_time": "08:45"}
        work = build_desired_alarms(
            start_date=date(2026, 12, 28), get_day_info=lambda day: info, days=1,
            settings=AlarmSettings(enabled=True), timezone=KST, now=self.now)
        alarms = self.build(info, ["08:50"], work, trip_5=True)
        self.assertEqual(len(alarms), 1)
        self.assertEqual(alarms[0].shift, "morning")
        self.assertIn("첫탕 08:50 출발 5분 전", alarms[0].message)

    def test_turning_off_cancels_every_trip_alarm(self):
        on = self.build({"status": "오전"}, ["08:50", "11:50"], trip_5=True)
        self.assertEqual(len(build_reconcile_plan([], on).cancel), 2)

    def test_widget_gets_trips_only_for_work_days(self):
        infos = {"2026-12-28": {"status": "오전", "start_time": "05:50"}, "2026-12-29": {"status": "휴무"}}
        data = build_widget_data(
            get_day_info=lambda key: infos.get(key, {}), work_statuses={"오전"}, status_color=lambda s: "#3F6EA8",
            settings=AlarmSettings(), timezone=KST, now=self.now, get_trips=lambda key: ["05:50", "08:50"])
        self.assertEqual([len(day["trips"]) for day in data["days"][:3]], [2, 0, 0])
        self.assertEqual(data["days"][0]["trips"][1], {
            "time": "08:50", "at": int(datetime(2026, 12, 28, 8, 50, tzinfo=KST).timestamp() * 1000)})


if __name__ == "__main__":
    unittest.main()
