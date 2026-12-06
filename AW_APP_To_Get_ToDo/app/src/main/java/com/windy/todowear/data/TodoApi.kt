package com.windy.todowear.data

import com.windy.todowear.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import java.net.ConnectException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL
import java.net.UnknownHostException

data class TodoNote(
    val title: String,
    val content: String,
    val updatedAt: String,
)

class ApiException(message: String) : IOException(message)

/**
 * 只读接口客户端。对应服务端的 GET /api/public/todo，
 * 该接口只返回标题为「待做」的那一条笔记，不需要登录。
 */
object TodoApi {

    val baseUrl: String
        get() = BuildConfig.API_BASE_URL

    suspend fun fetchTodo(baseUrl: String): TodoNote = withContext(Dispatchers.IO) {
        val trimmedBase = baseUrl.trim()
        if (trimmedBase.isBlank()) {
            throw ApiException("还没有配置服务器地址")
        }
        if (!trimmedBase.startsWith("http://") && !trimmedBase.startsWith("https://")) {
            throw ApiException("服务器地址需要以 http:// 或 https:// 开头")
        }

        val url = URL(trimmedBase.trimEnd('/') + "/api/public/todo")
        val connection = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 10_000
            readTimeout = 15_000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("Cache-Control", "no-cache")
        }

        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()

            if (code !in 200..299) {
                val serverMessage = runCatching {
                    JSONObject(body).optString("error")
                }.getOrNull()
                throw ApiException(
                    when (code) {
                        404 -> "找不到标题为「待做」的笔记"
                        else -> "服务器返回 $code" +
                            if (!serverMessage.isNullOrBlank()) "：$serverMessage" else ""
                    }
                )
            }

            val json = JSONObject(body)
            TodoNote(
                title = json.optString("title", "待做"),
                content = json.optString("content", ""),
                updatedAt = json.optString("updated_at", ""),
            )
        } catch (e: ApiException) {
            throw e
        } catch (e: Exception) {
            throw ApiException(friendlyMessage(e))
        } finally {
            connection.disconnect()
        }
    }

    private fun friendlyMessage(e: Exception): String = when (e) {
        is UnknownHostException -> "无法解析服务器地址，请检查地址是否正确"
        is SocketTimeoutException -> "连接超时，请检查网络和服务器状态"
        is ConnectException -> "无法连接服务器，请确认 Flask 服务已启动、端口可访问"
        else -> e.message ?: "网络请求失败"
    }
}
