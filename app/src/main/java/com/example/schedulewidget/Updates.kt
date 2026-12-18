package com.example.schedulewidget

import android.app.AlarmManager
import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.content.*
import android.os.Build
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.glance.appwidget.GlanceAppWidgetManager
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.state.updateAppWidgetState
import androidx.work.*
import kotlinx.coroutines.*
import java.time.ZonedDateTime
import java.util.concurrent.TimeUnit

internal const val REFRESH = "com.example.schedulewidget.REFRESH"
private const val PERIODIC = "schedule-periodic"
private const val BOUNDARY = "com.example.schedulewidget.BOUNDARY"

class ScheduleWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget = ScheduleWidget()

    override fun onEnabled(context: Context) {
        super.onEnabled(context)
        context.startPeriodic()
    }

    override fun onDisabled(context: Context) {
        super.onDisabled(context)
        WorkManager.getInstance(context).cancelUniqueWork(PERIODIC)
        context.alarms().cancel(context.boundaryIntent())
    }
}

private fun Context.startPeriodic() {
    WorkManager.getInstance(this).enqueueUniquePeriodicWork(
        PERIODIC, ExistingPeriodicWorkPolicy.KEEP,
        PeriodicWorkRequestBuilder<RefreshWorker>(15, TimeUnit.MINUTES).build()
    )
}

class RefreshWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        val context = applicationContext
        context.redraw()
        context.download()
        context.redraw()
        Result.success()
    }
}

class TickReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val provider = ComponentName(context, ScheduleWidgetReceiver::class.java)
        if (AppWidgetManager.getInstance(context).getAppWidgetIds(provider).isEmpty()) return
        if (intent.action == REFRESH) {
            WorkManager.getInstance(context).enqueueUniqueWork(
                REFRESH, ExistingWorkPolicy.KEEP, OneTimeWorkRequestBuilder<RefreshWorker>().build()
            )
            return
        }
        if (intent.action != BOUNDARY) context.startPeriodic()
        val pending = goAsync()
        CoroutineScope(Dispatchers.IO).launch {
            try {
                context.redraw()
            } finally {
                pending.finish()
            }
        }
    }
}

private suspend fun Context.redraw() {
    val ids = GlanceAppWidgetManager(this).getGlanceIds(ScheduleWidget::class.java)
    if (ids.isEmpty()) return
    scheduleBoundary()
    ids.forEach { id ->
        updateAppWidgetState(this, id) { it[longPreferencesKey("revision")] = System.currentTimeMillis() }
        ScheduleWidget().update(this, id)
    }
}

private fun Context.alarms() = getSystemService(Context.ALARM_SERVICE) as AlarmManager
private fun Context.boundaryIntent() = PendingIntent.getBroadcast(
    this, 0, Intent(this, TickReceiver::class.java).setAction(BOUNDARY), PendingIntent.FLAG_IMMUTABLE
)

private fun Context.scheduleBoundary() {
    val now = ZonedDateTime.now(moscow)
    val today = now.toLocalDate()
    val next = cached()?.takeIf { it.date == today }?.lessons
        ?.flatMap { listOf(it.start, it.end) }
        ?.filter { it > now.toLocalTime() }?.minOrNull()
    val target = next?.let { today.atTime(it).atZone(moscow) } ?: today.plusDays(1).atStartOfDay(moscow)
    val millis = target.toInstant().toEpochMilli()
    val alarm = alarms()
    val intent = boundaryIntent()
    if (Build.VERSION.SDK_INT < 31 || alarm.canScheduleExactAlarms()) {
        try {
            alarm.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, millis, intent)
            return
        } catch (_: SecurityException) {
            // Permission may have been revoked after the check.
        }
    }
    alarm.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, millis, intent)
}
