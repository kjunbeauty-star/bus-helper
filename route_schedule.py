"""회사 제공 엑셀 시간표에서 빌드 시 생성된 정적 노선 데이터.

이 파일은 앱 실행 중 엑셀 파일을 읽지 않는다. 원본 변경 시
``tools_generate_route_schedule.py``를 다시 실행해 갱신한다.
"""

from __future__ import annotations

import re
from typing import Any, Mapping


SERVICE_WEEKDAY = "weekday"
SERVICE_SATURDAY = "saturday"
SERVICE_SUNDAY_HOLIDAY = "sunday_holiday"
SERVICE_LABELS = {
    SERVICE_WEEKDAY: "평일",
    SERVICE_SATURDAY: "토요일",
    SERVICE_SUNDAY_HOLIDAY: "일요일(공휴일)",
}
# 범용 버전은 build_apk.py --general이 아래 네 값을 비우거나 바꿔 만든다. DEPOT_ROUTES가 비면 범용이다.
APP_NAME = "버스캘린더"
APP_NOTICE = "※ 본 앱은 현직 76번 기사가 만든 미추홀교통과 제물포교통 기사님들을 위한 캘린더형 근무관리 앱입니다."
DEPOT_ROUTES = {
    "미추홀": ("76", "77", "75", "12"),
    "제물포": ("30", "78", "급행97"),
}
STATUS_TO_SHIFT = {"오전": "morning", "오후": "afternoon"}

