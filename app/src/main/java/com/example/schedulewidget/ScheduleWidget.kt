package com.example.schedulewidget

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.Color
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
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Calendar
import java.util.concurrent.TimeUnit

private const val JSON_URL = "https://cdn.jsdelivr.net/gh/trionirooo/schedule1@main/schedule.json"

class ScheduleWidget : GlanceAppWidget() {
    override suspend fun provideGlance(context: Context, id: GlanceId) {
        val data = getRealTimeData(context)
        
        provideContent {
            Box(
                modifier = GlanceModifier
                    .fillMaxSize()
                    .background(ColorProvider(Color.parseColor("#C08538")))
                    .padding(16.dp)
            ) {
                Column(
                    modifier = GlanceModifier.fillMaxSize(),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = data.optString("title", "НЕТ ДАННЫХ"),
                        style = TextStyle(
                            fontSize = 11.sp,
                            color = ColorProvider(Color.parseColor("#CCFFFFFF"))
                        )
                    )
                    Text(
                        text = data.optString("time", "--:--"),
                        style = TextStyle(
                            fontSize = 22.sp,
                            fontWeight = FontWeight.Bold,
                            color = ColorProvider(Color.WHITE)
                        )
                    )
                    Text(
                        text = data.optString("subject", "Загрузка..."),
                        style = TextStyle(
                            fontSize = 14.sp,
                            fontWeight = FontWeight.Medium,
                            color = ColorProvider(Color.WHITE)
                        )
                    )
                    Text(
                        text = data.optString("hint", ""),
                        style = TextStyle(
                            fontSize = 11.sp,
                            color = ColorProvider(Color.WHITE)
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
            return JSONObject("""{"title":"НЕТ ДАННЫХ","time":"--:--","subject":"Проверьте интернет","hint":"Требуется загрузка"}""")
        }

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
            result.put("time", "${currentPair.getString("start")} – ${currentPair.getString("end")}")
            result.put("subject", currentPair.getString("subject"))
            val endMins = timeToMinutes(currentPair.getString("end"))
            result.put("hint", "осталось ${endMins - currentMins} мин")
        } 
        else if (state == "NEXT" && nextPair != null) {
            result.put("title", "СЛЕДУЮЩИЙ УРОК")
            result.put("time", "${nextPair.getString("start")} – ${nextPair.getString("end")}")
            result.put("subject", nextPair.getString("subject"))
            val startMins = timeToMinutes(nextPair.getString("start"))
            result.put("hint", "через ${startMins - currentMins} мин")
        } 
        else {
            result.put("title", "ПАРЫ ОКОНЧЕНЫ")
            result.put("time", "--:--")
            result.put("subject", "Отдых")
            result.put("hint", "На сегодня всё")
        }
        
        return result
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
        startPeriodicNetworkWork(context)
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

fun scheduleNextTick(context: Context) {
    val alarmManager = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
    val intent = Intent(context, TickReceiver::class.java).apply {
        action = "com.example.schedulewidget.ACTION_TICK"
    }
    val pendingIntent = PendingIntent.getBroadcast(
        context, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )
    
    val now = System.currentTimeMillis()
    val nextMinute = (now / 60000 + 1) * 60000
    
    alarmManager.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, nextMinute, pendingIntent)
}

class ScheduleNetworkWorker(appContext: Context, workerParams: WorkerParameters) : 
    CoroutineWorker(appContext, workerParams) {

    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        try {
            val url = URL(JSON_URL)
            val connection = url.openConnection() as HttpURLConnection
            connection.connectTimeout = 5000
            connection.readTimeout = 5000
            
            if (connection.responseCode == HttpURLConnection.HTTP_OK) {
                val response = connection.inputStream.bufferedReader().use { it.readText() }
                val prefs = applicationContext.getSharedPreferences("schedule_prefs", Context.MODE_PRIVATE)
                prefs.edit().putString("schedule_data", response).apply()
                
                ScheduleWidget().updateAll(applicationContext)
                return@withContext Result.success()
            }
        } catch (e: Exception) {
            e.printStackTrace()
        }
        Result.retry()
    }
}

fun startPeriodicNetworkWork(context: Context) {
    val workRequest = PeriodicWorkRequestBuilder<ScheduleNetworkWorker>(2, TimeUnit.HOURS)
        .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
        .build()
    WorkManager.getInstance(context).enqueueUniquePeriodicWork(
        "ScheduleNetworkUpdate",
        ExistingPeriodicWorkPolicy.UPDATE,
        workRequest
    )
}
