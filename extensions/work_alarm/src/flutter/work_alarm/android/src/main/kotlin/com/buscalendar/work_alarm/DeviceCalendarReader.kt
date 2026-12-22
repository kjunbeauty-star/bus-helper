package com.buscalendar.work_alarm

import android.accounts.Account
import android.content.ContentResolver
import android.content.ContentUris
import android.content.Context
import android.os.Bundle
import android.provider.CalendarContract

/** 휴대폰 캘린더(구글 일정 포함)를 읽기만 한다. 쓰는 기능은 WorkCalendarWriter에만 둔다. */
internal class DeviceCalendarReader(private val context: Context) {
    /**
     * 휴대폰 설정의 "지금 동기화"와 같은 요청을 구글 캘린더에 보낸다.
     * 새로 만든 캘린더는 하루 한 번 받는 목록에 들어 있어, 요청하지 않으면 다음 날까지 안 보일 수 있다.
     */
    fun requestGoogleSync(): Int {
        val accounts = calendars()
            .filter { it["account_type"] == "com.google" }
            .map { it["account"] as String }
            .filter { it.isNotEmpty() }
            .distinct()
        val extras = Bundle().apply {
            putBoolean(ContentResolver.SYNC_EXTRAS_MANUAL, true)
            putBoolean(ContentResolver.SYNC_EXTRAS_EXPEDITED, true)
        }
        accounts.forEach {
            ContentResolver.requestSync(Account(it, "com.google"), CalendarContract.AUTHORITY, extras)
        }
        return accounts.size
    }

    fun calendars(): List<Map<String, Any>> {
        val projection = arrayOf(
            CalendarContract.Calendars._ID,
            CalendarContract.Calendars.CALENDAR_DISPLAY_NAME,
            CalendarContract.Calendars.ACCOUNT_NAME,
            CalendarContract.Calendars.ACCOUNT_TYPE,
            CalendarContract.Calendars.OWNER_ACCOUNT,
            CalendarContract.Calendars.VISIBLE,
        )
        val rows = mutableListOf<Map<String, Any>>()
        context.contentResolver.query(
            CalendarContract.Calendars.CONTENT_URI, projection, null, null,
            CalendarContract.Calendars._ID,
        )?.use { cursor ->
            while (cursor.moveToNext()) {
                rows.add(
                    mapOf(
                        "id" to cursor.getLong(0).toString(),
                        "name" to cursor.getString(1).orEmpty(),
                        "account" to cursor.getString(2).orEmpty(),
                        "account_type" to cursor.getString(3).orEmpty(),
                        "owner" to cursor.getString(4).orEmpty(),
                        "visible" to (cursor.getInt(5) != 0),
                    ),
                )
            }
        }
        return rows
    }

    /** Instances 표는 반복 일정을 날짜별로 펼쳐서 돌려준다. */
    fun events(begin: Long, end: Long): List<Map<String, Any>> {
        val uri = CalendarContract.Instances.CONTENT_URI.buildUpon().let {
            ContentUris.appendId(it, begin)
            ContentUris.appendId(it, end)
            it.build()
        }
        val projection = arrayOf(
            CalendarContract.Instances.CALENDAR_ID,
            CalendarContract.Instances.TITLE,
            CalendarContract.Instances.BEGIN,
            CalendarContract.Instances.END,
            CalendarContract.Instances.ALL_DAY,
            CalendarContract.Instances.EVENT_LOCATION,
            CalendarContract.Instances.RRULE,
            CalendarContract.Instances.STATUS,
            CalendarContract.Instances.SELF_ATTENDEE_STATUS,
        )
        val rows = mutableListOf<Map<String, Any>>()
        context.contentResolver.query(
            uri, projection, null, null, CalendarContract.Instances.BEGIN,
        )?.use { cursor ->
            while (cursor.moveToNext()) {
                val cancelled = !cursor.isNull(7) &&
                    cursor.getInt(7) == CalendarContract.Events.STATUS_CANCELED
                val declined = cursor.getInt(8) == CalendarContract.Attendees.ATTENDEE_STATUS_DECLINED
                if (cancelled || declined) continue
                rows.add(
                    mapOf(
                        "calendar_id" to cursor.getLong(0).toString(),
                        "title" to cursor.getString(1).orEmpty(),
                        "begin" to cursor.getLong(2),
                        "end" to cursor.getLong(3),
                        "all_day" to (cursor.getInt(4) != 0),
                        "location" to cursor.getString(5).orEmpty(),
                        "rrule" to cursor.getString(6).orEmpty(),
                    ),
                )
            }
        }
        return rows
    }
}