ROUTE_SCHEDULES = {
    "76": {
        "weekday": {
            "label": "평일",
            "fleet_count": 7,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:20",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:25",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:45",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:15",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:15",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:40",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:35",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:05",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "06:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:30",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "07:20",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:45",
                        "departure": ""
                    }
                }
            }
        },
        "saturday": {
            "label": "토요일",
            "fleet_count": 6,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:15",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:50",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "06:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:25",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:00",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:30",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "07:20",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:40",
                        "departure": ""
                    }
                }
            }
        },
        "sunday_holiday": {
            "label": "일요일(공휴일)",
            "fleet_count": 5,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:20",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:00",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "06:05",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:40",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:20",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "07:15",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:40",
                        "departure": ""
                    }
                }
            }
        }
    },
    "77": {
        "weekday": {
            "label": "평일",
            "fleet_count": 6,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:10",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:40",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "06:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:10",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:25",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:40",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:15",
                        "departure": "계양역"
                    },
                    "afternoon": {
                        "time": "13:10",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "05:35",
                        "departure": "계양역"
                    },
                    "afternoon": {
                        "time": "13:40",
                        "departure": ""
                    }
                }
            }
        },
        "saturday": {
            "label": "토요일",
            "fleet_count": 5,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:30",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:10",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "06:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:50",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:15",
                        "departure": "계양역"
                    },
                    "afternoon": {
                        "time": "13:10",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:40",
                        "departure": "계양역"
                    },
                    "afternoon": {
                        "time": "13:50",
                        "departure": ""
                    }
                }
            }
        },
        "sunday_holiday": {
            "label": "일요일(공휴일)",
            "fleet_count": 5,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:30",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:10",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "06:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:50",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:15",
                        "departure": "계양역"
                    },
                    "afternoon": {
                        "time": "13:10",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:40",
                        "departure": "계양역"
                    },
                    "afternoon": {
                        "time": "13:50",
                        "departure": ""
                    }
                }
            }
        }
    },
    "75": {
        "weekday": {
            "label": "평일",
            "fleet_count": 10,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:13",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:15",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:29",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:05",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:45",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:21",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:37",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "06:13",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:53",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "06:26",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:09",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "06:39",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:25",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "06:52",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:41",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "07:05",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:57",
                        "departure": ""
                    }
                }
            }
        },
        "saturday": {
            "label": "토요일",
            "fleet_count": 8,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:20",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:20",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:00",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:20",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:40",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:19",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:00",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "06:38",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:20",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "06:57",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:40",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "07:16",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:00",
                        "departure": ""
                    }
                }
            }
        },
        "sunday_holiday": {
            "label": "일요일(공휴일)",
            "fleet_count": 7,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:16",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:22",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:04",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:44",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:26",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:06",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:48",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:28",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:10",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "06:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:32",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "07:12",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:54",
                        "departure": ""
                    }
                }
            }
        }
    },
    "12": {
        "weekday": {
            "label": "평일",
            "fleet_count": 33,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:50",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:00",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "04:56",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:10",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:02",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:20",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:08",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:30",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:14",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:40",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "05:20",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:50",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "05:26",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "13:00",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "05:32",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "13:10",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "05:38",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "13:20",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "05:00",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:30",
                        "departure": ""
                    }
                },
                "11": {
                    "morning": {
                        "time": "05:07",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:40",
                        "departure": ""
                    }
                },
                "12": {
                    "morning": {
                        "time": "05:14",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:50",
                        "departure": ""
                    }
                },
                "13": {
                    "morning": {
                        "time": "05:21",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:00",
                        "departure": ""
                    }
                },
                "14": {
                    "morning": {
                        "time": "05:28",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:09",
                        "departure": ""
                    }
                },
                "15": {
                    "morning": {
                        "time": "05:35",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:18",
                        "departure": ""
                    }
                },
                "16": {
                    "morning": {
                        "time": "05:42",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:27",
                        "departure": ""
                    }
                },
                "17": {
                    "morning": {
                        "time": "05:49",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:36",
                        "departure": ""
                    }
                },
                "18": {
                    "morning": {
                        "time": "05:56",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:45",
                        "departure": ""
                    }
                },
                "19": {
                    "morning": {
                        "time": "05:00",
                        "departure": "루원상"
                    },
                    "afternoon": {
                        "time": "14:54",
                        "departure": ""
                    }
                },
                "20": {
                    "morning": {
                        "time": "05:00",
                        "departure": "가좌농협"
                    },
                    "afternoon": {
                        "time": "15:03",
                        "departure": ""
                    }
                },
                "21": {
                    "morning": {
                        "time": "05:08",
                        "departure": "가좌농협"
                    },
                    "afternoon": {
                        "time": "15:12",
                        "departure": ""
                    }
                },
                "22": {
                    "morning": {
                        "time": "05:16",
                        "departure": "가좌농협"
                    },
                    "afternoon": {
                        "time": "15:21",
                        "departure": ""
                    }
                },
                "23": {
                    "morning": {
                        "time": "04:40",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:30",
                        "departure": ""
                    }
                },
                "24": {
                    "morning": {
                        "time": "04:50",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:39",
                        "departure": ""
                    }
                },
                "25": {
                    "morning": {
                        "time": "05:00",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:48",
                        "departure": ""
                    }
                },
                "26": {
                    "morning": {
                        "time": "05:10",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:57",
                        "departure": ""
                    }
                },
                "27": {
                    "morning": {
                        "time": "05:20",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:06",
                        "departure": ""
                    }
                },
                "28": {
                    "morning": {
                        "time": "05:30",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:15",
                        "departure": ""
                    }
                },
                "29": {
                    "morning": {
                        "time": "05:40",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:24",
                        "departure": ""
                    }
                },
                "30": {
                    "morning": {
                        "time": "05:50",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:33",
                        "departure": ""
                    }
                },
                "31": {
                    "morning": {
                        "time": "06:00",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:42",
                        "departure": ""
                    }
                },
                "32": {
                    "morning": {
                        "time": "06:10",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:51",
                        "departure": ""
                    }
                },
                "33": {
                    "morning": {
                        "time": "06:20",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "17:00",
                        "departure": ""
                    }
                }
            }
        },
        "saturday": {
            "label": "토요일",
            "fleet_count": 25,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:50",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:13",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "04:59",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:24",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:08",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:35",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:17",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:46",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:26",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:57",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "05:35",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "13:09",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "05:00",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:21",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "05:10",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:33",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "05:20",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:45",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "05:30",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:57",
                        "departure": ""
                    }
                },
                "11": {
                    "morning": {
                        "time": "05:40",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:10",
                        "departure": ""
                    }
                },
                "12": {
                    "morning": {
                        "time": "05:50",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:23",
                        "departure": ""
                    }
                },
                "13": {
                    "morning": {
                        "time": "05:00",
                        "departure": "루원상"
                    },
                    "afternoon": {
                        "time": "14:36",
                        "departure": ""
                    }
                },
                "14": {
                    "morning": {
                        "time": "05:00",
                        "departure": "가좌농협"
                    },
                    "afternoon": {
                        "time": "14:49",
                        "departure": ""
                    }
                },
                "15": {
                    "morning": {
                        "time": "05:15",
                        "departure": "가좌농협"
                    },
                    "afternoon": {
                        "time": "15:02",
                        "departure": ""
                    }
                },
                "16": {
                    "morning": {
                        "time": "04:40",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:15",
                        "departure": ""
                    }
                },
                "17": {
                    "morning": {
                        "time": "04:52",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:28",
                        "departure": ""
                    }
                },
                "18": {
                    "morning": {
                        "time": "05:04",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:41",
                        "departure": ""
                    }
                },
                "19": {
                    "morning": {
                        "time": "05:16",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:54",
                        "departure": ""
                    }
                },
                "20": {
                    "morning": {
                        "time": "05:28",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:07",
                        "departure": ""
                    }
                },
                "21": {
                    "morning": {
                        "time": "05:40",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:20",
                        "departure": ""
                    }
                },
                "22": {
                    "morning": {
                        "time": "05:52",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:33",
                        "departure": ""
                    }
                },
                "23": {
                    "morning": {
                        "time": "06:04",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:46",
                        "departure": ""
                    }
                },
                "24": {
                    "morning": {
                        "time": "06:16",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:59",
                        "departure": ""
                    }
                },
                "25": {
                    "morning": {
                        "time": "06:28",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "17:12",
                        "departure": ""
                    }
                }
            }
        },
        "sunday_holiday": {
            "label": "일요일(공휴일)",
            "fleet_count": 22,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:50",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:11",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:01",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:25",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:12",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:39",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:23",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "12:53",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:34",
                        "departure": "루원하"
                    },
                    "afternoon": {
                        "time": "13:07",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "05:00",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:21",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "05:12",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:35",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "05:24",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "13:49",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "05:36",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:03",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "05:48",
                        "departure": "일신동"
                    },
                    "afternoon": {
                        "time": "14:17",
                        "departure": ""
                    }
                },
                "11": {
                    "morning": {
                        "time": "05:00",
                        "departure": "루원상"
                    },
                    "afternoon": {
                        "time": "14:31",
                        "departure": ""
                    }
                },
                "12": {
                    "morning": {
                        "time": "05:00",
                        "departure": "가좌농협"
                    },
                    "afternoon": {
                        "time": "14:45",
                        "departure": ""
                    }
                },
                "13": {
                    "morning": {
                        "time": "05:15",
                        "departure": "가좌농협"
                    },
                    "afternoon": {
                        "time": "14:59",
                        "departure": ""
                    }
                },
                "14": {
                    "morning": {
                        "time": "04:40",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:13",
                        "departure": ""
                    }
                },
                "15": {
                    "morning": {
                        "time": "04:54",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:27",
                        "departure": ""
                    }
                },
                "16": {
                    "morning": {
                        "time": "05:08",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:41",
                        "departure": ""
                    }
                },
                "17": {
                    "morning": {
                        "time": "05:22",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "15:55",
                        "departure": ""
                    }
                },
                "18": {
                    "morning": {
                        "time": "05:36",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:10",
                        "departure": ""
                    }
                },
                "19": {
                    "morning": {
                        "time": "05:50",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:25",
                        "departure": ""
                    }
                },
                "20": {
                    "morning": {
                        "time": "06:04",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:40",
                        "departure": ""
                    }
                },
                "21": {
                    "morning": {
                        "time": "06:18",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "16:55",
                        "departure": ""
                    }
                },
                "22": {
                    "morning": {
                        "time": "06:32",
                        "departure": "연안부두"
                    },
                    "afternoon": {
                        "time": "17:10",
                        "departure": ""
                    }
                }
            }
        }
    },
    "78": {
        "weekday": {
            "label": "평일",
            "fleet_count": 8,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:54",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:18",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:21",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:36",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:48",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:54",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:15",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:12",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:42",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "06:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:09",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "06:48",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:35",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "07:06",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:27",
                        "departure": ""
                    }
                }
            }
        },
        "saturday": {
            "label": "토요일",
            "fleet_count": 6,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:40",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:25",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:15",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:50",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:25",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:55",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "07:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:05",
                        "departure": ""
                    }
                }
            }
        },
        "sunday_holiday": {
            "label": "일요일(공휴일)",
            "fleet_count": 6,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:40",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:25",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:15",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:50",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:25",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:55",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "07:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:05",
                        "departure": ""
                    }
                }
            }
        }
    },
    "급행97": {
        "weekday": {
            "label": "평일",
            "fleet_count": 10,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:00",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:20",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:20",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:40",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:00",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:19",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:20",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "06:38",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:40",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "06:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:00",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "07:15",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:20",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "07:35",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:40",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "07:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:00",
                        "departure": ""
                    }
                }
            }
        },
        "saturday": {
            "label": "토요일",
            "fleet_count": 8,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:00",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:25",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:28",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:56",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:15",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:24",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "06:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:52",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "07:05",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:20",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "07:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:48",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "07:57",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:16",
                        "departure": ""
                    }
                }
            }
        },
        "sunday_holiday": {
            "label": "일요일(공휴일)",
            "fleet_count": 7,
            "orders": {
                "1": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:10",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "12:42",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "06:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:14",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "06:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "13:46",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "07:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:18",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "07:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:50",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "08:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:22",
                        "departure": ""
                    }
                }
            }
        }
    },
    "30": {
        "weekday": {
            "label": "평일",
            "fleet_count": 33,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:09",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "04:48",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:18",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "04:56",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:27",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:03",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:36",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:45",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "05:17",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:54",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "05:24",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:03",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "05:31",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:12",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "05:37",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:21",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "05:43",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:30",
                        "departure": ""
                    }
                },
                "11": {
                    "morning": {
                        "time": "05:49",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:39",
                        "departure": ""
                    }
                },
                "12": {
                    "morning": {
                        "time": "05:55",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:48",
                        "departure": ""
                    }
                },
                "13": {
                    "morning": {
                        "time": "06:01",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:57",
                        "departure": ""
                    }
                },
                "14": {
                    "morning": {
                        "time": "06:07",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:06",
                        "departure": ""
                    }
                },
                "15": {
                    "morning": {
                        "time": "06:13",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:15",
                        "departure": ""
                    }
                },
                "16": {
                    "morning": {
                        "time": "06:19",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:24",
                        "departure": ""
                    }
                },
                "17": {
                    "morning": {
                        "time": "06:25",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:33",
                        "departure": ""
                    }
                },
                "18": {
                    "morning": {
                        "time": "06:31",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:42",
                        "departure": ""
                    }
                },
                "19": {
                    "morning": {
                        "time": "06:38",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:51",
                        "departure": ""
                    }
                },
                "20": {
                    "morning": {
                        "time": "06:45",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:00",
                        "departure": ""
                    }
                },
                "21": {
                    "morning": {
                        "time": "06:52",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:09",
                        "departure": ""
                    }
                },
                "22": {
                    "morning": {
                        "time": "07:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:18",
                        "departure": ""
                    }
                },
                "23": {
                    "morning": {
                        "time": "07:09",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:27",
                        "departure": ""
                    }
                },
                "24": {
                    "morning": {
                        "time": "05:00",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:29",
                        "departure": ""
                    }
                },
                "25": {
                    "morning": {
                        "time": "05:13",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:39",
                        "departure": ""
                    }
                },
                "26": {
                    "morning": {
                        "time": "05:26",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:50",
                        "departure": ""
                    }
                },
                "27": {
                    "morning": {
                        "time": "05:00",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:00",
                        "departure": ""
                    }
                },
                "28": {
                    "morning": {
                        "time": "05:13",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:10",
                        "departure": ""
                    }
                },
                "29": {
                    "morning": {
                        "time": "05:26",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:20",
                        "departure": ""
                    }
                },
                "30": {
                    "morning": {
                        "time": "05:39",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:30",
                        "departure": ""
                    }
                },
                "31": {
                    "morning": {
                        "time": "05:52",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:40",
                        "departure": ""
                    }
                },
                "32": {
                    "morning": {
                        "time": "06:05",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:50",
                        "departure": ""
                    }
                },
                "33": {
                    "morning": {
                        "time": "06:18",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "14:00",
                        "departure": ""
                    }
                }
            }
        },
        "saturday": {
            "label": "토요일",
            "fleet_count": 25,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:20",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "04:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:33",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:46",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:59",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:20",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:12",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "05:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:25",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "05:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:38",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "05:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:51",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "06:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:04",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "06:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:17",
                        "departure": ""
                    }
                },
                "11": {
                    "morning": {
                        "time": "06:20",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:30",
                        "departure": ""
                    }
                },
                "12": {
                    "morning": {
                        "time": "06:30",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:41",
                        "departure": ""
                    }
                },
                "13": {
                    "morning": {
                        "time": "06:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:52",
                        "departure": ""
                    }
                },
                "14": {
                    "morning": {
                        "time": "06:50",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:03",
                        "departure": ""
                    }
                },
                "15": {
                    "morning": {
                        "time": "07:00",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:14",
                        "departure": ""
                    }
                },
                "16": {
                    "morning": {
                        "time": "05:00",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:10",
                        "departure": ""
                    }
                },
                "17": {
                    "morning": {
                        "time": "05:13",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:23",
                        "departure": ""
                    }
                },
                "18": {
                    "morning": {
                        "time": "05:26",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:36",
                        "departure": ""
                    }
                },
                "19": {
                    "morning": {
                        "time": "05:00",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "12:49",
                        "departure": ""
                    }
                },
                "20": {
                    "morning": {
                        "time": "05:13",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:02",
                        "departure": ""
                    }
                },
                "21": {
                    "morning": {
                        "time": "05:26",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:15",
                        "departure": ""
                    }
                },
                "22": {
                    "morning": {
                        "time": "05:39",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:28",
                        "departure": ""
                    }
                },
                "23": {
                    "morning": {
                        "time": "05:52",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:41",
                        "departure": ""
                    }
                },
                "24": {
                    "morning": {
                        "time": "06:05",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:54",
                        "departure": ""
                    }
                },
                "25": {
                    "morning": {
                        "time": "06:18",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "14:07",
                        "departure": ""
                    }
                }
            }
        },
        "sunday_holiday": {
            "label": "일요일(공휴일)",
            "fleet_count": 22,
            "orders": {
                "1": {
                    "morning": {
                        "time": "04:40",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:30",
                        "departure": ""
                    }
                },
                "2": {
                    "morning": {
                        "time": "04:53",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "14:45",
                        "departure": ""
                    }
                },
                "3": {
                    "morning": {
                        "time": "05:06",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:00",
                        "departure": ""
                    }
                },
                "4": {
                    "morning": {
                        "time": "05:19",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:15",
                        "departure": ""
                    }
                },
                "5": {
                    "morning": {
                        "time": "05:32",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:30",
                        "departure": ""
                    }
                },
                "6": {
                    "morning": {
                        "time": "05:45",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "15:45",
                        "departure": ""
                    }
                },
                "7": {
                    "morning": {
                        "time": "05:58",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:00",
                        "departure": ""
                    }
                },
                "8": {
                    "morning": {
                        "time": "06:10",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:15",
                        "departure": ""
                    }
                },
                "9": {
                    "morning": {
                        "time": "06:22",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:30",
                        "departure": ""
                    }
                },
                "10": {
                    "morning": {
                        "time": "06:34",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "16:45",
                        "departure": ""
                    }
                },
                "11": {
                    "morning": {
                        "time": "06:46",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:00",
                        "departure": ""
                    }
                },
                "12": {
                    "morning": {
                        "time": "06:58",
                        "departure": ""
                    },
                    "afternoon": {
                        "time": "17:14",
                        "departure": ""
                    }
                },
                "13": {
                    "morning": {
                        "time": "05:00",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:00",
                        "departure": ""
                    }
                },
                "14": {
                    "morning": {
                        "time": "05:13",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:15",
                        "departure": ""
                    }
                },
                "15": {
                    "morning": {
                        "time": "05:26",
                        "departure": "부평"
                    },
                    "afternoon": {
                        "time": "12:30",
                        "departure": ""
                    }
                },
                "16": {
                    "morning": {
                        "time": "05:00",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "12:45",
                        "departure": ""
                    }
                },
                "17": {
                    "morning": {
                        "time": "05:13",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:00",
                        "departure": ""
                    }
                },
                "18": {
                    "morning": {
                        "time": "05:26",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:15",
                        "departure": ""
                    }
                },
                "19": {
                    "morning": {
                        "time": "05:39",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:30",
                        "departure": ""
                    }
                },
                "20": {
                    "morning": {
                        "time": "05:52",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "13:45",
                        "departure": ""
                    }
                },
                "21": {
                    "morning": {
                        "time": "06:05",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "14:00",
                        "departure": ""
                    }
                },
                "22": {
                    "morning": {
                        "time": "06:18",
                        "departure": "송내"
                    },
                    "afternoon": {
                        "time": "14:15",
                        "departure": ""
                    }
                }
            }
        }
    }
}

