"""
Safety analytics on top of the wrong-side judge:

* split_people()   - tell pedestrians apart from people riding a two-wheeler
* speed_kmh()      - approximate speed from pixel motion, using the vehicle's own
                     box height as a ruler (no camera calibration needed)
* find_conflict()  - near-miss between a wrong-side rider and a pedestrian or an
                     oncoming vehicle, using time-to-collision (TTC)
* privacy_blur()   - pixelate faces and likely number-plate zones in outputs

All estimates are approximate (single camera, no calibration) and are labelled
that way in the UI.
"""
from __future__ import annotations

import math
from typing import Iterable, Optional

import cv2
import numpy as np

from .direction import FOUR_WHEELERS, PERSON, TWO_WHEELERS, TrackState

# Typical real-world heights of YOLO boxes (metres). A motorcycle box usually covers
# the bike (the rider is a separate "person" box), so ~1.1 m.
REF_HEIGHT_M = {0: 1.65, 1: 1.05, 2: 1.5, 3: 1.1, 5: 3.0, 7: 3.0}

Box = tuple[float, float, float, float]


# --------------------------------------------------------------------------- #
# Pedestrian vs rider
# --------------------------------------------------------------------------- #
def _overlap_ratio(a: Box, b: Box) -> float:
    """Intersection area divided by the area of `a`."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    area = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
    return ix * iy / area


def split_people(dets: Iterable[tuple]) -> tuple[set[int], set[int]]:
    """
    dets: (track_id, cls, conf, x1, y1, x2, y2)
    Returns (pedestrian_ids, rider_ids). A person whose box sits on a two-wheeler
    (feet inside the bike box, or large overlap) is a rider, otherwise a pedestrian.
    """
    dets = list(dets)
    bikes = [(d[3], d[4], d[5], d[6]) for d in dets if d[1] in TWO_WHEELERS]
    peds, riders = set(), set()
    for d in dets:
        if d[1] != PERSON:
            continue
        pbox: Box = (d[3], d[4], d[5], d[6])
        feet_x, feet_y = (pbox[0] + pbox[2]) / 2, pbox[3]
        is_rider = False
        for b in bikes:
            bw = b[2] - b[0]
            inside = (b[0] - 0.15 * bw) <= feet_x <= (b[2] + 0.15 * bw) and b[1] <= feet_y <= b[3] + 0.1 * (b[3] - b[1])
            if inside or _overlap_ratio(pbox, b) > 0.35:
                is_rider = True
                break
        (riders if is_rider else peds).add(d[0])
    return peds, riders


# --------------------------------------------------------------------------- #
# Speed
# --------------------------------------------------------------------------- #
def metres_per_pixel(cls: int, box_h_px: float) -> float:
    return REF_HEIGHT_M.get(cls, 1.2) / max(box_h_px, 1.0)


def speed_kmh(st: TrackState, cls: int, window: int = 6) -> Optional[float]:
    """Approximate ground speed. Uses the average box height over the window as the ruler."""
    h = list(st.history)[-window:]
    if len(h) < 3:
        return None
    vx, vy = st.velocity(window)
    avg_h = sum(p[2] for p in h) / len(h)
    v = math.hypot(vx, vy) * metres_per_pixel(cls, avg_h) * 3.6
    return v if 0 <= v < 150 else None     # ignore tracker glitches


# --------------------------------------------------------------------------- #
# Near-miss (conflict) detection
# --------------------------------------------------------------------------- #
SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3}


def classify_conflict(gap_m: float, ttc_s: Optional[float]) -> Optional[str]:
    """
    Thresholds follow common surrogate-safety practice (TTC under ~1.5 s is
    usually treated as a serious conflict). Returns None when it is not a conflict.
    """
    if gap_m < 1.0 or (ttc_s is not None and ttc_s < 1.0):
        return "high"
    if gap_m < 2.0 or (ttc_s is not None and ttc_s < 1.5):
        return "medium"
    if ttc_s is not None and ttc_s < 2.5 and gap_m < 12:
        return "low"
    return None


def pair_metrics(a: TrackState, a_cls: int, b: TrackState) -> tuple[float, Optional[float]]:
    """(gap in metres, time-to-collision in seconds or None if not closing)."""
    ax, ay, ah, _ = a.history[-1]
    bx, by, _, _ = b.history[-1]
    px, py = bx - ax, by - ay
    dist_px = math.hypot(px, py)
    m_per_px = metres_per_pixel(a_cls, ah)
    gap_m = dist_px * m_per_px
    avx, avy = a.velocity()
    bvx, bvy = b.velocity()
    rvx, rvy = bvx - avx, bvy - avy
    if dist_px < 1e-6:
        return 0.0, 0.0
    closing = -(px * rvx + py * rvy) / dist_px      # px/s, positive = getting closer
    ttc = dist_px / closing if closing > 1e-3 else None
    return gap_m, ttc


def find_conflict(rider: TrackState, rider_cls: int, others: list[tuple[TrackState, int, bool]],
                  t: float) -> Optional[dict]:
    """
    others: (track_state, cls, is_pedestrian) seen in the same frame.
    Returns the most severe conflict for this frame, or None.
    """
    best = None
    for st, cls, is_ped in others:
        if st.track_id == rider.track_id or not st.history:
            continue
        if abs(st.last_seen() - t) > 1e-6:
            continue
        if cls == PERSON and not is_ped:
            continue                                   # a rider, not a pedestrian
        if cls not in FOUR_WHEELERS and cls not in TWO_WHEELERS and cls != PERSON:
            continue
        gap_m, ttc = pair_metrics(rider, rider_cls, st)
        if cls != PERSON and ttc is None:
            continue        # vehicles count only when actually closing in (head-on), not riding alongside
        sev = classify_conflict(gap_m, ttc)
        if not sev:
            continue
        cand = {
            "with": "pedestrian" if cls == PERSON else ("two-wheeler" if cls in TWO_WHEELERS else "vehicle"),
            "severity": sev,
            "gap_m": round(gap_m, 1),
            "ttc_s": round(ttc, 2) if ttc is not None else None,
            "t": round(t, 2),
        }
        if best is None or _worse(cand, best):
            best = cand
    return best


def _worse(a: dict, b: dict) -> bool:
    sa, sb = SEVERITY_ORDER[a["severity"]], SEVERITY_ORDER[b["severity"]]
    if sa != sb:
        return sa > sb
    if a["with"] != b["with"]:
        return a["with"] == "pedestrian"               # pedestrians are most vulnerable
    ta = a["ttc_s"] if a["ttc_s"] is not None else 99
    tb = b["ttc_s"] if b["ttc_s"] is not None else 99
    return (ta, a["gap_m"]) < (tb, b["gap_m"])


def merge_conflict(current: Optional[dict], new: Optional[dict]) -> Optional[dict]:
    if new is None:
        return current
    if current is None or _worse(new, current):
        return new
    return current


# --------------------------------------------------------------------------- #
# Privacy
# --------------------------------------------------------------------------- #
def _pixelate(img: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> None:
    h, w = img.shape[:2]
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if x2 - x1 < 4 or y2 - y1 < 4:
        return
    roi = img[y1:y2, x1:x2]
    small = cv2.resize(roi, (max(1, (x2 - x1) // 8), max(1, (y2 - y1) // 8)), interpolation=cv2.INTER_LINEAR)
    img[y1:y2, x1:x2] = cv2.resize(small, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)


def privacy_blur(img: np.ndarray, dets: Iterable[tuple]) -> None:
    """
    In place. Faces: top ~28% of every person box (riders and pedestrians).
    Number plates: the zone where plates usually sit on each vehicle. This is an
    approximation (there is no plate detector), so it is labelled as such in the UI.
    """
    for d in dets:
        _tid, cls, _cf, x1, y1, x2, y2 = d
        bw, bh = x2 - x1, y2 - y1
        if cls == PERSON:
            _pixelate(img, int(x1), int(y1), int(x2), int(y1 + 0.28 * bh))
        elif cls in TWO_WHEELERS:
            _pixelate(img, int(x1 + 0.25 * bw), int(y1 + 0.50 * bh), int(x2 - 0.25 * bw), int(y1 + 0.92 * bh))
        elif cls in FOUR_WHEELERS:
            _pixelate(img, int(x1 + 0.28 * bw), int(y1 + 0.68 * bh), int(x2 - 0.28 * bw), int(y1 + 0.96 * bh))
