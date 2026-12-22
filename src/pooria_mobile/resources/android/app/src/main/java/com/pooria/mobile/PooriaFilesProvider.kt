package com.pooria.mobile

import android.content.ContentProvider
import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.webkit.MimeTypeMap
import java.io.File
import java.io.FileNotFoundException

/**
 * Minimal read/write file provider used to hand the system camera app a
 * content:// Uri for EXTRA_OUTPUT (file:// Uris are rejected by other apps
 * on modern Android). Only app-private files/cache files are served, and
 * path traversal is rejected by canonical-path checks.
 * Authorities: "<applicationId>.pooria.files" (declared in the manifest).
 */
class PooriaFilesProvider : ContentProvider() {
    override fun onCreate(): Boolean = true

    private fun ctx(): Context =
        context ?: throw IllegalStateException("PooriaFilesProvider is not attached")

    private fun allowedRoots(context: Context): List<File> {
        return listOfNotNull(
            context.filesDir?.canonicalFile,
            context.cacheDir?.canonicalFile
        )
    }

    private fun resolve(uri: Uri): File {
        val relative = uri.path?.removePrefix("/") ?: throw FileNotFoundException("empty path")
        // The first path segment names the root kind (files|cache); the rest
        // is the file path inside it. Rebuild against the matching root.
        val segments = relative.split("/")
        if (segments.isEmpty()) throw FileNotFoundException("empty path")
        val root = when (segments.first()) {
            "files" -> ctx().filesDir.canonicalFile
            "cache" -> ctx().cacheDir.canonicalFile
            else -> throw FileNotFoundException("unsupported root: ${segments.first()}")
        }
        var file = root
        for (segment in segments.drop(1)) {
            if (segment.isEmpty() || segment == "." || segment == "..") {
                throw FileNotFoundException("illegal path segment")
            }
            file = File(file, segment)
        }
        val canonical = file.canonicalFile
        if (!canonical.path.startsWith(root.path + File.separator) &&
            canonical.path != root.path
        ) {
            throw FileNotFoundException("path escapes app storage")
        }
        return canonical
    }

    companion object {
        fun uriFor(context: Context, file: File): Uri {
            val root: File
            val kind: String
            val filesCanonical = context.filesDir.canonicalFile
            val cacheCanonical = context.cacheDir.canonicalFile
            val canonical = file.canonicalFile
            when {
                canonical.path.startsWith(filesCanonical.path + File.separator) -> {
                    root = filesCanonical; kind = "files"
                }
                canonical.path.startsWith(cacheCanonical.path + File.separator) -> {
                    root = cacheCanonical; kind = "cache"
                }
                else -> throw IllegalArgumentException("file is outside app storage: $file")
            }
            val relative = canonical.path.removePrefix(root.path + File.separator)
            return Uri.Builder()
                .scheme("content")
                .authority("${context.packageName}.pooria.files")
                .path(kind + "/" + relative.replace(File.separator, "/"))
                .build()
        }
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor? {
        val file = resolve(uri)
        val parsedMode = when (mode) {
            "r" -> ParcelFileDescriptor.MODE_READ_ONLY
            "w" -> ParcelFileDescriptor.MODE_WRITE_ONLY or
                ParcelFileDescriptor.MODE_CREATE or ParcelFileDescriptor.MODE_TRUNCATE
            "wt" -> ParcelFileDescriptor.MODE_WRITE_ONLY or
                ParcelFileDescriptor.MODE_CREATE or ParcelFileDescriptor.MODE_TRUNCATE
            "wa" -> ParcelFileDescriptor.MODE_WRITE_ONLY or
                ParcelFileDescriptor.MODE_CREATE or ParcelFileDescriptor.MODE_APPEND
            "rw" -> ParcelFileDescriptor.MODE_READ_WRITE or ParcelFileDescriptor.MODE_CREATE
            else -> throw IllegalArgumentException("unsupported mode: $mode")
        }
        file.parentFile?.mkdirs()
        return ParcelFileDescriptor.open(file, parsedMode)
    }

    override fun getType(uri: Uri): String? {
        val extension = uri.lastPathSegment?.substringAfterLast('.', "") ?: ""
        return MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension.lowercase())
            ?: "application/octet-stream"
    }

    override fun query(
        uri: Uri, projection: Array<out String>?, selection: String?,
        selectionArgs: Array<out String>?, sortOrder: String?
    ): Cursor? = null

    override fun insert(uri: Uri, values: ContentValues?): Uri? = null

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = 0

    override fun update(
        uri: Uri, values: ContentValues?, selection: String?,
        selectionArgs: Array<out String>?
    ): Int = 0
}
