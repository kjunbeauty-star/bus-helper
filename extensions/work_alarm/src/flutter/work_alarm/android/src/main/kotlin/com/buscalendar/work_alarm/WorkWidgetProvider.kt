package com.buscalendar.work_alarm

import android.app.AlarmManager
import android.app.PendingIntent
import android.app.WallpaperManager
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.util.Log
import android.view.View
import android.widget.RemoteViews
import org.json.JSONObject

/**
 * 설정에서 고른 위젯의 바탕색과 투명도(0~100, 100이면 바탕이 보이지 않는다).
 * 투명도는 바탕에만 쓴다. 글자색은 배경 사진의 밝기에 맞춘다.
 */
private class WidgetStyle(dark: Boolean, transparency: Int, wallpaper: List<Int>) {
    val background = if (dark) Color.parseColor("#1B2026") else Color.WHITE
    val backgroundAlpha = 255 * (100 - transparency.coerceIn(0, 100)) / 100
    val lightText = useLightText(background, transparency, wallpaper)
    val strong = if (lightText) Color.WHITE else Color.parseColor("#111827")
    val soft = if (lightText) Color.WHITE else Color.parseColor("#374151")
    val divider = if (lightText) Color.parseColor("#80FFFFFF") else Color.parseColor("#33111827")

    /** 근무 글자색. 흰 글자일 때는 어두운 배경에서도 서로 구분되게 밝고 선명한 색으로 바꾼다. */
    fun status(color: Int): Int {
        val hsv = FloatArray(3)
        Color.colorToHSV(color, hsv)
        if (lightText) {
            hsv[1] = hsv[1].coerceAtMost(0.27f)
            hsv[2] = 1f
        } else {
            hsv[2] *= 0.85f
        }
        return Color.HSVToColor(hsv)
    }
}

