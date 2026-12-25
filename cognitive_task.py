import argparse
import csv
import random
import string
import threading
import time
from datetime import datetime

import pygame

from red_light_pupil_detector import RedLightPupilDetector
from white_light_pupil_detector import WhiteLightPupilDetector

# ------------------ Experiment Settings ------------------
SETTLE_MS = 2000  # fixation before the baseline is measured
BASELINE_MS = 3000

N_BACK_TRIALS = 15  # one third of the letters are targets
N_BACK_TRIAL_MS = 2500

ARITHMETIC_TRIALS = 8
ARITHMETIC_TIMEOUT_MS = 8000

STROOP_TRIALS = 15

DIGIT_SPAN_TRIALS = 4
DIGIT_SPAN_LENGTH = 5  # same for both directions, so only direction differs
DIGIT_ON_MS = 800
DIGIT_GAP_MS = 200  # blank between digits
DIGIT_SPAN_TIMEOUT_MS = 15000

FEEDBACK_MS = 500
ANSWER_FEEDBACK_MS = 1000

# Practice round: (task, level, number of trials), always in this order
PRACTICE = [
    ("Mental Arithmetic", "Low", 2),
    ("Stroop Test", "Incongruent", 4),
    ("Digit Span", "Forward", 1),
    ("Digit Span", "Backward", 1),
    ("N-Back", 1, 9),
    ("N-Back", 2, 9),
]

# ------------------ Colors ------------------
# Dark background, and every text color has the same luminance as TEXT, so
# screen light does not change the pupil size between conditions.
BG = (40, 40, 40)
TEXT = (140, 140, 140)
STROOP_COLORS = {"red": (255, 71, 68), "green": (39, 159, 89), "blue": (63, 137, 255)}

# ------------------ Setup ------------------
DETECTORS = {"red": RedLightPupilDetector, "white": WhiteLightPupilDetector}
parser = argparse.ArgumentParser(description="Cognitive load experiment")
parser.add_argument(
    "--light",
    choices=DETECTORS,
    default="red",
    help="room lighting: red (default), or white for ordinary or poor white light",
)
light = parser.parse_args().light

# One session ID for both logs, so their files can be paired.
session_start = datetime.now().strftime("%Y%m%d_%H%M%S")
pupil_detector = DETECTORS[light](session_id=session_start, auto_calibrate=False)
pupil_thread = threading.Thread(target=pupil_detector.run, daemon=True)

pygame.init()
W, H = 1000, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Cognitive Load Experiment")

TITLE = pygame.font.SysFont("Segoe UI", 50, bold=True)
SUB = pygame.font.SysFont("Segoe UI", 30, bold=True)
BODY = pygame.font.SysFont("Segoe UI", 24)
BIG = pygame.font.SysFont("Segoe UI", 80, bold=True)

# ------------------ Logging ------------------
LOG_FILE = f"session_reports/task_log_{session_start}.csv"
with open(LOG_FILE, "w", newline="") as f:
    csv.writer(f).writerow(
        [
            "timestamp_iso",
            "timestamp_ms",
            "event_type",
            "task",
            "level",
            "stimulus",
            "response",
            "correct",
            "expected",
            "rt_ms",
            "phase",
        ]
    )

phase = ""  # "practice" or "main", written to every log row


def log(
    event, task="", level="", stim="", resp="", correct="", expected="", rt_ms=None
):
    now = datetime.now()
    with open(LOG_FILE, "a", newline="") as f:
        csv.writer(f).writerow(
            [
                now.isoformat(),
                int(now.timestamp() * 1000),
                event,
                task,
                level,
                stim,
                resp,
                correct,
                expected,
                "" if rt_ms is None else round(rt_ms),
                phase,
            ]
        )


# ------------------ Helpers ------------------
def finish(completed):
    """Stop tracking, wait for the graph to be saved, and close the window."""
    log("PROGRAM_END" if completed else "PROGRAM_ABORTED")
    pupil_detector.stop(completed=completed)
    if pupil_thread.is_alive():
        pupil_thread.join()
    pygame.quit()


def quit_experiment():
    print("Quitting experiment...")
    finish(completed=False)
    raise SystemExit


def key_presses():
    """Return new key presses; Q or closing the window quits."""
    pygame.time.wait(5)  # leaves the CPU to the pupil thread
    presses = []
    for e in pygame.event.get():
        if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_q):
            quit_experiment()
        if e.type == pygame.KEYDOWN:
            presses.append(e)
    return presses


def pause(ms):
    """Wait, discarding keys so they cannot count towards the next response."""
    start = time.perf_counter()
    while (time.perf_counter() - start) * 1000 < ms:
        key_presses()


def draw(text, font, x, y, color=TEXT):
    s = font.render(text, True, color)
    screen.blit(s, s.get_rect(center=(x, y)))