# 순번마다 "오전 회차 | 오후 회차" 출발 시간. 원본은 회사 시간표(76·12번 엑셀, 나머지 그림)이고,
# 기사 이름과 차량번호는 옮기지 않는다. 첫 시간은 위 ROUTE_SCHEDULES의 첫탕과 같아야 한다.
ROUTE_TRIPS = {
    "76": {
        "weekday": (
            "04:55 07:45 10:55 | 14:20 17:20 20:30",
            "05:25 08:15 11:25 | 14:45 17:50 20:55",
            "05:50 08:50 11:50 | 15:15 18:20 21:25",
            "06:15 09:10 12:15 | 15:40 18:50 21:55",
            "06:35 09:35 12:40 | 16:05 19:20 22:25",
            "06:55 10:00 13:10 | 16:30 19:40 22:50",
            "07:20 10:30 | 13:45 16:55 20:05",
        ),
        "saturday": (
            "04:55 07:45 10:45 | 14:15 17:35 20:35",
            "05:30 08:15 11:20 | 14:50 18:05 21:05",
            "06:00 08:45 11:55 | 15:25 18:35 21:40",
            "06:30 09:15 12:30 | 16:00 19:05 22:15",
            "06:55 09:45 13:05 | 16:30 19:35 22:50",
            "07:20 10:15 | 13:40 17:05 20:05",
        ),
        "sunday_holiday": (
            "04:55 07:45 10:55 | 14:20 17:30 20:40",
            "05:30 08:20 11:35 | 15:00 18:05 21:20",
            "06:05 08:55 12:15 | 15:40 18:45 22:05",
            "06:40 09:35 12:55 | 16:20 19:20 22:50",
            "07:15 10:15 | 13:40 16:55 20:00",
        ),
    },
    "77": {
        "weekday": (
            "04:50 07:55 11:00 | 14:10 17:20 20:45",
            "05:30 08:30 11:30 | 14:40 17:50 21:20",
            "06:00 09:00 12:05 | 15:10 18:25 21:55",
            "06:25 09:30 12:40 | 15:40 19:00 22:30",
            "05:15 06:50 10:00 | 13:10 16:15 19:35 22:40",
            "05:35 07:20 10:30 | 13:40 16:50 20:10 22:50",
        ),
        "saturday": (
            "04:50 07:55 11:10 | 14:30 17:40 21:05",
            "05:30 08:30 11:50 | 15:10 18:20 21:50",
            "06:10 09:10 12:30 | 15:50 19:00 22:30",
            "05:15 06:45 09:50 | 13:10 16:30 19:40 22:40",
            "05:40 07:20 10:30 | 13:50 17:05 20:20 22:50",
        ),
        "sunday_holiday": (
            "04:50 07:55 11:10 | 14:30 17:40 21:05",
            "05:30 08:30 11:50 | 15:10 18:20 21:50",
            "06:10 09:10 12:30 | 15:50 19:00 22:30",
            "05:15 06:45 09:50 | 13:10 16:30 19:40 22:40",
            "05:40 07:20 10:30 | 13:50 17:05 20:20 22:50",
        ),
    },
    "75": {
        "weekday": (
            "05:00 07:18 10:00 12:33 | 15:13 17:45 20:15 22:45",
            "05:15 07:34 10:15 12:49 | 15:29 18:00 20:30 23:00",
            "05:30 07:51 10:30 | 13:05 15:45 18:15 20:45",
            "05:45 08:09 10:45 | 13:21 16:00 18:30 21:00",
            "06:00 08:28 11:00 | 13:37 16:15 18:45 21:15",
            "06:13 08:45 11:15 | 13:53 16:30 19:00 21:30",
            "06:26 09:00 11:30 | 14:09 16:45 19:15 21:45",
            "06:39 09:15 11:45 | 14:25 17:00 19:30 22:00",
            "06:52 09:30 12:01 | 14:41 17:15 19:45 22:15",
            "07:05 09:45 12:17 | 14:57 17:30 20:00 22:30",
        ),
        "saturday": (
            "05:00 07:35 10:07 12:40 | 15:20 17:53 20:25 23:00",
            "05:20 07:54 10:26 | 13:00 15:40 18:12 20:44",
            "05:40 08:13 10:45 | 13:20 15:59 18:31 21:03",
            "06:00 08:32 11:04 | 13:40 16:18 18:50 21:22",
            "06:19 08:51 11:23 | 14:00 16:37 19:09 21:41",
            "06:38 09:10 11:42 | 14:20 16:56 19:28 22:00",
            "06:57 09:29 12:01 | 14:40 17:15 19:47 22:20",
            "07:16 09:48 12:20 | 15:00 17:34 20:06 22:40",
        ),
        "sunday_holiday": (
            "05:00 07:34 10:08 12:42 | 15:16 17:50 20:24 23:00",
            "05:22 07:56 10:30 | 13:04 15:38 18:12 20:46",
            "05:44 08:18 10:52 | 13:26 16:00 18:34 21:08",
            "06:06 08:40 11:14 | 13:48 16:22 18:56 21:30",
            "06:28 09:02 11:36 | 14:10 16:44 19:18 21:52",
            "06:50 09:24 11:58 | 14:32 17:06 19:40 22:14",
            "07:12 09:46 12:20 | 14:54 17:28 20:02 22:37",
        ),
    },
    "12": {
        "weekday": (
            "04:50 06:30 | 12:00 17:10",
            "04:56 06:40 | 12:10 17:20",
            "05:02 06:50 | 12:20 17:30",
            "05:08 07:00 | 12:30 17:40",
            "05:14 07:10 | 12:40 17:50",
            "05:20 07:20 | 12:50 18:00",
            "05:26 07:30 | 13:00 18:10",
            "05:32 07:40 | 13:10 18:20",
            "05:38 07:50 | 13:20 18:30",
            "05:00 08:00 | 13:30 18:40",
            "05:07 08:09 | 13:40 18:50",
            "05:14 08:18 | 13:50 19:00",
            "05:21 08:27 | 14:00 19:10",
            "05:28 08:36 | 14:09 19:20",
            "05:35 08:45 | 14:18 19:30",
            "05:42 08:54 | 14:27 19:40",
            "05:49 09:03 | 14:36 19:50",
            "05:56 09:12 | 14:45 20:00",
            "05:00 09:21 | 14:54 20:10",
            "05:00 09:30 | 15:03 20:20",
            "05:08 09:40 | 15:12 20:30",
            "05:16 09:50 | 15:21 20:40",
            "04:40 10:00 | 15:30 20:50",
            "04:50 10:11 | 15:39 20:59",
            "05:00 10:22 | 15:48 21:08",
            "05:10 10:33 | 15:57 21:17",
            "05:20 10:44 | 16:06 21:26",
            "05:30 10:55 | 16:15 21:35",
            "05:40 11:06 | 16:24 21:44",
            "05:50 11:17 | 16:33 21:53",
            "06:00 11:28 | 16:42 22:02",
            "06:10 11:39 | 16:51 22:11",
            "06:20 11:50 | 17:00 22:20",
        ),
        "saturday": (
            "04:50 06:40 | 12:13 17:25",
            "04:59 06:53 | 12:24 17:38",
            "05:08 07:06 | 12:35 17:51",
            "05:17 07:19 | 12:46 18:04",
            "05:26 07:32 | 12:57 18:17",
            "05:35 07:45 | 13:09 18:30",
            "05:00 07:58 | 13:21 18:43",
            "05:10 08:11 | 13:33 18:56",
            "05:20 08:24 | 13:45 19:08",
            "05:30 08:37 | 13:57 19:20",
            "05:40 08:50 | 14:10 19:32",
            "05:50 09:03 | 14:23 19:44",
            "05:00 09:16 | 14:36 19:56",
            "05:00 09:29 | 14:49 20:08",
            "05:15 09:42 | 15:02 20:20",
            "04:40 09:55 | 15:15 20:32",
            "04:52 10:09 | 15:28 20:44",
            "05:04 10:23 | 15:41 20:56",
            "05:16 10:37 | 15:54 21:08",
            "05:28 10:51 | 16:07 21:20",
            "05:40 11:05 | 16:20 21:32",
            "05:52 11:19 | 16:33 21:44",
            "06:04 11:33 | 16:46 21:56",
            "06:16 11:47 | 16:59 22:08",
            "06:28 12:01 | 17:12 22:20",
        ),
        "sunday_holiday": (
            "04:50 06:46 | 12:11 17:25",
            "05:01 07:00 | 12:25 17:40",
            "05:12 07:15 | 12:39 17:55",
            "05:23 07:30 | 12:53 18:10",
            "05:34 07:45 | 13:07 18:25",
            "05:00 08:00 | 13:21 18:40",
            "05:12 08:15 | 13:35 18:55",
            "05:24 08:30 | 13:49 19:10",
            "05:36 08:45 | 14:03 19:25",
            "05:48 09:00 | 14:17 19:40",
            "05:00 09:15 | 14:31 19:55",
            "05:00 09:30 | 14:45 20:10",
            "05:15 09:45 | 14:59 20:25",
            "04:40 10:00 | 15:13 20:40",
            "04:54 10:15 | 15:27 20:55",
            "05:08 10:30 | 15:41 21:10",
            "05:22 10:45 | 15:55 21:25",
            "05:36 11:00 | 16:10 21:40",
            "05:50 11:15 | 16:25 21:50",
            "06:04 11:29 | 16:40 22:00",
            "06:18 11:43 | 16:55 22:10",
            "06:32 11:57 | 17:10 22:20",
        ),
    },
    "78": {
        "weekday": (
            "05:00 07:30 10:42 | 13:54 17:22 20:40",
            "05:18 07:54 11:05 | 14:21 17:45 21:00",
            "05:36 08:18 11:28 | 14:48 18:15 21:20",
            "05:54 08:42 11:51 | 15:15 18:40 21:40",
            "06:12 09:06 12:14 | 15:42 19:05 22:05",
            "06:30 09:30 12:37 | 16:09 19:30 22:30",
            "06:48 09:54 13:00 | 16:35 19:55 22:50",
            "07:06 10:18 | 13:27 16:59 20:20",
        ),
        "saturday": (
            "05:00 07:40 11:05 | 14:40 17:55 20:50",
            "05:25 08:10 11:40 | 15:15 18:30 21:20",
            "05:50 08:45 12:15 | 15:50 19:00 21:50",
            "06:10 09:20 12:50 | 16:25 19:30 22:20",
            "06:40 09:55 13:25 | 16:55 20:00 22:50",
            "07:10 10:30 | 14:05 17:25 20:25",
        ),
        "sunday_holiday": (
            "05:00 07:40 11:05 | 14:40 17:55 20:50",
            "05:25 08:10 11:40 | 15:15 18:30 21:20",
            "05:50 08:45 12:15 | 15:50 19:00 21:50",
            "06:10 09:20 12:50 | 16:25 19:30 22:20",
            "06:40 09:55 13:25 | 16:55 20:00 22:50",
            "07:10 10:30 | 14:05 17:25 20:25",
        ),
    },
    "급행97": {
        "weekday": (
            "05:00 08:18 | 12:00 15:21 19:12",
            "05:20 08:41 | 12:20 15:42 19:34",
            "05:40 09:04 | 12:40 16:03 19:55",
            "06:00 09:27 | 13:00 16:25 20:16",
            "06:19 09:50 | 13:20 16:47 20:35",
            "06:38 10:12 | 13:40 17:12 20:55",
            "06:55 10:34 | 14:00 17:36 21:17",
            "07:15 10:56 | 14:20 18:00 21:38",
            "07:35 11:18 | 14:40 18:24 21:59",
            "07:55 11:40 | 15:00 18:48 22:20",
        ),
        "saturday": (
            "05:00 08:25 | 12:00 15:44 19:22",
            "05:25 08:53 | 12:28 16:10 19:48",
            "05:50 09:21 | 12:56 16:38 20:15",
            "06:15 09:49 | 13:24 17:06 20:42",
            "06:40 10:16 | 13:52 17:34 21:08",
            "07:05 10:44 | 14:20 18:02 21:34",
            "07:30 11:10 | 14:48 18:28 21:57",
            "07:57 11:35 | 15:16 18:55 22:20",
        ),
        "sunday_holiday": (
            "05:00 08:30 | 12:10 15:54 19:38",
            "05:30 09:02 | 12:42 16:26 20:10",
            "06:00 09:34 | 13:14 16:58 20:40",
            "06:30 10:06 | 13:46 17:30 21:05",
            "07:00 10:38 | 14:18 18:02 21:30",
            "07:30 11:10 | 14:50 18:34 21:55",
            "08:00 11:40 | 15:22 19:06 22:20",
        ),
    },
    "30": {
        "weekday": (
            "04:40 09:13 | 14:09 19:16",
            "04:48 09:25 | 14:18 19:25",
            "04:56 09:36 | 14:27 19:34",
            "05:03 09:47 | 14:36 19:43",
            "05:10 09:58 | 14:45 19:52",
            "05:17 10:08 | 14:54 20:01",
            "05:24 10:17 | 15:03 20:10",
            "05:31 10:26 | 15:12 20:19",
            "05:37 10:34 | 15:21 20:28",
            "05:43 10:42 | 15:30 20:37",
            "05:49 10:50 | 15:39 20:46",
            "05:55 10:58 | 15:48 20:55",
            "06:01 11:06 | 15:57 21:04",
            "06:07 11:13 | 16:06 21:13",
            "06:13 11:20 | 16:15 21:22",
            "06:19 11:27 | 16:24 21:30",
            "06:25 11:34 | 16:33 21:38",
            "06:31 11:41 | 16:42 21:46",
            "06:38 11:48 | 16:51 21:54",
            "06:45 11:56 | 17:00 22:02",
            "06:52 12:04 | 17:09 22:10",
            "07:00 12:12 | 17:18 22:20",
            "07:09 12:20 | 17:27 22:30",
            "05:00 07:19 | 12:29 17:36",
            "05:13 07:29 | 12:39 17:46",
            "05:26 07:40 | 12:50 17:56",
            "05:00 07:51 | 13:00 18:06",
            "05:13 08:02 | 13:10 18:16",
            "05:26 08:13 | 13:20 18:26",
            "05:39 08:25 | 13:30 18:36",
            "05:52 08:37 | 13:40 18:46",
            "06:05 08:49 | 13:50 18:56",
            "06:18 09:01 | 14:00 19:06",
        ),
        "saturday": (
            "04:40 09:10 | 14:20 19:20",
            "04:50 09:22 | 14:33 19:32",
            "05:00 09:34 | 14:46 19:44",
            "05:10 09:46 | 14:59 19:56",
            "05:20 09:58 | 15:12 20:08",
            "05:30 10:10 | 15:25 20:20",
            "05:40 10:22 | 15:38 20:33",
            "05:50 10:34 | 15:51 20:46",
            "06:00 10:46 | 16:04 20:59",
            "06:10 10:58 | 16:17 21:12",
            "06:20 11:10 | 16:30 21:25",
            "06:30 11:22 | 16:41 21:38",
            "06:40 11:34 | 16:52 21:51",
            "06:50 11:46 | 17:03 22:05",
            "07:00 11:58 | 17:14 22:30",
            "05:00 07:10 | 12:10 17:25",
            "05:13 07:22 | 12:23 17:36",
            "05:26 07:34 | 12:36 17:47",
            "05:00 07:46 | 12:49 17:58",
            "05:13 07:58 | 13:02 18:09",
            "05:26 08:10 | 13:15 18:20",
            "05:39 08:22 | 13:28 18:32",
            "05:52 08:34 | 13:41 18:44",
            "06:05 08:46 | 13:54 18:56",
            "06:18 08:58 | 14:07 19:08",
        ),
        "sunday_holiday": (
            "04:40 09:10 | 14:30 19:46",
            "04:53 09:22 | 14:45 20:01",
            "05:06 09:35 | 15:00 20:15",
            "05:19 09:48 | 15:15 20:29",
            "05:32 10:02 | 15:30 20:43",
            "05:45 10:16 | 15:45 20:57",
            "05:58 10:30 | 16:00 21:11",
            "06:10 10:45 | 16:15 21:25",
            "06:22 11:00 | 16:30 21:40",
            "06:34 11:15 | 16:45 21:55",
            "06:46 11:30 | 17:00 22:10",
            "06:58 11:45 | 17:14 22:30",
            "05:00 07:10 | 12:00 17:28",
            "05:13 07:22 | 12:15 17:42",
            "05:26 07:34 | 12:30 17:56",
            "05:00 07:46 | 12:45 18:10",
            "05:13 07:58 | 13:00 18:24",
            "05:26 08:10 | 13:15 18:38",
            "05:39 08:22 | 13:30 18:52",
            "05:52 08:34 | 13:45 19:06",
            "06:05 08:46 | 14:00 19:20",
            "06:18 08:58 | 14:15 19:33",
        ),
    },
}


