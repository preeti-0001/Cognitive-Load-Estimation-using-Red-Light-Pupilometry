# Cognitive Load Estimation using Red‑Light Pupilometry

A **research‑oriented Python project** that estimates **cognitive load** by combining **standardized cognitive tasks** with **real‑time pupilometry under red‑light illumination**.

The system is designed with a **modular experiment architecture**: cognitive tasks and pupil measurement run independently and are synchronized using timestamps for offline analysis.

This project is suitable for **MTech/PG research, human–computer interaction (HCI), neuroergonomics, and human–robot interaction studies**.

**Web app:** https://preeti-0001.github.io/Cognitive-Load-Estimation-using-Red-Light-Pupilometry/
Try short versions of the tasks in your browser, and chart the log files from your own sessions.

---

## System Overview

**Flow of Experiment**

1. Experiment overview & instructions
   <img width="1028" height="766" alt="" src="https://github.com/user-attachments/assets/983eba60-d61b-4ecd-a309-9749043293f8" />
3. Pupil tracking check on the overview screen
4. Practice round with a few trials of each task (can be repeated)
5. Cognitive tasks presented in random order, with a new baseline before each level
6. Continuous pupil measurement in the background
7. Timestamped logs for task events and pupil data
8. Post‑session visualization of pupil response

Cognitive tasks and pupilometry are **decoupled** to ensure robustness and clean data logging.

---

## Cognitive Tasks

Task order, and level order within each task, are **randomized** per session so that
fatigue is not mixed up with difficulty. The order is recorded in the task log. Each level includes:

* Level description
* Start / Quit option
* Baseline fixation (+): 2 sec to settle, then 3 sec of baseline measurement
* Task execution

### Practice Round

Before the real tasks, participants practice Arithmetic (Low), Stroop (Incongruent),
Digit Span (both directions) and N‑Back (1 and 2). It takes about 2–3 minutes, has no
baselines, and is marked `practice` in the task log. Exclude these rows from analysis.

### 1. N‑Back Task (Working Memory)

| Level  | Description                           | Estimated Time |
| ------ | ------------------------------------- | -------------- |
| 0‑Back | Press space when letter **X** appears | ~45 sec        |
| 1‑Back | Match previous letter                 | ~45 sec        |
| 2‑Back | Match letter from two steps back      | ~45 sec        |
| 3‑Back | Match letter from three steps back    | ~45 sec        |

**Total:** ~3 minutes
<img width="1028" height="766" alt="image" src="https://github.com/user-attachments/assets/3e8b1ed2-1c78-4aa6-b96c-c6f38154a0c9" />

---

Each level has 15 letters, exactly 5 of them targets.

### 2. Mental Arithmetic (Cognitive Processing Load)

| Level | Description          | Estimated Time |
| ----- | -------------------- | -------------- |
| Low   | One‑digit addition   | ~40 sec        |
| High  | Two‑digit addition with carry | ~40 sec |

**Total:** ~1.5 minutes
<img width="1028" height="766" alt="image" src="https://github.com/user-attachments/assets/5df57d29-2950-4d3e-a23a-773f2c73e335" />

---

Each level has 8 problems, with up to 8 seconds per answer.

### 3. Stroop Test (Selective Attention)

| Level       | Description                   | Estimated Time |
| ----------- | ----------------------------- | -------------- |
| Congruent   | Word matches ink color        | ~45 sec        |
| Incongruent | Word conflicts with ink color | ~45 sec        |

**Total:** ~1.5 minutes
<img width="1028" height="766" alt="image" src="https://github.com/user-attachments/assets/5b6c3443-133e-40cc-82d5-dd5d7f734606" />

---

### 4. Digit Span (Short‑Term Memory)

| Level    | Description                    | Estimated Time |
| -------- | ------------------------------ | -------------- |
| Forward  | Recall digits in order         | ~40 sec        |
| Backward | Recall digits in reverse order | ~40 sec        |

**Total:** ~1.5 minutes
<img width="1028" height="766" alt="image" src="https://github.com/user-attachments/assets/c5295c34-cc51-4dd9-86e5-3ca0e6fdcc9f" />

---

Each level has 4 sequences of 5 different digits.

### ⏱ Total Experiment Duration

**Approximately 11–13 minutes per participant, including practice** (excluding setup time).

---

## Red‑Light Pupilometry Module

Implemented in `red_light_pupil_detector.py`.

### Why Red Light?

* Minimizes involuntary pupil light reflex
* Standard practice in pupillometry experiments
* Provides stable baseline during cognitive load measurement

### Detection Pipeline

* MediaPipe Face Mesh for eye & iris landmarks
* Red channel extraction (green/blue treated as noise)
* Iris region resampled to a fixed size for sub‑pixel measurement
* Gaussian smoothing for sensor noise
* Otsu thresholding using only pixels inside the iris
* Morphological filtering for corneal glints and eyelashes
* Size (2–9 mm), circularity and contrast checks for pupil validation

### Poor White Light

`white_light_pupil_detector.py` is a second flow for ordinary rooms with dim, uneven or
reflective white light. Start it with `python cognitive_task.py --light white`. The tasks,
baselines and log files are the same. Only the pupil measurement differs:

