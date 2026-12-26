package com.buscalendar.work_alarm

import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log

class StopAlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != AlarmRingingService.ACTION_STOP_RINGING) return
        val alarmId = intent.getStringExtra("alarm_id").orEmpty()
        Log.i(TAG, "stop requested alarm_id=$alarmId")
        try {
            // 회차 알림은 소리가 끝난 뒤에도 남아 있으므로 함께 지운다.
            context.getSystemService(NotificationManager::class.java)
                .cancel(AlarmRingingService.TRIP_NOTIFICATION_ID)
            val stopped = context.stopService(Intent(context, AlarmRingingService::class.java))
            AlarmStore(context).setCurrentAlarm(null)
            Log.i(TAG, "stopService result=$stopped alarm_id=$alarmId")
        } catch (error: Exception) {
            val reason =
                "stop_alarm_failed:${error.javaClass.simpleName}:${error.message.orEmpty()}"
            Log.e(TAG, reason, error)
            AlarmStore(context).recordFailure(reason, System.currentTimeMillis())
        }
    }

    companion object {
        private const val TAG = "StopAlarmReceiver"
    }
}
