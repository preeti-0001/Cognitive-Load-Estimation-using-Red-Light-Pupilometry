# Cognitive Load Estimation using Red‑Light Pupilometry

A **research‑oriented Python project** that estimates **cognitive load** by combining **standardized cognitive tasks** with **real‑time pupilometry under red‑light illumination**.

The system is designed with a **modular experiment architecture**: cognitive tasks and pupil measurement run independently and are synchronized using timestamps for offline analysis.

This project is suitable for **MTech/PG research, human–computer interaction (HCI), neuroergonomics, and human–robot interaction studies**.

---

## System Overview

**Flow of Experiment**

1. Experiment overview & instructions
   <img width="1028" height="766" alt="" src="https://github.com/user-attachments/assets/983eba60-d61b-4ecd-a309-9749043293f8" />
3. Red‑light pupil calibration (baseline)
4. Cognitive tasks presented sequentially (increasing difficulty)
5. Continuous pupil measurement in the background
6. Timestamped logs for task events and pupil data
7. Post‑session visualization of pupil response

Cognitive tasks and pupilometry are **decoupled** to ensure robustness and clean data logging.

---

## Cognitive Tasks

All tasks are presented **sequentially by level**. Each level includes:

* Level description
* Start / Back option
* Baseline fixation (+)
* Task execution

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

### 2. Mental Arithmetic (Cognitive Processing Load)

| Level | Description          | Estimated Time |
| ----- | -------------------- | -------------- |
| Low   | Simple arithmetic    | ~40 sec        |
| High  | Two‑digit arithmetic | ~40 sec        |

**Total:** ~1.5 minutes
<img width="1028" height="766" alt="image" src="https://github.com/user-attachments/assets/5df57d29-2950-4d3e-a23a-773f2c73e335" />

---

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

### ⏱ Total Experiment Duration

**Approximately 8–9 minutes per participant** (excluding setup time).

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
* CLAHE contrast enhancement
* Gaussian smoothing for sensor noise
* Otsu adaptive thresholding
* Morphological closing for corneal glint removal
* Contour + circularity filtering for pupil validation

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
├── requirements.txt
├── README.md
├── session_reports/
├──── task_log.csv   # Timestamped task events
├──── pupil_log.csv   # Continuous pupil measurements
└──── pupil_graph.csv   # pupil measurement graph

```

* Cognitive tasks and pupil tracking run **independently**
* Pupil detection runs in a **background thread**
* Synchronization is achieved via **timestamps**

---

## Installation

### Requirements

* Python 3.8+
* Webcam

### Install Dependencies

```bash
pip install -r requirements.txt
```

Main libraries:

* OpenCV
* MediaPipe
* Pygame
* NumPy
* Matplotlib

---

## How to Run (Recommended)

Run as a Python script (not Jupyter):

```bash
python cognitive_task.py
```

> ⚠️ Pygame + OpenCV is **not stable in Jupyter notebooks**. Always use a `.py` script for experiments.

---

## Output Data

### `task_log.csv`

* Timestamp (ms)
* Event type (task start/end, trial start/end)
* Task name and level
* User response and correctness

### `pupil_log.csv`

* Timestamp (seconds)
* Pupil diameter (mm)
* Baseline pupil size
* Deviation from baseline

These logs can be merged offline for:

* Cognitive load analysis
* Statistical evaluation
* Machine learning experiments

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
* Single‑eye measurement
* Not intended for medical use

---

## Author

**Preeti Dudi**

M.Tech – Automation & Robotics

Focus Areas: Computer Vision, Robotics, Image Analysis

---

## License

For academic and research use only.
