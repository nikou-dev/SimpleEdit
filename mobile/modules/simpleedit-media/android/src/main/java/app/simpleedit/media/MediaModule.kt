package app.simpleedit.media

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import expo.modules.kotlin.exception.CodedException
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.functions.Coroutine
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class MediaException(message: String, cause: Throwable? = null) : CodedException(message, cause)

/** What React Native can't do itself: read frames and sound from a video, export it and save it to the gallery. */
class MediaModule : Module() {
  private val context: Context
    get() = appContext.reactContext ?: throw Exceptions.ReactContextLost()
  private var source: Source? = null
  private var exporter: Exporter? = null
  private var gallery: Gallery? = null
  private var firstIntentTaken = false

  private fun opened() = source ?: throw MediaException("No video is open.")

  override fun definition() = ModuleDefinition {
    Name("SimpleEditMedia")

    Events("onOpened", "onWaveform", "onExportProgress")

    /** The video that another app started this one with, once. */
    Function("takeOpened") {
      val intent = appContext.currentActivity?.intent
      if (firstIntentTaken) {
        null
      } else {
        firstIntentTaken = true
        // From the list of recent apps the same intent comes again, but without the right to read the video.
        intent?.takeIf { it.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY == 0 }?.let(::videoIn)?.toString()
      }
    }

    OnNewIntent { intent ->
      videoIn(intent)?.let { sendEvent("onOpened", mapOf("uri" to it.toString())) }
    }

    AsyncFunction("open") Coroutine { uri: String ->
      withContext(Dispatchers.IO) {
        source?.close()
        source = null
        val next = Source(context, Uri.parse(uri))
        source = next
        next.info() + mapOf("canReplace" to (Gallery.original(context, next.uri) != null))
      }
    }

    AsyncFunction("close") Coroutine { ->
      withContext(Dispatchers.IO) {
        source?.close()
        source = null
      }
    }

    /** One frame as a picture file, or null when there is none at that time. */
    AsyncFunction("frame") Coroutine { time: Double, height: Int ->
      withContext(Dispatchers.IO) { source?.frame(time.toLong(), height)?.toString() }
    }

    /** Sends the loudness in pieces, as base64 with a byte for every 10 ms. */
    Function("readWaveform") {
      val from = opened()
      Thread {
        from.readWaveform { levels -> sendEvent("onWaveform", mapOf("uri" to from.uri.toString(), "levels" to levels)) }
      }.start()
    }

    /** Returns the finished file, or null when it was canceled. */
    AsyncFunction("export") Coroutine { ranges: List<List<Double>>, keepDetails: Boolean ->
      val job = Exporter(context, opened()) { sendEvent("onExportProgress", mapOf("progress" to it)) }
      exporter = job
      try {
        job.run(ranges.map { (start, end) -> start.toLong() to end.toLong() }, keepDetails)?.path
      } finally {
        exporter = null
      }
    }

    AsyncFunction("cancelExport") Coroutine { ->
      exporter?.cancel()
      Unit
    }

    /**
     * Moves an exported file to the gallery. With replaceAs, the original goes to the trash and the new
     * video gets this name; Android asks the user first, and after a no it is saved next to it as name.
     */
    AsyncFunction("save") Coroutine { path: String, name: String, replaceAs: String? ->
      val saver = Gallery(context) { appContext.currentActivity }
      gallery = saver
      try {
        saver.save(path, name, replaceAs, opened().uri)
      } finally {
        gallery = null
      }
    }

    OnActivityResult { _, (requestCode, resultCode, _) ->
      if (requestCode == Gallery.TRASH_REQUEST) {
        gallery?.answered(resultCode == Activity.RESULT_OK)
      }
    }

    Function("readSettings") {
      preferences().getString("settings", null)
    }

    Function("writeSettings") { settings: String ->
      preferences().edit().putString("settings", settings).apply()
    }

    OnDestroy {
      source?.close()
      source = null
    }
  }

  private fun preferences() = context.getSharedPreferences("SimpleEdit", Context.MODE_PRIVATE)

  private fun videoIn(intent: Intent): Uri? = when (intent.action) {
    Intent.ACTION_VIEW, Intent.ACTION_EDIT -> intent.data
    Intent.ACTION_SEND ->
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
      } else {
        @Suppress("DEPRECATION")
        intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM)
      }
    else -> null
  }
}
