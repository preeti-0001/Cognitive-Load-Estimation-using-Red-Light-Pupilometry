"""Pupil detection under poor white light: dim, washed out, uneven or with glare.

Calibration and logging are shared with the red-light detector. The differences:
* the camera exposure is set for the eyes, not for the whole picture
* each eye is averaged over a few frames, then searched for the circle with the
  strongest dark-to-bright step, ignoring reflections
* the two eyes are compared, and readings that jump around are rejected
* the preview shows both eyes enlarged, with the detected pupil drawn on them
"""

import math
import sys
from collections import deque

import cv2
import numpy as np

from red_light_pupil_detector import RedLightPupilDetector

IRIS_WORK_PX = 200  # must match RedLightPupilDetector.IRIS_WORK_PX
IRIS_MM = 11.7


class EyeTracker:
    """Measures the pupil of one eye."""

    MIN_IRIS_PX = 18
    MIN_PUPIL_MM = 1.5  # pupils are smaller in white light
    MAX_PUPIL_MM = 8.0  # beyond this it is the edge of the iris
    AVERAGE_FRAMES = 4
    MAX_FRAME_CHANGE = 0.25  # larger jumps are blinks or movement
    MIN_BRIGHTNESS = 12  # grey levels around the eye
    MAX_BRIGHTNESS = 200  # above this, blame the light if no pupil is found
    MAX_GLARE = 0.35  # share of the iris hidden by reflections
    MIN_STEP_LEVELS = 4  # pupil edge step in grey levels...
    MIN_STEP = 0.04  # ...and relative to iris brightness
    MIN_EDGE_SHARE = 0.9  # share of directions that show the edge
    MIN_EDGE_T = 12.0  # edge step / its standard error
    CHANNEL_FRAMES = 15  # measurements before the channel is fixed
    CHANNEL_CHECK = 10  # frames between looks at the unused channel

    def __init__(self, iris_patch):
        self.iris_patch = iris_patch
        self.patches = deque(maxlen=self.AVERAGE_FRAMES)
        self.failure = "no_pupil"
        self.brightness = None
        self.view = None  # (centre, iris_px, pupil centre, pupil radius)
        # Red suits brown irises, green suits blue ones. Changing channel shifts
        # the measured size slightly, so the choice is fixed for each baseline.
        self.channel = None
        self.channel_scores = {1: deque(maxlen=60), 2: deque(maxlen=60)}
        self.frames = 0
        self._make_polar_maps()

    # --------------------------------------------------
    def _make_polar_maps(self):
        """Sampling positions for circles around each candidate centre."""
        size = IRIS_WORK_PX
        # Only directions near the horizontal: eyelids cover the others.
        side = np.radians(np.arange(-50, 51, 5))
        angles = np.concatenate([side, side + np.pi])
        self.radii = np.arange(6, int(size * 0.45), dtype=np.float32)

        # The pupil is close to, but not exactly at, the iris centre.
        offsets = np.arange(-12, 13, 6)
        self.centers = [(dx, dy) for dy in offsets for dx in offsets]
        mid = (size - 1) / 2
        x = [
            mid + dx + np.outer(np.cos(angles), self.radii) for dx, _ in self.centers
        ]
        y = [
            mid + dy + np.outer(np.sin(angles), self.radii) for _, dy in self.centers
        ]
        self.map_x = np.concatenate(x).astype(np.float32)
        self.map_y = np.concatenate(y).astype(np.float32)
        self.n_angles = len(angles)

        yy, xx = np.mgrid[:size, :size] - mid
        self.iris_mask = np.hypot(xx, yy) < size * 0.45

    # --------------------------------------------------
    def reset(self):
        self.patches.clear()
        self.brightness = None
        self.view = None

    def choose_channel(self):
        scores = {c: np.median(s) for c, s in self.channel_scores.items() if s}
        if scores:
            self.channel = max(scores, key=scores.get)

    # --------------------------------------------------
    def detect(self, frame, iris_center, iris_px):
        """Return the pupil diameter in (sub-pixel) frame pixels, or None."""
        self.view = (iris_center, iris_px, None, None)
        self.brightness = self._eye_brightness(frame, iris_center, iris_px)
        if iris_px < self.MIN_IRIS_PX:
            self.failure = "too_far"
            self.patches.clear()
            return None
        if self.brightness is None or self.brightness < self.MIN_BRIGHTNESS:
            self.failure = "too_dark"
            self.patches.clear()
            return None
        bright = self.brightness > self.MAX_BRIGHTNESS
        self.failure = "too_bright" if bright else "no_pupil"

        patch = self._average(self.iris_patch(frame, iris_center, iris_px))
        if len(self.patches) < self.AVERAGE_FRAMES:
            return None  # too noisy; also skips the frames around a blink
        # Reflections are whitish and far brighter than the iris in all channels.
        low = patch.min(axis=2)
        typical = float(np.median(low[self.iris_mask]))
        glare = low > max(typical * 1.8, typical + 25)
        glare = cv2.dilate(glare.astype(np.uint8), np.ones((9, 9), np.uint8))
        if glare[self.iris_mask].mean() > self.MAX_GLARE:
            self.failure = "glare"
            return None

        # The unused channel is only checked now and then, to save time.
        self.frames += 1
        both = self.channel is None or self.frames % self.CHANNEL_CHECK == 0
        channels = (1, 2) if both else (self.channel,)
        fits = {c: self._fit_circle(patch[:, :, c], glare) for c in channels}
        if both:
            for c, fit in fits.items():
                self.channel_scores[c].append(fit[1] if fit else 0.0)

        channel = self.channel
        if channel is None:
            channel = max(fits, key=lambda c: fits[c][1] if fits[c] else 0.0)
            found = sum(s > 0 for s in self.channel_scores[channel])
            if found >= self.CHANNEL_FRAMES:
                self.choose_channel()
        if fits[channel] is None:
            return None

        radius, _, (dx, dy) = fits[channel]
        scale = iris_px / IRIS_WORK_PX
        pupil_center = (iris_center[0] + dx * scale, iris_center[1] + dy * scale)
        self.view = (iris_center, iris_px, pupil_center, radius * scale)
        return 2 * radius * scale

    # --------------------------------------------------
    def _eye_brightness(self, frame, center, iris_px):
        """Mean grey level around the eye, to spot changes in room light."""
        h, w = frame.shape[:2]
        x, y, r = center[0], center[1], 1.5 * iris_px
        x0, x1 = max(int(x - r), 0), min(int(x + r) + 1, w)
        y0, y1 = max(int(y - r), 0), min(int(y + r) + 1, h)
        if x0 >= x1 or y0 >= y1:
            return None
        return float(cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).mean())

    def _average(self, patch):
        """Average with the last few frames, unless the eye has changed."""
        patch = patch.astype(np.float32)
        if self.patches:
            old = cv2.resize(self.patches[-1], (10, 10), interpolation=cv2.INTER_AREA)
            new = cv2.resize(patch, (10, 10), interpolation=cv2.INTER_AREA)
            if np.abs(new - old).mean() > self.MAX_FRAME_CHANGE * old.mean():
                self.patches.clear()
        self.patches.append(patch)
        return np.mean(self.patches, axis=0)

    # --------------------------------------------------
    def _fit_circle(self, image, glare):
        """Return (radius, edge score, centre offset) in patch pixels, or None."""
        weight = 1.0 - glare.astype(np.float32)
        # Smooth without letting reflections bleed into their surroundings.
        soft = cv2.GaussianBlur(image * weight, (0, 0), 2)
        soft /= np.maximum(cv2.GaussianBlur(weight, (0, 0), 2), 1e-3)

        shape = (len(self.centers), self.n_angles, len(self.radii))
        rays = cv2.remap(soft, self.map_x, self.map_y, cv2.INTER_LINEAR).reshape(shape)
        valid = cv2.remap(
            weight, self.map_x, self.map_y, cv2.INTER_NEAREST
        ).reshape(shape)

        # Brightness step between the bands just outside and just inside each
        # radius. Being local, it is not affected by light from one side.
        gap, band = 2, 6
        total = np.cumsum(rays * valid, axis=2, dtype=np.float32)
        count = np.cumsum(valid, axis=2, dtype=np.float32)

        def band_mean(first):
            n = len(self.radii) - 2 * (gap + band)
            a, b = slice(first, first + n), slice(first + band, first + band + n)
            seen = count[:, :, b] - count[:, :, a]
            mean = (total[:, :, b] - total[:, :, a]) / np.maximum(seen, 1)
            return mean, seen >= band / 2

        inner, inner_ok = band_mean(0)
        outer, outer_ok = band_mean(band + 2 * gap)
        ok = inner_ok & outer_ok
        n_ok = ok.sum(axis=1)
        step = np.where(ok, outer - inner, 0)
        mean_step = step.sum(axis=1) / np.maximum(n_ok, 1)
        mean_step[n_ok < self.n_angles / 2] = 0
        radii = self.radii[band + gap : band + gap + mean_step.shape[1]] + 0.5

        mm = 2 * radii / IRIS_WORK_PX * IRIS_MM
        mean_step[:, (mm < self.MIN_PUPIL_MM) | (mm > self.MAX_PUPIL_MM)] = 0
        best, k = np.unravel_index(np.argmax(mean_step), mean_step.shape)
        peak = float(mean_step[best, k])

        # The edge must be a real peak, not the end of the search range.
        if peak <= 0 or k == 0 or k == mean_step.shape[1] - 1:
            return None
        before, after = float(mean_step[best, k - 1]), float(mean_step[best, k + 1])
        if before <= 0 or after <= 0:
            return None

        # It must also show in most directions and stand out from the noise.
        steps = step[best, ok[best, :, k], k]
        error = float(steps.std(ddof=1)) / math.sqrt(len(steps))
        t = peak / max(error, 1e-3)
        level = float(np.median(soft[self.iris_mask]))
        if (
            peak < max(self.MIN_STEP_LEVELS, self.MIN_STEP * level)
            or (steps > 0).mean() < self.MIN_EDGE_SHARE
            or t < self.MIN_EDGE_T
        ):
            return None

        curve = before - 2 * peak + after
        shift = 0.5 * (before - after) / curve if curve < 0 else 0.0
        return float(radii[k]) + shift, t, self.centers[best]


