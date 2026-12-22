package com.buscalendar.work_alarm

import android.content.ContentProviderOperation
import android.content.ContentUris
import android.content.Context
import android.provider.CalendarContract

/**
 * 근무를 구글 "버스근무" 캘린더에만 쓴다.
 * 이름이 다른 캘린더나 앱 표시가 없는 일정은 요청이 잘못 와도 고치거나 지우지 않는다.
 */
internal class WorkCalendarWriter(private val context: Context) {
    fun findCalendar(): Map<String, Any>? {
        val projection = arrayOf(
            CalendarContract.Calendars._ID,
            CalendarContract.Calendars.CALENDAR_DISPLAY_NAME,
            CalendarContract.Calendars.ACCOUNT_NAME,
            CalendarContract.Calendars.SYNC_EVENTS,
        )
        val selection = "${CalendarContract.Calendars.ACCOUNT_TYPE}=? AND " +
            "${CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL}>=?"
        val arguments = arrayOf(
            "com.google", CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR.toString(),
        )
        context.contentResolver.query(
            CalendarContract.Calendars.CONTENT_URI, projection, selection, arguments,
            CalendarContract.Calendars._ID,
        )?.use { cursor ->
            while (cursor.moveToNext()) {
                if (cursor.getString(1).orEmpty().trim() != CALENDAR_NAME) continue
                return mapOf(
                    "id" to cursor.getLong(0).toString(),
                    "account" to cursor.getString(2).orEmpty(),
                    "sync" to (cursor.getInt(3) != 0),
                )
            }
        }
        return null
    }

    /** 이 캘린더에서 앱이 넣은 일정만 돌려준다. */
    fun ownEvents(calendarId: String): List<Map<String, Any>> {
        val projection = arrayOf(
            CalendarContract.Events._ID,
            CalendarContract.Events.TITLE,
            CalendarContract.Events.DESCRIPTION,
            CalendarContract.Events.DTSTART,
            CalendarContract.Events.ALL_DAY,
            CalendarContract.Events._SYNC_ID,
        )
        val selection = "${CalendarContract.Events.CALENDAR_ID}=? AND ${CalendarContract.Events.DELETED}=0"
        val rows = mutableListOf<Map<String, Any>>()
        val cursor = context.contentResolver.query(
            CalendarContract.Events.CONTENT_URI, projection, selection, arrayOf(calendarId),
            CalendarContract.Events._ID,
        ) ?: error("Calendar query failed")
        cursor.use {
            while (it.moveToNext()) {
                val description = it.getString(2).orEmpty()
                if (!description.contains(MARKER)) continue
                rows.add(
                    mapOf(
                        "id" to it.getLong(0).toString(),
                        "title" to it.getString(1).orEmpty(),
                        "description" to description,
                        "begin" to it.getLong(3),
                        "all_day" to (it.getInt(4) != 0),
                        "uploaded" to !it.getString(5).isNullOrEmpty(),
                    ),
                )
            }
        }
        return rows
    }

    fun apply(
        calendarId: String,
        inserts: List<Map<*, *>>,
        updates: List<Map<*, *>>,
        deletes: List<String>,
    ): Int {
        val calendar = requireNotNull(findCalendar()) { "work calendar not found" }
        require(calendar["id"] == calendarId) { "work calendar changed" }
        val own = ownEvents(calendarId).map { it["id"] as String }.toSet()

        val colors = eventColors(calendar["account"] as String)

        val operations = ArrayList<ContentProviderOperation>()
        for (entry in inserts) {
            operations.add(
                fill(ContentProviderOperation.newInsert(CalendarContract.Events.CONTENT_URI), entry, colors)
                    .withValue(CalendarContract.Events.CALENDAR_ID, calendarId.toLong())
                    .withValue(CalendarContract.Events.AVAILABILITY, CalendarContract.Events.AVAILABILITY_FREE)
                    .build(),
            )
        }
        for (entry in updates) {
            val id = entry["id"].toString()
            require(own.contains(id)) { "not an app event" }
            operations.add(fill(ContentProviderOperation.newUpdate(eventUri(id)), entry, colors).build())
        }
        for (id in deletes) {
            require(own.contains(id)) { "not an app event" }
            operations.add(ContentProviderOperation.newDelete(eventUri(id)).build())
        }
        // 한 번에 너무 많이 보내면 안드로이드가 거부하므로 나눠 보낸다.
        for (chunk in operations.chunked(100)) {
            context.contentResolver.applyBatch(CalendarContract.AUTHORITY, ArrayList(chunk))
        }
        return operations.size
    }

    /** 이 계정에서 쓸 수 있는 일정 색 번호. 없는 번호를 쓰면 안드로이드가 저장 전체를 거부한다. */
    private fun eventColors(account: String): Set<String> {
        val selection = "${CalendarContract.Colors.ACCOUNT_NAME}=? AND " +
            "${CalendarContract.Colors.ACCOUNT_TYPE}=? AND ${CalendarContract.Colors.COLOR_TYPE}=?"
        val arguments = arrayOf(account, "com.google", CalendarContract.Colors.TYPE_EVENT.toString())
        val keys = mutableSetOf<String>()
        context.contentResolver.query(
            CalendarContract.Colors.CONTENT_URI, arrayOf(CalendarContract.Colors.COLOR_KEY),
            selection, arguments, null,
        )?.use { while (it.moveToNext()) keys.add(it.getString(0).orEmpty()) }
        return keys
    }

    private fun eventUri(id: String) =
        ContentUris.withAppendedId(CalendarContract.Events.CONTENT_URI, id.toLong())

    private fun fill(
        builder: ContentProviderOperation.Builder, entry: Map<*, *>, colors: Set<String>,
    ): ContentProviderOperation.Builder {
        val description = entry["description"].toString()
        require(description.contains(MARKER)) { "app marker is required" }
        val color = entry["color"]?.toString().orEmpty()
        if (color in colors) builder.withValue(CalendarContract.Events.EVENT_COLOR_KEY, color)
        return builder
            .withValue(CalendarContract.Events.TITLE, entry["title"].toString())
            .withValue(CalendarContract.Events.DESCRIPTION, description)
            .withValue(CalendarContract.Events.DTSTART, (entry["begin"] as Number).toLong())
            .withValue(CalendarContract.Events.DTEND, (entry["end"] as Number).toLong())
            .withValue(CalendarContract.Events.ALL_DAY, 1)
            .withValue(CalendarContract.Events.EVENT_TIMEZONE, "UTC")
    }

    companion object {
        const val CALENDAR_NAME = "버스근무"
        const val MARKER = "[버스캘린더:"
    }
}
