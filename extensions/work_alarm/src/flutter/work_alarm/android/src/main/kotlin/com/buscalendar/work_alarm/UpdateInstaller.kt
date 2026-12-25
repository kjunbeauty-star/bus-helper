package com.buscalendar.work_alarm

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import java.io.File

/** 다른 부품의 FileProvider와 매니페스트에서 겹치지 않도록 따로 둔다. */
class UpdateFileProvider : FileProvider()

/** 앱이 직접 받은 새 버전 APK의 설치 화면을 연다. 설치 여부는 사용자가 안드로이드 화면에서 정한다. */
internal class UpdateInstaller(private val context: Context) {
    fun directory(): File = File(context.cacheDir, "updates").apply { mkdirs() }

    fun install(name: String) {
        val file = File(directory(), name)
        require(file.canonicalFile.parentFile == directory().canonicalFile) { "invalid update file name" }
        val archive = context.packageManager.getPackageArchiveInfo(file.path, 0)
        // 서명은 안드로이드가 설치할 때 확인한다. 여기서는 다른 앱의 파일이 아닌지만 본다.
        check(archive?.packageName == context.packageName) { "update file is not this app" }
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.work_alarm.update", file)
        context.startActivity(
            Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }
}
