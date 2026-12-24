package app.simpleedit.media

import android.content.Context
import android.graphics.Bitmap
import android.media.AudioFormat
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Base64
import java.io.File
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.roundToInt
import kotlin.math.sqrt

private const val STEP_US = 10_000L // of sound that shares one level
private const val PIECE = 1000 // levels to send at once
private const val WAIT_US = 10_000L

/** The video that is being edited. */
class Source(private val context: Context, val uri: Uri) {
  private val retriever = MediaMetadataRetriever()
  private val pictures = File(context.cacheDir, "frames")
  @Volatile private var closed = false

  val width: Int
  val height: Int
  val duration: Long
  val bitrate: Int
  val frameRate: Float
  val videoMime: String
  val audioTracks: Int

  init {
    try {
      retriever.setDataSource(context, uri)
    } catch (problem: RuntimeException) {
      throw MediaException("This video can't be opened.", problem)
    }
    duration = number(MediaMetadataRetriever.METADATA_KEY_DURATION).toLong()
    bitrate = number(MediaMetadataRetriever.METADATA_KEY_BITRATE)
    val turned = number(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION) % 180 != 0
    val storedWidth = number(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH)
    val storedHeight = number(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT)
    width = if (turned) storedHeight else storedWidth
    height = if (turned) storedWidth else storedHeight
    if (duration <= 0 || width <= 0 || height <= 0) {
      throw MediaException("There is no video in this file.")
    }

    var rate = 0f
    var mime = ""
    var sounds = 0
    withExtractor { extractor ->
      for (i in 0 until extractor.trackCount) {
        val format = extractor.getTrackFormat(i)
        val type = format.getString(MediaFormat.KEY_MIME) ?: continue
        if (type.startsWith("audio/")) sounds++
        if (type.startsWith("video/") && mime.isEmpty()) {
          mime = type
          if (format.containsKey(MediaFormat.KEY_FRAME_RATE)) rate = format.getInteger(MediaFormat.KEY_FRAME_RATE).toFloat()
        }
      }
    }
    frameRate = if (rate > 0) rate else 30f
    videoMime = mime
    audioTracks = sounds

    pictures.deleteRecursively()
    pictures.mkdirs()
  }

  private fun number(key: Int) = retriever.extractMetadata(key)?.toIntOrNull() ?: 0

