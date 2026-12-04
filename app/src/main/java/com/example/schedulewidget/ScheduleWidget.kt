package com.example.schedulewidget

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetManager
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Calendar

val JSON_URLS = listOf(
    "https://trionirooo.github.io/schedule1/schedule.json",
    "https://raw.githack.com/trionirooo/schedule1/main/schedule.json",
    "https://cdn.jsdelivr.net/gh/trionirooo/schedule1@main/schedule.json",
    "https://raw.githubusercontent.com/trionirooo/schedule1/main/schedule.json"
)

// Полностью прозрачный фон + стеклянные карточки (glassmorphism)
private val GLASS = Color(0x33FFFFFF)
private val GLASS_DARK = Color(0x66000000)
private val TEXT_PRIMARY = Color(0xFFFFFFFF)
private val TEXT_DIM = Color(0xB3FFFFFF)
private val TEXT_ACCENT = Color(0xFF0A84FF)

class ScheduleWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val data = getRealTimeData(context)

        provideContent {
            // БЕЗ background — прозрачный, видны обои
            Column(
                modifier = GlanceModifier
                    .fillMaxSize()
                    .padding(10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                // Эмодзи в стеклянной карточке
                Box(
                    modifier = GlanceModifier
                        .background(ColorProvider(GLASS))
                        .padding(10.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = data.optString("emoji", "📚"),
                        style = TextStyle(fontSize = 24.sp)
                    )
                }

                Spacer(modifier = GlanceModifier.height(8.dp))

                // Время в стеклянной карточке
                Box(
                    modifier = GlanceModifier
                        .fillMaxWidth()
                        .background(ColorProvider(GLASS_DARK))
                        .padding(10.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Text(
                            text = data.optString("title", "").uppercase(),
                            style = TextStyle(
                                fontSize = 9.sp,
                                fontWeight = FontWeight.Bold,
                                color = ColorProvider(TEXT_DIM)
                            )
                        )
                        Text(
                            text = data.optString("time", "--:--"),
                            style = TextStyle(
                                fontSize = 22.sp,
                                fontWeight = FontWeight.Bold,
                                color = ColorProvider(TEXT_PRIMARY)
                            )
                        )
                    }
                }

                Spacer(modifier = GlanceModifier.height(8.dp))

                // Предмет в стеклянной карточке
                Box(
                    modifier = GlanceModifier
                        .fillMaxWidth()
                        .background(ColorProvider(GLASS))
                        .padding(10.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = data.optString("subject", "Загрузка..."),
                        style = TextStyle(
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                            color = ColorProvider(TEXT_PRIMARY)
                        )
                    )
                }

                Spacer(modifier = GlanceModifier.height(8.dp))

                // Таймер
                Text(
                    text = data.optString("countdown", ""),
                    style = TextStyle(
                        fontSize = 18.sp,
                        fontWeight = FontWeight.Bold,
                        color = ColorProvider(TEXT_ACCENT)
                    )
                )

                Spacer(modifier = GlanceModifier.height(2.dp))

                Text(
                    text = data.optString("pair_num", ""),
                    style = TextStyle(
                        fontSize = 9.sp,
                        color = ColorProvider(TEXT_DIM)
                    )
                )

                // Статус загрузки (для отладки)
                Text(
                    text = data.optString("debug", ""),
                    style = TextStyle(
                        fontSize = 8.sp,
                        color = ColorProvider(TEXT_DIM)
                    )
                )
            }
        }
    }

    private fun getRealTimeData(context: Context): JSONObject {
        val prefs = context.getSharedPreferences("schedule_prefs", Context.MODE_PRIVATE)
        val cachedJson = prefs.getString("schedule_data", null)
        val lastError = prefs.getString("last_error", "") ?: ""

        if (cachedJson == null) {
            return JSONObject("""{"title":"ЗАГРУЗКА","time":"--:--","subject":"Жди...","countdown":"⏳","emoji":"⌛","pair_num":"","debug":"$lastError"}""")
        }

        return try {
            val root = JSONObject(cachedJson)
            val pairs = root.getJSONArray("pairs")

            if (pairs.length() == 0) {
                return JSONObject("""{"title":"ВЫХОДНОЙ","time":"—","subject":"Пар нет","countdown":"☕","emoji":"🌴","pair_num":"","debug":""}""")
            }

            val now = Calendar.getInstance()
            val currentMins = now.get(Calendar.HOUR_OF_DAY) * 60 + now.get(Calendar.MINUTE)
            val currentSecs = now.get(Calendar.SECOND)
            val totalSecs = currentMins * 60 + currentSecs

            var currentPair: JSONObject? = null
            var nextPair: JSONObject? = null
            var state = "DONE"
            var currentIndex = -1

            for (i in 0 until pairs.length()) {
                val pair = pairs.getJSONObject(i)
                val startMins = timeToMinutes(pair.getString("start"))
                val endMins = timeToMinutes(pair.getString("end"))

                if (totalSecs >= startMins * 60 && totalSecs < endMins * 60) {
                    currentPair = pair
                    currentIndex = i
                    state = "CURRENT"
                    if (i + 1 < pairs.length()) {
                        nextPair = pairs.getJSONObject(i + 1)
                    }
                    break
                } else if (totalSecs < startMins * 60) {
                    nextPair = pair
                    state = "NEXT"
                    currentIndex = i
                    break
                }
            }

            val result = JSONObject()

            if (state == "CURRENT" && currentPair != null) {
                val endMins = timeToMinutes(currentPair.getString("end"))
                val remainingSecs = endMins * 60 - totalSecs
                result.put("title", "идёт")
                result.put("time", currentPair.getString("start") + " – " + currentPair.getString("end"))
                result.put("subject", currentPair.getString("subject"))
                result.put("countdown", String.format("%02d:%02d", remainingSecs / 60, remainingSecs % 60))
                result.put("emoji", "📖")
                result.put("pair_num", "пара " + (currentIndex + 1) + " из " + pairs.length())
            } else if (state == "NEXT" && nextPair != null) {
                val startMins = timeToMinutes(nextPair.getString("start"))
                val untilSecs = startMins * 60 - totalSecs
                result.put("title", "следующий")
                result.put("time", nextPair.getString("start") + " – " + nextPair.getString("end"))
                result.put("subject", nextPair.getString("subject"))
                result.put("countdown", String.format("%02d:%02d", untilSecs / 60, untilSecs % 60))
                result.put("emoji", "⏰")
                result.put("pair_num", "пара " + (currentIndex + 1) + " из " + pairs.length())
            } else {
                result.put("title", "готово")
                result.put("time", "—")
                result.put("subject", "Свободен")
                result.put("countdown", "🌙")
                result.put("emoji", "✨")
                result.put("pair_num", "")
            }
            result.put("debug", "")
            result
        } catch (e: Exception) {
            JSONObject("""{"title":"ОШИБКА","time":"--:--","subject":"JSON бит","countdown":"","emoji":"⚠️","pair_num":"","debug":"${e.message}"}""")
        }
    }

    private fun timeToMinutes(timeStr: String): Int {
        val parts = timeStr.split(":")
        return parts[0].toInt() * 60 + parts[1].toInt()
    }
}

class ScheduleWidgetReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = ScheduleWidget()

    override fun onEnabled(context: Context) {
        super.onEnabled(context)
        forceDownload(context)
        scheduleNextTick(context)
    }

    override fun onUpdate(
        context: Context,
        glanceAppWidgetManager: GlanceAppWidgetManager,
        appWidgetIds: IntArray
    ) {
        super.onUpdate(context, glanceAppWidgetManager, appWidgetIds)
        forceDownload(context)
    }
}

class TickReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == "com.example.schedulewidget.ACTION_TICK") {
            forceDownload(context)
            scheduleNextTick(context)
        }
    }
}

fun forceDownload(context: Context) {
    CoroutineScope(Dispatchers.IO + SupervisorJob()).launch {
        val prefs = context.getSharedPreferences("schedule_prefs", Context.MODE_PRIVATE)
        var error = ""
        for (url in JSON_URLS) {
            try {
                val connection = URL(url).openConnection() as HttpURLConnection
                connection.connectTimeout = 8000
                connection.readTimeout = 8000
                connection.setRequestProperty("User-Agent", "Mozilla/5.0")
                val code = connection.responseCode
                if (code == HttpURLConnection.HTTP_OK) {
                    val response = connection.inputStream.bufferedReader().use { it.readText() }
                    prefs.edit()
                        .putString("schedule_data", response)
                        .putString("last_error", "OK:" + url.substringAfterLast("/").substringBefore("."))
                        .apply()
                    ScheduleWidget().updateAll(context)
                    return@launch
                } else {
                    error += code + " "
                }
            } catch (e: Exception) {
                error += e.javaClass.simpleName + " "
            }
        }
        prefs.edit().putString("last_error", error.take(40)).apply()
        ScheduleWidget().updateAll(context)
    }
}

fun scheduleNextTick(context: Context) {
    val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
    val intent = Intent(context, TickReceiver::class.java).apply {
        action = "com.example.schedulewidget.ACTION_TICK"
    }
    val pendingIntent = PendingIntent.getBroadcast(
        context, 0, intent,
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )
    val nextSecond = System.currentTimeMillis() + 1000
    try {
        if (android.os.Build.VERSION.SDK_INT >= 31 && !alarmManager.canScheduleExactAlarms()) {
            alarmManager.set(AlarmManager.RTC_WAKEUP, nextSecond, pendingIntent)
        } else {
            alarmManager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, nextSecond, pendingIntent)
        }
    } catch (e: Exception) {
        alarmManager.set(AlarmManager.RTC_WAKEUP, nextSecond, pendingIntent)
    }
}
