export const colors = ["#36afff", "#ff913e", "#2ae1b3", "#bd94ff"];
export const clock = (s) => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
const fmtSeconds = (t) => t.toFixed(1) + "s";
function surface(canvas) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    r = Math.min(devicePixelRatio, 2);
  if (!w || !h) return;
  if (canvas.width !== Math.round(w * r) || canvas.height !== Math.round(h * r)) {
    canvas.width = Math.round(w * r);
    canvas.height = Math.round(h * r);
  }
  const c = canvas.getContext("2d");
  c.setTransform(r, 0, 0, r, 0, 0);
  c.clearRect(0, 0, w, h);
  return { c, w, h };
}
async function grid(m) {
  const img = new Image();
  img.src = "data:image/png;base64," + m.image;
  await img.decode();
  const canvas = document.createElement("canvas");
  canvas.width = img.width;
  canvas.height = img.height;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0);
  const pixels = ctx.getImageData(0, 0, img.width, img.height),
    p = pixels.data;
  for (let i = 0; i < p.length; i += 4) {
    if (p[i] === 215 && p[i + 1] === 225) {
      p[i + 3] = 0;
      continue;
    }
    const t = Math.min(1, (251 - p[i]) / 175);
    p[i] = 47 + t * 179;
    p[i + 1] = 70 + t * 168;
    p[i + 2] = 94 + t * 159;
  }
  ctx.putImageData(pixels, 0, 0);
  return canvas;
}
export async function mapModel(data) {
  const images = await Promise.all(data.maps.map(grid));
  const paths = data.routes.map((points) => {
    const path = new Path2D();
    for (const [x, y] of points) path.lineTo(x, -y);
    return path;
  });
  return {
    data,
    images,
    paths,
    zoom: 1,
    dx: 0,
    dy: 0,
    base: 0,
    split: false,
    visible: paths.map(() => true),
  };
}
export function drawMap(canvas, model, index) {
  const frame = surface(canvas);
  if (!frame || !model) return;
  const { c, w, h } = frame,
    { paths, data, images, base, split, visible, zoom, dx, dy } = model;
  c.save();
  c.fillStyle = "#101d2e";
  c.fillRect(0, 0, w, h);
  const count = data.maps.length;
  const columns = split ? Math.min(2, count) : 1;
  const rows = split ? Math.ceil(count / columns) : 1;
  const top = split ? 52 : 0;
  const height = (h - top) / rows;
  for (let j = 0; j < (split ? rows * columns : 1); j++) {
    const col = j % columns,
      row = Math.floor(j / columns);
    c.save();
    c.translate(0, top + row * height);
    const overlay = split && j === count;
    const width = w / columns,
      k = split && !overlay ? j : base,
      m = data.maps[k];
    const grids = split ? data.maps : [m];
    const leftEdge = Math.min(...grids.map((g) => g.x)),
      lower = Math.min(...grids.map((g) => g.y));
    const spanX = Math.max(...grids.map((g) => g.x + g.w)) - leftEdge;
    const spanY = Math.max(...grids.map((g) => g.y + g.h)) - lower;
    const scale = Math.min((width - 24) / spanX, (height - (split ? 35 : 65)) / spanY) * zoom;
    const ox = width * (col + 0.5) + dx - (leftEdge + spanX / 2) * scale,
      oy = height / 2 + (split ? 4 : 12) + dy + (lower + spanY / 2) * scale;
    c.save();
    c.beginPath();
    c.rect(col * width, 0, width, height);
    c.clip();
    c.translate(ox, oy);
    c.imageSmoothingEnabled = false;
    c.drawImage(images[k], m.x * scale, -(m.y + m.h) * scale, m.w * scale, m.h * scale);
    c.strokeStyle = "#b5d5ff14";
    c.lineWidth = 1;
    c.beginPath();
    const step = scale * 2 ** Math.round(Math.log2(34 / scale));
    for (let x = col * width - ox - ((col * width - ox) % step); x < width * (col + 1) - ox; x += step) {
      c.moveTo(x, -oy);
      c.lineTo(x, height - oy);
    }
    for (let y = -oy + (oy % step); y < height - oy; y += step) {
      c.moveTo(-ox, y);
      c.lineTo(w - ox, y);
    }
    c.stroke();
    c.scale(scale, scale);
    c.lineJoin = "round";
    c.lineCap = "round";
    function shown(i) {
      return visible[i] && (!split || overlay || i === count || i === j);
    }
    for (let i = 0; i < paths.length; i++) {
      if (!shown(i)) continue;
      c.strokeStyle = i === count ? "#fff" : colors[i];
      c.lineWidth = (i === count ? 1.6 : i === 0 ? 4 : 2.6) / scale;
      if (i === count) c.setLineDash([4 / scale, 5 / scale]);
      c.shadowColor = i === count ? "#102036" : colors[i];
      c.shadowBlur = i === count ? 2 : 5;
      c.stroke(paths[i]);
    }
    c.setLineDash([]);
    for (let i = 0; i < count; i++) {
      if (!shown(i)) continue;
      const [x, y, a] = data.routes[i][index];
      c.save();
      c.translate(x, -y);
      c.rotate(-a);
      c.scale(1 / scale, 1 / scale);
      c.shadowColor = colors[i];
      c.shadowBlur = 12;
      c.fillStyle = colors[i];
      c.strokeStyle = "white";
      c.lineWidth = 1.6;
      c.beginPath();
      c.moveTo(11, 0);
      c.lineTo(-8, -7);
      c.lineTo(-5, 0);
      c.lineTo(-8, 7);
      c.closePath();
      c.fill();
      c.stroke();
      c.restore();
    }
    c.restore();
    c.fillStyle = "#edf4ff";
    c.font = "500 11px Inter, sans-serif";
    const meters = 2 ** Math.floor(Math.log2(80 / scale)),
      left = col * width + 17;
    c.fillText(+meters.toPrecision(3) + " m", left, height - 19);
    c.fillRect(left, height - 12, meters * scale, 2);
    for (const x of [left, left + meters * scale]) c.fillRect(x, height - 16, 2, 6);
    if (split) {
      c.fillStyle = colors[k];
      c.fillText(overlay ? "Overlay · " + data.names[k] + " grid" : data.names[k], left, 16);
      c.fillStyle = "#c1d8ef60";
      c.fillRect(width, 0, 1, height);
      c.fillRect(0, 0, w, 1);
    }
    c.restore();
  }
  c.restore();
}
export function series(data, mode) {
  const dist = mode === "distribution",
    angle = mode === "heading";
  const values = dist ? data.position.map((v) => v.slice().sort((a, b) => a - b)) : data[mode];
  let peak = 0,
    max = 0,
    min = 0;
  for (const row of values)
    row.forEach((v, i) => {
      if (Math.abs(v) > Math.max(max, -min)) peak = i;
      max = Math.max(max, v);
      min = Math.min(min, v);
    });
  const raw = (max - min || 1) / 4,
    base = 10 ** Math.floor(Math.log10(raw));
  const tick = base * [1, 2, 2.5, 5, 10].find((n) => n * base >= raw);
  const lo = Math.floor(min / tick) * tick,
    hi = Math.ceil((max || min || 1) > 0 ? (max || 1) / tick : 0) * tick;
  return {
    values,
    dist,
    peak,
    lo,
    hi,
    tick,
    unit: angle ? "°" : " cm",
    time: data.time,
    reference: data.reference,
  };
}
export function drawChart(canvas, s, index) {
  const frame = surface(canvas);
  if (!frame || !s) return;
  const { w, h, c } = frame,
    { values, dist, lo, hi, tick, time, unit } = s;
  const css = getComputedStyle(document.documentElement),
    color = (k) => css.getPropertyValue("--" + k).trim();
  const x0 = 54,
    x1 = w - 21,
    y0 = h - 34,
    y1 = 16,
    n = time.length;
  const x = (i) => x0 + (x1 - x0) * (dist ? i / Math.max(1, n - 1) : time[i] / (time.at(-1) || 1)),
    y = (v) => y0 - ((v - lo) * (y0 - y1)) / (hi - lo);
  s.nearest = (px) => {
    let l = 0,
      r = n - 1;
    while (l < r) {
      const m = (l + r) >> 1;
      if (px > (x(m) + x(m + 1)) / 2) l = m + 1;
      else r = m;
    }
    return l;
  };
  // Keep the axes and series until the viewport, theme or selected metric changes.
  const palette = [color("a"), color("barB"), color("teal"), color("purple")];
  const key = [canvas.width, canvas.height, w, h, color("paper")].join(":");
  if (s.cache?.key === key) {
    c.drawImage(s.cache.image, 0, 0, w, h);
  } else {
    c.save();
    c.font = "11px Inter,sans-serif";
    c.textAlign = "right";
    c.fillStyle = color("sub");
    c.strokeStyle = color("line");
    for (let v = lo; v <= hi + tick * 0.01; v += tick) {
      c.fillText(+v.toFixed(4) + unit, x0 - 10, y(v) + 4);
      c.beginPath();
      c.moveTo(x0, y(v));
      c.lineTo(x1, y(v));
      c.stroke();
    }
    c.textAlign = "center";
    const count = w < 600 ? 4 : 10;
    for (let i = 0; i <= count; i++)
      c.fillText(
        dist
          ? (100 * i) / count + "%"
          : time.at(-1) < 10
            ? fmtSeconds((time.at(-1) * i) / count)
            : clock((time.at(-1) * i) / count),
        x0 + ((x1 - x0) * i) / count,
        h - 11,
      );
    values.forEach((row, k) => {
      const path = new Path2D();
      row.forEach((v, i) => path.lineTo(x(i), y(v)));
      c.lineWidth = 1.9;
      c.lineJoin = "round";
      c.strokeStyle = palette[k];
      c.stroke(path);
      path.lineTo(x(n - 1), y(0));
      path.lineTo(x(0), y(0));
      const gradient = c.createLinearGradient(0, y1, 0, y0);
      gradient.addColorStop(0, palette[k] + "32");
      gradient.addColorStop(1, palette[k] + "04");
      c.fillStyle = gradient;
      c.fill(path);
    });
    c.restore();
    const image = document.createElement("canvas");
    image.width = canvas.width;
    image.height = canvas.height;
    image.getContext("2d").drawImage(canvas, 0, 0);
    s.cache = { key, image };
  }
  c.save();
  if (index != null) {
    c.strokeStyle = color("sub");
    c.lineWidth = 1;
    c.setLineDash([4, 4]);
    c.beginPath();
    c.moveTo(x(index), y1);
    c.lineTo(x(index), y0);
    c.stroke();
    c.setLineDash([]);
    values.forEach((row, k) => {
      c.beginPath();
      c.arc(x(index), y(row[index]), 4.5, 0, 2 * Math.PI);
      c.fillStyle = palette[k];
      c.fill();
      c.strokeStyle = color("paper");
      c.lineWidth = 2;
      c.stroke();
    });
  }
  c.restore();
}
