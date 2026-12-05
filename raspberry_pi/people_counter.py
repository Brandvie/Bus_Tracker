"""Count people crossing a line in front of a camera (Raspberry Pi + USB webcam).

How it works (simple version):
  1. Background subtraction finds things that move.
  2. Each moving blob gets a centre point, and we follow it frame by frame.
  3. When a centre point crosses the counting line, we count one IN or OUT.

Privacy: no pictures are saved unless you use --snapshot. Frames are
processed in memory and thrown away.

Run:  python3 people_counter.py
Stop: Ctrl+C  (it prints a summary)
"""

import argparse
import os
import queue
import threading
import time
import uuid

import cv2
import numpy as np


class BackendSender:
    """Sends each IN/OUT event to the backend in a background thread,
    so a slow network never freezes the camera loop.

    Backend route (backend/routes/camera.py):
      POST {API_BASE}/api/camera/event
      body {"event_id": "<unique>", "camera_id": "USB_CAM_01",
            "direction": "in"|"out", "quantity": 1}
    The event_id makes a retry safe: if the first try reached the server but
    the answer got lost, the second try is ignored as a duplicate.
    API_BASE (and API_KEY if the backend asks for one) come from .env.
    """

    def __init__(self, base, key, camera_id="USB_CAM_01"):
        import requests
        self._requests = requests
        self.url = f"{base.rstrip('/')}/api/camera/event"
        self.camera_id = camera_id
        self.headers = {"X-API-Key": key} if key else {}
        self.q = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    def send(self, direction):
        self.q.put({"event_id": uuid.uuid4().hex,
                    "camera_id": self.camera_id,
                    "direction": direction,
                    "quantity": 1})

    def _worker(self):
        while True:
            body = self.q.get()
            for attempt in range(1, 4):          # up to 3 tries, same event_id
                try:
                    r = self._requests.post(self.url, headers=self.headers,
                                            json=body, timeout=5)
                    info = ""
                    if r.ok:
                        info = f" passengers={r.json().get('current_passengers')}"
                    print(f"   sent {body['direction']}: HTTP {r.status_code}{info}")
                    break
                except Exception as exc:  # network down, wrong URL, ...
                    print(f"   send failed (try {attempt}/3): {exc}")
                    time.sleep(2)

    def wait(self, seconds=8):
        """Give pending messages a moment to go out before exiting."""
        end = time.time() + seconds
        while not self.q.empty() and time.time() < end:
            time.sleep(0.1)
        time.sleep(0.5)


class PeopleCounter:
    """All the counting logic. It does not touch the camera, so it is easy to test."""

    def __init__(self, axis="x", line_pos=0.5, min_area=3000,
                 max_distance=150, max_missing=8, deadband=30,
                 warmup_frames=90, cooldown_frames=20, min_age=3,
                 flip=False):
        self.axis = axis              # "x": vertical line, people walk left/right
        self.line_pos = line_pos      # 0.0 - 1.0, where the line is on the image
        self.min_area = min_area      # ignore small blobs (noise)
        self.max_distance = max_distance
        self.max_missing = max_missing
        self.deadband = deadband      # pixels around the line that do not count
        self.warmup_frames = warmup_frames
        self.cooldown_frames = cooldown_frames  # one track cannot count twice in a row
        self.min_age = min_age        # a blob must be seen this many frames first
        self.flip = flip              # swap IN and OUT

        self.bg = cv2.createBackgroundSubtractorMOG2(
            history=300, varThreshold=50, detectShadows=True)
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        # big kernel: glues the pieces of one person (head, body, legs) together
        self.glue = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))

        self.tracks = {}              # id -> dict(centre, side, missing)
        self.next_id = 0
        self.frames_seen = 0
        self.count_in = 0
        self.count_out = 0

    # ---- helpers -------------------------------------------------------
    def _blobs(self, frame):
        """Return a list of (cx, cy, area, box) for moving blobs."""
        fg = self.bg.apply(frame)
        self.frames_seen += 1
        # 127 = shadow in MOG2; keep only real foreground (255)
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
        """-1 before the line, +1 after it, 0 inside the dead band."""
        if value < line - self.deadband:
            return -1
        if value > line + self.deadband:
            return 1
        return 0

    # ---- main entry ----------------------------------------------------
    def update(self, frame):
        """Process one frame. Returns a list of events: "in" / "out"."""
        blobs = self._blobs(frame)
        events = []
        if self.frames_seen <= self.warmup_frames:
            return events         # still learning the background

        line = self._line_value(frame.shape)
        used = set()

        # match each blob to the nearest existing track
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
                    going_forward = side > t["side"]      # -1 -> +1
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

        # forget tracks that have not been seen for a while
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
        """Draw the line, tracks and counts on a copy of the frame."""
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
    p.add_argument("--axis", choices=["x", "y"], default="x",
                   help="x = vertical line (walk left/right), "
                        "y = horizontal line (walk up/down in the picture)")
    p.add_argument("--line", type=float, default=0.5,
                   help="line position 0.0-1.0 (default 0.5 = middle)")
    p.add_argument("--min-area", type=int, default=3000,
                   help="smallest blob that counts as a person")
    p.add_argument("--flip", action="store_true", help="swap IN and OUT")
    p.add_argument("--snapshot", type=int, default=0, metavar="SECONDS",
                   help="save debug.jpg every N seconds (off by default)")
    p.add_argument("--send", action="store_true",
                   help="send every IN/OUT event to the backend (.env)")
    p.add_argument("--camera-id", default="USB_CAM_01",
                   help="camera id sent to the backend")
    args = p.parse_args()

    sender = None
    if args.send:
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        base, key = os.environ.get("API_BASE"), os.environ.get("API_KEY")
        if not base:
            raise SystemExit("--send needs API_BASE in the .env file")
        sender = BackendSender(base, key, args.camera_id)
        print(f"Sending events to {sender.url}")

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
                if sender:
                    sender.send(ev)
            if args.snapshot and time.time() - last_snap >= args.snapshot:
                cv2.imwrite("debug.jpg", counter.draw(frame))
                last_snap = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        if sender:
            sender.wait()
        print(f"\nSummary: IN={counter.count_in}  OUT={counter.count_out}  "
              f"INSIDE={counter.inside}")


if __name__ == "__main__":
    main()
