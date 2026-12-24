package app.simpleedit.media

import android.app.Activity
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.MediaStore
import androidx.annotation.RequiresApi
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException

/** Saves exports where the gallery shows them. */
class Gallery(private val context: Context, private val activity: () -> Activity?) {
  private val resolver = context.contentResolver
  private val answer = CompletableDeferred<Boolean>()

  /** The user's answer to moving the original to the trash. */
  fun answered(yes: Boolean) {
    answer.complete(yes)
  }

  suspend fun save(path: String, name: String, replaceAs: String?, source: Uri): Map<String, Any?> =
    withContext(Dispatchers.IO) {
      val original = original(context, source)
      val values = ContentValues().apply {
        put(MediaStore.Video.Media.DISPLAY_NAME, "$name.mp4")
        put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
        put(MediaStore.Video.Media.RELATIVE_PATH, original?.let(::folder) ?: "${Environment.DIRECTORY_MOVIES}/SimpleEdit")
        put(MediaStore.Video.Media.IS_PENDING, 1) // hidden until it is complete
      }
      val collection = MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
      val target = resolver.insert(collection, values) ?: throw MediaException("The gallery did not accept the video.")
      val file = File(path)
      var replaced = false
      try {
        val output = resolver.openOutputStream(target) ?: throw IOException("The new video could not be written.")
        output.use { out -> file.inputStream().use { it.copyTo(out, 1 shl 20) } }
        // Only now, so that a failed export never costs the original.
        if (replaceAs != null && original != null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
          replaced = trash(original)
        }
        val finished = ContentValues().apply {
          if (replaced) put(MediaStore.Video.Media.DISPLAY_NAME, "$replaceAs.mp4")
          put(MediaStore.Video.Media.IS_PENDING, 0)
        }
        resolver.update(target, finished, null, null)
      } catch (problem: Exception) {
        // With the original in the trash, the new video is worth keeping whatever went wrong after that.
        if (!replaced) resolver.delete(target, null, null)
        throw MediaException("Couldn't save the video: ${problem.message}", problem)
      }
      file.delete()
      mapOf("uri" to target.toString(), "name" to (nameOf(target) ?: "$name.mp4"), "folder" to folder(target), "replaced" to replaced)
    }

  @RequiresApi(Build.VERSION_CODES.R)
  private suspend fun trash(original: Uri): Boolean {
    val asking = activity() ?: return false
    try {
      val request = MediaStore.createTrashRequest(resolver, listOf(original), true)
      withContext(Dispatchers.Main) {
        asking.startIntentSenderForResult(request.intentSender, TRASH_REQUEST, null, 0, 0, 0)
      }
    } catch (problem: Exception) {
      return false // then the new video is saved next to it
    }
    return answer.await()
  }

  private fun column(uri: Uri, name: String): String? = try {
    resolver.query(uri, arrayOf(name), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
  } catch (problem: RuntimeException) {
    null
  }

  private fun nameOf(uri: Uri) = column(uri, MediaStore.Video.Media.DISPLAY_NAME)

  /** Videos can only be saved in these folders. */
  private fun folder(uri: Uri) = column(uri, MediaStore.Video.Media.RELATIVE_PATH)?.trimEnd('/')?.takeIf {
    it.substringBefore('/') in listOf(Environment.DIRECTORY_DCIM, Environment.DIRECTORY_MOVIES, Environment.DIRECTORY_PICTURES)
  }

  companion object {
    const val TRASH_REQUEST = 7341

    /** The video's own place in the gallery, or null when it can't be moved to the trash. */
    fun original(context: Context, uri: Uri): Uri? {
      if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return null
      return try {
        val found = if (DocumentsContract.isDocumentUri(context, uri)) MediaStore.getMediaUri(context, uri) else uri
        found?.takeIf { it.authority == MediaStore.AUTHORITY && ContentUris.parseId(it) > 0 && "picker" !in it.pathSegments }
      } catch (problem: Exception) {
        null // from the cloud or another app
      }
    }
  }
}
