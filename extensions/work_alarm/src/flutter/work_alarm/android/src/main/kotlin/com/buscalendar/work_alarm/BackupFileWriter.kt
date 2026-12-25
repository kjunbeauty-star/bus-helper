package com.buscalendar.work_alarm

import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.annotation.RequiresApi

/** 다운로드 폴더에 백업을 저장한다. 이 폴더의 파일은 앱을 지워도 남고 권한이 필요 없다. */
@RequiresApi(Build.VERSION_CODES.Q)
internal class BackupFileWriter(private val context: Context) {
    private val downloads: Uri = MediaStore.Downloads.EXTERNAL_CONTENT_URI

    /** 새 파일을 끝까지 쓴 뒤에만 오래된 것을 지운다. 남은 개수를 돌려준다. */
    fun save(name: String, content: String, keep: Int): Int {
        require(keep > 0) { "keep must be positive" }
        val resolver = context.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, name)
            put(MediaStore.MediaColumns.MIME_TYPE, "application/json")
            put(MediaStore.MediaColumns.RELATIVE_PATH, FOLDER)
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }
        val uri = resolver.insert(downloads, values) ?: error("backup file was not created")
        try {
            (resolver.openOutputStream(uri) ?: error("backup file cannot be opened")).use {
                it.write(content.toByteArray(Charsets.UTF_8))
            }
            val done = ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }
            check(resolver.update(uri, done, null, null) == 1) { "backup file was not finished" }
        } catch (error: Exception) {
            resolver.delete(uri, null, null)
            throw error
        }
        val files = ownBackups()
        files.drop(keep).forEach { id ->
            // 지우기에 실패해도 새 백업은 이미 저장됐으므로 넘어간다.
            runCatching { resolver.delete(ContentUris.withAppendedId(downloads, id), null, null) }
        }
        return minOf(files.size, keep)
    }

    /** 휴지통으로 옮긴 파일은 조회되지 않으므로 지운 것으로 친다. */
    fun count(): Int = ownBackups().size

    /** 이 앱이 자동으로 만든 백업만, 최근 것부터. 사용자가 직접 저장한 파일은 이름이 달라 빠진다. */
    private fun ownBackups(): List<Long> {
        val ids = mutableListOf<Long>()
        context.contentResolver.query(
            downloads,
            arrayOf(MediaStore.MediaColumns._ID),
            "${MediaStore.MediaColumns.OWNER_PACKAGE_NAME} = ? AND ${MediaStore.MediaColumns.DISPLAY_NAME} LIKE ?",
            arrayOf(context.packageName, "$PREFIX%"),
            "${MediaStore.MediaColumns._ID} DESC",
        )?.use { cursor -> while (cursor.moveToNext()) ids.add(cursor.getLong(0)) }
        return ids
    }

    private companion object {
        const val PREFIX = "버스캘린더_자동백업_"
        val FOLDER = "${Environment.DIRECTORY_DOWNLOADS}/버스캘린더"
    }
}
