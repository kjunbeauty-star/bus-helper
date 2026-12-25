package com.buscalendar.work_alarm

import java.util.Calendar
import java.util.Locale
import java.util.TimeZone

internal data class WidgetDay(
    val date: String,
    val weekday: String,
    val status: String,
    val work: Boolean,
    val color: String,
    val order: String,
    val start: String,
    val startAt: Long,
    val alarm: String,
    val alarmAt: Long,
)

/**
 * 바탕 너머로 비치는 배경 사진까지 섞어 흰 글자가 나은지 고른다. 배경 사진에 어두운 곳이 있으면
 * 흰 글자를 쓴다. 흰 글자는 그림자가 있어 밝은 곳에서도 읽히지만 어두운 글자는 그렇지 않다.
 */
internal fun useLightText(background: Int, transparency: Int, wallpaper: List<Int>): Boolean {
    fun brightness(color: Int) =
        (0.299 * (color shr 16 and 255) + 0.587 * (color shr 8 and 255) + 0.114 * (color and 255)) / 255
    val through = transparency.coerceIn(0, 100) / 100.0
    // 배경 색을 알 수 없는 휴대폰에서는 어두운 배경으로 본다.
    val darkest = wallpaper.minOfOrNull(::brightness) ?: 0.0
    return brightness(background) * (1 - through) + darkest * through < 0.62
}

/** 위젯에 무엇을 보여줄지 고른다. 화면과 무관한 계산만 두어 PC에서도 시험할 수 있게 한다. */
internal class WorkWidgetModel(
    private val days: List<WidgetDay>,
    private val alarmsEnabled: Boolean,
    private val now: Long,
) {
    private val today = dateText(now)
    private val upcoming = days.filter { it.date >= today }

    /** 아직 시작하지 않은 가장 가까운 근무. 시간을 모르는 오늘 근무는 하루 종일 보여준다. */
    val next: WidgetDay? = upcoming.firstOrNull {
        it.work && !(it.date == today && it.startAt in 1..now)
    }

    /** 앱을 오래 열지 않아 넘겨받은 근무가 바닥났다. */
    val outdated: Boolean = upcoming.isEmpty()

    fun following(count: Int): List<WidgetDay> =
        (if (next == null) upcoming else upcoming.filter { it.date > next.date }).take(count)

    val nextDayText: String
        get() {
            val day = next ?: return ""
            val relative = when (day.date) {
                today -> "오늘 "
                dateText(now + DAY) -> "내일 "
                dateText(now + 2 * DAY) -> "모레 "
                else -> ""
            }
            return "$relative${shortDate(day.date)} (${day.weekday})"
        }

    val alarmText: String
        get() {
            val day = next ?: return ""
            return when {
                !alarmsEnabled -> ""
                day.alarmAt > now -> "알람 ${day.alarm}"
                // 오늘은 이미 울렸을 수 있어 없다고 적지 않는다.
                day.date == today || day.alarmAt > 0 -> ""
                else -> "알람 없음"
            }
        }

    /** 위젯 내용이 바뀌는 다음 시각: 근무 시작, 알람, 자정 가운데 가장 빠른 것. */
    val nextChangeAt: Long
        get() {
            val midnight = ((now + KST_OFFSET) / DAY + 1) * DAY - KST_OFFSET
            return listOfNotNull(next?.startAt, next?.alarmAt, midnight).filter { it > now }.min()
        }

    companion object {
        private const val DAY = 86_400_000L
        private const val KST_OFFSET = 32_400_000L

        fun dateText(millis: Long): String =
            Calendar.getInstance(TimeZone.getTimeZone("GMT+09:00")).run {
                timeInMillis = millis
                String.format(
                    Locale.US, "%04d-%02d-%02d",
                    get(Calendar.YEAR), get(Calendar.MONTH) + 1, get(Calendar.DAY_OF_MONTH),
                )
            }

        fun shortDate(date: String): String =
            "${date.substring(5, 7).toInt()}/${date.substring(8, 10).toInt()}"
    }
}