def show(text="", font=BIG, color=TEXT):
    screen.fill(BG)
    if text:
        draw(text, font, W // 2, H // 2, color)
    pygame.display.flip()


def wait_key(valid):
    """Return the first valid key and its reaction time in ms."""
    start = time.perf_counter()
    while True:
        for e in key_presses():
            key = pygame.key.name(e.key)
            if key in valid:
                return key, (time.perf_counter() - start) * 1000


def type_number(prompt, timeout_ms):
    """Return the typed digits and the time to Enter (None on timeout)."""
    start = time.perf_counter()
    user = ""
    while True:
        screen.fill(BG)
        draw(prompt, TITLE, W // 2, H // 2 - 60)
        draw(user, BIG, W // 2, H // 2 + 60)
        pygame.display.flip()
        for e in key_presses():
            if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if user:
                    return user, (time.perf_counter() - start) * 1000
            elif e.key == pygame.K_BACKSPACE:
                user = user[:-1]
            elif e.unicode and e.unicode in string.digits:
                user += e.unicode
        if (time.perf_counter() - start) * 1000 >= timeout_ms:
            return user, None


def baseline(task, level):
    show("+")
    pause(SETTLE_MS)
    log("BASELINE_START", task, level)
    pupil_detector.begin_baseline()
    pause(BASELINE_MS)
    size = pupil_detector.end_baseline()
    log("BASELINE_END", task, level, resp="failed" if size is None else f"{size:.4f}")


def description_screen(title, desc):
    screen.fill(BG)
    draw(title, TITLE, W // 2, 120)
    for i, line in enumerate(desc):
        draw(line, BODY, W // 2, 260 + 35 * i)
    draw("[S] Start   [Q] Quit", BODY, W // 2, 450)
    pygame.display.flip()
    wait_key(["s"])


# ------------------ N-BACK ------------------
def make_n_back_letters(level, trials):
    """Return letters and target flags; exactly one third are targets."""
    targets = set(random.sample(range(level, trials), trials // 3))
    letters = []
    for i in range(trials):
        match = "X" if level == 0 else letters[i - level] if i >= level else None
        if i in targets:
            letters.append(match)
        else:
            letters.append(
                random.choice([c for c in string.ascii_uppercase if c != match])
            )
    return letters, [i in targets for i in range(trials)]


def run_n_back(task, level, trials=N_BACK_TRIALS):
    letters, targets = make_n_back_letters(level, trials)
    for letter, is_target in zip(letters, targets):
        log("TRIAL_START", task, level, letter)
        show(letter)

        start = time.perf_counter()
        rt = None
        while (time.perf_counter() - start) * 1000 < N_BACK_TRIAL_MS:
            for e in key_presses():
                if e.key == pygame.K_SPACE and rt is None:
                    rt = (time.perf_counter() - start) * 1000

        pressed = rt is not None
        correct = pressed == is_target
        log(
            "TRIAL_END",
            task,
            level,
            letter,
            "space" if pressed else "",
            correct,
            "space" if is_target else "",
            rt,
        )
        show("Correct" if correct else "Incorrect", SUB)
        pause(FEEDBACK_MS)


# ------------------ ARITHMETIC ------------------
def make_arithmetic_problem(level):
    if level == "Low":
        return random.randint(1, 9), random.randint(1, 9)
    while True:
        a, b = random.randint(11, 99), random.randint(11, 99)
        if a % 10 + b % 10 >= 10:  # needs a carry
            return a, b


def run_arithmetic(task, level, trials=ARITHMETIC_TRIALS):
    for _ in range(trials):
        a, b = make_arithmetic_problem(level)
        problem, answer = f"{a} + {b}", str(a + b)

        log("TRIAL_START", task, level, problem)
        user, rt = type_number(problem, ARITHMETIC_TIMEOUT_MS)
        correct = rt is not None and user == answer
        log("TRIAL_END", task, level, problem, user, correct, answer, rt)

        show("Correct" if correct else f"Answer: {answer}", SUB)
        pause(ANSWER_FEEDBACK_MS)


# ------------------ STROOP ------------------
def run_stroop(task, level, trials=STROOP_TRIALS):
    keymap = {"r": "red", "g": "green", "b": "blue"}
    for _ in range(trials):
        word = random.choice(list(STROOP_COLORS))
        ink = word
        if level == "Incongruent":
            ink = random.choice([c for c in STROOP_COLORS if c != word])

        stim = f"{word}/{ink}"
        log("TRIAL_START", task, level, stim)
        show(word.upper(), BIG, STROOP_COLORS[ink])

        key, rt = wait_key(list(keymap))
        correct = keymap[key] == ink
        log("TRIAL_END", task, level, stim, keymap[key], correct, ink, rt)

        show("Correct" if correct else "Incorrect", SUB)
        pause(FEEDBACK_MS)


# ------------------ DIGIT SPAN ------------------
def run_digit_span(task, level, trials=DIGIT_SPAN_TRIALS):
    backward = level == "Backward"
    prompt = "Type in REVERSE order" if backward else "Type in the SAME order"
    for _ in range(trials):
        seq = "".join(random.sample(string.digits, DIGIT_SPAN_LENGTH))
        expected = seq[::-1] if backward else seq

        log("TRIAL_START", task, level, seq)
        for d in seq:
            show(d)
            pause(DIGIT_ON_MS)
            show()
            pause(DIGIT_GAP_MS)

        log("RECALL_START", task, level, seq)
        user, rt = type_number(prompt, DIGIT_SPAN_TIMEOUT_MS)
        correct = rt is not None and user == expected
        log("TRIAL_END", task, level, seq, user, correct, expected, rt)

        show("Correct" if correct else f"Answer: {expected}", SUB)
        pause(ANSWER_FEEDBACK_MS)


# ------------------ EXPERIMENT FLOW ------------------
TYPE_HELP = "Type the answer and press ENTER."
STROOP_HELP = "Press the key for the INK color: R = red, G = green, B = blue"
N_BACK_HELP = "Otherwise, do not press anything."

# task: [(level, instructions, function), ...]
TASKS = {
    "Mental Arithmetic": [
        ("Low", ["Add two one-digit numbers.", TYPE_HELP], run_arithmetic),
        ("High", ["Add two two-digit numbers.", TYPE_HELP], run_arithmetic),
    ],
    "Stroop Test": [
        ("Congruent", ["The word matches its ink color.", STROOP_HELP], run_stroop),
        (
            "Incongruent",
            ["The word does NOT match its ink color.", STROOP_HELP],
            run_stroop,
        ),
    ],
    "Digit Span": [
        (
            "Forward",
            ["Remember the digits, then type them in the same order.", TYPE_HELP],
            run_digit_span,
        ),
        (
            "Backward",
            ["Remember the digits, then type them in reverse order.", TYPE_HELP],
            run_digit_span,
        ),
    ],
    "N-Back": [
        (
            n,
            [f"Press SPACE when the letter {rule}.", N_BACK_HELP],
            run_n_back,
        )
        for n, rule in enumerate(
            [
                "is X",
                "matches the previous letter",
                "matches the letter two steps back",
                "matches the letter three steps back",
            ]
        )
    ],
}


def run_practice():
    """Short round without baselines, repeated until the participant is ready."""
    global phase
    phase = "practice"
    while True:
        for task, level, trials in PRACTICE:
            desc, func = next((d, f) for lvl, d, f in TASKS[task] if lvl == level)
            description_screen(f"Practice: {task} {level}", desc)
            log("TASK_START", task, level)
            func(task, level, trials)
            log("TASK_END", task, level)

        screen.fill(BG)
        draw("Practice finished", TITLE, W // 2, 120)
        draw("The real tasks work the same way, with more trials.", BODY, W // 2, 260)
        draw("Ask the experimenter now if anything is unclear.", BODY, W // 2, 295)
        draw("[S] Start real tasks   [P] Practice again   [Q] Quit", BODY, W // 2, 450)
        pygame.display.flip()
        if wait_key(["s", "p"])[0] == "s":
            return


def run_task_sequence():
    global phase
    phase = "main"
    # Random order of tasks, and of levels within each task, so that fatigue
    # is not mixed up with difficulty.
    for task in random.sample(list(TASKS), len(TASKS)):
        for level, desc, func in random.sample(TASKS[task], len(TASKS[task])):
            description_screen(f"{task}: {level}", desc)
            baseline(task, level)
            log("TASK_START", task, level)
            func(task, level)
            log("TASK_END", task, level)


TRACKING_MESSAGES = {
    "starting": "starting...",
    "ok": "OK",
    "no_face": "face not found",
    "no_pupil": "pupil not found, check the lighting",
    "too_far": "too far away, move closer",
    "too_dark": "too dark, add some light",
    "too_bright": "too bright, dim the light",
    "unsteady": "not steady yet, keep still",
    "glare": "reflection on the eye, move the lamp or screen",
    "no_frame": "NO IMAGE from the camera",
    "no_camera": "NO CAMERA, nothing will be recorded",
    "stopped": "STOPPED, restart the program",
}


def experiment_overview():
    lines = [
        "This experiment measures cognitive load using standard tasks",
        "while pupil dilation is recorded continuously.",
        "",
        "You will first do a short practice round (~2–3 minutes).",
        "The real tasks and difficulty levels appear in random order.",
        "Before each level, look at the + in the middle of the screen.",
        "",
        "N-Back: ~3 minutes",
        "Mental Arithmetic, Stroop Test, Digit Span: ~1.5 minutes each",
        "",
        "Total experiment time: ~11–13 minutes",
    ]
    while True:
        screen.fill(BG)
        draw("Cognitive Load Experiment", TITLE, W // 2, 80)
        for i, line in enumerate(lines):
            draw(line, BODY, W // 2, 160 + 30 * i)
        status = pupil_detector.last_status
        draw(f"Pupil tracking: {TRACKING_MESSAGES[status]}", SUB, W // 2, 510)
        draw("[S] Start Experiment   [Q] Quit", BODY, W // 2, 590)
        pygame.display.flip()
        if any(e.key == pygame.K_s for e in key_presses()):
            return


def main():
    pupil_thread.start()
    experiment_overview()
    pupil_detector.show_preview = False  # its light would affect the pupil
    log("PROGRAM_START", stim=f"light={light}", resp=pupil_detector.last_status)
    run_practice()
    run_task_sequence()
    finish(completed=True)


# ------------------ RUN ------------------
if __name__ == "__main__":
    main()
