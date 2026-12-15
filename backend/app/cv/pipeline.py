"""
Video pipeline: YOLOv8n detection + ByteTrack tracking + wrong-side judging,
plus near-miss detection, speed estimates and privacy blurring.

`FrameProcessor` does the per-frame work and is shared by:
  * run_pipeline()  - recorded videos (calibration pass, then judging pass)
  * live.LiveSession - webcam / CCTV stream / real-time replay (calibrates online)
"""
from __future__ import annotations

import math
import os
import shutil
import statistics
import subprocess
from dataclasses import dataclass
from typing import Callable, Optional

import cv2
import numpy as np

from .direction import (
    CLASS_NAMES, DETECT_CLASSES, PERSON, TWO_WHEELERS, VEHICLE_CLASSES, FlowLearner, JudgeConfig,
    TrackState, WrongSideJudge, Zone, find_zone,
)
from .safety import find_conflict, merge_conflict, privacy_blur, speed_kmh, split_people

ProgressFn = Callable[[float, str], None]

MAX_WIDTH = int(os.getenv("SAHIDISHA_MAX_WIDTH", "960"))
TARGET_FPS = float(os.getenv("SAHIDISHA_TARGET_FPS", "12"))
MODEL_NAME = os.getenv("SAHIDISHA_MODEL", "yolov8n.pt")
CONF = float(os.getenv("SAHIDISHA_CONF", "0.3"))

# Colours (BGR)
RED = (40, 40, 235)
GREEN = (90, 200, 70)
GREY = (170, 170, 170)
AMBER = (0, 190, 255)
BLUE = (235, 150, 40)
WHITE = (255, 255, 255)
MAGENTA = (200, 60, 230)


