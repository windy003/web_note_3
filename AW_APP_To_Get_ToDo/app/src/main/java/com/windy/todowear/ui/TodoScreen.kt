package com.windy.todowear.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.wear.compose.foundation.lazy.ScalingLazyColumn
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.material.Button
import androidx.wear.compose.material.CircularProgressIndicator
import androidx.wear.compose.material.MaterialTheme
import androidx.wear.compose.material.PositionIndicator
import androidx.wear.compose.material.Scaffold
import androidx.wear.compose.material.Text
import androidx.wear.compose.material.TimeText
import androidx.wear.compose.material.Vignette
import androidx.wear.compose.material.VignettePosition
import com.windy.todowear.BuildConfig
import com.windy.todowear.TodoUiState
import com.windy.todowear.data.TodoNote

@Composable
fun TodoScreen(state: TodoUiState, onRefresh: () -> Unit) {
    when (state) {
        is TodoUiState.Loading -> LoadingScreen()
        is TodoUiState.Error -> ErrorScreen(message = state.message, onRefresh = onRefresh)
        is TodoUiState.Success -> TodoContent(note = state.note, onRefresh = onRefresh)
    }
}

@Composable
private fun LoadingScreen() {
    Scaffold(timeText = { TimeText() }) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                CircularProgressIndicator()
                Spacer(Modifier.height(8.dp))
                Text(
                    text = "读取中…",
                    style = MaterialTheme.typography.caption1,
                    color = MaterialTheme.colors.onSurface.copy(alpha = 0.7f),
                )
            }
        }
    }
}

@Composable
private fun ErrorScreen(message: String, onRefresh: () -> Unit) {
    Scaffold(timeText = { TimeText() }) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 18.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(
                text = "加载失败",
                style = MaterialTheme.typography.title2,
                color = MaterialTheme.colors.error,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                text = message,
                style = MaterialTheme.typography.body2,
                textAlign = TextAlign.Center,
            )
            Spacer(Modifier.height(12.dp))
            Button(onClick = onRefresh) {
                Text("重试")
            }
            Spacer(Modifier.height(10.dp))
            Text(
                text = BuildConfig.API_BASE_URL,
                style = MaterialTheme.typography.caption2,
                color = MaterialTheme.colors.onSurface.copy(alpha = 0.45f),
                textAlign = TextAlign.Center,
            )
        }
    }
}

@Composable
private fun TodoContent(note: TodoNote, onRefresh: () -> Unit) {
    val listState = rememberScalingLazyListState()
    val lines = remember(note.content) { parseLines(note.content) }
    val hasContent = remember(lines) { lines.any { it.kind != LineKind.Empty } }

    Scaffold(
        timeText = { TimeText() },
        positionIndicator = { PositionIndicator(scalingLazyListState = listState) },
        vignette = { Vignette(vignettePosition = VignettePosition.TopAndBottom) },
    ) {
        ScalingLazyColumn(
            state = listState,
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 24.dp),
            verticalArrangement = Arrangement.spacedBy(2.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            item {
                Header(note)
            }

            if (!hasContent) {
                item {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 20.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = "空",
                            style = MaterialTheme.typography.display2,
                            color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f),
                        )
                    }
                }
            } else {
                items(count = lines.size) { index ->
                    TodoLineRow(lines[index])
                }
            }

            item {
                Spacer(Modifier.height(10.dp))
            }
            item {
                Button(onClick = onRefresh) {
                    Text("刷新")
                }
            }
        }
    }
}

@Composable
private fun Header(note: TodoNote) {
    Column(
        modifier = Modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            text = note.title.ifBlank { "待做" },
            style = MaterialTheme.typography.title1,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colors.primary,
        )
        if (note.updatedAt.isNotBlank()) {
            Text(
                text = "更新于 ${note.updatedAt}",
                style = MaterialTheme.typography.caption1,
                color = MaterialTheme.colors.onSurface.copy(alpha = 0.6f),
                textAlign = TextAlign.Center,
            )
        }
    }
}

