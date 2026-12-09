# Canvas line chart with devicePixelRatio scaling

## When to use
A crisp line chart in a plain web page (no chart library) that stays sharp on high-DPI screens and redraws when the window resizes.

## Files to change
- `chart.mjs` (new) - paste the code below.
- `index.html` - add `<canvas id="chart" style="width:100%;height:260px"></canvas>`.

## Code
```javascript
// chart.mjs - draws a line for [{x, y}] points with axes. Pure drawing, no globals besides the canvas.
export function drawLineChart(canvas, points, opts = {}) {
  const dpr = globalThis.devicePixelRatio || 1;
  const cssW = canvas.clientWidth || 400;
  const cssH = canvas.clientHeight || 260;
  canvas.width = Math.round(cssW * dpr);
  canvas.height = Math.round(cssH * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssW, cssH);

  const pad = 36;
  const color = opts.color || "#3b82f6";
  if (!points.length) {
    ctx.fillStyle = "#888";
    ctx.fillText("No data", pad, cssH / 2);
    return;
  }
  const xs = points.map((p) => p.x);
  const ys = points.map((p) => p.y);
  const [minX, maxX] = [Math.min(...xs), Math.max(...xs)];
  const [minY, maxY] = [Math.min(0, ...ys), Math.max(...ys) || 1];
  const sx = (x) => pad + ((x - minX) / (maxX - minX || 1)) * (cssW - 2 * pad);
  const sy = (y) => cssH - pad - ((y - minY) / (maxY - minY || 1)) * (cssH - 2 * pad);

  ctx.strokeStyle = "#999";
  ctx.beginPath();
  ctx.moveTo(pad, pad);
  ctx.lineTo(pad, cssH - pad);
  ctx.lineTo(cssW - pad, cssH - pad);
  ctx.stroke();

  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  points.forEach((p, i) => (i === 0 ? ctx.moveTo(sx(p.x), sy(p.y)) : ctx.lineTo(sx(p.x), sy(p.y))));
  ctx.stroke();
}
```

## Test idea
In a browser test page, call `drawLineChart(canvas, [{x:0,y:1},{x:1,y:3}])` and check `canvas.width === canvas.clientWidth * devicePixelRatio`. A `node --check` pass covers syntax only; screenshot the page to verify drawing.

## DEMANDS line example
`ui: "No data"` on an empty dataset and a screenshot showing a blue line.

## Pitfalls
- Set `canvas.width/height` from the CSS size times DPR; the CSS size alone gives blurry text.
- Reset the transform each draw with `setTransform`, or scales compound on every redraw.
- Protect against equal min and max (divide by zero); the `|| 1` guards handle it.