# --------------------------------------------------------------------------- #
# Video helpers
# --------------------------------------------------------------------------- #
def probe_video(path: str, first_frame_out: Optional[str] = None) -> dict:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError("Could not open the video file. Try an MP4 (H.264) file.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    if fps <= 1 or fps > 240:
        fps = 25.0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise ValueError("The video has no readable frames.")
    h, w = frame.shape[:2]
    scale = min(1.0, MAX_WIDTH / w)
    pw, ph = int(round(w * scale)) // 2 * 2, int(round(h * scale)) // 2 * 2
    if first_frame_out:
        cv2.imwrite(first_frame_out, cv2.resize(frame, (pw, ph), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])
    return {"fps": float(fps), "frames": frames, "orig_width": w, "orig_height": h, "width": pw, "height": ph,
            "duration": frames / fps if frames else 0.0}


def processing_size(w: int, h: int) -> tuple[int, int]:
    scale = min(1.0, MAX_WIDTH / w)
    return int(round(w * scale)) // 2 * 2, int(round(h * scale)) // 2 * 2


def ffmpeg_exe() -> Optional[str]:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def to_browser_mp4(src: str, dst: str) -> bool:
    """Re-encode OpenCV's mp4v output to H.264 so every browser can play it."""
    exe = ffmpeg_exe()
    if not exe:
        return False
    cmd = [exe, "-y", "-loglevel", "error", "-i", src, "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", dst]
    try:
        subprocess.run(cmd, check=True, timeout=1800)
        return True
    except Exception:
        return False


def finish_video(raw_path: str, final_path: str) -> str:
    """Encode for the browser; keep the raw file if ffmpeg is missing. Returns the file name."""
    if to_browser_mp4(raw_path, final_path):
        os.remove(raw_path)
    else:
        os.replace(raw_path, final_path)
    return os.path.basename(final_path)




def load_model():
    from ultralytics import YOLO   # imported lazily so the API starts fast
    return YOLO(MODEL_NAME)


def iter_tracks(model, frame, classes=DETECT_CLASSES):
    """Yield (track_id, cls, conf, x1, y1, x2, y2) for tracked objects in a frame."""
    res = model.track(frame, persist=True, tracker="bytetrack.yaml", classes=classes,
                      imgsz=640, conf=CONF, verbose=False)
    if not res:
        return
    b = res[0].boxes
    if b is None or b.id is None:
        return
    ids = b.id.int().cpu().tolist()
    clss = b.cls.int().cpu().tolist()
    confs = b.conf.cpu().tolist()
    xyxy = b.xyxy.cpu().numpy()
    for tid, c, cf, box in zip(ids, clss, confs, xyxy):
        yield int(tid), int(c), float(cf), *map(float, box)


# --------------------------------------------------------------------------- #
# Drawing
# --------------------------------------------------------------------------- #
def _draw_arrow(img, cx, cy, d, length, color, thickness=2):
    x2, y2 = int(cx + d[0] * length), int(cy + d[1] * length)
    cv2.arrowedLine(img, (int(cx), int(cy)), (x2, y2), color, thickness, cv2.LINE_AA, tipLength=0.35)


def zone_layers(zones: list[Zone], w: int, h: int):
    """Pre-render zones: a faint tint (added) and solid outlines/arrows (pasted via mask)."""
    tint = np.zeros((h, w, 3), np.uint8)
    lines = np.zeros((h, w, 3), np.uint8)
    for z in zones:
        pts = np.array([[p[0] * w, p[1] * h] for p in z.polygon], dtype=np.int32)
        cx, cy = pts[:, 0].mean(), pts[:, 1].mean()
        if z.source == "manual":
            cv2.fillPoly(tint, [pts], (0, 45, 0) if z.direction else (30, 30, 30))
            cv2.polylines(lines, [pts], True, GREEN if z.direction else GREY, 2, cv2.LINE_AA)
            if z.direction:
                _draw_arrow(lines, cx, cy, z.direction, min(w, h) * 0.12, GREEN, 3)
        elif z.direction:
            _draw_arrow(lines, cx, cy, z.direction, min(w, h) * 0.06, (120, 220, 120), 2)
    mask = cv2.cvtColor(lines, cv2.COLOR_BGR2GRAY) > 0
    return tint, lines, mask


def render_flow_preview(image_path: str, zones: list[Zone], out_path: str) -> None:
    """Save the first frame with learned/drawn directions on it (shown in the dashboard)."""
    img = cv2.imread(image_path)
    if img is None:
        return
    h, w = img.shape[:2]
    tint, lines, mask = zone_layers(zones, w, h)
    img = cv2.add(img, tint)
    img[mask] = lines[mask]
    cv2.imwrite(out_path, img, [cv2.IMWRITE_JPEG_QUALITY, 88])


def _label(img, text, x, y, color, scale=0.5):
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    y = max(th + 6, int(y))
    cv2.rectangle(img, (int(x), y - th - 6), (int(x) + tw + 8, y), color, -1)
    cv2.putText(img, text, (int(x) + 4, y - 4), cv2.FONT_HERSHEY_SIMPLEX, scale, WHITE, 1, cv2.LINE_AA)


def _hud(img, t, wrong, judged, near_miss, mode_text=None):
    w = img.shape[1]
    cv2.rectangle(img, (10, 10), (400, 82), (20, 20, 20), -1)
    cv2.putText(img, mode_text or "SahiDisha  |  wrong-side detector", (20, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.5, WHITE, 1, cv2.LINE_AA)
    cv2.putText(img, f"Wrong-side: {wrong}", (20, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.7, RED, 2, cv2.LINE_AA)
    cv2.putText(img, f"Near-miss: {near_miss}", (190, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.6, MAGENTA, 2, cv2.LINE_AA)
    cv2.putText(img, f"2W: {judged}", (330, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 230, 200), 1, cv2.LINE_AA)
    mm, ss = divmod(int(t), 60)
    cv2.putText(img, f"{mm:02d}:{ss:02d}", (w - 70, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, WHITE, 2, cv2.LINE_AA)


# --------------------------------------------------------------------------- #
# Per-frame processor (shared by file and live)
# --------------------------------------------------------------------------- #
class FrameProcessor:
    def __init__(self, zones: list[Zone], w: int, h: int, proc_fps: float, snaps_dir: str,
                 privacy: bool = True, online_calibration_s: float = 0.0, model=None):
        self.zones = zones
        self.w, self.h = w, h
        self.proc_fps = proc_fps
        self.snaps_dir = snaps_dir
        os.makedirs(snaps_dir, exist_ok=True)
        self.privacy = privacy
        self.model = model or load_model()
        self.cfg = JudgeConfig(window=max(4, int(round(0.7 * proc_fps))),
                               min_streak=max(4, int(round(0.5 * proc_fps))))
        self.events: list[dict] = []
        self._ev_state: list[TrackState] = []
        self._cur_clean = None
        self._cur_boxes: dict[int, tuple] = {}
        self.judge = WrongSideJudge(zones, w, h, self.cfg, on_flag=self._on_flag)
        # Online calibration (live mode): learn directions for the first N seconds
        self.learner = FlowLearner() if online_calibration_s > 0 else None
        self.calib_until = online_calibration_s
        self.calib_extended = 0
        self._layers = zone_layers(zones, w, h)

    # -------- state
    @property
    def calibrating(self) -> bool:
        return self.learner is not None

    def _finish_calibration(self, t: float) -> None:
        self.learner.apply(self.zones)
        if any(z.direction for z in self.zones) or self.calib_extended >= 3:
            self.learner = None
            self._layers = zone_layers(self.zones, self.w, self.h)
        else:
            self.calib_extended += 1
            self.calib_until = t + 30.0          # not enough traffic yet: keep learning

    # -------- events
    def _on_flag(self, st: TrackState) -> None:
        snap_name = f"event_{len(self.events) + 1:04d}_t{st.track_id}.jpg"
        frame, box = self._cur_clean, self._cur_boxes.get(st.track_id)
        if frame is not None and box is not None:
            x1, y1, x2, y2 = box
            pad = max(x2 - x1, y2 - y1) * 1.6 + 40
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            X1, Y1 = int(max(0, cx - pad)), int(max(0, cy - pad))
            X2, Y2 = int(min(self.w, cx + pad)), int(min(self.h, cy + pad))
            crop = frame[Y1:Y2, X1:X2].copy()
            cv2.rectangle(crop, (int(x1 - X1), int(y1 - Y1)), (int(x2 - X1), int(y2 - Y1)), RED, 2, cv2.LINE_AA)
            if crop.shape[1] > 0:
                s = 320 / crop.shape[1]
                crop = cv2.resize(crop, (320, max(1, int(crop.shape[0] * s))), interpolation=cv2.INTER_AREA)
            cv2.imwrite(os.path.join(self.snaps_dir, snap_name), crop, [cv2.IMWRITE_JPEG_QUALITY, 85])
        self.events.append({"track_id": st.track_id, "cls": CLASS_NAMES.get(st.cls, str(st.cls)),
                            "t": round(st.flag_t or 0.0, 2), "zone_id": st.flag_zone,
                            "snapshot": f"snaps/{snap_name}"})
        self._ev_state.append(st)

    def event_dicts(self) -> list[dict]:
        """Events with their latest exit point, path, speed and worst near-miss (non-destructive)."""
        out = []
        w, h = self.w, self.h
        for ev, st in zip(self.events, self._ev_state):
            d = dict(ev)
            d["entry"] = [round(st.entry[0] / w, 4), round(st.entry[1] / h, 4)] if st.entry else None
            d["exit"] = [round(st.exit[0] / w, 4), round(st.exit[1] / h, 4)] if st.exit else None
            path = st.wrong_path[:: max(1, len(st.wrong_path) // 25)]
            d["path"] = [[round(p[0] / w, 4), round(p[1] / h, 4)] for p in path]
            last_t = st.last_seen() if st.history else d["t"]
            d["duration_s"] = round(max(0.0, last_t - (st.flag_t or last_t)) + self.cfg.min_streak / self.proc_fps, 2)
            d["min_cos"] = round(st.min_cos, 3)
            sp = [v for v in st.speeds_kmh if v is not None]
            d["speed_kmh"] = round(statistics.median(sp), 1) if sp else None
            d["max_speed_kmh"] = round(max(sp), 1) if sp else None
            d["near_miss"] = st.conflict
            out.append(d)
        return out

    def summary(self) -> dict:
        s = self.judge.summary()
        evs = self.event_dicts()
        nm = [e["near_miss"] for e in evs if e.get("near_miss")]
        speeds = [e["speed_kmh"] for e in evs if e.get("speed_kmh") is not None]
        s.update({
            "near_misses": len(nm),
            "near_misses_high": sum(1 for c in nm if c["severity"] == "high"),
            "pedestrian_conflicts": sum(1 for c in nm if c["with"] == "pedestrian"),
            "median_wrong_speed_kmh": round(statistics.median(speeds), 1) if speeds else None,
            "share": round(s["share"], 4),
        })
        return s

    # -------- main step
    def process(self, frame: np.ndarray, t: float, hud_text: Optional[str] = None) -> tuple[np.ndarray, np.ndarray]:
        """Returns (annotated frame, clean frame). Clean = privacy-blurred, no overlays."""
        dets = list(iter_tracks(self.model, frame))
        peds, _riders = split_people(dets)
        clean = frame.copy()
        if self.privacy:
            privacy_blur(clean, dets)
        self._cur_clean = clean
        self._cur_boxes = {d[0]: (d[3], d[4], d[5], d[6]) for d in dets}

        if self.calibrating:
            for tid, c, _cf, x1, y1, x2, y2 in dets:
                bx, by = (x1 + x2) / 2, y2
                self.learner.observe(tid, c, find_zone(self.zones, bx, by, self.w, self.h), bx, by, y2 - y1)
            if t >= self.calib_until:
                self._finish_calibration(t)

        states = {}
        for tid, c, _cf, x1, y1, x2, y2 in dets:
            states[tid] = (self.judge.update(tid, c, (x1 + x2) / 2, y2, y2 - y1, t), c)

        # Near-miss + speed for riders currently on the wrong side
        others = [(st, c, tid in peds) for tid, (st, c) in states.items()]
        conflicts_now = []
        for tid, (st, c) in states.items():
            if c in TWO_WHEELERS and st.wrong_streak > 0:
                st.speeds_kmh.append(speed_kmh(st, c))
                conf = find_conflict(st, c, others, t)
                if conf:
                    st.conflict = merge_conflict(st.conflict, conf)
                    conflicts_now.append((tid, conf))

        # ---- draw
        tint, lines, mask = self._layers
        draw = cv2.add(clean, tint)
        draw[mask] = lines[mask]
        conflict_ids = {tid for tid, _ in conflicts_now}
        for tid, c, _cf, x1, y1, x2, y2 in dets:
            st, _ = states[tid]
            if c in TWO_WHEELERS:
                pts = [(int(p[0]), int(p[1])) for p in list(st.history)[-20:]]
                trail_col = RED if st.flagged else GREEN
                max_jump = max(20.0, 1.5 * (y2 - y1))
                for a, b in zip(pts, pts[1:]):
                    if math.hypot(b[0] - a[0], b[1] - a[1]) <= max_jump:
                        cv2.line(draw, a, b, trail_col, 2, cv2.LINE_AA)
                if st.flagged:
                    cv2.rectangle(draw, (int(x1), int(y1)), (int(x2), int(y2)), RED, 3, cv2.LINE_AA)
                    sp = st.speeds_kmh[-1] if st.speeds_kmh and st.speeds_kmh[-1] else None
                    _label(draw, f"WRONG SIDE #{tid}" + (f"  ~{sp:.0f} km/h" if sp else ""), x1, y1, RED)
                else:
                    col = GREEN if st.status == "ok" else AMBER
                    cv2.rectangle(draw, (int(x1), int(y1)), (int(x2), int(y2)), col, 2, cv2.LINE_AA)
            elif c == PERSON:
                if tid in peds:
                    cv2.rectangle(draw, (int(x1), int(y1)), (int(x2), int(y2)), BLUE, 1, cv2.LINE_AA)
            else:
                cv2.rectangle(draw, (int(x1), int(y1)), (int(x2), int(y2)), GREY, 1, cv2.LINE_AA)
        for tid in conflict_ids:
            st, _ = states[tid]
            conf = dict(conflicts_now)[tid]
            if st.flagged or st.wrong_streak > 0:
                x, y = int(st.history[-1][0]), int(st.history[-1][1])
                _label(draw, f"NEAR-MISS ({conf['with']})", x - 40, y + 26, MAGENTA, 0.45)

        s = self.judge.summary()
        n_nm = sum(1 for st in self._ev_state if st.conflict)
        if self.calibrating:
            hud_text = f"Learning traffic direction... {max(0, int(self.calib_until - t))}s"
        _hud(draw, t, s["wrong_side"], s["two_wheelers_judged"], n_nm, hud_text)
        return draw, clean


# --------------------------------------------------------------------------- #
# Recorded-video pipeline
# --------------------------------------------------------------------------- #
@dataclass
class PipelineResult:
    zones: list[Zone]
    events: list[dict]
    summary: dict
    output_video: Optional[str]
    clean_video: Optional[str]
    processed_seconds: float
    fps_processed: float


def _calibrate(video_path: str, zones: list[Zone], scale: float, stride: int, fps: float,
               max_seconds: float, progress: ProgressFn, w: int, h: int) -> list[Zone]:
    model = load_model()
    learner = FlowLearner()
    cap = cv2.VideoCapture(video_path)
    max_frames = int(max_seconds * fps)
    idx = 0
    while idx < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % stride == 0:
            if scale < 1 or frame.shape[1] != w:
                frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
            for tid, c, _cf, x1, y1, x2, y2 in iter_tracks(model, frame, VEHICLE_CLASSES):
                bx, by = (x1 + x2) / 2, y2
                learner.observe(tid, c, find_zone(zones, bx, by, w, h), bx, by, y2 - y1)
            if (idx // stride) % 10 == 0:
                progress(0.30 * idx / max(max_frames, 1), "Learning traffic direction (calibration)…")
        idx += 1
    cap.release()
    return learner.apply(zones)


def run_pipeline(video_path: str, out_dir: str, zones: list[Zone], progress: ProgressFn,
                 calib_seconds: float = 90.0, privacy: bool = True) -> PipelineResult:
    os.makedirs(out_dir, exist_ok=True)
    meta = probe_video(video_path)
    fps, w, h = meta["fps"], meta["width"], meta["height"]
    scale = w / meta["orig_width"]
    stride = max(1, int(round(fps / TARGET_FPS)))
    proc_fps = fps / stride
    total_frames = meta["frames"] or 1

    calib_share = 0.0
    if any(z.direction is None for z in zones):
        calib_share = 0.30
        dur = meta["duration"] or calib_seconds
        zones = _calibrate(video_path, zones, scale, stride, fps, min(calib_seconds, max(dur, 1)), progress, w, h)
        if not any(z.direction for z in zones):
            raise RuntimeError("Could not learn the traffic direction: too few vehicles were tracked. "
                               "Use a longer clip, or draw lanes and arrows manually.")

    proc = FrameProcessor(zones, w, h, proc_fps, os.path.join(out_dir, "snaps"), privacy=privacy)
    raw_ann = os.path.join(out_dir, "annotated_raw.mp4")
    raw_clean = os.path.join(out_dir, "clean_raw.mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    w_ann = cv2.VideoWriter(raw_ann, fourcc, proc_fps, (w, h))
    w_clean = cv2.VideoWriter(raw_clean, fourcc, proc_fps, (w, h))

    cap = cv2.VideoCapture(video_path)
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % stride == 0:
            if frame.shape[1] != w or frame.shape[0] != h:
                frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
            t = idx / fps
            ann, clean = proc.process(frame, t)
            w_ann.write(ann)
            w_clean.write(clean)
            if (idx // stride) % 10 == 0:
                frac = calib_share + (1 - calib_share - 0.06) * idx / total_frames
                progress(min(frac, 0.94), f"Detecting wrong-side riders and near-misses… {int(t)} s processed")
        idx += 1
    cap.release()
    w_ann.release()
    w_clean.release()

    progress(0.95, "Encoding videos for the browser…")
    out_video = finish_video(raw_ann, os.path.join(out_dir, "annotated.mp4"))
    clean_video = finish_video(raw_clean, os.path.join(out_dir, "clean.mp4"))

    summary = proc.summary()
    summary["duration_s"] = round(meta["duration"], 2)
    summary["rate_per_hour"] = round(summary["wrong_side"] / meta["duration"] * 3600, 1) if meta["duration"] else 0.0
    return PipelineResult(zones=zones, events=proc.event_dicts(), summary=summary, output_video=out_video,
                          clean_video=clean_video, processed_seconds=meta["duration"], fps_processed=proc_fps)
