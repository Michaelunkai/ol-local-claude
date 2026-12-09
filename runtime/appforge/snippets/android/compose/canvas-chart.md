# Compose: simple bar and line chart with Canvas

## When to use
Showing a few values over time or categories (weekly steps, scores, expenses). No chart library.

## Files to change
- Add `ChartDemo.kt`. Set `package` to your applicationId.
- Show `ChartDemo()` from `MainScreen.kt`.

## Code
```kotlin path=ChartDemo.kt
package com.example.app

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.dp

data class ChartPoint(val label: String, val value: Float)

private val demoPoints = listOf(
    ChartPoint("Mon", 3f), ChartPoint("Tue", 7f), ChartPoint("Wed", 5f),
    ChartPoint("Thu", 9f), ChartPoint("Fri", 4f),
)

@Composable
fun ChartDemo(points: List<ChartPoint> = demoPoints) {
    val barColor = MaterialTheme.colorScheme.primary
    val lineColor = MaterialTheme.colorScheme.tertiary
    val maxValue = (points.maxOfOrNull { it.value } ?: 1f).coerceAtLeast(1f)

    Column(modifier = Modifier.padding(16.dp)) {
        Text("Bar chart", style = MaterialTheme.typography.titleMedium)
        Canvas(modifier = Modifier.fillMaxWidth().height(180.dp)) {
            if (points.isEmpty()) return@Canvas
            val slot = size.width / points.size
            val barWidth = slot * 0.6f
            points.forEachIndexed { i, p ->
                val h = size.height * (p.value / maxValue)
                drawRect(
                    color = barColor,
                    topLeft = Offset(i * slot + (slot - barWidth) / 2f, size.height - h),
                    size = Size(barWidth, h),
                )
            }
        }

        Text("Line chart", style = MaterialTheme.typography.titleMedium)
        Canvas(modifier = Modifier.fillMaxWidth().height(180.dp)) {
            if (points.size < 2) return@Canvas
            val step = size.width / (points.size - 1)
            val path = Path()
            points.forEachIndexed { i, p ->
                val x = i * step
                val y = size.height - size.height * (p.value / maxValue)
                if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
            }
            drawPath(path = path, color = lineColor, style = Stroke(width = 6f))
        }
    }
}
```

## Test idea
Pure function `fun barHeight(value: Float, max: Float, height: Float) = height * value / max` and test edge cases: max 0 -> coerce to 1. Visual check with a screenshot.

## DEMANDS line example
`- [ ] Chart shows five days | ui: "Bar chart" | ui: "Line chart"`

## Pitfalls
- Always coerce the max to at least 1 (or your own epsilon), or `value / 0` gives Infinity/NaN.
- Labels: Canvas has no text helper in this recipe; for axis text use `rememberTextMeasurer` and `drawText`, or a Row of `Text` under the bars.
- Use `return@Canvas` (not `return`) to exit a Canvas lambda early.