class WhiteLightPupilDetector(RedLightPupilDetector):
    LIGHT = "White"
    EXTRA_COLUMNS = ["brightness"]
    # Iris landmarks of each eye: two horizontal edge points and the centre.
    EYES = [(474, 476, 473), (469, 471, 468)]

    def __init__(self, session_id=None, auto_calibrate=True):
        super().__init__(session_id, auto_calibrate)

        # ---------------- Constants ----------------
        self.DARK_FACE = 90  # mean grey level below which the face is brightened
        self.MAX_EYE_DIFFERENCE = 1.0  # mm between the two pupils
        self.STEADY_FRAMES = 45  # recent frames compared with each reading
        self.STEADY_READINGS = 8  # readings needed among them
        self.STEADY_MM = 0.5
        self.STEADY_SHARE = 0.7  # share that must lie within STEADY_MM

        self.EXPOSURE_RANGE = (70, 185)  # accepted grey level around the eyes
        self.EXPOSURE_WAIT = 20  # frames for the camera to settle

        # ---------------- Per-session State ----------------
        self.eyes = [EyeTracker(self.iris_patch) for _ in self.EYES]
        self.differences = deque(maxlen=60)  # first eye minus second, in mm
        self.recent = deque(maxlen=self.STEADY_FRAMES)  # None if not measured

        self.exposure_enabled = True  # until the first baseline
        self.exposure = None  # None while the camera controls it
        self.exposure_changed = False
        self.exposure_wait = self.EXPOSURE_WAIT
        self.levels = deque(maxlen=self.EXPOSURE_WAIT)  # recent brightness
        self.exposure_before = None  # brightness before the last change
        self.exposure_no_effect = 0

    # --------------------------------------------------
    def begin_baseline(self):
        for eye in self.eyes:
            eye.choose_channel()
        self.exposure_enabled = False  # keep the picture constant from here on
        super().begin_baseline()

    @property
    def brightness(self):
        values = [e.brightness for e in self.eyes if e.brightness is not None]
        return float(np.mean(values)) if values else None

    def extra_values(self):
        return [self.brightness]

    def tracking_lost(self):
        self.recent.append(None)
        for eye in self.eyes:
            eye.reset()

    # --------------------------------------------------
    def prepare_face_image(self, rgb):
        """Brighten dark frames, for finding the face only."""
        level = float(rgb[::8, ::8].mean())
        if level >= self.DARK_FACE:
            return rgb
        gamma = math.log(self.DARK_FACE / 255) / math.log(max(level, 2) / 255)
        table = 255 * (np.arange(256) / 255) ** max(gamma, 0.35)
        return cv2.LUT(rgb, table.astype(np.uint8))

    # --------------------------------------------------
    def measure(self, frame, landmarks):
        h, w = frame.shape[:2]
        sizes = []
        for eye, (a, b, c) in zip(self.eyes, self.EYES):
            p_a, p_b, p_ctr = landmarks[a], landmarks[b], landmarks[c]
            iris_px = math.hypot((p_a.x - p_b.x) * w, (p_a.y - p_b.y) * h)
            center = (p_ctr.x * w - 0.5, p_ctr.y * h - 0.5)
            pupil_px = eye.detect(frame, center, iris_px)
            sizes.append(None if pupil_px is None else pupil_px * IRIS_MM / iris_px)

        size = self._combine(*sizes)
        self.recent.append(size)
        if size is None:
            if None not in sizes:
                return "unsteady", None  # the eyes disagree
            # Report the eye that came closest to a measurement.
            failures = [e.failure for e, s in zip(self.eyes, sizes) if s is None]
            order = ["no_pupil", "too_bright", "glare", "too_dark", "too_far"]
            return min(failures, key=order.index), None
        if not self._is_steady(size):
            return "unsteady", None
        return "ok", size

    def _combine(self, first, second):
        """Mean of both eyes, or an estimate of it from one eye."""
        if first is not None and second is not None:
            if abs(first - second) > self.MAX_EYE_DIFFERENCE:
                return None
            self.differences.append(first - second)
            return (first + second) / 2
        # Eyes differ slightly, so losing one must not look like a size change.
        half = float(np.median(self.differences)) / 2 if self.differences else 0.0
        if first is not None:
            return first - half
        return None if second is None else second + half

    def _is_steady(self, size):
        """Real pupils change smoothly; false readings jump around."""
        recent = np.array([s for s in self.recent if s is not None])
        if len(recent) < self.STEADY_READINGS:
            return False
        near = np.abs(recent - np.median(recent)) <= self.STEADY_MM
        return bool(
            near.mean() >= self.STEADY_SHARE
            and abs(size - np.median(recent[-self.STEADY_READINGS :]))
            <= self.STEADY_MM
        )

    # ---------------- Camera exposure ----------------
    def adjust_camera(self, cap):
        """Before the first baseline, set the exposure to suit the eyes."""
        level = self.brightness
        if not self.exposure_enabled or level is None:
            return
        if self.exposure_wait > 0:
            self.exposure_wait -= 1
            self.levels.clear()
            return
        # React to lasting problems only, not to a passing shadow or movement.
        self.levels.append(level)
        if len(self.levels) < self.levels.maxlen:
            return
        level = float(np.median(self.levels))

        if self.exposure_before is not None:
            if abs(level - self.exposure_before) < 0.08 * self.exposure_before:
                self.exposure_no_effect += 1
            else:
                self.exposure_no_effect = 0
            self.exposure_before = None
            if self.exposure_no_effect >= 2:
                print("Camera exposure cannot be controlled; adjust the light instead.")
                self.restore_camera(cap)
                self.exposure_enabled = False
                return

        low, high = self.EXPOSURE_RANGE
        if low <= level <= high:
            return
        if level < low:
            # Automatic exposure is the better choice for a dark picture. If a
            # manual setting made it dark, go back and leave it alone.
            if self.exposure_changed:
                print(f"Eye brightness {level:.0f}/255: back to automatic exposure")
                self.restore_camera(cap)
                self.exposure_enabled = False
            return
        windows = sys.platform == "win32"
        if self.exposure is None:
            now = cap.get(cv2.CAP_PROP_EXPOSURE)
            if windows:  # log2 of seconds
                self.exposure = now if -13 <= now <= -1 else -6
            else:  # units of 0.1 ms
                self.exposure = now if now > 1 else 150
        if windows:
            wanted = max(self.exposure - 1, -13)
        else:
            wanted = max(self.exposure * 0.67, 1)
        if wanted == self.exposure:
            return

        if not windows:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)  # 1 = manual on Linux
        self.exposure_changed = True
        if not cap.set(cv2.CAP_PROP_EXPOSURE, wanted):
            print("Camera exposure cannot be controlled; adjust the light instead.")
            self.restore_camera(cap)
            self.exposure_enabled = False
            return
        print(f"Eye brightness {level:.0f}/255: camera exposure set to {wanted:g}")
        self.exposure = wanted
        self.exposure_before = level
        self.exposure_wait = self.EXPOSURE_WAIT

    def restore_camera(self, cap):
        """Return to automatic exposure, as other programs expect."""
        if self.exposure_changed:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1 if sys.platform == "win32" else 3)
            self.exposure_changed = False
            self.exposure = None

    # ---------------- Preview ----------------
    def preview_image(self, frame):
        """Both eyes enlarged: iris in grey, detected pupil in green."""
        side = 360
        views = [e.view for e in self.eyes if e.view is not None]
        tiles = []
        for center, iris_px, pupil_center, radius in sorted(
            views, key=lambda v: v[0][0]
        ):
            zoom = side / (2.4 * max(iris_px, 1))
            shift = [(side - 1) / 2 - zoom * c for c in center]
            to_tile = np.float32([[zoom, 0, shift[0]], [0, zoom, shift[1]]])
            tile = cv2.warpAffine(
                frame, to_tile, (side, side), flags=cv2.INTER_CUBIC
            ).astype(np.float32)
            # Stretch the contrast for the viewer; measurements do not use this.
            low, high = np.percentile(tile, (1, 97))
            tile = np.clip((tile - low) * 255 / max(high - low, 1), 0, 255)
            tile = tile.astype(np.uint8)

            def circle(c, r, color, thickness):
                x, y = (round(zoom * v + s) for v, s in zip(c, shift))
                cv2.circle(
                    tile, (x, y), round(r * zoom), color, thickness, cv2.LINE_AA
                )

            circle(center, iris_px / 2, (170, 170, 170), 1)
            if radius is not None:
                circle(pupil_center, radius, (0, 255, 0), 2)
            tiles.append(tile)
        while len(tiles) < len(self.eyes):
            tiles.append(np.zeros((side, side, 3), np.uint8))

        bar = np.zeros((44, side * len(tiles), 3), np.uint8)
        text = f"Status: {self.last_status}"
        if self.brightness is not None:
            text += f"   Brightness: {self.brightness:.0f}/255"
        if self.last_status in ("ok", "calibrating") and self.recent:
            text += f"   Pupil: {self.recent[-1]:.1f} mm"
        cv2.putText(
            bar, text, (12, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (220, 220, 220), 1,
            cv2.LINE_AA,
        )
        return np.vstack([np.hstack(tiles), bar])


# ---------------- RUN ----------------
if __name__ == "__main__":
    detector = WhiteLightPupilDetector()
    detector.run()
