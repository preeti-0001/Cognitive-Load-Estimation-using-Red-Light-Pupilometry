import pygame
import csv
import random
import string
import time
from datetime import datetime
from red_light_pupil_detector import RedLightPupilDetector
import threading

# ------------------ Start Pupil Detector ------------------

pupil_detector = RedLightPupilDetector()

pupil_thread = threading.Thread(target=pupil_detector.run, daemon=True)
pupil_thread.start()


# ------------------ Setup ------------------
pygame.quit()
pygame.init()
pygame.display.init()
pygame.font.init()

def quit_experiment():
    print("Quitting experiment...")
    pupil_detector.stop()
    pygame.quit()
    raise SystemExit

W, H = 1000, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Cognitive Load Experiment")


W, H = 1000, 700
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Cognitive Load Experiment")

# ------------------ Colors ------------------
BG = (245, 247, 250)
CARD = (255, 255, 255)
TEXT = (30, 30, 30)
MUTED = (120, 120, 120)
ACCENT = (52, 152, 219)
SUCCESS = (46, 204, 113)
ERROR = (231, 76, 60)

# ------------------ Fonts ------------------
TITLE = pygame.font.SysFont("Segoe UI", 50, bold=True)
SUB = pygame.font.SysFont("Segoe UI", 30, bold=True)
BODY = pygame.font.SysFont("Segoe UI", 24)
BIG = pygame.font.SysFont("Segoe UI", 80, bold=True)

# ------------------ Logging ------------------
session_start = datetime.now().strftime("%Y%m%d_%H%M%S")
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
        ]
    )


def log(event, task="", level="", stim="", resp="", correct=""):
    now = datetime.now()
    with open(LOG_FILE, "a", newline="") as f:
        csv.writer(f).writerow(
            [
                now.isoformat(),
                int(time.time() * 1000),
                event,
                task,
                level,
                stim,
                resp,
                correct,
            ]
        )


# ------------------ UI Helpers ------------------


def draw(text, font, color, x, y):
    if not pygame.display.get_init():
        return
    s = font.render(text, True, color)
    r = s.get_rect(center=(x, y))
    screen.blit(s, r)


def wait_key(valid):
    while pygame.get_init():
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                quit_experiment()

            if e.type == pygame.KEYDOWN:
                key = pygame.key.name(e.key)

                if key == "q":
                    quit_experiment()

                if key in valid:
                    return key



