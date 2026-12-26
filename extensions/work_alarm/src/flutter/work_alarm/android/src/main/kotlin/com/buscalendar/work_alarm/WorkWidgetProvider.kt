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

/** "오늘 회차" 위젯. 그리는 일과 새로고침은 다음 근무 위젯과 함께 한다. */
class TripWidgetProvider : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) =
        WorkWidgetProvider.refresh(context)

    override fun onAppWidgetOptionsChanged(
        context: Context, manager: AppWidgetManager, id: Int, options: Bundle,
    ) = WorkWidgetProvider.refresh(context)

    override fun onDisabled(context: Context) = WorkWidgetProvider.refresh(context)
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

    override fun onDisabled(context: Context) = refresh(context)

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
                val tripIds = manager.getAppWidgetIds(ComponentName(context, TripWidgetProvider::class.java))
                if (ids.isEmpty() && tripIds.isEmpty()) {
                    context.getSystemService(AlarmManager::class.java).cancel(refreshIntent(context))
                    return
                }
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
                for (id in tripIds) {
                    manager.updateAppWidget(id, renderTrips(context, model, style, manager.getAppWidgetOptions(id)))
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
                    trips = item.optJSONArray("trips").let { trips ->
                        (0 until (trips?.length() ?: 0)).map {
                            val trip = trips!!.getJSONObject(it)
                            WidgetTrip(trip.optString("time"), trip.optLong("at"))
                        }
                    },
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

            openAppOnClick(context, views, R.id.work_widget_root)
            return views
        }

        private fun openAppOnClick(context: Context, views: RemoteViews, root: Int) {
            val launch = context.packageManager.getLaunchIntentForPackage(context.packageName) ?: return
            views.setOnClickPendingIntent(
                root,
                PendingIntent.getActivity(
                    context, 0, launch, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                ),
            )
        }

        private fun renderTrips(
            context: Context, model: WorkWidgetModel, style: WidgetStyle, options: Bundle,
        ): RemoteViews {
            val views = RemoteViews(
                context.packageName, if (style.lightText) R.layout.trip_widget_light_text else R.layout.trip_widget)
            views.setInt(R.id.trip_widget_background, "setColorFilter", style.background)
            views.setInt(R.id.trip_widget_background, "setImageAlpha", style.backgroundAlpha)
            for (id in listOf(R.id.trip_widget_date, R.id.trip_widget_order, R.id.trip_widget_message)) {
                views.setTextColor(id, style.soft)
            }
            val message = model.tripMessage
            val day = model.tripDay
            val hasTrips = message.isEmpty() && day != null
            // 한 줄로 낮게 줄이면 제목을 빼고 회차만 남긴다. 0이면 아직 모르는 것이다.
            val low = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT) in 1 until 72
            views.setViewVisibility(R.id.trip_widget_title, if (hasTrips && !low) View.VISIBLE else View.GONE)
            views.setViewVisibility(R.id.trip_widget_trips, if (hasTrips) View.VISIBLE else View.GONE)
            showText(views, R.id.trip_widget_message, message)
            views.removeAllViews(R.id.trip_widget_trips)
            if (hasTrips) {
                val color = style.status(parseColor(day!!.color))
                views.setTextViewText(R.id.trip_widget_date, model.tripTitle)
                views.setTextViewText(R.id.trip_widget_status, day.status)
                views.setTextColor(R.id.trip_widget_status, color)
                views.setTextViewText(R.id.trip_widget_order, if (day.order.isEmpty()) "" else "${day.order}번")
                day.trips.forEachIndexed { index, trip ->
                    val item = RemoteViews(
                        context.packageName,
                        if (style.lightText) R.layout.trip_widget_item_light_text else R.layout.trip_widget_item,
                    )
                    // 이미 출발한 회차는 흐리게, 다음 회차는 근무 색으로 보여준다.
                    val gone = trip.at <= System.currentTimeMillis()
                    val next = index == model.nextTrip
                    // 낮은 위젯에는 제목이 없으므로 첫 칸에 내일임을 알린다.
                    val name = if (low && index == 0 && model.tripIsTomorrow) "내일" else "${index + 1}회차"
                    item.setTextViewText(R.id.trip_widget_item_name, name)
                    item.setTextViewText(R.id.trip_widget_item_time, trip.time)
                    item.setTextColor(
                        R.id.trip_widget_item_name, if (next) color else if (gone) faded(style.soft) else style.soft)
                    item.setTextColor(
                        R.id.trip_widget_item_time, if (next) color else if (gone) faded(style.strong) else style.strong)
                    views.addView(R.id.trip_widget_trips, item)
                }
            }
            openAppOnClick(context, views, R.id.trip_widget_root)
            return views
        }

        private fun faded(color: Int): Int =
            Color.argb(120, Color.red(color), Color.green(color), Color.blue(color))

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
