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

// URL'ы по приоритету: GitHub Pages работает в РФ без VPN
val JSON_URLS = listOf(
    "https://trionirooo.github.io/schedule1/schedule.json",
    "https://raw.githack.com/trionirooo/schedule1/main/schedule.json",
    "https://cdn.jsdelivr.net/gh/trionirooo/schedule1@main/schedule.json",
    "https://raw.githubusercontent.com/trionirooo/schedule1/main/schedule.json",
    "https://github.com/trionirooo/schedule1/raw/main/schedule.json"
)

// iOS 18 палитра — тёмный фон, стеклянная карточка
private val BG_DARK = Color(0xFF1C1C1E)
private val GLASS_CARD = Color(0x20FFFFFF)
private val TEXT_PRIMARY = Color(0xFFFFFFFF)
private val TEXT_SECONDARY = Color(0x99FFFFFF)
private val TEXT_DIM = Color(0x66FFFFFF)
private val TEXT_ACCENT = Color(0xFF0A84FF)

class ScheduleWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val data = getRealTimeData(context)

        provideContent {
            Box(
                modifier = GlanceModifier
                    .fillMaxSize()
                    .background(ColorProvider(BG_DARK))
                    .padding(14.dp)
            ) {
                Column(
                    modifier = GlanceModifier.fillMaxSize(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    // Эмодзи + мигающая точка
                    Text(
                        text = data.optString("emoji", "📚"),
                        style = TextStyle(fontSize = 26.sp)
                    )

                    Spacer(modifier = GlanceModifier.height(10.dp))

                    // Статус (мелким)
                    Text(
                        text = data.optString("title", "НЕТ ДАННЫХ"),
                        style = TextStyle(
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Medium,
                            color = ColorProvider(TEXT_DIM)
                        )
                    )

                    Spacer(modifier = GlanceModifier.height(4.dp))

                    // Время пары (крупно)
                    Text(
                        text = data.optString("time", "--:--"),
                        style = TextStyle(
                            fontSize = 30.sp,
                            fontWeight = FontWeight.Bold,
                            color = ColorProvider(TEXT_PRIMARY)
                        )
                    )

                    Spacer(modifier = GlanceModifier.height(10.dp))

                    // Стеклянная карточка с предметом
                    Box(
                        modifier = GlanceModifier
                            .fillMaxWidth()
                            .background(ColorProvider(GLASS_CARD))
                            .padding(14.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = data.optString("subject", "Загрузка..."),
                            style = TextStyle(
                                fontSize = 14.sp,
                                fontWeight = FontWeight.Bold,
                                color = ColorProvider(TEXT_PRIMARY)
                            )
                        )
                    }

                    Spacer(modifier = GlanceModifier.height(10.dp))

                    // Тикающий таймер MM:SS
                    Text(
                        text = data.optString("countdown", ""),
                        style = TextStyle(
                            fontSize = 20.sp,
                            fontWeight = FontWeight.Bold,
                            color = ColorProvider(TEXT_ACCENT)
                        )
                    )

                    Spacer(modifier = GlanceModifier.height(4.dp))

                    // Номер пары
                    Text(
                        text = data.optString("pair_num", ""),
                        style = TextStyle(
                            fontSize = 9.sp,
                            color = ColorProvider(TEXT_DIM)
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
            return JSONObject("""{"title":"ЗАГРУЗКА","time":"--:--","subject":"Подождите...","countdown":"⏳","emoji":"⌛","pair_num":""}""")
        }

        return try {
            val root = JSONObject(cachedJson)
            val pairs = root.getJSONArray("pairs")

            if (pairs.length() == 0) {
                return JSONObject("""{"title":"ВЫХОДНОЙ","time":"—","subject":"Пар нет","countdown":"☕","emoji":"🌴","pair_num":""}""")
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
                val remMin = remainingSecs / 60
                val remSec = remainingSecs % 60
                val countdown = String.format("%02d:%02d", remMin, remSec)

                result.put("title", "ИДЁТ УРОК")
                result.put("time", currentPair.getString("start") + " – " + currentPair.getString("end"))
                result.put("subject", currentPair.getString("subject"))
                result.put("countdown", countdown)
                result.put("emoji", "📖")
                result.put("pair_num", "пара " + (currentIndex + 1) + " из " + pairs.length())
            } else if (state == "NEXT" && nextPair != null) {
                val startMins = timeToMinutes(nextPair.getString("start"))
                val untilSecs = startMins * 60 - totalSecs
                val untilMin = untilSecs / 60
                val untilSec = untilSecs % 60
                val countdown = String.format("%02d:%02d", untilMin, untilSec)

                result.put("title", "СЛЕДУЮЩИЙ УРОК")
                result.put("time", nextPair.getString("start") + " – " + nextPair.getString("end"))
                result.put("subject", nextPair.getString("subject"))
                result.put("countdown", countdown)
                result.put("emoji", "⏰")
                result.put("pair_num", "пара " + (currentIndex + 1) + " из " + pairs.length())
            } else {
                result.put("title", "ДЕНЬ ОКОНЧЕН")
                result.put("time", "—")
                result.put("subject", "Свободен")
                result.put("countdown", "🌙")
                result.put("emoji", "✨")
                result.put("pair_num", "")
            }

            result
        } catch (e: Exception) {
            JSONObject("""{"title":"ОШИБКА","time":"--:--","subject":"Данные биты","countdown":"⚠️","emoji":"❌","pair_num":""}""")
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
    val nextSecond = System.currentTimeMillis() + 1000
    alarmManager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, nextSecond, pendingIntent)
}
