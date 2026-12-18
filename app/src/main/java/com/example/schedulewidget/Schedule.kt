package com.example.schedulewidget

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.time.*
import java.time.format.DateTimeFormatter

internal val moscow = ZoneId.of("Europe/Moscow")
private val clock = DateTimeFormatter.ofPattern("H:mm")
private val urls = listOf(
    "https://trionirooo.github.io/schedule1/schedule.json",
    "https://cdn.jsdelivr.net/gh/trionirooo/schedule1@main/schedule.json"
)

internal data class Lesson(val start: LocalTime, val end: LocalTime, val name: String, val room: String)
internal data class Schedule(val date: LocalDate, val lessons: List<Lesson>, val updated: Instant?)

private fun parse(json: String, fallback: LocalDate): Schedule {
    val root = JSONObject(json)
    require(root.optString("group", "11-11") == "11-11")
    val date = LocalDate.parse(root.optString("date", fallback.toString()))
    val updated = if (root.isNull("updated_at")) null else {
        val timestamp = root.getString("updated_at")
        runCatching { OffsetDateTime.parse(timestamp).toInstant() }.getOrElse {
            LocalDateTime.parse(timestamp).atZone(moscow).toInstant()
        }
    }
    val pairs = root.getJSONArray("pairs")
    val lessons = (0 until pairs.length()).mapNotNull { index ->
        val p = pairs.getJSONObject(index)
        if (p.optInt("num", -1) == 0) return@mapNotNull null
        val subject = p.getString("subject").trim()
        if (subject.equals("Окно", ignoreCase = true)) return@mapNotNull null
        val room = if (p.isNull("room")) "" else p.getString("room").trim()
        val start = LocalTime.parse(p.getString("start"), clock)
        val end = LocalTime.parse(p.getString("end"), clock)
        require(start < end && subject.isNotBlank())
        Lesson(start, end, subject.removeSuffix("($room)").trim(), room)
    }.sortedBy { it.start }
    return Schedule(date, lessons, updated)
}

private fun Context.cache() = getSharedPreferences("schedule_prefs", Context.MODE_PRIVATE)

internal fun Context.cached(): Schedule? = runCatching {
    val prefs = cache()
    val raw = prefs.getString("schedule_data", null) ?: return null
    // Anchor legacy data once, so an offline copy doesn't roll forward every midnight.
    val date = prefs.getString("legacy_day", null) ?: LocalDate.now(moscow).toString().also {
        prefs.edit().putString("legacy_day", it).apply()
    }
    parse(raw, LocalDate.parse(date))
}.getOrNull()

internal fun Context.download() {
    val previous = cached()
    for (url in urls) {
        var fallback = previous?.date ?: LocalDate.now(moscow)
        val raw = runCatching {
            val connection = URL("$url?t=${System.currentTimeMillis()/300000}").openConnection() as HttpURLConnection
            try {
                connection.connectTimeout = 5000
                connection.readTimeout = 5000
                connection.useCaches = false
                require(connection.responseCode == 200)
                if (connection.lastModified > 0L) {
                    fallback = Instant.ofEpochMilli(connection.lastModified).atZone(moscow).toLocalDate()
                }
                connection.inputStream.bufferedReader().use { it.readText() }
            } finally {
                connection.disconnect()
            }
        }.getOrNull() ?: continue
        val data = runCatching { parse(raw, fallback) }.getOrNull() ?: continue
        if (data.date < LocalDate.now(moscow)) continue
        if (previous?.updated != null && (data.updated == null || data.updated < previous.updated)) continue
        cache().edit().putString("schedule_data", raw).putString("legacy_day", data.date.toString()).apply()
        return
    }
}
