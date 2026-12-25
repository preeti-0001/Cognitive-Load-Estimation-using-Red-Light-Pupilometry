(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const SVG = "http://www.w3.org/2000/svg";
  function svg(name, attrs, parent, text) {
    const el = document.createElementNS(SVG, name);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    if (text !== undefined) el.textContent = text;
    if (parent) parent.append(el);
    return el;
  }
  function html(name, text, parent) {
    const el = document.createElement(name);
    if (text !== undefined) el.textContent = text;
    if (parent) parent.append(el);
    return el;
  }

  for (let i = 0; i < 48; i++) {
    svg("path", { d: "M120 62V18", transform: `rotate(${i * 7.5} 120 120)` }, $("fibers"));
  }

  // ------------------ Tasks ------------------
  const { TASKS } = window.Tasks;
  const stimulus = $("stimulus"), choices = $("choices"), form = $("answer"), typed = $("typed");
  class Stopped extends Error {}
  let stop = null; // ends the running task

  function show(text, color, small) {
    stimulus.textContent = text;
    stimulus.style.color = color || "";
    stimulus.classList.toggle("small", Boolean(small));
  }

  /** Wait for an answer, a timeout (null) or a stop. setup returns a cleanup. */
  function wait(timeoutMs, setup) {
    return new Promise((resolve, reject) => {
      let timer, cleanup;
      const end = (fn, value) => {
        clearTimeout(timer);
        if (cleanup) cleanup();
        fn(value);
      };
      stop = () => end(reject, new Stopped());
      cleanup = setup && setup((value) => end(resolve, value));
      if (timeoutMs) timer = setTimeout(() => end(resolve, null), timeoutMs);
    });
  }

  const ui = {
    show,
    pause: (ms) => wait(ms),
    /** stay: keep waiting until the timeout after a response, as in N-Back. */
    keys(map, timeoutMs, stay) {
      const start = performance.now();
      let first = null;
      const answered = (finish) => (key) => {
        if (first) return;
        first = { key, rt: performance.now() - start };
        if (!stay) finish(first);
      };
      return wait(timeoutMs, (finish) => {
        const answer = answered(finish);
        const onKey = (e) => {
          const key = e.key.toLowerCase();
          if (!(key in map) || e.ctrlKey || e.metaKey || e.altKey) return;
          e.preventDefault();
          if (!e.repeat) answer(key);
        };
        document.addEventListener("keydown", onKey);
        for (const key in map) {
          const b = html("button", map[key], choices);
          b.type = "button";
          b.addEventListener("click", () => answer(key));
        }
        return () => {
          document.removeEventListener("keydown", onKey);
          choices.replaceChildren();
        };
      }).then(() => first);
    },
    type(prompt, timeoutMs) {
      show(prompt, null, prompt.length > 12);
      const start = performance.now();
      return wait(timeoutMs, (finish) => {
        typed.value = "";
        form.hidden = false;
        typed.focus({ preventScroll: true });
        form.onsubmit = (e) => {
          e.preventDefault();
          const text = typed.value.trim();
          if (text) finish({ text, rt: performance.now() - start });
        };
        return () => { form.hidden = true; form.onsubmit = null; };
      });
    },
  };

  function idle(message) {
    const task = $("task").value, level = $("level").value;
    show(message || TASKS[task].levels[level], null, true);
    choices.replaceChildren();
    const b = html("button", message ? "Try again" : "Start", choices);
    b.type = "button";
    b.addEventListener("click", run);
  }

  async function run() {
    const name = $("task").value, level = $("level").value, task = TASKS[name];
    const results = [];
    const progress = () => {
      $("progress").textContent = `${name}, ${level}: trial ${Math.min(results.length + 1, task.trials)} of ${task.trials}`;
    };
    choices.replaceChildren();
    $("stop").hidden = false;
    if (document.activeElement) document.activeElement.blur();
    progress();
    try {
      show("+");
      await ui.pause(1000);
      await task.run(ui, level, task.trials, (correct, rt) => {
        results.push({ correct, rt });
        progress();
      });
      const right = results.filter((r) => r.correct).length;
      const times = results.map((r) => r.rt).filter((x) => x !== null).sort((a, b) => a - b);
      const mid = times.length >> 1;
      const median = times.length % 2 ? times[mid] : (times[mid - 1] + times[mid]) / 2;
      stop = null;
      idle(`${right} of ${results.length} correct` + (times.length ? `\nMedian response time: ${(median / 1000).toFixed(2)} s` : ""));
    } catch (e) {
      if (!(e instanceof Stopped)) throw e;
      stop = null;
      idle();
    }
    $("progress").textContent = "";
    $("stop").hidden = true;
  }

  function fillLevels() {
    $("level").replaceChildren(...Object.keys(TASKS[$("task").value].levels).map((l) => new Option(l, l)));
  }
  function changed() {
    if (stop) stop(); // the stopped task then shows the new instructions
    else idle();
  }
  $("task").append(...Object.entries(TASKS).map(([n, t]) => new Option(`${n} (${t.measures.toLowerCase()})`, n)));
  $("task").addEventListener("change", () => { fillLevels(); changed(); });
  $("level").addEventListener("change", changed);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && stop) stop(); });
  $("stop").addEventListener("click", () => { if (stop) stop(); });
  fillLevels();
  idle();

  // ------------------ Results ------------------
  const tip = $("tooltip");
  function showTip(x, y, value, ...lines) {
    tip.replaceChildren();
    html("strong", value, tip);
    lines.forEach((l) => html("span", l, tip));
    tip.hidden = false;
    const r = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(x + 14, innerWidth - r.width - 8))}px`;
    tip.style.top = `${y - r.height - 12 < 8 ? y + 16 : y - r.height - 12}px`;
  }
  const hideTip = () => { tip.hidden = true; };
  addEventListener("scroll", hideTip, { passive: true });

  const pct = (x) => (x === null ? "–" : `${Math.round(x * 100)}%`);
  const signed = (x) => (x === null ? "–" : `${x < 0 ? "−" : "+"}${Math.abs(x).toFixed(1)}%`);
  const secs = (x) => (x === null ? "–" : `${(x / 1000).toFixed(2)} s`);
  const mm = (x) => (x === null ? "–" : `${x.toFixed(2)} mm`);
  const clock = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;
  function ticks(lo, hi, count) {
    const raw = (hi - lo) / count || 1, p = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 5, 10].map((m) => m * p).find((s) => s >= raw);
    const out = [];
    for (let i = Math.ceil(lo / step - 1e-9); i * step <= hi + 1e-9; i++) out.push(+(i * step).toFixed(6));
    return { out, step };
  }

  function drawBars(data) {
    const box = $("bars"), w = box.clientWidth, rowH = 30, left = w < 520 ? 150 : 210, right = 60;
    const rows = data.levels, h = rows.length * rowH + 28;
    const vals = rows.map((r) => r.dev).filter((v) => v !== null);
    const { out: ts, step } = ticks(Math.min(0, ...vals), Math.max(1, ...vals), w < 520 ? 3 : 6);
    const lo = Math.min(ts[0], Math.floor(Math.min(0, ...vals) / step) * step), hi = Math.max(1, ...vals, ...ts);
    const pad = lo < 0 ? 50 : 0;
    const x = (v) => left + pad + ((v - lo) / (hi - lo)) * (w - left - right - pad);
    const root = svg("svg", { viewBox: `0 0 ${w} ${h}`, height: h, role: "group", "aria-label": "Average pupil change by level. The table below has the same values." });
    for (const t of ts) {
      svg("line", { class: "grid", x1: x(t), x2: x(t), y1: 0, y2: h - 24 }, root);
      svg("text", { x: x(t), y: h - 6, "text-anchor": "middle" }, root, `${t}%`);
    }
    rows.forEach((r, i) => {
      const y = i * rowH, mid = y + rowH / 2, name = `${r.task}, ${r.level}`;
      const g = svg("g", { class: "row", tabindex: 0, role: "img", "aria-label": `${name}: ${r.dev === null ? "no data" : signed(r.dev)}` }, root);
      svg("text", { class: "strong", x: left - 12, y: mid + 4, "text-anchor": "end" }, g, w < 520 ? name.replace("Mental ", "").replace(" Test", "") : name);
      if (r.dev === null) svg("text", { x: x(0) + 8, y: mid + 4 }, g, "no data");
      else {
        const len = Math.abs(x(r.dev) - x(0)), s = r.dev < 0 ? -1 : 1, c = Math.min(4, len);
        svg("path", { class: "bar", d: `M${x(0)} ${mid - 9}h${s * (len - c)}q${s * c} 0 ${s * c} ${c}v${18 - 2 * c}q0 ${c} ${-s * c} ${c}h${-s * (len - c)}z` }, g);
        svg("text", { class: "strong", x: x(r.dev) + s * 8, y: mid + 4, "text-anchor": s > 0 ? "start" : "end" }, g, signed(r.dev));
      }
      svg("rect", { class: "hit", x: 1, y: y + 1, width: w - 2, height: rowH - 2, rx: 4 }, g);
      const tipAt = (cx, cy) => showTip(cx, cy, signed(r.dev), name, `Average pupil: ${mm(r.mm)}`, `Baseline: ${mm(r.baseline)}`, `Frames measured: ${pct(r.measured)}`);
      g.addEventListener("pointermove", (e) => tipAt(e.clientX, e.clientY));
      g.addEventListener("focus", () => { const b = g.getBoundingClientRect(); tipAt(b.left + left, b.top); });
      g.addEventListener("pointerleave", hideTip);
      g.addEventListener("blur", hideTip);
    });
    svg("line", { class: "axis", x1: x(0), x2: x(0), y1: 0, y2: h - 24 }, root);
    box.replaceChildren(root);
  }

  function drawTimeline(data) {
    const box = $("timeline"), w = box.clientWidth, h = 300, left = 40, right = 8, top = 40, bottom = h - 28;
    const pts = data.timeline, seen = pts.filter((p) => p.mm !== null);
    if (!seen.length) { box.textContent = "No pupil measurements in this session."; return; }
    const all = [...seen.map((p) => p.mm), ...data.levels.map((l) => l.baseline).filter((b) => b !== null)];
    const lowest = Math.min(...all), highest = Math.max(...all), extra = Math.max(0.1, (highest - lowest) * 0.08);
    const lo = lowest - extra, hi = highest + extra;
    const x = (t) => left + ((t - data.t0) / (data.t1 - data.t0)) * (w - left - right);
    const y = (v) => bottom - ((v - lo) / (hi - lo)) * (bottom - top);
    const root = svg("svg", { viewBox: `0 0 ${w} ${h}`, height: h, tabindex: 0, role: "img", "aria-label": "Pupil diameter over the session. Use the left and right arrow keys to read values. The table below summarizes each level." });

    for (const l of data.chronological) {
      const x1 = x(l.start), bw = x(l.end) - x1;
      svg("rect", { class: "band", x: x1, y: 0, width: bw, height: bottom }, root);
      [l.task.replace("Mental ", "").replace(" Test", ""), l.level].forEach((t, i) => svg("text", { x: x1 + bw / 2, y: 15 + i * 16, "text-anchor": "middle", class: i ? "" : "strong", "data-fit": bw - 4, "data-band": l.start }, root, t));
    }
    const yt = ticks(lo, hi, 4), digits = yt.step < 0.1 ? 2 : 1;
    for (const t of yt.out) {
      svg("line", { class: "grid", x1: left, x2: w - right, y1: y(t), y2: y(t) }, root);
      svg("text", { x: left - 8, y: y(t) + 4, "text-anchor": "end" }, root, t.toFixed(digits));
    }
    svg("line", { class: "axis", x1: left, x2: w - right, y1: bottom, y2: bottom }, root);
    const span = data.t1 - data.t0, every = [10, 30, 60, 120, 300, 600].map((s) => s * 1000).find((s) => span / s <= w / 70) || 1200000;
    for (let t = 0; t <= span; t += every) svg("text", { x: x(data.t0 + t), y: h - 8, "text-anchor": t ? "middle" : "start" }, root, clock(t));
    for (const l of data.chronological) {
      if (l.baseline !== null) svg("line", { class: "base", x1: x(l.start), x2: x(l.end), y1: y(l.baseline), y2: y(l.baseline) }, root);
    }
    let d = "", pen = false;
    for (const p of pts) {
      if (p.mm === null) { pen = false; continue; }
      d += `${pen ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.mm).toFixed(1)}`;
      pen = true;
    }
    svg("path", { class: "trace", d }, root);
    const cross = svg("line", { class: "cross", y1: top, y2: bottom, visibility: "hidden" }, root);

    let at = -1;
    function read(i, clientY) {
      at = Math.max(0, Math.min(pts.length - 1, i));
      const p = pts[at], l = data.chronological.find((s) => p.t >= s.start && p.t <= s.end);
      cross.setAttribute("x1", x(p.t));
      cross.setAttribute("x2", x(p.t));
      cross.setAttribute("visibility", "visible");
      const b = root.getBoundingClientRect();
      const lines = [`Time ${clock(p.t - data.t0)}`, l ? `${l.task}, ${l.level}` : "Between levels"];
      if (l) lines.push(`Baseline: ${mm(l.baseline)}`);
      showTip(b.left + x(p.t), clientY === undefined ? b.top + top : clientY, p.mm === null ? "Not measured" : mm(p.mm), ...lines);
    }
    const leave = () => { cross.setAttribute("visibility", "hidden"); hideTip(); };
    root.addEventListener("pointermove", (e) => {
      const px = e.clientX - root.getBoundingClientRect().left;
      read(Math.floor(((px - left) / (w - left - right)) * pts.length), e.clientY);
    });
    root.addEventListener("pointerleave", leave);
    root.addEventListener("blur", leave);
    root.addEventListener("keydown", (e) => {
      const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!move) return;
      e.preventDefault();
      read(at + move * (e.shiftKey ? 20 : 1));
    });
    box.replaceChildren(root);
    // Drop level names that do not fit; the tooltip still gives them.
    const names = [...root.querySelectorAll("[data-fit]")];
    const tooWide = new Set(names.filter((n) => n.getComputedTextLength() > Number(n.dataset.fit)).map((n) => n.dataset.band));
    names.filter((n) => tooWide.has(n.dataset.band)).forEach((n) => n.remove());
  }

  function drawTable(data) {
    const table = $("table");
    table.replaceChildren(table.caption);
    const head = html("tr", undefined, html("thead", undefined, table));
    ["Level", "Trials", "Correct", "Median response", "Average pupil", "Baseline", "Pupil change", "Frames measured"]
      .forEach((t) => { html("th", t, head).scope = "col"; });
    const body = html("tbody", undefined, table);
    for (const r of data.levels) {
      const tr = html("tr", undefined, body);
      html("th", `${r.task}, ${r.level}`, tr).scope = "row";
      [r.trials, pct(r.accuracy), secs(r.rt), mm(r.mm), mm(r.baseline), signed(r.dev), pct(r.measured)].forEach((v) => html("td", v, tr));
    }
  }

  let current = null;
  function draw() {
    if (!current || !$("bars").clientWidth) return; // nothing to draw, or not visible
    drawBars(current);
    drawTimeline(current);
  }
  function report(taskText, pupilText, source, simulated) {
    current = null;
    $("report").hidden = true;
    current = window.Analysis.analyse(taskText, pupilText);
    $("source").textContent = source;
    $("report").classList.toggle("simulated", Boolean(simulated));
    $("tiles").replaceChildren();
    for (const [k, v] of [
      ["Levels completed", current.levels.length],
      ["Trials", current.trials],
      ["Correct answers", pct(current.accuracy)],
      ["Frames with a pupil measurement", pct(current.measured)],
    ]) {
      const div = html("div", undefined, $("tiles"));
      html("dt", k, div);
      html("dd", v, div);
    }
    $("report").hidden = false;
    drawTable(current);
    draw();
    $("message").textContent = current.measured < 0.7
      ? "⚠ The pupil was measured in fewer than 70% of frames, so treat these results with caution." : "";
  }

  $("files").addEventListener("change", async (e) => {
    const files = [...e.target.files];
    e.target.value = ""; // so the same files can be chosen again
    if (!files.length) return;
    const found = {};
    try {
      for (const file of files) {
        const text = await file.text(), kind = window.Analysis.detectKind(text);
        if (kind === "old") throw new Error(`${file.name} is from an older version of the program, whose two logs cannot be lined up.`);
        if (!kind) throw new Error(`${file.name} is not a task log or a pupil log.`);
        if (found[kind]) throw new Error(`Choose one task log and one pupil log, not two ${kind} logs.`);
        found[kind] = { text, name: file.name };
      }
      if (!found.task || !found.pupil) throw new Error(`Choose both files together. The ${found.task ? "pupil" : "task"} log is missing.`);
      report(found.task.text, found.pupil.text, `Showing ${found.task.name} and ${found.pupil.name}`);
    } catch (err) {
      current = null;
      $("report").hidden = true;
      $("message").textContent = err.message;
    }
  });
  $("example").addEventListener("click", () => {
    const logs = window.Analysis.simulatedLogs();
    report(logs.task, logs.pupil, "Simulated example: made-up numbers that show the layout, not results from a participant.", true);
  });

  let width = innerWidth;
  addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; hideTip(); draw(); } });
})();
