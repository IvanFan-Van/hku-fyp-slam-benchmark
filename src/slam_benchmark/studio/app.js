import { icons } from "./icons.js";
import { mapModel, drawMap, drawChart, series, clock, labels, colors } from "./charts.js";
const $ = (id) => document.getElementById(id);
const icon = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${icons[name]}</svg>`;
document.querySelectorAll("[data-i]").forEach((el) => (el.outerHTML = icon(el.dataset.i)));
const escape = (value) =>
  String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const session = document.querySelector("[name=session]").content;
async function api(url, body) {
  const r = await fetch("/" + url, {
    headers: { "X-Session": session },
    method: body ? "POST" : "GET",
    body: JSON.stringify(body),
  });
  if (r.status === 403) throw Error("The workspace has restarted. Reload this window.");
  if (!r.ok) throw Error((await r.json()).error);
  return url.startsWith("export") ? r.blob() : r.json();
}
let timeout;
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(timeout);
  timeout = setTimeout(() => ($("toast").hidden = true), 4500);
}
window.addEventListener("unhandledrejection", (e) => toast(e.reason.message));
function modal(title, html) {
  $("dialogTitle").textContent = title;
  $("body").innerHTML = html;
  if (!$("dialog").open) $("dialog").showModal();
}
$("close").onclick = () => $("dialog").close();
const fmt = (n, d = 2) => (n == null ? "—" : n.toFixed(d));
const pct = (v) => fmt(v * 100, 1) + "%";
const date = (r) =>
  new Date(r.date * 1000).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
let runs = [],
  data,
  model,
  chart,
  index = 0,
  hover,
  playing = false,
  request = 0;
function theme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  localStorage.theme = document.documentElement.dataset.theme;
  $("theme").innerHTML = icon(dark ? "sun" : "moon");
  render();
}
$("theme").onclick = () => theme(localStorage.theme !== "dark");
function render() {
  if (!data || !chart || $("analysis").hidden) return;
  drawMap($("map"), model, index);
  plot();
}
function plot() {
  const i = hover ?? (chart.dist ? null : index);
  drawChart($("plot"), chart, i);
  $("lineMeta").innerHTML =
    (i == null
      ? "Sorted by error"
      : chart.dist
        ? fmt((i / Math.max(1, data.time.length - 1)) * 100, 1) + "%"
        : fmt(data.time[i]) + " s") +
    chart.values
      .map(
        (row, k) =>
          `<span class="key" style="--color:var(--${k ? "barB" : "a"})">${data.reference ? labels[k] : "Separation"} <b>${i == null ? "" : fmt(row[i]) + chart.unit}</b></span>`,
      )
      .join("");
}
const resize = new ResizeObserver(render);
resize.observe($("map"));
resize.observe($("plot"));
function seek(i) {
  index = Math.max(0, Math.min(i, data.time.length - 1));
  $("time").value = index;
  $("time").style.setProperty("--progress", (100 * index) / Math.max(1, data.time.length - 1) + "%");
  $("now").textContent = clock(data.time[index]);
  $("time").setAttribute("aria-valuetext", fmt(data.time[index]) + " seconds");
  render();
}
let frame, start, offset;
function play(on) {
  cancelAnimationFrame(frame);
  playing = on;
  $("play").innerHTML = icon(on ? "pause" : "play");
  $("play").setAttribute("aria-label", on ? "Pause" : "Play");
  if (!on) return;
  if (index === data.time.length - 1) seek(0);
  offset = data.time[index];
  start = performance.now();
  function tick(now) {
    const t = offset + ((now - start) / 1000) * Number($("speed").value);
    let i = index;
    while (data.time[i + 1] <= t) i++;
    if (i !== index) seek(i);
    if (i === data.time.length - 1) play(false);
    else frame = requestAnimationFrame(tick);
  }
  frame = requestAnimationFrame(tick);
}
$("play").onclick = () => play(!playing);
$("speed").onchange = () => {
  if (playing) play(true);
};
$("time").oninput = (e) => {
  play(false);
  seek(+e.target.value);
};
function segment(id, key, value) {
  for (const button of $(id).children)
    button.setAttribute("aria-pressed", button.dataset[key] === value);
}
function changeSeries(mode) {
  chart = series(data, mode);
  hover = null;
  segment("series", "chart", mode);
  $("chartTitle").textContent =
    (mode === "heading"
      ? "Heading error"
      : data.reference
        ? "Position error"
        : "Trajectory separation") + (chart.dist ? " distribution" : "");
  $("peak").hidden = chart.dist;
  plot();
}
$("series").onclick = (e) => {
  const b = e.target.closest("button");
  if (b) changeSeries(b.dataset.chart);
};
$("peak").onclick = () => {
  play(false);
  seek(chart.peak);
};
$("plot").onpointermove = (e) => {
  hover = chart.nearest(e.offsetX);
  const tip = $("tooltip");
  tip.hidden = false;
  tip.textContent =
    (chart.dist ? fmt((hover / (data.time.length - 1)) * 100, 1) + "%" : fmt(data.time[hover]) + " s") +
    "  ·  " +
    chart.values.map((row) => fmt(row[hover]) + chart.unit).join("  /  ");
  tip.style.top = "0";
  tip.style.left = Math.max(0, Math.min(e.offsetX + 12, $("plot").clientWidth - tip.offsetWidth)) + "px";
  if (e.buttons === 1 && !chart.dist) {
    play(false);
    seek(hover);
  } else plot();
};
$("plot").onpointerdown = (e) => {
  $("plot").setPointerCapture(e.pointerId);
  $("plot").onpointermove(e);
};
$("plot").onpointerleave = () => {
  hover = null;
  $("tooltip").hidden = true;
  plot();
};
function layers() {
  $("layers").innerHTML = model.visible
    .map(
      (v, i) =>
        `<button aria-pressed="${v}"><span class="swatch ${i === 2 ? "ref" : ""}" style="--color:${colors[i]}"></span>${labels[i]}</button>`,
    )
    .join("");
  $("base").hidden = model.split;
  $("base").innerHTML = icon("layers") + labels[model.base] + " grid" + icon("chevrons-up-down");
  segment("view", "mode", model.split ? "split" : "overlay");
  render();
}
$("layers").onclick = (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  const i = [...$("layers").children].indexOf(b);
  model.visible[i] = !model.visible[i];
  b.setAttribute("aria-pressed", model.visible[i]);
  render();
};
$("base").onclick = () => {
  model.base = 1 - model.base;
  layers();
};
function fit() {
  Object.assign(model, { zoom: 1, dx: 0, dy: 0 });
  render();
}
$("view").onclick = (e) => {
  const b = e.target.closest("button");
  if (b) {
    model.split = b.dataset.mode === "split";
    fit();
    layers();
  }
};
$("fit").onclick = fit;
function zoom(f, x = 0, y = 0) {
  const z = Math.max(0.4, Math.min(model.zoom * f, 30)),
    r = z / model.zoom;
  model.dx = x + (model.dx - x) * r;
  model.dy = y + (model.dy - y) * r;
  model.zoom = z;
  render();
}
for (const b of document.querySelectorAll("[data-zoom]")) b.onclick = () => zoom(+b.dataset.zoom);
const map = $("map");
map.onwheel = (e) => {
  e.preventDefault();
  const w = map.clientWidth / (model.split ? 2 : 1);
  zoom(Math.exp(-e.deltaY * 0.0015), (e.offsetX % w) - w / 2, e.offsetY - map.clientHeight / 2 - 12);
};
map.onpointerdown = (e) => map.setPointerCapture(e.pointerId);
map.onpointermove = (e) => {
  if (map.hasPointerCapture(e.pointerId)) {
    model.dx += e.movementX;
    model.dy += e.movementY;
    render();
  }
};
$("expand").onclick = () => {
  const large = $("mapPanel").classList.toggle("large");
  $("expand").innerHTML = icon(large ? "minimize" : "maximize");
  $("expand").title = large ? "Restore map (F)" : "Expand map (F)";
  $("expand").setAttribute("aria-label", $("expand").title);
};
window.onkeydown = (e) => {
  if (!data || $("analysis").hidden || $("dialog").open || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "Escape" && $("mapPanel").classList.contains("large")) $("expand").click();
  if (e.target.matches("input,select") || (e.code === "Space" && e.target.matches("button,a"))) return;
  if (e.code === "Space") {
    e.preventDefault();
    play(!playing);
  }
  if (e.code === "KeyF") $("expand").click();
  if (["ArrowLeft", "ArrowRight"].includes(e.code)) {
    e.preventDefault();
    play(false);
    seek(index + (e.code === "ArrowRight" ? 1 : -1));
  }
};
const accuracy = [
  ["Position RMSE", "ate_rmse_m", "cm", "target"],
  ["Heading RMSE", "yaw_rmse_deg", "°", "compass"],
  ["95th percentile error", "p95_m", "cm", "chart-spline"],
  ["Median error", "median_m", "cm"],
  ["Maximum error", "max_m", "cm"],
  ["Final error", "end_m", "cm"],
  ["Relative position RMSE", "rpe_rmse_m", "cm"],
  ["Relative heading RMSE", "rpe_yaw_deg", "°"],
];
function metrics() {
  const rows = [
    ...(data.reference
      ? accuracy
      : [
          ["Estimated path", "path_m", "m", "route"],
          ["End to start", "end_to_start_m", "m", "target"],
        ]),
    ["Poses", "poses", "", "scan-line"],
    ["Mapped area", "known", "m²", "map"],
  ];
  return rows
    .map(([title, key, unit, symbol]) => {
      const values = [data.sync, data.cartographer].map((d, i) =>
        key === "known" ? data.maps[i].known : d[key],
      );
      if (!values.every(Number.isFinite)) return;
      return {
        title,
        symbol: symbol || "activity",
        values,
        text: values.map(
          (v) => fmt(v * (unit === "cm" ? 100 : 1), unit ? 2 : 0) + (unit === "°" ? "" : " ") + unit,
        ),
      };
    })
    .filter(Boolean);
}
function overview() {
  const d = data;
  $("peak").lastChild.textContent = d.reference ? "Peak error" : "Peak gap";
  $("peak").title = d.reference ? "Go to the largest absolute error" : "Go to the largest separation";
  $("name").textContent = d.title;
  $("badge").className = d.verified ? "" : "neutral";
  $("badge").innerHTML =
    icon(d.verified ? "shield-check" : "info") + (d.verified ? "Inputs verified" : "Inputs unverified");
  $("report").hidden = !d.files.includes("report.html");
  $("repeat").hidden = !d.replayable;
  $("meta").innerHTML = [
    ["clock-3", clock(d.duration || d.time.at(-1))],
    [
      "route",
      !d.reference
        ? "No reference"
        : d.reference_path_m
          ? fmt(d.reference_path_m) + " m"
          : "Reference available",
    ],
    ["scan-line", d.common.toLocaleString("en-US") + " / " + d.scans.toLocaleString("en-US") + " scans"],
    ["circle-check", pct(d.coverage) + " coverage"],
  ]
    .map(([i, t]) => "<span>" + icon(i) + t + "</span>")
    .join("");
  $("metrics").innerHTML = metrics()
    .slice(0, 3)
    .map(
      (m) =>
        `<div class="metric"><h3>${icon(m.symbol)}${m.title}</h3>${m.values.map((v, k) => `<div class="metricLine" style="--color:var(--${k ? "barB" : "a"})"><span class="key">${labels[k]}</span><div class="meter"><div style="width:${(100 * v) / (Math.max(...m.values) || 1)}%"></div></div><b>${m.text[k]}</b></div>`).join("")}</div>`,
    )
    .join("");
  $("detailsText").innerHTML = [
    ["Completed", date(d)],
    ["Replay speed", (d.rate || 1) + "×"],
    ["First mapper", d.order ? labels[+(d.order[0] === "cartographer")] : "Unavailable"],
    ["Largest scan gap", d.max_gap_s ? fmt(d.max_gap_s, 3) + " s" : "Unavailable"],
  ]
    .map(([k, v]) => `<div><small>${k}</small><strong>${escape(v)}</strong></div>`)
    .join("");
  $("time").max = d.time.length - 1;
  $("end").textContent = clock(d.time.at(-1));
  $("series").children[1].hidden = !d.heading?.length;
  changeSeries("position");
  layers();
  seek(chart.peak);
}
$("allMetrics").onclick = () =>
  modal(
    "All metrics",
    "<table><tr><th>Metric</th><th>SLAM Toolbox</th><th>Cartographer</th></tr>" +
      metrics()
        .map((m) => "<tr><td>" + m.title + "</td><td>" + m.text.join("</td><td>") + "</td></tr>")
        .join("") +
      "</table><p>" +
      (data.reference
        ? "Lower errors indicate closer agreement with the reference."
        : "No reference was recorded. Differences do not establish accuracy.") +
      " Mapped area counts known grid cells.</p>",
  );
$("explain").onclick = () =>
  modal(
    "Reading performance",
    "<p>Each bar compares the two values for that metric. The longer bar marks the larger value.</p><p>Position and heading RMSE give larger mistakes more weight. Lower is better. The 95th percentile is the distance within which 95% of matched positions fall.</p><p>The chart shows signed heading differences. Distribution sorts each position series independently from smallest to largest.</p>",
  );
$("audit").onclick = $("badge").onclick = () =>
  modal(
    "Input audit",
    `<p>${data.verified ? "The verification subscriber received the expected laser and odometry streams during both replays." : "Matching inputs have not been verified for this run."} This does not establish how many messages each algorithm used internally.</p>${Object.entries(
      data.audit?.expected || {},
    )
      .map(
        ([k, v]) =>
          `<h3>${escape(k)} · ${v.count} messages</h3><p class="hash">SHA-256 · ${escape(v.sha256)}</p>`,
      )
      .join(
        "",
      )}<p>${data.common} paired scans out of ${data.scans}. ${data.verification?.identical ? "The reverse-order check produced identical outputs." : ""}</p>`,
  );

const stars = new Set(JSON.parse(localStorage.stars || "[]"));
const selected = new Set();
function compareSelection() {
  $("compareRuns").disabled = selected.size !== 2;
  $("compareRuns").textContent = "Compare runs" + (selected.size ? " (" + selected.size + "/2)" : "");
  for (const checkbox of $("runs").querySelectorAll("input"))
    checkbox.disabled = selected.size === 2 && !checkbox.checked;
}
$("runs").onchange = (e) => {
  const id = e.target.closest(".runrow").dataset.id;
  if (e.target.checked) selected.add(id);
  else selected.delete(id);
  compareSelection();
};
$("compareRuns").onclick = () => {
  const pair = [...selected].map((id) => runs.find((r) => r.id === id));
  const [a, b] = pair;
  const same =
    a.recording_hashes.length &&
    JSON.stringify(a.recording_hashes) === JSON.stringify(b.recording_hashes);
  const comparable = a.reference === b.reference;
  const rows = a.reference
    ? accuracy.slice(0, 3)
    : [
        ["Estimated path", "path_m", "m"],
        ["End to start", "end_to_start_m", "m"],
      ];
  const table = labels
    .slice(0, 2)
    .map(
      (name, i) =>
        `<h3>${name}</h3><table><tr><th>Metric</th><th>Run A</th><th>Run B</th></tr>${rows
          .map(
            ([title, key, unit]) =>
              `<tr><td>${title}</td>${pair
                .map((r) => {
                  const v = r.summary[i][key];
                  return (
                    "<td>" +
                    (v == null ? "—" : fmt(v * (unit === "cm" ? 100 : 1)) + " " + unit) +
                    "</td>"
                  );
                })
                .join("")}</tr>`,
          )
          .join("")}</table>`,
    )
    .join("");
  modal(
    "Compare runs",
    pair
      .map(
        (r, i) =>
          `<h3>Run ${i ? "B" : "A"} · ${escape(r.title)}</h3><small>${date(r)} · ${r.common} paired scans · ${pct(r.coverage)} coverage</small>`,
      )
      .join("") +
      "<p>" +
      (same
        ? "The recorded database hashes match. Check coverage before comparing results."
        : "The recordings differ or lack fingerprints. Route and sensor differences can affect the results.") +
      "</p>" +
      (comparable
        ? table
        : "<p>Only one run has a reference trajectory. Their accuracy metrics cannot be compared.</p>"),
  );
};
function list() {
  const filter = $("filter").value,
    q = $("search").value.toLowerCase();
  const matches = runs.filter(
    (r) =>
      (r.title + " " + r.id + " " + (r.source || "")).toLowerCase().includes(q) &&
      {
        all: true,
        verified: r.verified,
        reference: r.reference,
        unlabelled: !r.reference,
        star: stars.has(r.id),
      }[filter],
  );
  const sort = $("sort").value;
  matches.sort((a, b) => (sort === "title" ? a.title.localeCompare(b.title, "en") : b[sort] - a[sort]));
  $("count").textContent = matches.length + (matches.length === 1 ? " run" : " runs");
  $("runs").innerHTML =
    matches
      .map(
        (r) =>
          `<div class="runrow" data-id="${escape(r.id)}"><input type="checkbox" aria-label="Compare ${escape(r.title)}" ${selected.has(r.id) ? "checked" : ""}><button class="star ${stars.has(r.id) ? "on" : ""}" aria-label="Star run" aria-pressed="${stars.has(r.id)}">${icon("star")}</button><button class="selectRun"><span>${escape(r.title)}<small>${r.common} paired scans · ${pct(r.coverage)} · ${r.reference ? "Reference" : "No reference"}</small></span><span class="push preview">${r.reference && r.summary.every((v) => v.ate_rmse_m != null) ? "Position RMSE " + r.summary.map((v, i) => `<b class="key" style="--color:var(--${i ? "barB" : "a"})" title="${labels[i]}">${fmt(v.ate_rmse_m * 100)} cm</b>`).join("") : ""}</span><small class="when">${date(r)}</small>${icon("chevron-right")}</button>${r.replayable ? '<button class="outline" aria-label="Rerun">' + icon("repeat-2") + "Rerun</button>" : ""}</div>`,
      )
      .join("") || '<p class="prose">No matching runs. Try another filter or start a new benchmark.</p>';
  compareSelection();
}
$("sort").onchange = $("search").oninput = $("filter").onchange = list;
$("runs").onclick = (e) => {
  const button = e.target.closest("button");
  if (!button) return;
  const id = button.closest(".runrow").dataset.id;
  if (button.classList.contains("star")) {
    if (stars.has(id)) stars.delete(id);
    else stars.add(id);
    localStorage.stars = JSON.stringify([...stars]);
    list();
  } else if (button.classList.contains("outline")) setup("saved", id);
  else openRun(id);
};
async function openRun(id) {
  const token = ++request;
  play(false);
  $("loading").textContent = "Opening recording…";
  try {
    const run = await api("run?id=" + encodeURIComponent(id)),
      next = await mapModel(run);
    if (token !== request) return;
    data = run;
    model = next;
    localStorage.last = id;
    index = 0;
    hover = null;
    location.hash = "analysis";
    page();
    overview();
    window.scrollTo(0, 0);
  } catch (e) {
    toast("Could not open run. " + e.message);
    location.hash = "history";
  }
}
function page() {
  const tab = ["history", "guide"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "analysis";
  if (tab !== "analysis") play(false);
  for (const id of ["analysis", "history", "guide"])
    $(id).hidden = id !== tab || (id === "analysis" && !data);
  for (const link of document.querySelectorAll("nav a"))
    link.classList.toggle("active", link.hash === "#" + tab);
  $("loading").hidden = tab !== "analysis" || !!data;
  if (!data)
    $("loading").innerHTML =
      '<h1>Compare two SLAM algorithms</h1><p>Start with a short Gazebo route or choose your own recording.</p><button class="primary" id="firstRun">Choose a recording</button>';
  if ($("firstRun")) $("firstRun").onclick = () => $("new").click();
  if (tab === "history") {
    list();
    api("runs").then((fresh) => {
      runs = fresh;
      for (const id of selected) if (!runs.some((r) => r.id === id)) selected.delete(id);
      list();
    });
  }
  if (data && chart && chart.time === data.time) render();
}
window.onhashchange = page;
$("pick").onclick = () => (location.hash = "history");
const fileUrl = (file) => "export?" + new URLSearchParams({ id: data.id, file });
$("export").onclick = () => {
  modal(
    "Export results",
    data.files
      .map(
        (file, i) =>
          `<button class="choice" data-file="${i}">${icon("file-text")}<span>${escape(file)}</span>${icon("download")}</button>`,
      )
      .join(""),
  );
  for (const b of $("body").children)
    b.onclick = async () => {
      const file = data.files[b.dataset.file],
        a = document.createElement("a");
      a.href = URL.createObjectURL(await api(fileUrl(file)));
      a.download = data.id + "-" + file.replace("/", "-");
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    };
};
$("report").onclick = async () => {
  const win = window.open("about:blank", "_blank");
  if (!win) return toast("Allow pop-ups to view the full report.");
  win.opener = null;
  win.document.title = data.title + " · Full report";
  const iframe = win.document.createElement("iframe");
  iframe.style.cssText = "position:fixed;inset:0;width:100%;height:100%;border:none";
  iframe.sandbox = "allow-scripts allow-modals allow-downloads";
  const report = await (await api(fileUrl("report.html"))).text();
  iframe.srcdoc = report
    .replace('onclick="window.print()"', 'id="printReport"')
    .replace(
      "<script>",
      '<script nonce="' +
        session +
        '">document.getElementById("printReport")?.addEventListener("click",()=>window.print());',
    );
  win.document.body.append(iframe);
};
const sources = {
  quick: ["timer", "Quick example", "Short Gazebo recording · about one minute"],
  public: ["database", "IPBLab", "42 m indoor route with reference · about six minutes"],
  bag: ["folder-open", "Open recording", "Choose a ROS 2 bag folder on this computer"],
  simulation: ["box", "Gazebo simulation", "Open slam_test.world and record a new route"],
  robot: ["radio", "Manual recording", "Listen to an existing ROS 2 robot on your network"],
  saved: ["repeat-2", "Repeat comparison", "Replay the same recording with both algorithms"],
};
$("new").onclick = () => {
  modal(
    "Choose a data source",
    Object.entries(sources)
      .slice(0, -1)
      .map(
        ([id, [i, name, hint]]) =>
          `<button class="choice" data-source="${id}">${icon(i)}<span>${name}<small>${hint}</small></span>${icon("chevron-right")}</button>`,
      )
      .join(""),
  );
  for (const b of $("body").children) b.onclick = () => setup(b.dataset.source);
};
$("repeat").onclick = () => setup("saved", data.id);
function setup(source, run) {
  const saved = runs.find((r) => r.id === run);
  modal(
    sources[source][1],
    `<form id="form"><p>SLAM Toolbox and Cartographer will process the same recording in sequence. Existing runs are preserved.</p>
 <div class="fields"><label>Run name<input name="title" maxlength="70" value="${escape(saved ? saved.title + " · Repeat" : sources[source][1])}"></label>
 ${source === "bag" ? '<label>Recording folder<input name="folder" required placeholder="/home/…/bag"></label><button type="button" class="outline" id="browse">Browse folders</button>' : ""}
 ${source === "robot" ? '<label>Recording duration (seconds)<input type="number" name="seconds" min="10" max="600" value="30" required></label><label>ROS domain ID<input type="number" name="domain" min="0" max="101" value="0" required></label><p>Recording only. Operate your robot separately. No motion commands are sent by the recorder.</p>' : ""}
 <label>Replay speed<select name="rate"><option value="1">1× · Real time</option><option value="0.5">0.5× · Slower replay</option><option value="2">2× · Faster replay</option></select></label>
 <label>First mapper<select name="first"><option>SLAM Toolbox</option><option>Cartographer</option></select></label></div>
 <p class="warning" id="error" role="alert"></p><div class="row formfoot"><button type="button" id="back">${saved ? "Cancel" : "Back"}</button><button class="primary push" id="start">${icon("play")}${source === "robot" ? "Start recording" : "Start benchmark"}</button></div></form>`,
  );
  $("back").onclick = () => (saved ? $("dialog").close() : $("new").click());
  if ($("browse"))
    $("browse").onclick = async () => {
      const { path } = await api("browse", {});
      if (path && $("form")) $("form").elements.folder.value = path;
    };
  $("form").onsubmit = async (e) => {
    e.preventDefault();
    const values = Object.fromEntries(new FormData(e.target));
    $("start").disabled = true;
    try {
      const state = await api("start", {
        source,
        run,
        ...values,
        reverse: values.first === "Cartographer",
      });
      $("dialog").close();
      window.scrollTo(0, 0);
      status(state);
    } catch (e) {
      $("error").textContent = e.message;
      $("start").disabled = false;
    }
  };
}
let active, lastState;
async function status(job) {
  const initialPoll = lastState === undefined;
  active = ["running", "stopping"].includes(job.status);
  $("new").disabled = $("repeat").disabled = active;
  const key = job.id + job.status + job.stage;
  if (key === lastState) {
    if ($("elapsed")) $("elapsed").textContent = clock(Date.now() / 1000 - job.started);
    return;
  }
  lastState = key;
  $("job").hidden = !active && job.status !== "failed";
  if (active) {
    $("job").innerHTML =
      `<div class="row"><strong>${escape(job.title || job.id)}</strong>${escape(job.stage)}<span class="push" id="elapsed"></span><button id="cancel" class="outline">${job.status === "running" ? "Cancel" : "Stopping…"}</button></div><div class="steps">${["Recording", "First mapper", "Second mapper", "Report"].map((t, i) => `<div class="${i === job.step ? "active" : i < job.step ? "done" : ""}">${t}</div>`).join("")}</div>`;
    $("cancel").disabled = job.status !== "running";
    $("cancel").onclick = () => {
      if (confirm("Stop this benchmark? Completed runs will be kept."))
        api("cancel", { id: job.id }).then(status);
    };
  } else if (job.status === "complete" && !initialPoll) {
    runs = await api("runs");
    list();
    await openRun(job.id);
    toast("Benchmark complete");
  } else if (job.status === "failed") {
    $("job").innerHTML =
      `<div class="row warning">${escape(job.stage)}<button class="push outline" id="dismiss">Dismiss</button></div><small>Log · ${escape(job.log)}</small>`;
    $("dismiss").onclick = () => ($("job").hidden = true);
  } else if (job.status === "cancelled" && !initialPoll) toast("Run cancelled");
}
async function poll() {
  try {
    const job = await api("status");
    $("connection").innerHTML = '<b class="dot"></b>Local workspace';
    await status(job);
  } catch (e) {
    $("connection").textContent = "Reconnecting…";
    if (e.message.includes("restarted")) location.reload();
  }
  setTimeout(poll, active ? 900 : 3000);
}
theme(localStorage.theme === "dark");
runs = await api("runs");
const initial =
  runs.find((r) => r.id === localStorage.last) || runs.find((r) => r.id === "IPBLab") || runs[0];
const hash = location.hash;
if (initial) await openRun(initial.id);
if (hash) location.hash = hash;
page();
poll();
