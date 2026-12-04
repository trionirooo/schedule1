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
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.fillMaxSize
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

// Несколько URL для fallback
val JSON_URLS = listOf(
    "https://cdn.jsdelivr.net/gh/trionirooo/schedule1@main/schedule.json",
    "https://raw.githubusercontent.com/trionirooo/schedule1/main/schedule.json",
    "https://github.com/trionirooo/schedule1/raw/main/schedule.json"
)

private val GOLD = ColorProvider(Color(0xFFC08538))
private val WHITE = ColorProvider(Color(0xFFFFFFFF))
private val LIGHT_WHITE = ColorProvider(Color(0xE6FFFFFF))

class ScheduleWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val data = getRealTimeData(context)

        provideContent {
            Box(
                modifier = GlanceModifier
                    .fillMaxSize()
                    .background(GOLD)
                    .padding(16.dp)
            ) {
                Column(
                    modifier = GlanceModifier.fillMaxSize(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalAlignment = Alignment.Start
                ) {
                    Text(
                        text = data.optString("title", "НЕТ ДАННЫХ"),
                        style = TextStyle(
                            fontSize = 12.sp,
                            color = LIGHT_WHITE
                        )
                    )
                    Text(
                        text = data.optString("time", "--:--"),
                        style = TextStyle(
                            fontSize = 24.sp,
                            fontWeight = FontWeight.Bold,
                            color = WHITE
                        )
                    )
                    Text(
                        text = data.optString("subject", "Загрузка..."),
                        style = TextStyle(
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Medium,
                            color = WHITE
                        )
                    )
                    Text(
                        text = data.optString("hint", ""),
                        style = TextStyle(
                            fontSize = 12.sp,
                            color = LIGHT_WHITE
                        )
                    )
                }
            }
        }
    }

    private fun getRealTimeData(context: Context): JSONObject {
        val prefs = context.getSharedPreferences("schedule_prefs", Context.MODE_PRIVATE)
        val cachedJson = prefs.getString("schedule_data", null)

        if (cachedJson == null) {
            return JSONObject("""{"title":"ЗАГРУЗКА...","time":"--:--","subject":"Получаю данные","hint":"Подождите 30 сек"}""")
        }

        return try {
            val root = JSONObject(cachedJson)
            val pairs = root.getJSONArray("pairs")

            if (pairs.length() == 0) {
                return JSONObject("""{"title":"ПАРЫ ОКОНЧЕНЫ","time":"--:--","subject":"Отдых","hint":"На сегодня всё"}""")
            }

            val now = Calendar.getInstance()
            val currentMins = now.get(Calendar.HOUR_OF_DAY) * 60 + now.get(Calendar.MINUTE)

            var currentPair: JSONObject? = null
            var nextPair: JSONObject? = null
            var state = "DONE"

            for (i in 0 until pairs.length()) {
                val pair = pairs.getJSONObject(i)
                val startMins = timeToMinutes(pair.getString("start"))
                val endMins = timeToMinutes(pair.getString("end"))

                if (currentMins >= startMins && currentMins < endMins) {
                    currentPair = pair
                    state = "CURRENT"
                    if (i + 1 < pairs.length()) {
                        nextPair = pairs.getJSONObject(i + 1)
                    }
                    break
                } else if (currentMins < startMins) {
                    nextPair = pair
                    state = "NEXT"
                    break
                }
            }

            val result = JSONObject()

            if (state == "CURRENT" && currentPair != null) {
                result.put("title", "СЕЙЧАС ИДЁТ")
                result.put("time", currentPair.getString("start") + " – " + currentPair.getString("end"))
                result.put("subject", currentPair.getString("subject"))
                val endMins = timeToMinutes(currentPair.getString("end"))
                result.put("hint", "осталось " + (endMins - currentMins) + " мин")
            } else if (state == "NEXT" && nextPair != null) {
                result.put("title", "СЛЕДУЮЩИЙ УРОК")
                result.put("time", nextPair.getString("start") + " – " + nextPair.getString("end"))
                result.put("subject", nextPair.getString("subject"))
                val startMins = timeToMinutes(nextPair.getString("start"))
                result.put("hint", "через " + (startMins - currentMins) + " мин")
            } else {
                result.put("title", "ПАРЫ ОКОНЧЕНЫ")
                result.put("time", "--:--")
                result.put("subject", "Отдых")
                result.put("hint", "На сегодня всё")
            }

            result
        } catch (e: Exception) {
            JSONObject("""{"title":"ОШИБКА","time":"--:--","subject":"Данные повреждены","hint":"Проверьте JSON"}""")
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
        // Мгновенная загрузка при первом добавлении
        CoroutineScope(Dispatchers.Main + SupervisorJob()).launch {
            downloadAndSave(context)
            ScheduleWidget().updateAll(context)
        }
        scheduleNextTick(context)
    }
}

class TickReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == "com.example.schedulewidget.ACTION_TICK") {
            CoroutineScope(Dispatchers.Main + SupervisorJob()).launch {
                downloadAndSave(context)
                ScheduleWidget().updateAll(context)
            }
            scheduleNextTick(context)
        }
    }
}

suspend fun downloadAndSave(context: Context) {
    withContext(Dispatchers.IO) {
        for (url in JSON_URLS) {
            try {
                val connection = URL(url).openConnection() as HttpURLConnection
                connection.connectTimeout = 5000
                connection.readTimeout = 5000
                if (connection.responseCode == HttpURLConnection.HTTP_OK) {
                    val response = connection.inputStream.bufferedReader().use { it.readText() }
                    context.getSharedPreferences("schedule_prefs", Context.MODE_PRIVATE)
                        .edit().putString("schedule_data", response).apply()
                    return@withContext
                }
            } catch (e: Exception) {
                continue
            }
        }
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
    val nextMinute = (System.currentTimeMillis() / 60000 + 1) * 60000
    alarmManager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, nextMinute, pendingIntent)
}
