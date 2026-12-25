import cv2
import mediapipe as mp
import numpy as np
import math
import os
import matplotlib

matplotlib.use("Agg")  # the graph is saved from a background thread
import matplotlib.pyplot as plt
import time
from datetime import datetime


class RedLightPupilDetector:
    LIGHT = "Red"
    EXTRA_COLUMNS = []  # added to the end of each pupil log row

    def __init__(self, session_id=None, auto_calibrate=True):
        # ---------------- Session Metadata ----------------
        self.session_start = datetime.now()
        self.session_id = session_id or self.session_start.strftime(
            "%Y%m%d_%H%M%S"
        )
        self.session_status = "aborted"  # default

        # ---------------- Runtime Flags ----------------
        self.running = True
        self.show_preview = True
        self.last_status = "starting"

        # ---------------- MediaPipe ----------------
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.7,
            min_tracking_confidence=0.7,
        )

        # Ring and centre must belong to the same eye: 473 is the centre of
        # the 474-477 ring (468 is the centre of the other eye, 469-472).
        self.LEFT_IRIS = [474, 475, 476, 477]
        self.LEFT_PUPIL_CENTER = 473

        # ---------------- Data ----------------
        self.pupil_sizes = []
        self.timestamps = []
        self.baseline_size = None
        self.baselines = []  # baseline in use for each entry of pupil_sizes

        # ---------------- Calibration ----------------
        # auto_calibrate: use the first CALIBRATION_FRAMES measurements.
        # Otherwise the caller marks each period with begin/end_baseline().
        self.auto_calibrate = auto_calibrate
        self.calibrating = auto_calibrate
        self.calibration_data = []
        self.CALIBRATION_FRAMES = 50
        self.MIN_BASELINE_FRAMES = 10
        self.start_time = time.time()

        # ---------------- Constants ----------------
        self.AVG_IRIS_DIAMETER_MM = 11.7
        self.MIN_PUPIL_MM = 2.0
        self.MAX_PUPIL_MM = 9.0
        self.MIN_IRIS_PX = 18  # smaller irises give false readings
        self.IRIS_WORK_PX = 200  # iris is resampled to this width
        self.MIN_CONTRAST = 8  # grey levels between pupil and iris
        self.MIN_CIRCLE_FILL = 0.8  # contour area / enclosing circle area

        # ---------------- CSV Logging ----------------
        self.log_file = f"session_reports/pupil_log_{self.session_id}.csv"
        os.makedirs("session_reports", exist_ok=True)
        with open(self.log_file, "w") as f:
            columns = "timestamp_ms,elapsed_s,status,pupil_mm,baseline_mm,deviation_pct"
            f.write(",".join([columns, *self.EXTRA_COLUMNS]) + "\n")

    # --------------------------------------------------
    def stop(self, completed=False):
        if completed:
            self.session_status = "completed"
        self.running = False

    # --------------------------------------------------
    def begin_baseline(self):
        self.baseline_size = None
        self.calibration_data = []
        self.calibrating = True

    def end_baseline(self):
        """Set the baseline; return it, or None if too few measurements."""
        self.calibrating = False
        data = list(self.calibration_data)
        if len(data) >= self.MIN_BASELINE_FRAMES:
            self.baseline_size = float(np.median(data))
        return self.baseline_size

    # --------------------------------------------------
    def log_sample(
        self, frame_time, status, pupil_mm=None, baseline=None, deviation=None
    ):
        """Write one row per camera frame; unmeasured values are left blank."""

        def fmt(value):
            return "" if value is None else f"{value:.4f}"

        with open(self.log_file, "a") as f:
            f.write(
                f"{int(frame_time * 1000)},{frame_time - self.start_time:.3f},"
                f"{status},{fmt(pupil_mm)},{fmt(baseline)},{fmt(deviation)}"
                + "".join(f",{fmt(value)}" for value in self.extra_values())
                + "\n"
            )

    # ---------------- Overridden for other lighting ----------------
    def prepare_face_image(self, rgb):
        """Return the image used to find the face."""
        return rgb

    def configure_camera(self, cap):
        # The usual 640x480 default leaves too few pixels across the iris.
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    def adjust_camera(self, cap):
        """Called after every measured frame."""

    def restore_camera(self, cap):
        """Called before the camera is released."""

    def preview_image(self, frame):
        """Return the image for the preview window."""
        return frame

    def extra_values(self):
        """Return this frame's values for EXTRA_COLUMNS."""
        return []

    def tracking_lost(self):
        """Called for frames without a face."""

    # --------------------------------------------------
    def iris_patch(self, image, iris_center, iris_px):
        """Resample the iris to a fixed size, so nothing depends on distance."""
        size = self.IRIS_WORK_PX
        scale = size / iris_px
        mid = (size - 1) / 2
        to_frame = np.float32(
            [
                [1 / scale, 0, iris_center[0] - mid / scale],
                [0, 1 / scale, iris_center[1] - mid / scale],
            ]
        )
        return cv2.warpAffine(
            image,
            to_frame,
            (size, size),
            flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )

    # --------------------------------------------------
    def detect_pupil(self, frame, iris_center, iris_px):
        """Return the pupil diameter in (sub-pixel) frame pixels, or None.

        iris_center and iris_px are the float iris centre and diameter.
        """
        if iris_px < self.MIN_IRIS_PX:
            return None

        size = self.IRIS_WORK_PX
        red = self.iris_patch(frame[:, :, 2], iris_center, iris_px)
        blurred = cv2.GaussianBlur(red, (9, 9), 0)

        # Threshold only pixels inside the iris; skin and sclera are ignored.
        mask = np.zeros((size, size), np.uint8)
        cv2.circle(mask, (size // 2, size // 2), int(size * 0.45), 255, -1)
        # Pick the level from the central band, which eyelids rarely cover, and
        # cap glints; bright skin would otherwise hide the pupil in dark irises.
        band = np.zeros_like(mask)
        band[int(size * 0.25) : int(size * 0.75)] = 255
        inside = blurred[(mask > 0) & (band > 0)]
        inside = np.minimum(inside, int(np.percentile(inside, 90))).astype(np.uint8)
        level, _ = cv2.threshold(
            inside.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
        )
        dark = np.where((blurred <= level) & (mask > 0), 255, 0).astype(np.uint8)

        # Remove corneal glints and thin eyelashes.
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, kernel)
        dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contours:
            return None
        cnt = max(contours, key=cv2.contourArea)

        # Filled pixel count, so glints inside the pupil do not shrink it.
        pupil = np.zeros_like(mask)
        cv2.drawContours(pupil, [cnt], -1, 255, -1)
        area = cv2.countNonZero(pupil)
        diameter = 2 * math.sqrt(area / math.pi)

        diameter_mm = diameter / size * self.AVG_IRIS_DIAMETER_MM
        if not self.MIN_PUPIL_MM <= diameter_mm <= self.MAX_PUPIL_MM:
            return None

        _, radius = cv2.minEnclosingCircle(cnt)
        if area < self.MIN_CIRCLE_FILL * math.pi * radius**2:
            return None

        iris_only = (mask > 0) & (band > 0) & (pupil == 0)
        contrast = np.median(blurred[iris_only]) - np.median(blurred[pupil > 0])
        if contrast < self.MIN_CONTRAST:
            return None

        return diameter / (size / iris_px)

    # --------------------------------------------------
    def run(self):
        cap = cv2.VideoCapture(0)
        self.configure_camera(cap)

        if not cap.isOpened():
            self.last_status = "no_camera"
            print("ERROR: webcam could not be opened. No pupil data is recorded.")
            return

        try:
            self._track(cap)
        finally:
            self.restore_camera(cap)
            cap.release()
            cv2.destroyAllWindows()

        self.save_session_plot()

    # --------------------------------------------------
    def measure(self, frame, landmarks):
        """Return (status, pupil diameter in mm or None) for one frame."""
        h, w = frame.shape[:2]
        # Horizontal diameter: eyelids rarely cover these two points.
        p_a, p_b = landmarks[self.LEFT_IRIS[0]], landmarks[self.LEFT_IRIS[2]]
        p_ctr = landmarks[self.LEFT_PUPIL_CENTER]
        iris_px = math.hypot((p_a.x - p_b.x) * w, (p_a.y - p_b.y) * h)

        # Landmark coordinates count from the pixel edge, not its centre.
        center = (p_ctr.x * w - 0.5, p_ctr.y * h - 0.5)
        pupil_px = self.detect_pupil(frame, center, iris_px)
        if iris_px < self.MIN_IRIS_PX:
            return "too_far", None
        if pupil_px is None:
            return "no_pupil", None
        return "ok", pupil_px * self.AVG_IRIS_DIAMETER_MM / iris_px

    # --------------------------------------------------
    def _track(self, cap):
        """Measure every camera frame until the session is stopped."""
        window = "Cognitive Load Monitor (Do not focus)"
        window_open = False

        print(f"Starting Webcam ({self.LIGHT} Light Pupilometry)")
        print("Press 'r' to recalibrate | 'q' to quit")

        while cap.isOpened() and self.running:
            success, frame = cap.read()
            if not success:
                self.last_status = "no_frame"
                time.sleep(0.01)
                continue
            frame_time = time.time()  # same clock as the task log

            frame = cv2.flip(frame, 1)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self.face_mesh.process(self.prepare_face_image(rgb))

            status, current_mm, deviation = "no_face", None, None
            baseline = None
            if results.multi_face_landmarks:
                landmarks = results.multi_face_landmarks[0].landmark
                status, current_mm = self.measure(frame, landmarks)
            else:
                self.tracking_lost()

            if current_mm is not None and self.calibrating:
                status = "calibrating"
                self.calibration_data.append(current_mm)
            elif current_mm is not None:
                status = "ok"
                baseline = self.baseline_size
                if baseline is not None:
                    deviation = (current_mm - baseline) / baseline * 100
                self.baselines.append(np.nan if baseline is None else baseline)
                self.pupil_sizes.append(current_mm)
                self.timestamps.append(frame_time - self.start_time)

            self.last_status = status
            self.log_sample(frame_time, status, current_mm, baseline, deviation)
            self.adjust_camera(cap)

            if (
                self.auto_calibrate
                and self.calibrating
                and len(self.calibration_data) >= self.CALIBRATION_FRAMES
            ):
                self.end_baseline()
                print(f"Baseline calibrated: {self.baseline_size:.2f} mm")

            if not self.show_preview:
                if window_open:
                    cv2.destroyAllWindows()
                    cv2.waitKey(1)
                    window_open = False
                continue

            cv2.imshow(window, self.preview_image(frame))
            cv2.setWindowProperty(window, cv2.WND_PROP_TOPMOST, 0)
            window_open = True

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                print("Session aborted by user.")
                self.last_status = "stopped"
                break

            elif key == ord("r") and self.auto_calibrate:
                print("Recalibrating baseline...")
                self.pupil_sizes.clear()
                self.timestamps.clear()
                self.baselines.clear()
                self.begin_baseline()

    # --------------------------------------------------
    def save_session_plot(self):
        if not self.pupil_sizes:
            print("No pupil data to save.")
            return

        plt.figure(figsize=(10, 5))
        plt.plot(
            self.timestamps, self.pupil_sizes, label="Pupil Size (mm)", color="#2ecc71"
        )

        if not np.all(np.isnan(self.baselines)):
            plt.step(
                self.timestamps,
                self.baselines,
                where="post",
                color="red",
                linestyle="--",
                label="Baseline (mm)",
            )

        plt.title(
            f"Pupilometry Session ({self.LIGHT} Light)\n"
            f"Session ID: {self.session_id} | Status: {self.session_status}"
        )
        plt.xlabel("Time (seconds)")
        plt.ylabel("Pupil Diameter (mm)")
        plt.legend()
        plt.grid(alpha=0.3)

        filename = (
            f"session_reports/pupil_graph_{self.session_id}_{self.session_status}.png"
        )
        plt.tight_layout()
        plt.savefig(filename, dpi=200)
        plt.close()

        print(f"Session graph saved: {filename}")


# ---------------- RUN ----------------
if __name__ == "__main__":
    detector = RedLightPupilDetector()
    detector.run()
