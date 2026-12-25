// Short browser versions of the tasks. Rules and timings follow cognitive_task.py.
(function (root) {
  "use strict";

  const N_BACK_TRIAL_MS = 2500, FEEDBACK_MS = 500, ANSWER_FEEDBACK_MS = 1000;
  const DIGIT_ON_MS = 800, DIGIT_GAP_MS = 200, DIGIT_SPAN_LENGTH = 5;
  const ARITHMETIC_TIMEOUT_MS = 8000, DIGIT_SPAN_TIMEOUT_MS = 15000;
  const INK = { red: "#ff4744", green: "#279f59", blue: "#3f89ff" };

  const pick = (a) => a[Math.floor(Math.random() * a.length)];
  const int = (lo, hi) => lo + Math.floor(Math.random() * (hi - lo + 1));
  function sample(a, n) {
    const pool = [...a];
    return Array.from({ length: n }, () => pool.splice(int(0, pool.length - 1), 1)[0]);
  }

  /** Exactly one third of the letters are targets. */
  function makeNBack(n, trials) {
    const free = Array.from({ length: trials - n }, (_, i) => i + n);
    const targets = new Set(sample(free, Math.floor(trials / 3)));
    const letters = [];
    for (let i = 0; i < trials; i++) {
      const match = n === 0 ? "X" : i >= n ? letters[i - n] : null;
      letters.push(targets.has(i) ? match : pick([..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].filter((c) => c !== match)));
    }
    return letters.map((letter, i) => ({ letter, target: targets.has(i) }));
  }

  function makeProblem(level) {
    if (level === "Low") return [int(1, 9), int(1, 9)];
    for (;;) {
      const a = int(11, 99), b = int(11, 99);
      if ((a % 10) + (b % 10) >= 10) return [a, b]; // needs a carry
    }
  }

  // ui: show(text, color), pause(ms), keys(map, timeoutMs, stay), type(prompt, timeoutMs)
  async function nBack(ui, level, trials, done) {
    for (const { letter, target } of makeNBack(Number(level), trials)) {
      ui.show(letter);
      const r = await ui.keys({ " ": "Match (Space)" }, N_BACK_TRIAL_MS, true);
      const correct = (r !== null) === target;
      done(correct, r && r.rt);
      ui.show(correct ? "Correct" : "Incorrect", null, true);
      await ui.pause(FEEDBACK_MS);
    }
  }

  async function arithmetic(ui, level, trials, done) {
    for (let i = 0; i < trials; i++) {
      const [a, b] = makeProblem(level);
      const r = await ui.type(`${a} + ${b}`, ARITHMETIC_TIMEOUT_MS);
      const correct = r !== null && r.text === String(a + b);
      done(correct, r && r.rt);
      ui.show(correct ? "Correct" : `Answer: ${a + b}`, null, true);
      await ui.pause(ANSWER_FEEDBACK_MS);
    }
  }

  async function stroop(ui, level, trials, done) {
    const names = Object.keys(INK);
    for (let i = 0; i < trials; i++) {
      const word = pick(names);
      const ink = level === "Congruent" ? word : pick(names.filter((c) => c !== word));
      ui.show(word.toUpperCase(), INK[ink]);
      const r = await ui.keys({ r: "Red (R)", g: "Green (G)", b: "Blue (B)" });
      const correct = r.key === ink[0];
      done(correct, r.rt);
      ui.show(correct ? "Correct" : "Incorrect", null, true);
      await ui.pause(FEEDBACK_MS);
    }
  }

  async function digitSpan(ui, level, trials, done) {
    for (let i = 0; i < trials; i++) {
      const digits = sample("0123456789", DIGIT_SPAN_LENGTH);
      for (const d of digits) {
        ui.show(d);
        await ui.pause(DIGIT_ON_MS);
        ui.show("");
        await ui.pause(DIGIT_GAP_MS);
      }
      const backward = level === "Backward";
      const expected = (backward ? [...digits].reverse() : digits).join("");
      const r = await ui.type(backward ? "Type in REVERSE order" : "Type in the SAME order", DIGIT_SPAN_TIMEOUT_MS);
      const correct = r !== null && r.text === expected;
      done(correct, r && r.rt);
      ui.show(correct ? "Correct" : `Answer: ${expected}`, null, true);
      await ui.pause(ANSWER_FEEDBACK_MS);
    }
  }

  const typeHelp = "Type the answer and press Enter.";
  const inkHelp = "Choose the color of the ink, not the word.";
  const TASKS = {
    "N-Back": {
      measures: "Working memory", run: nBack, trials: 9,
      levels: {
        0: "Respond when the letter is X.",
        1: "Respond when the letter matches the previous one.",
        2: "Respond when the letter matches the one two steps back.",
        3: "Respond when the letter matches the one three steps back.",
      },
    },
    "Mental Arithmetic": {
      measures: "Processing load", run: arithmetic, trials: 4,
      levels: {
        Low: `Add two one-digit numbers. ${typeHelp}`,
        High: `Add two two-digit numbers. ${typeHelp}`,
      },
    },
    "Stroop Test": {
      measures: "Selective attention", run: stroop, trials: 8,
      levels: {
        Congruent: `The word matches its ink. ${inkHelp}`,
        Incongruent: `The word does not match its ink. ${inkHelp}`,
      },
    },
    "Digit Span": {
      measures: "Short-term memory", run: digitSpan, trials: 2,
      levels: {
        Forward: `Remember five digits, then type them in the same order. ${typeHelp}`,
        Backward: `Remember five digits, then type them in reverse order. ${typeHelp}`,
      },
    },
  };

  const api = { TASKS, makeNBack, makeProblem };
  root.Tasks = api;
  if (typeof module !== "undefined") module.exports = api;
})(globalThis);
