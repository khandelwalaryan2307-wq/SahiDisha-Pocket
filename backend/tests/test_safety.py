"""Tests for near-miss, speed and pedestrian/rider logic.  Run: python -m pytest -q"""
from app.cv.direction import TrackState
from app.cv.safety import classify_conflict, find_conflict, pair_metrics, speed_kmh, split_people

MOTO, CAR, PERSON = 3, 2, 0


def track(tid, cls, x0, y0, vx, vy, n=8, box_h=60, fps=10):
    st = TrackState(track_id=tid, cls=cls)
    for i in range(n):
        st.history.append((x0 + vx * i / fps, y0 + vy * i / fps, box_h, i / fps))
    return st


def test_rider_is_not_pedestrian():
    bike = (1, MOTO, 0.9, 100, 200, 160, 260)
    rider = (2, PERSON, 0.9, 105, 150, 155, 250)       # sits on the bike
    walker = (3, PERSON, 0.9, 400, 150, 430, 260)      # far away, on foot
    peds, riders = split_people([bike, rider, walker])
    assert peds == {3} and riders == {2}


def test_head_on_ttc():
    # wrong-side bike going left at 60 px/s, car coming right at 60 px/s, 120 px apart -> TTC 1.0 s
    bike = track(1, MOTO, 300, 300, -60, 0)
    car = track(2, CAR, bike.history[-1][0] - 120 - 60 * 0.7, 300, 60, 0)
    gap, ttc = pair_metrics(bike, MOTO, car)
    assert ttc is not None and 0.9 < ttc < 1.1


def test_moving_apart_has_no_ttc():
    a = track(1, MOTO, 300, 300, -60, 0)
    b = track(2, CAR, 500, 300, 60, 0)
    _, ttc = pair_metrics(a, MOTO, b)
    assert ttc is None


def test_severity_levels():
    assert classify_conflict(0.5, None) == "high"
    assert classify_conflict(5.0, 0.8) == "high"
    assert classify_conflict(5.0, 1.3) == "medium"
    assert classify_conflict(8.0, 2.0) == "low"
    assert classify_conflict(20.0, None) is None


def test_pedestrian_conflict_found_and_rider_ignored():
    bike = track(1, MOTO, 300, 300, -80, 0)
    walker = track(2, PERSON, bike.history[-1][0] - 40, 300, 0, 0, box_h=120)
    own_rider = track(3, PERSON, bike.history[-1][0], 290, -80, 0, box_h=110)
    t = bike.history[-1][3]
    others = [(walker, PERSON, True), (own_rider, PERSON, False)]
    c = find_conflict(bike, MOTO, others, t)
    assert c and c["with"] == "pedestrian" and c["severity"] == "high"


def test_speed_from_box_height():
    # 1.1 m tall box = 55 px -> 0.02 m/px; moving 500 px/s -> 10 m/s = 36 km/h
    st = track(1, MOTO, 0, 300, 500, 0, box_h=55)
    v = speed_kmh(st, MOTO)
    assert v is not None and 34 < v < 38


def test_riding_alongside_is_not_a_near_miss():
    a = track(1, MOTO, 300, 300, -60, 0)
    b = track(2, MOTO, 300, 330, -60, 0)       # same direction, same speed, close by
    assert find_conflict(a, MOTO, [(b, MOTO, False)], a.history[-1][3]) is None
