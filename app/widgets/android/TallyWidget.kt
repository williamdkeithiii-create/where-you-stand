// Where You Stand — home-screen Tally widget (Android).
// Shows the newest House and Senate roll call from data/tally.json on the live site.
// Copy into android/app/src/main/java/com/currenthue/whereyoustand/ (see app/README.md).
package com.currenthue.whereyoustand

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.RemoteViews
import org.json.JSONObject
import java.net.URL
import kotlin.concurrent.thread

class TallyWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        thread {
            val lines = try {
                val json = JSONObject(URL(TALLY_URL).readText())
                val rolls = json.getJSONArray("rolls")
                (0 until rolls.length()).joinToString("\n\n") { i ->
                    val r = rolls.getJSONObject(i)
                    val ch = if (r.optString("ch") == "S") "SENATE" else "HOUSE"
                    "$ch · ${r.optString("bill", "Latest vote")}\n${r.optString("res")}\nYes ${r.optInt("y")} · No ${r.optInt("n")}"
                }
            } catch (e: Exception) { "Open Where You Stand to see the newest votes." }
            for (id in ids) {
                val views = RemoteViews(context.packageName, R.layout.tally_widget)
                views.setTextViewText(R.id.tally_text, lines)
                val open = PendingIntent.getActivity(context, 0,
                    Intent(Intent.ACTION_VIEW, Uri.parse(OPEN_URL)), PendingIntent.FLAG_IMMUTABLE)
                views.setOnClickPendingIntent(R.id.tally_root, open)
                manager.updateAppWidget(id, views)
            }
        }
    }
    companion object {
        const val TALLY_URL = "https://williamdkeithiii-create.github.io/where-you-stand/data/tally.json"
        const val OPEN_URL = "https://williamdkeithiii-create.github.io/where-you-stand/#congress"
    }
}
