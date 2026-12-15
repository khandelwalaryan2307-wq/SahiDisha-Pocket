"""
Unit tests for the wrong-side logic using synthetic tracks.
Run:  cd backend && python -m pytest -q
"""
import math

from app.cv.direction import (
    FlowLearner, JudgeConfig, WrongSideJudge, Zone, cosine, make_grid_zones,
    point_in_polygon,
)

W, H = 1000, 600
MOTORCYCLE, CAR = 3, 2


def road_zone(direction=(1.0, 0.0)):
    # A horizontal road band across the middle of the frame, legal flow left -> right
    return Zone(id="z1", name="Main road", polygon=[[0, 0.3], [1, 0.3], [1, 0.7], [0, 0.7]],
                direction=direction)


def drive(judge, tid, cls, x0, y0, vx, vy, frames=30, box_h=40, fps=15):
    st = None
    for f in range(frames):
        st = judge.update(tid, cls, x0 + vx * f, y0 + vy * f, box_h, f / fps)
    return st


def test_point_in_polygon():
    sq = [[0, 0], [1, 0], [1, 1], [0, 1]]
    assert point_in_polygon(0.5, 0.5, sq)
    assert not point_in_polygon(1.5, 0.5, sq)


def test_cosine():
    assert math.isclose(cosine((1, 0), (1, 0)), 1.0)
    assert math.isclose(cosine((1, 0), (-1, 0)), -1.0)
    assert abs(cosine((1, 0), (0, 1))) < 1e-9


def test_correct_direction_not_flagged():
    j = WrongSideJudge([road_zone()], W, H)
    st = drive(j, 1, MOTORCYCLE, 100, 300, +12, 0)
    assert not st.flagged
    assert st.status == "ok"


def test_wrong_direction_flagged():
    flagged = []
    j = WrongSideJudge([road_zone()], W, H, on_flag=lambda s: flagged.append(s.track_id))
    st = drive(j, 7, MOTORCYCLE, 900, 300, -12, 0)
    assert st.flagged and st.status == "wrong"
    assert flagged == [7]                      # callback fires exactly once
    assert st.entry[0] > st.exit[0]            # moved right -> left


def test_cars_are_not_judged():
    j = WrongSideJudge([road_zone()], W, H)
    st = drive(j, 2, CAR, 900, 300, -12, 0)
    assert not st.flagged


def test_stationary_bike_not_flagged():
    j = WrongSideJudge([road_zone()], W, H)
    # tiny jitter, well under 25% of box height
    for f in range(60):
        st = j.update(3, MOTORCYCLE, 500 + (-1) ** f * 2, 300, 40, f / 15)
    assert not st.flagged


def test_short_wrong_wiggle_not_flagged():
    """A rider who drifts backwards for only a couple of frames is not flagged."""
    j = WrongSideJudge([road_zone()], W, H, cfg=JudgeConfig(min_streak=6))
    st = drive(j, 4, MOTORCYCLE, 100, 300, +12, 0, frames=20)
    x = 100 + 12 * 19
    for f in range(3):
        x -= 12
        st = j.update(4, MOTORCYCLE, x, 300, 40, (20 + f) / 15)
    assert not st.flagged


def test_outside_zone_is_unknown():
    j = WrongSideJudge([road_zone()], W, H)
    st = drive(j, 5, MOTORCYCLE, 900, 50, -12, 0)     # y=50 is above the road band
    assert not st.flagged and st.status == "unknown"


def test_summary_share():
    j = WrongSideJudge([road_zone()], W, H)
    drive(j, 1, MOTORCYCLE, 100, 300, +12, 0)
    drive(j, 2, MOTORCYCLE, 100, 320, +12, 0)
    drive(j, 3, MOTORCYCLE, 100, 340, +12, 0)
    drive(j, 4, MOTORCYCLE, 900, 360, -12, 0)
    s = j.summary()
    assert s["two_wheelers_judged"] == 4
    assert s["wrong_side"] == 1
    assert math.isclose(s["share"], 0.25)


def test_flow_learner_prefers_cars():
    """10 cars go right, 6 bikes go left (wrong-side). Learned direction must be 'right'."""
    z = Zone(id="z1", name="road", polygon=[[0, 0], [1, 0], [1, 1], [0, 1]])
    fl = FlowLearner()
    tid = 0
    for i in range(10):
        tid += 1
        for f in range(20):
            fl.observe(tid, CAR, z, 100 + 15 * f, 300, 50)
    for i in range(6):
        tid += 1
        for f in range(20):
            fl.observe(tid, MOTORCYCLE, z, 900 - 15 * f, 300, 40)
    fl.apply([z])
    assert z.learned and z.direction[0] > 0.9


def test_flow_learner_rejects_mixed_cell():
    """Equal traffic both ways in one cell -> no direction (cell is not judged)."""
    z = Zone(id="z1", name="road", polygon=[[0, 0], [1, 0], [1, 1], [0, 1]])
    fl = FlowLearner()
    for i in range(10):
        sign = 1 if i % 2 == 0 else -1
        for f in range(20):
            fl.observe(i, CAR, z, 500 + sign * 15 * f, 300, 50)
    fl.apply([z])
    assert z.direction is None


def test_grid_learns_two_way_road():
    """Two-way road: top half flows right, bottom half flows left; each cell learns its own way."""
    zones = make_grid_zones(cols=4, rows=2)
    fl = FlowLearner()
    tid = 0
    for lane_y, vx in ((150, +15), (450, -15)):
        for i in range(8):
            tid += 1
            for f in range(60):
                x = (50 + vx * f) if vx > 0 else (950 + vx * f)
                y = lane_y
                from app.cv.direction import find_zone
                fl.observe(tid, CAR, find_zone(zones, x, y, W, H), x, y, 50)
    fl.apply(zones)
    top = [z for z in zones if z.id.startswith("g0") and z.direction]
    bottom = [z for z in zones if z.id.startswith("g1") and z.direction]
    assert top and all(z.direction[0] > 0.9 for z in top)
    assert bottom and all(z.direction[0] < -0.9 for z in bottom)
