package com.example.schedulewidget

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import android.view.View
import android.widget.RemoteViews
import androidx.datastore.preferences.core.Preferences
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.appwidget.AndroidRemoteViews
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.provideContent
import androidx.glance.currentState
import androidx.glance.layout.fillMaxSize
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

class ScheduleWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        provideContent {
            // Observe revisions even when Glance reuses an active composition.
            currentState<Preferences>()
            AndroidRemoteViews(render(context), modifier = GlanceModifier.fillMaxSize())
        }
    }
}

private fun render(context: Context): RemoteViews {
    val data = context.cached()
    val now = ZonedDateTime.now(moscow)
    val today = now.toLocalDate()
    val future = data != null && data.date > today
    val remaining = when {
        data == null || data.date < today -> emptyList()
        future -> data.lessons
        else -> data.lessons.filter { it.end > now.toLocalTime() }
    }
    val first = remaining.firstOrNull()
    val active = first != null && first.start <= now.toLocalTime() && !future
    val status = when {
        data == null || data.date < today -> "11-11"
        future -> data.date.format(DateTimeFormatter.ofPattern("dd.MM.yyyy"))
        first == null -> "СЕГОДНЯ"
        active -> "СЕЙЧАС"
        else -> "СЛЕДУЮЩАЯ"
    }
    val title = when {
        data == null || data.date < today -> "Нет данных"
        first != null -> "${first.start}–${first.end}"
        data.lessons.isEmpty() -> "Нет пар"
        else -> "Пары окончены"
    }
    val views = RemoteViews(context.packageName, R.layout.schedule)
    views.setTextViewText(R.id.status, status)
    views.setTextViewText(R.id.interval, title)
    val subject = first?.let { it.name + if (it.room.isBlank()) "" else " · ${it.room}" }
    views.setTextViewText(R.id.subject, subject ?: "Нажмите для обновления")
    val timed = first != null && !future
    views.setViewVisibility(R.id.timer, if (timed) View.VISIBLE else View.GONE)
    if (first != null && !future) {
        val target = today.atTime(if (active) first.end else first.start).atZone(moscow)
        val base = SystemClock.elapsedRealtime() + target.toInstant().toEpochMilli() - System.currentTimeMillis()
        views.setChronometerCountDown(R.id.timer, true)
        views.setChronometer(R.id.timer, base, if (active) "Ещё %s" else "Через %s", true)
    } else {
        views.setChronometer(R.id.timer, 0L, null, false)
    }
    views.setTextViewText(R.id.header, if (remaining.size > 1) "ДАЛЕЕ · 11-11" else "11-11 · МСК")
    views.removeAllViews(R.id.rows)
    remaining.drop(1).forEach { pair ->
        val row = RemoteViews(context.packageName, R.layout.lesson)
        row.setTextViewText(R.id.name, "${pair.start} ${pair.name}")
        row.setTextViewText(R.id.room, pair.room)
        views.addView(R.id.rows, row)
    }
    val tap = Intent(context, TickReceiver::class.java).setAction(REFRESH)
    views.setOnClickPendingIntent(R.id.card, PendingIntent.getBroadcast(context, 1, tap, PendingIntent.FLAG_IMMUTABLE))
    return views
}
