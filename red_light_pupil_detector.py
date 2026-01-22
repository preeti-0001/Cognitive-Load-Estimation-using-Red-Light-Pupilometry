import cv2
import mediapipe as mp
import numpy as np
import math
import matplotlib.pyplot as plt
import time
from datetime import datetime


class RedLightPupilDetector:
    def __init__(self):
        # ---------------- Session Metadata ----------------
        self.session_start = datetime.now()
        self.session_id = self.session_start.strftime("%Y%m%d_%H%M%S")
        self.session_status = "aborted"  # default

        # ---------------- Runtime Flags ----------------
        self.running = False

        # ---------------- MediaPipe ----------------
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.7,
            min_tracking_confidence=0.7,
        )

        self.LEFT_IRIS = [474, 475, 476, 477]
        self.LEFT_PUPIL_CENTER = 468

        # ---------------- Data ----------------
        self.pupil_sizes = []
        self.timestamps = []
        self.baseline_size = None

        # ---------------- Calibration ----------------
        self.calibration_data = []
        self.is_calibrated = False
        self.CALIBRATION_FRAMES = 50
        self.start_time = time.time()

        # ---------------- Constants ----------------
        self.AVG_IRIS_DIAMETER_MM = 11.7

        # ---------------- CSV Logging ----------------
        self.log_file = f"session_reports/pupil_log_{self.session_id}.csv"
        with open(self.log_file, "w") as f:
            f.write("timestamp,pupil_mm,baseline_mm,deviation\n")

    # --------------------------------------------------
    def stop(self):
        self.running = False

    # --------------------------------------------------
    def detect_pupil_red_light(self, eye_roi):
        try:
            _, _, red = cv2.split(eye_roi)
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
            enhanced = clahe.apply(red)
            blurred = cv2.GaussianBlur(enhanced, (9, 9), 0)
            _, threshold = cv2.threshold(
                blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
            )

            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            closed = cv2.morphologyEx(threshold, cv2.MORPH_CLOSE, kernel)

            contours, _ = cv2.findContours(
                closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            contours = sorted(contours, key=cv2.contourArea, reverse=True)

            roi_area = eye_roi.shape[0] * eye_roi.shape[1]

            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < 0.02 * roi_area or area > 0.6 * roi_area:
                    continue

                perimeter = cv2.arcLength(cnt, True)
                if perimeter == 0:
                    continue

                circularity = 4 * math.pi * area / (perimeter**2)
                if circularity > 0.5:
                    (x, y), radius = cv2.minEnclosingCircle(cnt)
                    return radius * 2, (int(x), int(y)), closed

            return None, None, closed

        except Exception:
            return None, None, None

    # --------------------------------------------------
    def run(self):
        cap = cv2.VideoCapture(0)
        self.running = True

        print("Starting Webcam (Red Light Pupilometry)")
        print("Press 'r' to recalibrate | 'q' to quit")

        while cap.isOpened() and self.running:
            success, frame = cap.read()
            if not success:
                continue

            frame = cv2.flip(frame, 1)
            h, w, _ = frame.shape
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = self.face_mesh.process(rgb)

            if results.multi_face_landmarks:
                lm = results.multi_face_landmarks[0].landmark
                p_top = lm[self.LEFT_IRIS[1]]
                p_bot = lm[self.LEFT_IRIS[3]]
                p_ctr = lm[self.LEFT_PUPIL_CENTER]

                cx, cy = int(p_ctr.x * w), int(p_ctr.y * h)
                iris_px = abs(int(p_top.y * h) - int(p_bot.y * h))
                px_to_mm = self.AVG_IRIS_DIAMETER_MM / iris_px if iris_px > 0 else 0

                roi = int(iris_px * 1.5)
                y1, y2 = max(0, cy - roi), min(h, cy + roi)
                x1, x2 = max(0, cx - roi), min(w, cx + roi)

                eye_roi = frame[y1:y2, x1:x2]
                if eye_roi.size > 0:
                    pupil_px, center, _ = self.detect_pupil_red_light(eye_roi)
                    if pupil_px:
                        current_mm = pupil_px * px_to_mm
                        elapsed = time.time() - self.start_time

                        if not self.is_calibrated:
                            self.calibration_data.append(current_mm)
                            if len(self.calibration_data) >= self.CALIBRATION_FRAMES:
                                self.baseline_size = np.mean(self.calibration_data)
                                self.is_calibrated = True
                                print(
                                    f"Baseline calibrated: {self.baseline_size:.2f} mm"
                                )
                        else:
                            deviation = (
                                (current_mm - self.baseline_size) / self.baseline_size
                            ) * 100
                            self.pupil_sizes.append(current_mm)
                            self.timestamps.append(elapsed)

                            with open(self.log_file, "a") as f:
                                f.write(
                                    f"{elapsed},{current_mm},{self.baseline_size},{deviation}\n"
                                )

            cv2.imshow("Cognitive Load Monitor (Do not focus)", frame)
            cv2.setWindowProperty(
                "Cognitive Load Monitor (Do not focus)", cv2.WND_PROP_TOPMOST, 0
            )

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                print("Session aborted by user.")
                self.session_status = "aborted"
                break

            elif key == ord("r"):
                print("Recalibrating baseline...")
                self.calibration_data.clear()
                self.pupil_sizes.clear()
                self.timestamps.clear()
                self.start_time = time.time()
                self.is_calibrated = False

        cap.release()
        cv2.destroyAllWindows()

        if self.is_calibrated:
            self.session_status = "completed"

        self.save_session_plot()

    # --------------------------------------------------
    def save_session_plot(self):
        if not self.pupil_sizes:
            print("No pupil data to save.")
            return

        plt.figure(figsize=(10, 5))
        plt.plot(
            self.timestamps, self.pupil_sizes, label="Pupil Size (mm)", color="#2ecc71"
        )

        if self.baseline_size:
            plt.axhline(
                y=self.baseline_size,
                color="red",
                linestyle="--",
                label=f"Baseline ({self.baseline_size:.2f} mm)",
            )

        plt.title(
            f"Pupilometry Session\n"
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