def normalize_route_number(value: Any) -> str:
    route = str(value or "").strip()
    return route[:-1].strip() if route.endswith("번") else route


def default_service_for_day_type(day_type: str) -> str:
    return {
        "weekday": SERVICE_WEEKDAY,
        "saturday": SERVICE_SATURDAY,
        "sunday": SERVICE_SUNDAY_HOLIDAY,
    }.get(day_type, "")


def available_services(route_number: Any) -> tuple[str, ...]:
    route = ROUTE_SCHEDULES.get(normalize_route_number(route_number), {})
    return tuple(key for key in SERVICE_LABELS if key in route)


def service_for_date(route_number: Any, day_type: str, saved_service: str = "") -> str:
    services = available_services(route_number)
    if saved_service in services:
        return saved_service
    default = default_service_for_day_type(day_type)
    return default if default in services else ""


def service_or_day(route_number: Any, day_type: str, saved_service: str = "") -> str:
    """운행 구분. 회사 시간표가 없는 노선(공용에서 직접 등록한 노선)은 요일로 정한다."""
    return service_for_date(route_number, day_type, saved_service) or default_service_for_day_type(day_type)


def company_fleet_count(route_number: Any, service_type: str) -> int:
    try:
        return int(ROUTE_SCHEDULES[normalize_route_number(route_number)][service_type]["fleet_count"])
    except (KeyError, TypeError, ValueError):
        return 0


