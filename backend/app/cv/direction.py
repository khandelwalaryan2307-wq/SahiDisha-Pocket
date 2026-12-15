"""
Core wrong-side logic for SahiDisha.

Pure Python / numpy only (no YOLO, no OpenCV) so it can be unit-tested
with synthetic tracks.

Coordinate conventions
----------------------
* Zone polygons are stored NORMALISED (0..1) so the frontend can draw them
  at any display size.
* Track points are in PIXELS of the processed frame. We normalise when
  checking zone membership.
* A zone's `direction` is a unit vector (dx, dy) in IMAGE coordinates
  (x right, y down). Because we compare directions inside the same camera
  image, no real-world calibration (homography) is needed.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Optional

# COCO class ids used by YOLOv8
CLASS_NAMES = {0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
PERSON = 0
TWO_WHEELERS = {1, 3}
FOUR_WHEELERS = {2, 5, 7}
VEHICLE_CLASSES = sorted(TWO_WHEELERS | FOUR_WHEELERS)
DETECT_CLASSES = sorted({PERSON} | TWO_WHEELERS | FOUR_WHEELERS)   # people too, for pedestrian conflicts


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #
def point_in_polygon(x: float, y: float, poly: list[list[float]]) -> bool:
    """Ray-casting test. `poly` is a list of [x, y]."""
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def unit(dx: float, dy: float) -> tuple[float, float]:
    n = math.hypot(dx, dy)
    if n < 1e-9:
        return (0.0, 0.0)
    return (dx / n, dy / n)


def cosine(a: tuple[float, float], b: tuple[float, float]) -> float:
    na = math.hypot(*a)
    nb = math.hypot(*b)
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return (a[0] * b[0] + a[1] * b[1]) / (na * nb)


# --------------------------------------------------------------------------- #
# Zones
# --------------------------------------------------------------------------- #
@dataclass
class Zone:
    id: str
    name: str
    polygon: list[list[float]]            # normalised [[x, y], ...]
    direction: Optional[tuple[float, float]] = None   # unit vector, image coords
    source: str = "manual"                # "manual" | "grid"
    learned: bool = False                 # direction learned automatically?
    samples: int = 0                      # vehicles used to learn direction
    consistency: float = 0.0              # 0..1, how aligned the learned flow was

    def contains_norm(self, nx: float, ny: float) -> bool:
        return point_in_polygon(nx, ny, self.polygon)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "polygon": self.polygon,
            "direction": list(self.direction) if self.direction else None,
            "source": self.source,
            "learned": self.learned,
            "samples": self.samples,
            "consistency": round(self.consistency, 3),
        }

    @staticmethod
    def from_dict(d: dict) -> "Zone":
        direction = d.get("direction")
        if direction:
            direction = unit(float(direction[0]), float(direction[1]))
            if direction == (0.0, 0.0):
                direction = None
        return Zone(
            id=str(d["id"]),
            name=d.get("name") or str(d["id"]),
            polygon=[[float(p[0]), float(p[1])] for p in d["polygon"]],
            direction=direction,
            source=d.get("source", "manual"),
            learned=bool(d.get("learned", False)),
            samples=int(d.get("samples", 0)),
            consistency=float(d.get("consistency", 0.0)),
        )


def make_grid_zones(cols: int = 6, rows: int = 4) -> list[Zone]:
    """Full-auto mode: split the frame into a grid; each cell learns its own flow."""
    zones = []
    for r in range(rows):
        for c in range(cols):
            x0, x1 = c / cols, (c + 1) / cols
            y0, y1 = r / rows, (r + 1) / rows
            zones.append(
                Zone(
                    id=f"g{r}_{c}",
                    name=f"Cell {r + 1}-{c + 1}",
                    polygon=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
                    source="grid",
                )
            )
    return zones


def find_zone(zones: list[Zone], px: float, py: float, width: int, height: int) -> Optional[Zone]:
    nx, ny = px / max(width, 1), py / max(height, 1)
    for z in zones:
        if z.contains_norm(nx, ny):
            return z
    return None


# --------------------------------------------------------------------------- #
# Auto-calibration: learn the legal direction of each zone from traffic flow
# --------------------------------------------------------------------------- #
class FlowLearner:
    """
    Watches traffic for a calibration window and learns each zone's
    dominant direction of travel.

    Idea: most vehicles obey the rules, and four-wheelers (cars, buses,
    trucks) almost never ride wrong-side. So we prefer four-wheeler
    movement to learn the legal direction, and fall back to all vehicles
    when there are too few four-wheelers in a zone.

    Each track contributes ONE net-movement vector per zone, so a single
    slow vehicle cannot dominate the result.
    """

    def __init__(self, min_move_factor: float = 0.6, min_move_px: float = 6.0):
        self.min_move_factor = min_move_factor
        self.min_move_px = min_move_px
        # (track_id, zone_id) -> [first_x, first_y, last_x, last_y, max_box_h, cls]
        self._spans: dict[tuple[int, str], list] = {}

    def observe(self, track_id: int, cls: int, zone: Optional[Zone], x: float, y: float, box_h: float) -> None:
        if zone is None or cls == PERSON:     # pedestrians walk any way: never learn from them
            return
        key = (track_id, zone.id)
        s = self._spans.get(key)
        if s is None:
            self._spans[key] = [x, y, x, y, box_h, cls]
        else:
            s[2], s[3] = x, y
            s[4] = max(s[4], box_h)

    def _vectors(self) -> dict[str, dict[str, list[tuple[float, float]]]]:
        out: dict[str, dict[str, list[tuple[float, float]]]] = {}
        for (_tid, zid), (fx, fy, lx, ly, bh, cls) in self._spans.items():
            dx, dy = lx - fx, ly - fy
            if math.hypot(dx, dy) < max(self.min_move_px, self.min_move_factor * bh):
                continue
            bucket = out.setdefault(zid, {"four": [], "all": []})
            u = unit(dx, dy)
            bucket["all"].append(u)
            if cls in FOUR_WHEELERS:
                bucket["four"].append(u)
        return out

    def apply(self, zones: list[Zone], min_samples: int = 5, min_consistency: float = 0.55,
              overwrite_manual: bool = False) -> list[Zone]:
        """
        Fill in `direction` for zones that do not have one yet (or all zones,
        if overwrite_manual). Zones with too little / too inconsistent
        traffic keep direction=None and are simply not judged.
        """
        vecs = self._vectors()
        for z in zones:
            if z.direction is not None and not overwrite_manual:
                continue
            bucket = vecs.get(z.id)
            if not bucket:
                continue
            sample = bucket["four"] if len(bucket["four"]) >= min_samples else bucket["all"]
            if len(sample) < min_samples:
                continue
            mx = sum(v[0] for v in sample) / len(sample)
            my = sum(v[1] for v in sample) / len(sample)
            consistency = math.hypot(mx, my)   # 1.0 = everyone same way, ~0 = mixed
            if consistency < min_consistency:
                # Two-way traffic in one cell, or turning traffic: don't guess.
                z.samples, z.consistency = len(sample), consistency
                continue
            z.direction = unit(mx, my)
            z.learned = True
            z.samples = len(sample)
            z.consistency = consistency
        return zones


# --------------------------------------------------------------------------- #
# The judge: decides, frame by frame, whether a two-wheeler is wrong-side
# --------------------------------------------------------------------------- #
@dataclass
class TrackState:
    track_id: int
    cls: int
    history: deque = field(default_factory=lambda: deque(maxlen=90))  # (x, y, box_h, t)
    wrong_streak: int = 0
    moving_frames: int = 0
    judged: bool = False           # was this track ever judged in a zone with a known direction?
    flagged: bool = False
    flag_t: Optional[float] = None
    flag_zone: Optional[str] = None
    entry: Optional[tuple[float, float]] = None
    exit: Optional[tuple[float, float]] = None
    wrong_path: list = field(default_factory=list)   # pixel points while wrong
    min_cos: float = 1.0
    last_cos: Optional[float] = None
    status: str = "unknown"        # "ok" | "wrong" | "unknown"
    speeds_kmh: list = field(default_factory=list)   # estimated while wrong-side
    conflict: Optional[dict] = None                  # worst near-miss while wrong-side

    def velocity(self, window: int = 6) -> tuple[float, float]:
        """Pixels per second over the last `window` observations."""
        h = self.history
        if len(h) < 2:
            return (0.0, 0.0)
        a = h[-min(window, len(h))]
        b = h[-1]
        dt = b[3] - a[3]
        if dt <= 0:
            return (0.0, 0.0)
        return ((b[0] - a[0]) / dt, (b[1] - a[1]) / dt)

    def last_seen(self) -> float:
        return self.history[-1][3] if self.history else 0.0


@dataclass
class JudgeConfig:
    window: int = 8                # processed frames to measure movement over (~0.5-1 s)
    cos_threshold: float = -0.5    # angle > 120 degrees from legal direction
    min_streak: int = 6            # consecutive "wrong" frames before flagging
    min_move_factor: float = 0.25  # movement must exceed 25% of box height (perspective-aware)
    min_move_px: float = 3.0
    two_wheelers_only: bool = True


class WrongSideJudge:
    def __init__(self, zones: list[Zone], width: int, height: int, cfg: JudgeConfig | None = None,
                 on_flag: Optional[Callable[[TrackState], None]] = None):
        self.zones = zones
        self.width = width
        self.height = height
        self.cfg = cfg or JudgeConfig()
        self.tracks: dict[int, TrackState] = {}
        self.on_flag = on_flag
        self.zone_two_wheelers: dict[str, set[int]] = {}

    def _zone_at(self, x: float, y: float) -> Optional[Zone]:
        return find_zone(self.zones, x, y, self.width, self.height)

    def update(self, track_id: int, cls: int, x: float, y: float, box_h: float, t: float) -> TrackState:
        """
        Feed one observation (bottom-centre of the box, in pixels).
        Returns the track's state; state.status is "ok" | "wrong" | "unknown".
        """
        cfg = self.cfg
        st = self.tracks.get(track_id)
        if st is None:
            st = TrackState(track_id=track_id, cls=cls)
            self.tracks[track_id] = st
        st.history.append((x, y, box_h, t))

        if cfg.two_wheelers_only and cls not in TWO_WHEELERS:
            st.status = "unknown"
            return st

        if len(st.history) < max(3, cfg.window // 2):
            return st

        idx = -min(cfg.window, len(st.history))
        ox, oy, _, _ = st.history[idx]
        mv = (x - ox, y - oy)
        dist = math.hypot(*mv)
        avg_h = sum(h[2] for h in list(st.history)[idx:]) / abs(idx)

        zone = self._zone_at(x, y)
        if zone is None or zone.direction is None:
            st.wrong_streak = 0
            st.status = "unknown" if not st.flagged else "wrong"
            return st

        if dist < max(cfg.min_move_px, cfg.min_move_factor * avg_h):
            # Stationary or jittering: keep previous status, don't build a streak.
            return st

        st.moving_frames += 1
        # Count a track as "judged" only after it has moved for as long as a flag needs.
        # This stops short, broken tracks (tracker ID switches) from inflating the total.
        if st.moving_frames >= cfg.min_streak:
            st.judged = True
            self.zone_two_wheelers.setdefault(zone.id, set()).add(track_id)

        c = cosine(mv, zone.direction)
        st.last_cos = c
        st.min_cos = min(st.min_cos, c)

        if c < cfg.cos_threshold:
            if st.wrong_streak == 0:
                st.entry = (ox, oy)          # where the wrong-side run began
                st.wrong_path = [(ox, oy)]
            st.wrong_streak += 1
            st.wrong_path.append((x, y))
            st.exit = (x, y)
            if not st.flagged and st.wrong_streak >= cfg.min_streak:
                st.flagged = True
                st.judged = True
                self.zone_two_wheelers.setdefault(zone.id, set()).add(track_id)
                st.flag_t = t
                st.flag_zone = zone.id
                if self.on_flag:
                    self.on_flag(st)
            st.status = "wrong" if st.flagged else "unknown"
        else:
            st.wrong_streak = 0
            st.status = "wrong" if st.flagged else ("ok" if c > 0 else "unknown")
        return st

    # ---------------------------------------------------------------- summary
    def summary(self) -> dict:
        judged = [s for s in self.tracks.values() if s.judged and s.cls in TWO_WHEELERS]
        flagged = [s for s in judged if s.flagged]
        return {
            "two_wheelers_judged": len(judged),
            "wrong_side": len(flagged),
            "share": (len(flagged) / len(judged)) if judged else 0.0,
            "per_zone": {
                zid: {
                    "two_wheelers": len(ids),
                    "wrong_side": sum(1 for i in ids if self.tracks[i].flagged),
                }
                for zid, ids in self.zone_two_wheelers.items()
            },
        }
