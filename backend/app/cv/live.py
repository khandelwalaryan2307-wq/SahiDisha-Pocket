"""
Live mode: run the detector on a webcam, a CCTV/RTSP stream, or a real-time
replay of an uploaded video. Frames are served as an MJPEG stream; the session
records annotated + clean videos so that, when stopped, it becomes a normal
analysis with the full results page.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from typing import Callable, Optional

import cv2

from .direction import Zone
from .pipeline import TARGET_FPS, FrameProcessor, finish_video, processing_size, to_browser_mp4

FinishFn = Callable[["LiveSession"], None]


class LiveSession(threading.Thread):
    def __init__(self, aid: str, source_type: str, source: str, out_dir: str, zones: list[Zone],
                 privacy: bool, calib_seconds: float, on_finish: FinishFn, max_minutes: float = 120):
        super().__init__(daemon=True, name=f"live-{aid}")
        self.aid = aid
        self.source_type = source_type          # "webcam" | "stream" | "replay"
        self.source = source
        self.out_dir = out_dir
        self.zones = zones
        self.privacy = privacy
        self.calib_seconds = calib_seconds
        self.on_finish = on_finish
        self.max_seconds = max_minutes * 60
        self.stop_flag = threading.Event()
        self.lock = threading.Lock()
        self.latest_jpeg: Optional[bytes] = None
        self.state = {"status": "starting", "message": "Opening the video source…", "t": 0.0, "fps": 0.0,
                      "calibrating": False}
        self.proc: Optional[FrameProcessor] = None
        self.duration = 0.0
        self.width = self.height = 0
        self.error: Optional[str] = None
        self.output_video: Optional[str] = None
        self.clean_video: Optional[str] = None

    # ------------------------------------------------------------------ open
    def _open(self):
        if self.source_type == "webcam":
            idx = int(self.source or 0)
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(idx)
        else:
            cap = cv2.VideoCapture(self.source)
        if not cap.isOpened():
            raise RuntimeError({
                "webcam": "Could not open the webcam. Close other apps using the camera and try again.",
                "stream": "Could not open the stream URL. Check the RTSP/HTTP address and that the camera is reachable.",
            }.get(self.source_type, "Could not open the video file."))
        return cap

    def stop(self):
        self.stop_flag.set()

    def snapshot_state(self) -> dict:
        with self.lock:
            st = dict(self.state)
        if self.proc:
            s = self.proc.summary()
            evs = self.proc.event_dicts()
            st.update({
                "wrong_side": s["wrong_side"], "two_wheelers_judged": s["two_wheelers_judged"],
                "near_misses": s["near_misses"], "pedestrian_conflicts": s["pedestrian_conflicts"],
                "rate_per_hour": round(s["wrong_side"] / st["t"] * 3600, 1) if st["t"] > 30 else None,
                "recent_events": [{k: e[k] for k in ("t", "cls", "speed_kmh", "near_miss", "snapshot")} for e in evs[-8:]][::-1],
            })
        return st

    # ------------------------------------------------------------------- run
    def run(self):
        writers = []
        try:
            cap = self._open()
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError("The video source opened but sent no frames.")
            self.width, self.height = processing_size(frame.shape[1], frame.shape[0])
            w, h = self.width, self.height
            first = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
            cv2.imwrite(os.path.join(self.out_dir, "first.jpg"), first, [cv2.IMWRITE_JPEG_QUALITY, 90])
            src_fps = cap.get(cv2.CAP_PROP_FPS) or 0
            is_file = self.source_type == "replay"
            if not (1 < src_fps < 240):
                src_fps = 25.0
            stride = max(1, int(round(src_fps / TARGET_FPS))) if is_file else 1
            proc_fps = src_fps / stride if is_file else TARGET_FPS
            needs_calib = any(z.direction is None for z in self.zones)
            self.proc = FrameProcessor(self.zones, w, h, proc_fps, os.path.join(self.out_dir, "snaps"),
                                       privacy=self.privacy,
                                       online_calibration_s=self.calib_seconds if needs_calib else 0)
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            raw_ann = os.path.join(self.out_dir, "annotated_raw.mp4")
            raw_clean = os.path.join(self.out_dir, "clean_raw.mp4")
            w_ann = cv2.VideoWriter(raw_ann, fourcc, proc_fps, (w, h))
            w_clean = cv2.VideoWriter(raw_clean, fourcc, proc_fps, (w, h))
            writers = [w_ann, w_clean]

            with self.lock:
                self.state.update(status="running", message="Live", calibrating=self.proc.calibrating)
            start = time.monotonic()
            idx, n_proc = 0, 0
            while not self.stop_flag.is_set():
                if idx > 0:
                    ok, frame = cap.read()
                    if not ok:
                        if is_file:
                            break                              # replay finished
                        time.sleep(0.05)                       # stream hiccup: retry
                        ok, frame = cap.read()
                        if not ok:
                            raise RuntimeError("The camera/stream stopped sending frames.")
                if is_file and idx % stride != 0:
                    idx += 1
                    continue
                t = idx / src_fps if is_file else time.monotonic() - start
                if is_file:                                    # keep replay at real-time speed
                    ahead = t - (time.monotonic() - start)
                    if ahead > 0:
                        time.sleep(ahead)
                if frame.shape[1] != w or frame.shape[0] != h:
                    frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
                ann, clean = self.proc.process(frame, t, hud_text="SahiDisha  |  LIVE")
                w_ann.write(ann)
                w_clean.write(clean)
                ok_jpg, buf = cv2.imencode(".jpg", ann, [cv2.IMWRITE_JPEG_QUALITY, 75])
                n_proc += 1
                elapsed = time.monotonic() - start
                with self.lock:
                    if ok_jpg:
                        self.latest_jpeg = buf.tobytes()
                    self.state.update(t=round(t, 1), fps=round(n_proc / max(elapsed, 1e-3), 1),
                                      calibrating=self.proc.calibrating)
                idx += 1
                if t >= self.max_seconds:
                    break
            cap.release()
            self.duration = (idx / src_fps) if is_file else (time.monotonic() - start)
            for wr in writers:
                wr.release()
            writers = []
            with self.lock:
                self.state.update(status="finishing", message="Saving the recording…")
            # For cameras the real frame rate is only known now: re-time the video to match the clock.
            real_fps = proc_fps if is_file else max(1.0, n_proc / max(self.duration, 1e-3))
            self.output_video = self._encode(raw_ann, "annotated.mp4", real_fps, proc_fps)
            self.clean_video = self._encode(raw_clean, "clean.mp4", real_fps, proc_fps)
        except Exception as e:  # noqa: BLE001
            self.error = str(e)[:400]
            for wr in writers:
                wr.release()
        finally:
            with self.lock:
                self.state.update(status="error" if self.error else "done",
                                  message=self.error or "Stopped", calibrating=False)
            try:
                self.on_finish(self)
            except Exception as e:  # noqa: BLE001
                self.error = self.error or f"Saving failed: {e}"

    def _encode(self, raw: str, name: str, real_fps: float, written_fps: float) -> str:
        final = os.path.join(self.out_dir, name)
        if abs(real_fps - written_fps) > 0.5:
            # rewrite timing so playback matches real time
            retimed = raw.replace("_raw", "_retimed")
            cap = cv2.VideoCapture(raw)
            wr = cv2.VideoWriter(retimed, cv2.VideoWriter_fourcc(*"mp4v"), real_fps, (self.width, self.height))
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                wr.write(f)
            cap.release()
            wr.release()
            os.remove(raw)
            raw = retimed
        return finish_video(raw, final)


class LiveManager:
    """At most one live session at a time (a laptop CPU can't do more)."""

    def __init__(self):
        self.sessions: dict[str, LiveSession] = {}
        self.lock = threading.Lock()

    def active(self) -> Optional[LiveSession]:
        with self.lock:
            for s in self.sessions.values():
                if s.is_alive():
                    return s
        return None

    def start(self, session: LiveSession) -> None:
        with self.lock:
            self.sessions[session.aid] = session
        session.start()

    def get(self, aid: str) -> Optional[LiveSession]:
        return self.sessions.get(aid)


__all__ = ["LiveSession", "LiveManager", "to_browser_mp4"]