MAX_TRIPS = 6  # 하루 근무에 넣을 수 있는 회차 수


def trip_key(route_number: Any, service_type: str, status: str, order_no: Any) -> str:
    """직접 바꾼 회차 시간을 찾는 이름. 노선·운행 구분·오전/오후·순번이 모두 있어야 한다."""
    route, order = normalize_route_number(route_number), str(order_no or "").strip()
    if not route or not service_type or status not in STATUS_TO_SHIFT or not order.isdigit():
        return ""
    return f"{route}|{service_type}|{status}|{int(order)}"


def move_first_trip(trips: list[str], first: str) -> list[str]:
    """첫탕을 바꾼 회차 시간. 새 첫탕보다 이른 회차는 뺀다."""
    return [first] + [time for time in trips[1:] if time > first]


def valid_trips(value: Any) -> list[str]:
    """회차 시간 목록. 시간이 아니거나 이른 순서가 아니면 빈 목록."""
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_TRIPS:
        return []
    if not all(isinstance(time, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time) for time in value):
        return []
    return list(value) if all(a < b for a, b in zip(value, value[1:])) else []


def normalize_trip_times(value: Any) -> dict[str, list[str]]:
    """계속 적용하려고 직접 바꾼 회차 시간. {"노선|운행 구분|오전/오후|순번": [시간, …]}"""
    result = {}
    for key, trips in (value.items() if isinstance(value, dict) else ()):
        parts = key.split("|") if isinstance(key, str) else []
        if len(parts) == 4 and trip_key(*parts) == key and valid_trips(trips):
            result[key] = valid_trips(trips)
    return result