  /** When it was recorded, like 20201231T101500.000Z. */
  fun date(): String? = synchronized(retriever) {
    if (closed) null else retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DATE)
  }

  fun info(): Map<String, Any?> = mapOf(
    "name" to name(),
    "duration" to duration.toDouble(),
    "width" to width,
    "height" to height,
    "frameRate" to frameRate.toDouble(),
    "audioTracks" to audioTracks
  )

  private fun name(): String {
    val found = try {
      context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
        if (it.moveToFirst()) it.getString(0) else null
      }
    } catch (problem: RuntimeException) {
      null
    }
    return found ?: uri.lastPathSegment?.substringAfterLast('/') ?: "video.mp4"
  }

  fun frame(time: Long, pictureHeight: Int): Uri? = synchronized(retriever) {
    if (closed) return null
    val pictureWidth = max(1, (pictureHeight.toDouble() * width / height).roundToInt())
    val picture = try {
      retriever.getScaledFrameAtTime(time * 1000, MediaMetadataRetriever.OPTION_CLOSEST, pictureWidth, pictureHeight)
        // Some files have no frame at the very end.
        ?: retriever.getScaledFrameAtTime(time * 1000, MediaMetadataRetriever.OPTION_CLOSEST_SYNC, pictureWidth, pictureHeight)
    } catch (problem: RuntimeException) {
      null
    } ?: return null
    val file = File(pictures, "$time-$pictureHeight-${System.nanoTime()}.jpg")
    file.outputStream().use { picture.compress(Bitmap.CompressFormat.JPEG, 80, it) }
    picture.recycle()
    Uri.fromFile(file)
  }

  /** Decodes the first audio track. Where the sound starts late or has gaps, the levels stay 0. */
  fun readWaveform(send: (String) -> Unit) {
    try {
      withExtractor { extractor ->
        val track = (0 until extractor.trackCount).firstOrNull {
          extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true
        } ?: return@withExtractor
        extractor.selectTrack(track)
        val format = extractor.getTrackFormat(track)
        val codec = MediaCodec.createDecoderByType(format.getString(MediaFormat.KEY_MIME)!!)
        try {
          codec.configure(format, null, null, 0)
          codec.start()
          decode(extractor, codec, format, send)
        } finally {
          codec.release()
        }
      }
    } catch (problem: Exception) {
      // Without a decoder for this sound there is just no waveform.
    }
  }

  private fun decode(extractor: MediaExtractor, codec: MediaCodec, input: MediaFormat, send: (String) -> Unit) {
    var channels = input.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
    var rate = input.getInteger(MediaFormat.KEY_SAMPLE_RATE)
    var float = false
    var inputEnded = false
    val info = MediaCodec.BufferInfo()
    val peaks = FloatArray(PIECE)
    var first = 0L // the level at the start of peaks

    fun flush(count: Int) {
      if (count > 0) {
        // The root makes quiet speech visible too.
        val levels = ByteArray(count) { (sqrt(peaks[it].coerceIn(0f, 1f)) * 255).roundToInt().toByte() }
        send(Base64.encodeToString(levels, Base64.NO_WRAP))
      }
      peaks.fill(0f)
      first += count
    }

    var last = 0L
    while (!closed) {
      if (!inputEnded) {
        val index = codec.dequeueInputBuffer(0)
        if (index >= 0) {
          val size = extractor.readSampleData(codec.getInputBuffer(index)!!, 0)
          if (size < 0) {
            codec.queueInputBuffer(index, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
            inputEnded = true
          } else {
            codec.queueInputBuffer(index, 0, size, extractor.sampleTime, 0)
            extractor.advance()
          }
        }
      }
      val index = codec.dequeueOutputBuffer(info, WAIT_US)
      if (index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
        val output = codec.outputFormat
        channels = output.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
        rate = output.getInteger(MediaFormat.KEY_SAMPLE_RATE)
        float = output.containsKey(MediaFormat.KEY_PCM_ENCODING) &&
          output.getInteger(MediaFormat.KEY_PCM_ENCODING) == AudioFormat.ENCODING_PCM_FLOAT
      }
      if (index < 0) continue
      val data = codec.getOutputBuffer(index)
      if (data != null && info.size > 0) {
        data.position(info.offset)
        data.limit(info.offset + info.size)
        data.order(ByteOrder.nativeOrder())
        val shorts = if (float) null else data.asShortBuffer()
        val floats = if (float) data.asFloatBuffer() else null
        val moments = (shorts?.remaining() ?: floats!!.remaining()) / channels
        val skip = max(1, rate / 12_000) // enough to see how loud it is
        for (moment in 0 until moments step skip) {
          val time = info.presentationTimeUs + moment * 1_000_000L / rate
          val level = time / STEP_US
          if (level < first) continue
          while (level >= first + PIECE) flush(PIECE)
          var peak = 0f
          for (channel in 0 until channels) {
            val at = moment * channels + channel
            peak = max(peak, if (shorts != null) abs(shorts.get(at) / 32768f) else abs(floats!!.get(at)))
          }
          val place = (level - first).toInt()
          if (peak > peaks[place]) peaks[place] = peak
          last = max(last, level)
        }
      }
      codec.releaseOutputBuffer(index, false)
      if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) {
        flush((last - first + 1).toInt().coerceIn(0, PIECE))
        return
      }
    }
  }

  private fun withExtractor(use: (MediaExtractor) -> Unit) {
    val extractor = MediaExtractor()
    try {
      extractor.setDataSource(context, uri, null)
      use(extractor)
    } finally {
      extractor.release()
    }
  }

  fun close() {
    synchronized(retriever) {
      if (!closed) {
        closed = true
        retriever.release()
      }
    }
  }
}
