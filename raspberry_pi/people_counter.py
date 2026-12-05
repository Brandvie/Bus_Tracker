"""Count people crossing a line in front of a camera (Raspberry Pi + USB webcam).

Run:  python3 people_counter.py
Stop: Ctrl+C  (it prints a summary)
"""

import argparse
import time

import cv2
import numpy as np


class PeopleCounter:
    def __init__(self, axis="x", line_pos=0.5, min_area=3000,
                 max_distance=150, max_missing=8, deadband=30,
                 warmup_frames=90, cooldown_frames=20, min_age=3,
                 flip=False):
        self.axis = axis
        self.line_pos = line_pos
        self.min_area = min_area
        self.max_distance = max_distance
        self.max_missing = max_missing
        self.deadband = deadband
        self.warmup_frames = warmup_frames
        self.cooldown_frames = cooldown_frames
        self.min_age = min_age
        self.flip = flip

        self.bg = cv2.createBackgroundSubtractorMOG2(
            history=300, varThreshold=50, detectShadows=True)
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self.glue = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))

        self.tracks = {}
        self.next_id = 0
        self.frames_seen = 0
        self.count_in = 0
        self.count_out = 0

    def _blobs(self, frame):
        fg = self.bg.apply(frame)
        self.frames_seen += 1
        _, mask = cv2.threshold(fg, 200, 255, cv2.THRESH_BINARY)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.glue)
        mask = cv2.dilate(mask, self.kernel, iterations=2)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
        blobs = []
        for c in contours:
            area = cv2.contourArea(c)
            if area < self.min_area:
                continue
            x, y, w, h = cv2.boundingRect(c)
            blobs.append((x + w // 2, y + h // 2, area, (x, y, w, h)))
        return blobs

    def _line_value(self, frame_shape):
        h, w = frame_shape[:2]
        return int((w if self.axis == "x" else h) * self.line_pos)

    def _side(self, value, line):
        if value < line - self.deadband:
            return -1
        if value > line + self.deadband:
            return 1
        return 0

    def update(self, frame):
        blobs = self._blobs(frame)
        events = []
        if self.frames_seen <= self.warmup_frames:
            return events

        line = self._line_value(frame.shape)
        used = set()

        for cx, cy, _area, _box in blobs:
            best_id, best_dist = None, self.max_distance
            for tid, t in self.tracks.items():
                if tid in used:
                    continue
                d = np.hypot(cx - t["centre"][0], cy - t["centre"][1])
                if d < best_dist:
                    best_id, best_dist = tid, d

            value = cx if self.axis == "x" else cy
            side = self._side(value, line)

            if best_id is None:
                self.tracks[self.next_id] = {
                    "centre": (cx, cy), "side": side, "missing": 0,
                    "age": 1, "cooldown": 0}
                used.add(self.next_id)
                self.next_id += 1
                continue

            t = self.tracks[best_id]
            used.add(best_id)
            t["centre"] = (cx, cy)
            t["missing"] = 0
            t["age"] += 1
            if t["cooldown"] > 0:
                t["cooldown"] -= 1

            if side != 0:
                if (t["side"] != 0 and side != t["side"]
                        and t["age"] >= self.min_age and t["cooldown"] == 0):
                    going_forward = side > t["side"]
                    if self.flip:
                        going_forward = not going_forward
                    if going_forward:
                        self.count_in += 1
                        events.append("in")
                    else:
                        self.count_out += 1
                        events.append("out")
                    t["cooldown"] = self.cooldown_frames
                t["side"] = side

        for tid in list(self.tracks):
            if tid not in used:
                self.tracks[tid]["missing"] += 1
                if self.tracks[tid]["missing"] > self.max_missing:
                    del self.tracks[tid]

        return events

    @property
    def inside(self):
        return max(0, self.count_in - self.count_out)

    def draw(self, frame):
        out = frame.copy()
        h, w = out.shape[:2]
        line = self._line_value(out.shape)
        if self.axis == "x":
            cv2.line(out, (line, 0), (line, h), (0, 255, 255), 2)
        else:
            cv2.line(out, (0, line), (w, line), (0, 255, 255), 2)
        for t in self.tracks.values():
            cv2.circle(out, t["centre"], 6, (0, 255, 0), -1)
        text = f"IN {self.count_in}  OUT {self.count_out}  INSIDE {self.inside}"
        cv2.putText(out, text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (0, 0, 255), 2)
        return out


def main():
    p = argparse.ArgumentParser(description="Count people crossing a line.")
    p.add_argument("--camera", type=int, default=0, help="camera number (0)")
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--height", type=int, default=480)
    p.add_argument("--axis", choices=["x", "y"], default="x")
    p.add_argument("--line", type=float, default=0.5)
    p.add_argument("--min-area", type=int, default=3000)
    p.add_argument("--flip", action="store_true", help="swap IN and OUT")
    p.add_argument("--snapshot", type=int, default=0, metavar="SECONDS",
                   help="save debug.jpg every N seconds (off by default)")
    args = p.parse_args()

    cap = cv2.VideoCapture(args.camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    if not cap.isOpened():
        raise SystemExit("Cannot open the camera. Try --camera 1")

    counter = PeopleCounter(axis=args.axis, line_pos=args.line,
                            min_area=args.min_area, flip=args.flip)
    print("Learning the background... stay out of the picture for 3 seconds.")
    last_snap = time.time()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("Camera read failed.")
                break
            for ev in counter.update(frame):
                print(f"{time.strftime('%H:%M:%S')}  {ev.upper():3}  "
                      f"in={counter.count_in} out={counter.count_out} "
                      f"inside={counter.inside}")
            if args.snapshot and time.time() - last_snap >= args.snapshot:
                cv2.imwrite("debug.jpg", counter.draw(frame))
                last_snap = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        print(f"\nSummary: IN={counter.count_in}  OUT={counter.count_out}  "
              f"INSIDE={counter.inside}")


if __name__ == "__main__":
    main()
