package app.simpleedit.media

import android.content.Context
import android.os.Handler
import android.os.Looper
import androidx.annotation.OptIn
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.util.UnstableApi
import androidx.media3.container.Mp4LocationData
import androidx.media3.container.Mp4TimestampData
import androidx.media3.transformer.Composition
import androidx.media3.transformer.DefaultEncoderFactory
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.EditedMediaItemSequence
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.InAppMp4Muxer
import androidx.media3.transformer.ProgressHolder
import androidx.media3.transformer.Transformer
import androidx.media3.transformer.VideoEncoderSettings
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.text.ParseException
import java.text.SimpleDateFormat
import java.util.Locale
import java.util.TimeZone

private const val PROGRESS_EVERY = 200L // ms
private const val MOST_BITS = 100_000_000.0

/** Plays the kept ranges one after another into a new MP4, with the video encoder of the phone. */
@OptIn(UnstableApi::class)
class Exporter(private val context: Context, private val source: Source, private val progress: (Double) -> Unit) {
  private val done = CompletableDeferred<Boolean>()
  private val handler = Handler(Looper.getMainLooper())
  private var transformer: Transformer? = null
  @Volatile private var canceled = false

  suspend fun run(ranges: List<Pair<Long, Long>>, keepDetails: Boolean): File? {
    val file = File(context.cacheDir, "export.mp4")
    file.delete()
    var finished = false
    try {
      withContext(Dispatchers.Main) { if (!canceled) start(ranges, keepDetails, file) }
      finished = done.await()
    } finally {
      if (!finished) file.delete()
    }
    return if (finished) file else null
  }

  suspend fun cancel() = withContext(Dispatchers.Main) {
    canceled = true
    handler.removeCallbacksAndMessages(null)
    transformer?.cancel()
    done.complete(false)
    Unit
  }

  private fun start(ranges: List<Pair<Long, Long>>, keepDetails: Boolean, file: File) {
    val parts = ranges.map { (start, end) ->
      val clipping = MediaItem.ClippingConfiguration.Builder()
        .setStartPositionMs(start)
        .setEndPositionMs(end)
        .build()
      EditedMediaItem.Builder(MediaItem.Builder().setUri(source.uri).setClippingConfiguration(clipping).build()).build()
    }
    val sequence =
      if (source.audioTracks > 0) EditedMediaItemSequence.withAudioAndVideoFrom(parts)
      else EditedMediaItemSequence.withVideoFrom(parts)
    val composition = Composition.Builder(sequence)
      // H.264 has no HDR, and without this the colors would come out pale.
      .setHdrMode(Composition.HDR_MODE_TONE_MAP_HDR_TO_SDR_USING_OPEN_GL)
      .build()

    val encoders = DefaultEncoderFactory.Builder(context)
      .setRequestedVideoEncoderSettings(VideoEncoderSettings.Builder().setBitrate(bitrate()).build())
      .build()
    val recorded = if (keepDetails) recordedAt() else null
    val now = System.currentTimeMillis()
    val muxers = InAppMp4Muxer.Factory { entries ->
      entries.removeAll { it is Mp4TimestampData || (it is Mp4LocationData && !keepDetails) }
      val date = Mp4TimestampData.unixTimeToMp4TimeSeconds(recorded ?: now)
      entries.add(Mp4TimestampData(date, date))
    }
    val exporting = Transformer.Builder(context)
      .setVideoMimeType(MimeTypes.VIDEO_H264)
      .setAudioMimeType(MimeTypes.AUDIO_AAC)
      .setEncoderFactory(encoders)
      .setMuxerFactory(muxers)
      .addListener(object : Transformer.Listener {
        override fun onCompleted(composition: Composition, exportResult: ExportResult) {
          handler.removeCallbacksAndMessages(null)
          done.complete(true)
        }

        override fun onError(composition: Composition, exportResult: ExportResult, exportException: ExportException) {
          handler.removeCallbacksAndMessages(null)
          val reason = listOfNotNull(exportException.errorCodeName, exportException.cause?.message).joinToString(": ")
          done.completeExceptionally(MediaException(reason, exportException))
        }
      })
      .build()
    transformer = exporting
    exporting.start(composition, file.path)
    reportProgress(exporting)
  }

  private fun reportProgress(exporting: Transformer) {
    val holder = ProgressHolder()
    if (exporting.getProgress(holder) == Transformer.PROGRESS_STATE_AVAILABLE) {
      progress(holder.progress / 100.0)
    }
    handler.postDelayed({ reportProgress(exporting) }, PROGRESS_EVERY)
  }

  /** At least as much as the original has, because the video gets encoded a second time. */
  private fun bitrate(): Int {
    val usual = source.width.toDouble() * source.height * source.frameRate.coerceIn(15f, 60f) * 0.14
    // H.264 needs more than the newer formats for the same quality.
    val original = source.bitrate * if (source.videoMime == MimeTypes.VIDEO_H264) 1.2 else 1.7
    return maxOf(usual, original).coerceAtMost(MOST_BITS).toInt()
  }

  private fun recordedAt(): Long? {
    val date = source.date() ?: return null
    for (pattern in listOf("yyyyMMdd'T'HHmmss.SSS'Z'", "yyyyMMdd'T'HHmmss'Z'", "yyyy-MM-dd'T'HH:mm:ss'Z'")) {
      try {
        val format = SimpleDateFormat(pattern, Locale.US).apply { timeZone = TimeZone.getTimeZone("UTC") }
        // Videos without a date claim to be from 1904.
        return format.parse(date)?.time?.takeIf { it > 0 }
      } catch (problem: ParseException) {
        continue
      }
    }
    return null
  }
}
