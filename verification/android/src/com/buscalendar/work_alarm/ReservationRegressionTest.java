package com.buscalendar.work_alarm;

import android.app.AlarmManager;
import android.app.Application;
import android.content.Intent;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.List;
import java.util.Map;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlarmManager;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class ReservationRegressionTest {
    private WorkAlarmPlugin plugin;
    private Application context;
    private AlarmManager manager;
    private ShadowAlarmManager shadow;
    private long trigger;
    private Map<String, Object> arguments;

    @Before public void prepare() throws Exception {
        context = RuntimeEnvironment.getApplication();
        manager = context.getSystemService(AlarmManager.class);
        shadow = Shadows.shadowOf(manager);
        plugin = new WorkAlarmPlugin();
        Field field = WorkAlarmPlugin.class.getDeclaredField("context");
        field.setAccessible(true);
        field.set(plugin, context);
        trigger = System.currentTimeMillis() + 120000;
        Map<String, Object> alarm = Map.of(
            "alarm_id", "2026-09-29:morning", "request_code", 202609291,
            "trigger_at", trigger, "date", "2026-09-29", "shift", "morning",
            "status", "오전", "first_trip", "05:30", "title", "오전근무 알람",
            "sound_enabled", true, "vibration_enabled", true);
        arguments = Map.of("snapshot", Map.of("schema_version", 1,
            "generated_at", System.currentTimeMillis(), "alarms", List.of(alarm)));
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> reconcile() throws Exception {
        Method method = WorkAlarmPlugin.class.getDeclaredMethod("reconcile", Object.class);
        method.setAccessible(true);
        return (Map<String, Object>) method.invoke(plugin, arguments);
    }

    @Test public void registersExactTimestampAndReceiverPendingIntent() throws Exception {
        assertEquals(1, reconcile().get("scheduled"));
        assertEquals(1, shadow.getScheduledAlarms().size());
        ShadowAlarmManager.ScheduledAlarm alarm = shadow.getScheduledAlarms().get(0);
        assertEquals(trigger, alarm.triggerAtTime);
        assertEquals(AlarmManager.RTC_WAKEUP, alarm.type);
        Intent intent = Shadows.shadowOf(alarm.operation).getSavedIntent();
        assertEquals("com.buscalendar.work_alarm.AlarmReceiver", intent.getComponent().getClassName());
        assertEquals(202609291, intent.getIntExtra("request_code", -1));
        assertEquals(trigger, intent.getLongExtra("trigger_at", -1));
        alarm.operation.send();
        Intent service = Shadows.shadowOf(context).getNextStartedService();
        assertNotNull(service);
        assertEquals(AlarmRingingService.class.getName(), service.getComponent().getClassName());
        assertEquals(trigger, service.getLongExtra("trigger_at", -1));
    }

    @Test public void restoresLostSystemReservationEvenWhenStoredPayloadIsUnchanged() throws Exception {
        reconcile();
        manager.cancel(shadow.getScheduledAlarms().get(0).operation);
        assertEquals(0, shadow.getScheduledAlarms().size());
        assertEquals(1, reconcile().get("unchanged"));
        assertEquals(1, shadow.getScheduledAlarms().size());
        assertEquals(trigger, shadow.getScheduledAlarms().get(0).triggerAtTime);
    }

    @Test public void repeatedReconciliationDoesNotDuplicateAlarm() throws Exception {
        reconcile();
        reconcile();
        reconcile();
        assertEquals(1, shadow.getScheduledAlarms().size());
    }
}
