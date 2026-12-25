// Reads the two session logs and summarizes them. No DOM access in this file.
(function (root) {
  "use strict";

  const LEVEL_ORDER = [
    ["Mental Arithmetic", "Low"], ["Mental Arithmetic", "High"],
    ["Stroop Test", "Congruent"], ["Stroop Test", "Incongruent"],
    ["Digit Span", "Forward"], ["Digit Span", "Backward"],
    ["N-Back", "0"], ["N-Back", "1"], ["N-Back", "2"], ["N-Back", "3"],
  ];
  const TASK_COLUMNS = ["timestamp_ms", "event_type", "task", "level", "correct", "rt_ms", "phase"];
  const PUPIL_COLUMNS = ["timestamp_ms", "status", "pupil_mm", "baseline_mm", "deviation_pct"];
  const BIN_MS = 500;

  function parseCsv(text) {
    const rows = [];
    let row = [], cell = "", quoted = false;
    text = text.replace(/^\uFEFF/, "");
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (quoted) {
        if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
        else if (ch === '"') quoted = false;
        else cell += ch;
      } else if (ch === '"') quoted = true;
      else if (ch === ",") { row.push(cell); cell = ""; }
      else if (ch === "\n") { row.push(cell.replace(/\r$/, "")); rows.push(row); row = []; cell = ""; }
      else cell += ch;
    }
    if (cell || row.length) { row.push(cell.replace(/\r$/, "")); rows.push(row); }
    const header = rows.shift() || [];
    return {
      header,
      rows: rows.filter((r) => r.length === header.length)
        .map((r) => Object.fromEntries(header.map((h, i) => [h, r[i]]))),
    };
  }

  /** "task", "pupil", "old" (made before the logs shared a clock) or null. */
  function detectKind(text) {
    const { header } = parseCsv(text.slice(0, text.indexOf("\n") + 1));
    const has = (cols) => cols.every((c) => header.includes(c));
    if (has(TASK_COLUMNS)) return "task";
    if (has(PUPIL_COLUMNS)) return "pupil";
    if (header.includes("event_type") || header.includes("pupil_mm")) return "old";
    return null;
  }

  const mean = (a) => (a.length ? a.reduce((s, x) => s + x, 0) / a.length : null);
  function median(a) {
    if (!a.length) return null;
    const s = [...a].sort((x, y) => x - y), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }
  const num = (s) => (s === "" || s === undefined ? null : Number(s));

  function analyse(taskText, pupilText) {
    const events = parseCsv(taskText).rows.map((r) => ({ ...r, t: Number(r.timestamp_ms) }));
    const samples = parseCsv(pupilText).rows.map((r) => ({
      t: Number(r.timestamp_ms), status: r.status, mm: num(r.pupil_mm),
      baseline: num(r.baseline_mm), dev: num(r.deviation_pct),
    }));
    if (!events.length) throw new Error("The task log has no rows.");
    if (!samples.length) throw new Error("The pupil log has no rows. Was the camera working?");

    const levels = [];
    let open = null;
    for (const e of events) {
      if (e.phase !== "main") continue;
      if (e.event_type === "TASK_START") open = { task: e.task, level: e.level, start: e.t, trials: [] };
      else if (e.event_type === "TRIAL_END" && open) open.trials.push(e);
      else if (e.event_type === "TASK_END" && open) { open.end = e.t; levels.push(open); open = null; }
    }
    if (!levels.length) throw new Error("The task log has no completed levels. Practice rounds are not analyzed.");

    const summary = levels.map((l) => {
      const inside = samples.filter((s) => s.t >= l.start && s.t <= l.end);
      const ok = inside.filter((s) => s.status === "ok" && s.mm !== null);
      return {
        task: l.task, level: l.level, start: l.start, end: l.end,
        trials: l.trials.length,
        accuracy: l.trials.length ? l.trials.filter((t) => t.correct === "True").length / l.trials.length : null,
        rt: median(l.trials.map((t) => num(t.rt_ms)).filter((x) => x !== null)),
        frames: inside.length,
        measured: inside.length ? ok.length / inside.length : 0,
        mm: mean(ok.map((s) => s.mm)),
        baseline: ok.length ? ok[0].baseline : null,
        dev: mean(ok.map((s) => s.dev).filter((x) => x !== null)),
      };
    });
    if (summary.every((s) => s.frames === 0)) {
      throw new Error("These two files do not overlap in time. Pick two files with the same session ID.");
    }
    const rank = (s) => {
      const i = LEVEL_ORDER.findIndex(([t, l]) => t === s.task && l === s.level);
      return i < 0 ? LEVEL_ORDER.length : i;
    };

    // Median per half second, from the first level to the last.
    const t0 = Math.min(...levels.map((l) => l.start)), t1 = Math.max(...levels.map((l) => l.end));
    const bins = Array.from({ length: Math.ceil((t1 - t0) / BIN_MS) || 1 }, () => []);
    for (const s of samples) {
      if (s.mm === null || s.t < t0 || s.t >= t1) continue;
      bins[Math.floor((s.t - t0) / BIN_MS)].push(s.mm);
    }
    const total = summary.reduce((n, s) => n + s.frames, 0);
    const trials = summary.reduce((n, s) => n + s.trials, 0);
    return {
      t0, t1,
      timeline: bins.map((b, i) => ({ t: t0 + (i + 0.5) * BIN_MS, mm: median(b) })),
      chronological: summary,
      levels: [...summary].sort((a, b) => rank(a) - rank(b)),
      measured: total ? summary.reduce((n, s) => n + s.measured * s.frames, 0) / total : 0,
      accuracy: trials ? summary.reduce((n, s) => n + s.accuracy * s.trials, 0) / trials : null,
      trials,
    };
  }

  /** Two made-up logs in the real format, always the same. */
  function simulatedLogs() {
    let seed = 7;
    const rnd = () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    const noise = () => rnd() + rnd() + rnd() - 1.5;
    // [level index, pupil change %, accuracy, reaction time ms, trials, seconds]
    const plan = [
      [2, 1.4, 0.98, 720, 15, 24], [3, 3.6, 0.88, 960, 15, 28],
      [6, 0.9, 0.98, 480, 15, 45], [8, 5.1, 0.82, 760, 15, 45], [7, 2.8, 0.93, 610, 15, 45], [9, 6.0, 0.68, 890, 15, 45],
      [5, 5.6, 0.7, 5200, 4, 48], [4, 4.0, 0.9, 4100, 4, 44],
      [0, 1.8, 0.98, 1700, 8, 24], [1, 6.4, 0.8, 4600, 8, 46],
    ];
    const task = ["timestamp_iso,timestamp_ms,event_type,task,level,stimulus,response,correct,expected,rt_ms,phase"];
    const pupil = ["timestamp_ms,elapsed_s,status,pupil_mm,baseline_mm,deviation_pct"];
    const start = Date.UTC(2026, 0, 1, 10);
    let t = start, drift = 0;
    const ev = (type, l, correct = "", rt = "") =>
      task.push([new Date(t).toISOString(), Math.round(t), type, l[0], l[1], "", "", correct, "", rt, "main"].join(","));
    const record = (seconds, change, base, before = 0) => {
      let blink = 0; // before: seconds since the level started
      for (let i = 0; i < seconds * 20; i++, t += 50) {
        if (!blink && rnd() < 0.012) blink = 4;
        const head = `${Math.round(t)},${((t - start) / 1000).toFixed(3)}`;
        if (blink) { blink--; pupil.push(`${head},no_pupil,,,`); continue; }
        drift = drift * 0.97 + noise() * 0.018;
        const rise = 1 - Math.exp(-(before + i / 20) / 2);
        const mm = 4.6 * (1 + (change * rise) / 100) + drift + noise() * 0.03;
        pupil.push(base === null ? `${head},calibrating,${mm.toFixed(4)},,`
          : `${head},ok,${mm.toFixed(4)},${base.toFixed(4)},${(((mm - base) / base) * 100).toFixed(4)}`);
      }
    };
    for (const [i, change, acc, rt, trials, seconds] of plan) {
      const l = LEVEL_ORDER[i];
      record(5, 0, null);
      ev("TASK_START", l);
      for (let k = 0; k < trials; k++) {
        record(seconds / trials, change, 4.6, (k * seconds) / trials);
        ev("TRIAL_END", l, rnd() < acc ? "True" : "False", Math.round(rt * (1 + noise() * 0.3)));
      }
      ev("TASK_END", l);
    }
    return { task: task.join("\n") + "\n", pupil: pupil.join("\n") + "\n" };
  }

  const api = { parseCsv, detectKind, analyse, simulatedLogs, LEVEL_ORDER };
  root.Analysis = api;
  if (typeof module !== "undefined") module.exports = api;
})(globalThis);