def lookup_schedule(
    route_number: Any, service_type: str, status: str, order_no: Any, custom: Mapping[str, list[str]] | None = None,
) -> dict[str, str] | None:
    """첫탕 시간과 출발지. custom은 사용자가 계속 적용하려고 바꾼 회차 시간으로, 회사 시간표보다 먼저 쓴다."""
    shift = STATUS_TO_SHIFT.get(status)
    order = str(order_no or "").strip()
    if not shift or not order.isdigit():
        return None
    try:
        item = ROUTE_SCHEDULES[normalize_route_number(route_number)][service_type]["orders"][order][shift]
    except (KeyError, TypeError):
        item = None
    if not isinstance(item, Mapping) or not item.get("time"):
        item = {}
    changed = (custom or {}).get(trip_key(route_number, service_type, status, order))
    time = changed[0] if changed else str(item.get("time", "") or "")
    return {"time": time, "departure": str(item.get("departure", "") or "")} if time else None


def lookup_trips(
    route_number: Any, service_type: str, status: str, order_no: Any, first_time: str = "",
    custom: Mapping[str, list[str]] | None = None,
) -> list[str]:
    """그날 도는 회차의 출발 시간. first_time은 그날 저장된 첫탕으로, 직접 고친 첫탕이면 1회차만 바뀐다.

    회차 자료가 없는 노선은 첫탕 하나만 돌려준다.
    """
    order = str(order_no or "").strip()
    trips = list((custom or {}).get(trip_key(route_number, service_type, status, order)) or [])
    if not trips and status in STATUS_TO_SHIFT and order.isdigit():
        orders = ROUTE_TRIPS.get(normalize_route_number(route_number), {}).get(service_type, ())
        if 1 <= int(order) <= len(orders):
            trips = orders[int(order) - 1].split(" | ")[0 if status == "오전" else 1].split()
    if first_time and first_time != (trips[0] if trips else ""):
        trips = move_first_trip(trips, first_time)
    return trips


def refresh_company_times(
    schedules: Mapping[str, Any], today_key: str, custom: Mapping[str, list[str]] | None = None,
) -> int:
    """회사 시간표가 바뀌면 오늘부터 저장된 날짜의 첫탕도 맞춘다. 직접 고친 시간은 그대로 둔다."""
    changed = 0
    for date_key, info in schedules.items():
        if date_key < today_key or not isinstance(info, dict):
            continue
        if not info.get("start_time") or info.get("start_time_override") is True:
            continue
        item = lookup_schedule(
            info.get("route_number", ""), info.get("service_type", ""), info.get("status", ""), info.get("order_no", ""),
            custom)
        if item and item["time"] != info["start_time"]:
            info["start_time"] = item["time"]
            changed += 1
    return changed