// ---------------------------------------------------------------------------
// 极简 Markdown / 待办列表渲染（只读）
// ---------------------------------------------------------------------------

private enum class LineKind { Heading, Checked, Unchecked, Bullet, Text, Empty }

private data class TodoLine(
    val kind: LineKind,
    val text: String,
    val indent: Int,
)

private fun parseLines(content: String): List<TodoLine> =
    content
        .replace("\r\n", "\n")
        .split('\n')
        .map(::parseLine)

private fun parseLine(raw: String): TodoLine {
    val line = raw.trimEnd()
    val trimmed = line.trimStart()
    val indent = line.length - trimmed.length

    return when {
        trimmed.isEmpty() -> TodoLine(LineKind.Empty, "", 0)

        trimmed.startsWith("#") ->
            TodoLine(LineKind.Heading, trimmed.trimStart('#').trim(), 0)

        trimmed.startsWith("- [ ]") || trimmed.startsWith("* [ ]") || trimmed.startsWith("☐") ->
            TodoLine(LineKind.Unchecked, trimmed.removePrefix("- [ ]").removePrefix("* [ ]").removePrefix("☐").trim(), indent)

        trimmed.startsWith("- [x]") || trimmed.startsWith("- [X]") ||
            trimmed.startsWith("* [x]") || trimmed.startsWith("* [X]") ||
            trimmed.startsWith("☑") || trimmed.startsWith("✅") ->
            TodoLine(
                LineKind.Checked,
                trimmed
                    .removePrefix("- [x]").removePrefix("- [X]")
                    .removePrefix("* [x]").removePrefix("* [X]")
                    .removePrefix("☑").removePrefix("✅")
                    .trim(),
                indent,
            )

        trimmed.startsWith("- ") || trimmed.startsWith("* ") || trimmed.startsWith("• ") ->
            TodoLine(LineKind.Bullet, trimmed.substring(2).trim(), indent)

        else -> TodoLine(LineKind.Text, trimmed, indent)
    }
}

@Composable
private fun TodoLineRow(line: TodoLine) {
    val startPadding = (line.indent * 4).coerceAtMost(20).dp

    when (line.kind) {
        LineKind.Empty -> Spacer(Modifier.height(5.dp))

        LineKind.Heading -> Text(
            text = line.text,
            style = MaterialTheme.typography.title2,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colors.secondary,
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 8.dp, bottom = 2.dp),
        )

        LineKind.Checked -> MarkerRow(line, marker = "✓", checked = true, startPadding = startPadding)

        LineKind.Unchecked -> MarkerRow(line, marker = "○", checked = false, startPadding = startPadding)

        LineKind.Bullet -> MarkerRow(line, marker = "•", checked = false, startPadding = startPadding)

        LineKind.Text -> Text(
            text = line.text,
            style = MaterialTheme.typography.body2,
            color = MaterialTheme.colors.onSurface,
            modifier = Modifier
                .fillMaxWidth()
                .padding(start = startPadding, top = 1.dp, bottom = 1.dp),
            textAlign = TextAlign.Start,
        )
    }
}

@Composable
private fun MarkerRow(
    line: TodoLine,
    marker: String,
    checked: Boolean,
    startPadding: androidx.compose.ui.unit.Dp,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = startPadding, top = 1.dp, bottom = 1.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Text(
            text = marker,
            style = MaterialTheme.typography.body1,
            color = if (checked) {
                MaterialTheme.colors.onSurface.copy(alpha = 0.45f)
            } else {
                MaterialTheme.colors.primary
            },
            textAlign = TextAlign.Center,
            modifier = Modifier.width(20.dp),
        )
        Text(
            text = line.text,
            style = MaterialTheme.typography.body2,
            color = if (checked) {
                MaterialTheme.colors.onSurface.copy(alpha = 0.55f)
            } else {
                MaterialTheme.colors.onSurface
            },
            textDecoration = if (checked) TextDecoration.LineThrough else TextDecoration.None,
            modifier = Modifier.weight(1f),
        )
    }
}