def baseline():
    log("BASELINE_START")
    screen.fill(BG)
    draw("+", BIG, TEXT, W // 2, H // 2)

    draw("Relax and focus", BODY, MUTED, W // 2, H // 2 + 70)
    pygame.display.flip()
    pygame.time.wait(1500)
    log("BASELINE_END")


def description_screen(title, desc):
    while True:
        screen.fill(BG)
        draw(title, TITLE, TEXT, W // 2, 120)
        draw(desc, BODY, MUTED, W // 2, 260)
        draw("[S] Start   [Q] quit", BODY, ACCENT, W // 2, 420)
        pygame.display.flip()
        return wait_key(["s", "q"])


# ------------------ N-BACK ------------------
def run_n_back(level):
    task = "N-Back"
    log("TASK_START", task, level)

    letters = [random.choice(string.ascii_uppercase) for _ in range(15)]
    if level > 0:
        for i in range(4):
            idx = random.randint(level, 14)
            letters[idx] = letters[idx - level]

    for i, letter in enumerate(letters):
        is_target = (
            (letter == "X")
            if level == 0
            else i >= level and letter == letters[i - level]
        )
        log("TRIAL_START", task, level, letter)

        screen.fill(BG)
        draw(letter, BIG, TEXT, W // 2, H // 2)
        pygame.display.flip()

        start = time.time()
        pressed = False
        while time.time() - start < 2.5:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    quit_experiment()

                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_q:
                        quit_experiment()
                    if e.key == pygame.K_SPACE:
                        pressed = True


        correct = pressed == is_target
        log("TRIAL_END", task, level, letter, "space" if pressed else "", correct)

        screen.fill(BG)
        draw(
            "✓ Correct" if correct else "✗ Incorrect",
            SUB,
            SUCCESS if correct else ERROR,
            W // 2,
            H // 2,
        )
        pygame.display.flip()
        pygame.time.wait(500)

    log("TASK_END", task, level)


# ------------------ ARITHMETIC ------------------
def run_arithmetic(level):
    task = "Mental Arithmetic"
    log("TASK_START", task, level)

    a, b = random.randint(10, 99), random.randint(10, 99)
    problem = f"{a} + {b}"
    answer = str(a + b)

    log("TRIAL_START", task, level, problem)
    user = ""

    while True:
        screen.fill(BG)
        draw(problem, TITLE, TEXT, W // 2, H // 2)
        draw(user, BIG, ACCENT, W // 2, H // 2 + 90)
        pygame.display.flip()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                quit_experiment()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_q:
                    quit_experiment()
                if e.key == pygame.K_RETURN:
                    break
                elif e.key == pygame.K_BACKSPACE:
                    user = user[:-1]
                else:
                    user += e.unicode
        else:
            continue
        break

    correct = user.strip() == answer
    log("TRIAL_END", task, level, problem, user, correct)

    screen.fill(BG)
    draw(
        "✓ Correct" if correct else f"✗ {answer}",
        SUB,
        SUCCESS if correct else ERROR,
        W // 2,
        H // 2,
    )
    pygame.display.flip()
    pygame.time.wait(2000)

    log("TASK_END", task, level)


# ------------------ STROOP ------------------
def run_stroop(level):
    task = "Stroop Test"
    log("TASK_START", task, level)

    colors = {"red": (231, 76, 60), "green": (46, 204, 113), "blue": (52, 152, 219)}
    keymap = {"r": "red", "g": "green", "b": "blue"}

    for _ in range(15):
        word = random.choice(list(colors))
        ink = word if level == "Congruent" else random.choice(list(colors))
        while level == "Incongruent" and ink == word:
            ink = random.choice(list(colors))

        log("TRIAL_START", task, level, f"{word}/{ink}")
        screen.fill(BG)
        draw(word.upper(), BIG, colors[ink], W // 2, H // 2)
        pygame.display.flip()

        k = wait_key(["r", "g", "b"])
        correct = keymap[k] == ink
        log("TRIAL_END", task, level, word, keymap[k], correct)

        screen.fill(BG)
        draw(
            "✓ Correct" if correct else "✗ Incorrect",
            SUB,
            SUCCESS if correct else ERROR,
            W // 2,
            H // 2,
        )
        pygame.display.flip()
        pygame.time.wait(400)

    log("TASK_END", task, level)


def init_display():
    global screen
    pygame.display.quit()
    pygame.display.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Cognitive Load Experiment")


# ------------------ DIGIT SPAN ------------------
def run_digit_span(level, backward=False):
    task = "Digit Span"
    digits = 5 if backward else 7
    seq = "".join(random.choice(string.digits) for _ in range(digits))

    log("TRIAL_START", task, level, seq)

    for d in seq:
        screen.fill(BG)
        draw(d, BIG, TEXT, W // 2, H // 2)
        pygame.display.flip()
        pygame.time.wait(900)

    user = ""
    prompt = "Type sequence (reverse)" if backward else "Type sequence"
    while True:
        screen.fill(BG)
        draw(prompt, SUB, TEXT, W // 2, 220)
        draw(user, BIG, ACCENT, W // 2, 320)
        pygame.display.flip()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                quit_experiment()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_q:
                    quit_experiment()
                if e.key == pygame.K_RETURN:
                    break
                elif e.key == pygame.K_BACKSPACE:
                    user = user[:-1]
                else:
                    user += e.unicode
        else:
            continue
        break

    correct_seq = seq[::-1] if backward else seq
    correct = user.strip() == correct_seq
    log("TRIAL_END", task, level, seq, user, correct)

    screen.fill(BG)
    draw(
        "✓ Correct" if correct else f"✗ {correct_seq}",
        SUB,
        SUCCESS if correct else ERROR,
        W // 2,
        H // 2,
    )
    pygame.display.flip()
    pygame.time.wait(2000)


# ------------------ EXPERIMENT FLOW ------------------
def run_task_sequence():
    init_display()
    tasks = [
        (
            "Arithmetic",
            [
                ("Low", "Simple addition", lambda: run_arithmetic("Low")),
                ("High", "Two-digit addition", lambda: run_arithmetic("High")),
            ],
        ),
        (
            "Stroop",
            [
                ("Congruent", "Word matches color", lambda: run_stroop("Congruent")),
                (
                    "Incongruent",
                    "Word conflicts with color",
                    lambda: run_stroop("Incongruent"),
                ),
            ],
        ),
        (
            "Digit Span",
            [
                ("Forward", "Recall digits", lambda: run_digit_span("Forward")),
                (
                    "Backward",
                    "Recall digits in reverse",
                    lambda: run_digit_span("Backward", True),
                ),
            ],
        ),
        (
            "N-Back",
            [
                ("Level 0", "Press SPACE when letter is X", lambda: run_n_back(0)),
                ("Level 1", "Match previous letter", lambda: run_n_back(1)),
                ("Level 2", "Match two-back letter", lambda: run_n_back(2)),
                ("Level 3", "Match three-back letter", lambda: run_n_back(3)),
            ],
        )
    ]

    for task, levels in tasks:
        for lvl, desc, func in levels:
            key = description_screen(f"{task} – {lvl}", desc)
            if key == "b":
                return
            baseline()
            func()


def experiment_overview():
    init_display()
    while True:
        screen.fill(BG)

        draw("Cognitive Load Experiment", TITLE, TEXT, W // 2, 80)

        overview_text = [
            "This experiment measures cognitive load using standard tasks",
            "while pupil dilation is recorded continuously.",
            "",
            "Tasks increase in difficulty and are presented sequentially.",
            "A short baseline (+) is shown before each level.",
            "",
            "Estimated Duration:",
            "• N-Back (0–3): ~3 minutes",
            "• Mental Arithmetic: ~1.5 minutes",
            "• Stroop Test: ~1.5 minutes",
            "• Digit Span: ~1.5 minutes",
            "",
            "Total experiment time: ~8–9 minutes",
        ]

        y = 160
        for line in overview_text:
            draw(line, BODY, MUTED, W // 2, y)
            y += 30

        draw("[S] Start Experiment  [Q] Quit", BODY, ACCENT, W // 2, 560)

        pygame.display.flip()
        key = wait_key(["s", "q"])

        if key == "s":
            return
        elif key == "q":
            pygame.quit()
            exit()


# ------------------ RUN ------------------
if __name__ == "__main__":
    experiment_overview()
    log("PROGRAM_START")
    run_task_sequence()
    log("PROGRAM_END")
    pygame.quit()

pupil_detector.stop()
pupil_thread.join()   # WAIT until graph is saved