/** 홈 화면 위젯. 앱이 넘겨 둔 근무 자료만 읽으므로 앱이 꺼져 있어도 그린다. */
class WorkWidgetProvider : AppWidgetProvider() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            ACTION_REFRESH, Intent.ACTION_TIME_CHANGED, Intent.ACTION_TIMEZONE_CHANGED -> refresh(context)
            else -> super.onReceive(context, intent)
        }
    }

    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) = refresh(context)

    override fun onAppWidgetOptionsChanged(
        context: Context, manager: AppWidgetManager, id: Int, options: Bundle,
    ) = refresh(context)

    override fun onDisabled(context: Context) {
        context.getSystemService(AlarmManager::class.java).cancel(refreshIntent(context))
    }

    companion object {
        private const val ACTION_REFRESH = "com.buscalendar.work_alarm.WIDGET_REFRESH"
        private const val PREFERENCES_NAME = "work_widget_store"
        private const val KEY_DATA = "data_json"
        private const val TAG = "WorkWidget"
        private const val DEFAULT_COLOR = "#3E4957"
        private val SOFT_TEXTS = listOf(
            R.id.work_widget_date, R.id.work_widget_order, R.id.work_widget_alarm, R.id.work_widget_message,
        )

        fun save(context: Context, data: String) {
            JSONObject(data) // 잘못된 자료면 여기서 멈추고 이전 자료를 그대로 둔다.
            context.getSharedPreferences(PREFERENCES_NAME, Context.MODE_PRIVATE)
                .edit().putString(KEY_DATA, data).apply()
            refresh(context)
        }

        /** 위젯 때문에 알람이나 앱이 멈추면 안 되므로 오류는 기록만 한다. */
        fun refresh(context: Context) {
            try {
                val manager = AppWidgetManager.getInstance(context) ?: return
                val ids = manager.getAppWidgetIds(ComponentName(context, WorkWidgetProvider::class.java))
                if (ids.isEmpty()) return
                val json = readData(context)
                val model = readModel(json)
                val style = json.optJSONObject("style").let {
                    WidgetStyle(
                        it?.optBoolean("dark") ?: false, it?.optInt("transparency") ?: 0, wallpaperColors(context),
                    )
                }
                for (id in ids) {
                    manager.updateAppWidget(id, render(context, model, style, manager.getAppWidgetOptions(id)))
                }
                scheduleRefresh(context, model.nextChangeAt)
            } catch (error: Exception) {
                Log.e(TAG, "refresh failed", error)
            }
        }

        /** 배경 사진의 대표 색 몇 가지. 권한이 필요 없다. 알 수 없으면 비어 있다. */
        private fun wallpaperColors(context: Context): List<Int> {
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O_MR1) return emptyList()
            return try {
                val colors = WallpaperManager.getInstance(context)
                    .getWallpaperColors(WallpaperManager.FLAG_SYSTEM) ?: return emptyList()
                listOfNotNull(colors.primaryColor, colors.secondaryColor, colors.tertiaryColor).map { it.toArgb() }
            } catch (error: Exception) {
                Log.w(TAG, "wallpaper colors unavailable", error)
                emptyList()
            }
        }

        private fun readData(context: Context): JSONObject {
            val raw = context.getSharedPreferences(PREFERENCES_NAME, Context.MODE_PRIVATE)
                .getString(KEY_DATA, null)
            return if (raw == null) JSONObject() else JSONObject(raw)
        }

        private fun readModel(json: JSONObject): WorkWidgetModel {
            val array = json.optJSONArray("days")
            val days = (0 until (array?.length() ?: 0)).map { index ->
                val item = array!!.getJSONObject(index)
                WidgetDay(
                    date = item.getString("date"),
                    weekday = item.optString("weekday"),
                    status = item.optString("status"),
                    work = item.optBoolean("work"),
                    color = item.optString("color"),
                    order = item.optString("order"),
                    start = item.optString("start"),
                    startAt = item.optLong("start_at"),
                    alarm = item.optString("alarm"),
                    alarmAt = item.optLong("alarm_at"),
                )
            }
            return WorkWidgetModel(days, json.optBoolean("alarms_enabled"), System.currentTimeMillis())
        }

        private fun render(
            context: Context, model: WorkWidgetModel, style: WidgetStyle, options: Bundle,
        ): RemoteViews {
            val views = RemoteViews(
                context.packageName, if (style.lightText) R.layout.work_widget_light_text else R.layout.work_widget)
            val next = model.next
            views.setInt(R.id.work_widget_background, "setColorFilter", style.background)
            views.setInt(R.id.work_widget_background, "setImageAlpha", style.backgroundAlpha)
            views.setInt(R.id.work_widget_divider, "setBackgroundColor", style.divider)
            views.setTextColor(R.id.work_widget_time, style.strong)
            for (id in SOFT_TEXTS) views.setTextColor(id, style.soft)
            views.setViewVisibility(R.id.work_widget_next, if (next == null) View.GONE else View.VISIBLE)
            views.setViewVisibility(R.id.work_widget_message, if (next == null) View.VISIBLE else View.GONE)
            if (next == null) {
                views.setTextViewText(
                    R.id.work_widget_message,
                    if (model.outdated) "눌러서 앱을 열면 근무가 나옵니다" else "앞으로 입력된 근무가 없습니다",
                )
            } else {
                views.setTextViewText(R.id.work_widget_date, model.nextDayText)
                views.setTextViewText(R.id.work_widget_status, next.status)
                views.setTextColor(R.id.work_widget_status, style.status(parseColor(next.color)))
                views.setTextViewText(R.id.work_widget_order, if (next.order.isEmpty()) "" else "${next.order}번")
                showText(views, R.id.work_widget_time, next.start)
                showText(views, R.id.work_widget_alarm, model.alarmText)
            }

            // 세로 화면에서 실제 높이는 MAX_HEIGHT, 실제 너비는 MIN_WIDTH다. 0이면 아직 모르는 것이다.
            val height = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT)
            val width = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH)
            val following = if (height in 1 until 128) emptyList()
            else model.following(if (width in 1 until 230) 3 else 5)
            views.setViewVisibility(
                R.id.work_widget_following, if (following.isEmpty()) View.GONE else View.VISIBLE)
            views.removeAllViews(R.id.work_widget_days)
            following.forEach { views.addView(R.id.work_widget_days, renderDay(context, it, style)) }

            context.packageManager.getLaunchIntentForPackage(context.packageName)?.let { launch ->
                views.setOnClickPendingIntent(
                    R.id.work_widget_root,
                    PendingIntent.getActivity(
                        context, 0, launch,
                        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                    ),
                )
            }
            return views
        }

        private fun renderDay(context: Context, day: WidgetDay, style: WidgetStyle): RemoteViews {
            val views = RemoteViews(
                context.packageName,
                if (style.lightText) R.layout.work_widget_day_light_text else R.layout.work_widget_day,
            )
            views.setTextViewText(
                R.id.work_widget_day_date, "${day.date.substring(8, 10).toInt()} ${day.weekday}")
            views.setTextViewText(R.id.work_widget_day_status, day.status)
            views.setTextViewText(R.id.work_widget_day_time, day.start)
            views.setTextColor(R.id.work_widget_day_date, style.soft)
            views.setTextColor(R.id.work_widget_day_time, style.soft)
            views.setTextColor(R.id.work_widget_day_status, style.status(parseColor(day.color)))
            return views
        }

        private fun showText(views: RemoteViews, id: Int, text: String) {
            views.setTextViewText(id, text)
            views.setViewVisibility(id, if (text.isEmpty()) View.GONE else View.VISIBLE)
        }

        private fun parseColor(value: String): Int = try {
            Color.parseColor(value)
        } catch (_: Exception) {
            Color.parseColor(DEFAULT_COLOR)
        }

        private fun refreshIntent(context: Context): PendingIntent = PendingIntent.getBroadcast(
            context, 0,
            Intent(ACTION_REFRESH).setClass(context, WorkWidgetProvider::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        /** 화면이 꺼져 있을 때는 깨우지 않고, 켜질 때 바뀌게 한다(RTC). */
        private fun scheduleRefresh(context: Context, at: Long) {
            val manager = context.getSystemService(AlarmManager::class.java)
            val operation = refreshIntent(context)
            if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S || manager.canScheduleExactAlarms()) {
                manager.setExact(AlarmManager.RTC, at, operation)
            } else {
                manager.setWindow(AlarmManager.RTC, at, 600_000L, operation)
            }
        }
    }
}