* Camera exposure is set for the eyes instead of the whole picture, before the first baseline only. Some cameras do not allow this; then adjust the light
* Dark frames are brightened for finding the face (not for measuring)
* 4 frames are averaged to reduce noise, restarting after blinks or movement
* Reflections are detected and ignored
* The pupil is the circle with the strongest dark‑to‑bright edge, so light from one side matters less
* Red or green channel, whichever shows the pupil better, fixed for each baseline
* Both eyes are measured and averaged; frames where they differ by more than 1 mm are rejected
* Readings that jump around are rejected (`unsteady`)
* Unclear edges are left blank rather than guessed

The preview window shows both eyes enlarged, with the iris in grey and the detected pupil in
green. **Before pressing S, check that the green circle sits on the edge of the pupil** and
that the status stays `ok`. If the pupil itself is hard to see, patterns in the iris can be
mistaken for it.

Pupils also react to white light itself, and this flow cannot remove that effect. Keep the
lighting constant during a session, and check the `brightness` column for changes. Do not
compare pupil sizes between red‑light and white‑light sessions. Very dark irises may show no
visible pupil in white light; use red light for them.

This flow has been checked on synthetic eye images, not against a reference eye tracker.

### Measurement

* Iris diameter used as real‑world scale reference (11.7 mm average)
* Pupil diameter computed in millimeters
* Cognitive load estimated as **percentage deviation from baseline**

> Note: Measurements are intended for **relative cognitive load analysis**, not medical diagnosis.

---

## Project Architecture

```
project/
├── cognitive_task.py              # Experiment flow & cognitive tasks (Pygame)
├── red_light_pupil_detector.py    # Red‑light pupilometry backend (OpenCV)
├── white_light_pupil_detector.py  # Variant for poor white light
├── requirements.txt
├── README.md
├── docs/                         # Web app (GitHub Pages)
├── session_reports/
├──── task_log.csv   # Timestamped task events
├──── pupil_log.csv   # Continuous pupil measurements
└──── pupil_graph.png   # pupil measurement graph

```

* Cognitive tasks and pupil tracking run **independently**
* Pupil detection runs in a **background thread**
* Synchronization is achieved via **timestamps**

---

## Installation

### Requirements

* **Python 3.12 (64‑bit)** recommended; 3.9–3.12 are supported
* Webcam

> ⚠️ Python 3.13 and newer do **not** work, because the required MediaPipe version (0.10.21) has no build for them.

### 1. Create the Virtual Environment

Run these commands in the project folder.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks the activation script, run this first. It only affects the current window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

**Linux / macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

The prompt now starts with `(.venv)`. Check that `python --version` shows 3.12.

### 2. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

Main libraries:

* OpenCV
* MediaPipe
* Pygame
* NumPy
* Matplotlib

---

## How to Run (Recommended)

Activate `.venv` (see Installation) in each new terminal, then run as a Python script (not Jupyter):

```bash
python cognitive_task.py                 # red light
python cognitive_task.py --light white   # ordinary or poor white light
```

> ⚠️ Pygame + OpenCV is **not stable in Jupyter notebooks**. Always use a `.py` script for experiments.

---

## Output Data

### `task_log.csv`

* Timestamp (ms)
* Event type (program, baseline, task and trial start/end)
* Task name and level
* User response, expected response and correctness
* Reaction time (`rt_ms`, blank if there was no response in time)
* `phase`: `practice` or `main` (blank for program start)
* `PROGRAM_START` rows hold the lighting mode in `stimulus`, e.g. `light=white`
* `BASELINE_END` rows hold the baseline pupil size in mm, or `failed`

### `pupil_log.csv`

One row per camera frame:

* `timestamp_ms`: Unix time in ms, same clock as `timestamp_ms` in the task log
* `elapsed_s`: seconds since the detector started
* `status`: `calibrating`, `ok`, `no_face`, `no_pupil` or `too_far` (iris under 18 px wide; move closer). White light adds `too_dark`, `too_bright`, `glare` and `unsteady`
* `pupil_mm`: pupil diameter (blank if not measured)
* `baseline_mm`: baseline measured just before the current level (blank if none)
* `deviation_pct`: deviation from baseline (%)
* `brightness`: mean grey level (0–255) around the eye, white light only. Automatic camera exposure can hide part of a change

Both files from one run share the same session ID in their names.

These logs can be merged offline for:

* Cognitive load analysis
* Statistical evaluation
* Machine learning experiments

The web app charts both files together. They are read on your device and never uploaded.

---

## Web App

The site in `docs/` is plain HTML, CSS and JavaScript with no build step. To preview it locally:

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Then open http://127.0.0.1:8000. To publish it, open **Settings → Pages** on GitHub, choose
**Deploy from a branch**, and select `main` and `/docs`. The task rules in `docs/tasks.js` are
a copy of those in `cognitive_task.py`, so change both together.

---

## Applications

* Cognitive load estimation
* Human–robot interaction
* Operator / driver monitoring
* Neuroergonomics research
* Adaptive user interfaces

---

## Limitations

* Sensitive to lighting conditions
* Webcam quality affects precision
* Single‑eye measurement under red light
* Not intended for medical use

---

## Author

**Preeti Dudi**

M.Tech – Automation & Robotics

Focus Areas: Computer Vision, Robotics, Image Analysis

---

## License

For academic and research use only.
