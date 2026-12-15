"""
Make a SYNTHETIC test clip for smoke-testing the pipeline (not real evidence).

Real car and motorcycle photos from the COCO128 sample set are cut out and
moved across a drawn two-way road. Top carriageway flows left -> right,
bottom carriageway flows right -> left. Some motorcycles in the top
carriageway ride right -> left (wrong-side). The script prints the ground truth.

Usage:
  curl -L -o coco128.zip https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip
  unzip coco128.zip
  python tools/make_synthetic_clip.py --coco coco128 --out sample_synthetic.mp4
"""
import argparse
import glob
import os
import random

import cv2
import numpy as np

W, H, FPS = 960, 540, 25


def load_sprites(coco_dir, cls_id, min_w, max_n=25):
    sprites = []
    for lbl in sorted(glob.glob(os.path.join(coco_dir, "labels", "train2017", "*.txt"))):
        img_path = lbl.replace("labels", "images").replace(".txt", ".jpg")
        img = cv2.imread(img_path)
        if img is None:
            continue
        ih, iw = img.shape[:2]
        for line in open(lbl):
            c, cx, cy, bw, bh = map(float, line.split())
            if int(c) != cls_id:
                continue
            x1, y1 = int((cx - bw / 2) * iw), int((cy - bh / 2) * ih)
            x2, y2 = int((cx + bw / 2) * iw), int((cy + bh / 2) * ih)
            if x2 - x1 < min_w or y2 - y1 < min_w * 0.6:
                continue
            m = 6
            crop = img[max(0, y1 - m):min(ih, y2 + m), max(0, x1 - m):min(iw, x2 + m)]
            sprites.append(crop)
            if len(sprites) >= max_n:
                return sprites
    return sprites


def verify_sprites(sprites, cls_id, target_w, bg):
    """Keep only sprites YOLO recognises as `cls_id` once pasted on the road (needs ultralytics)."""
    from ultralytics import YOLO
    model = YOLO("yolov8n.pt")
    keep = []
    for spr in sprites:
        s = target_w / spr.shape[1]
        sp = cv2.resize(spr, (target_w, max(10, int(spr.shape[0] * s))))
        canvas = bg.copy()
        y0 = 245 - sp.shape[0]
        canvas[max(0, y0):245, 400:400 + target_w] = sp[max(0, -y0):]
        r = model.predict(canvas, imgsz=640, conf=0.4, verbose=False)[0]
        if any(int(c) == cls_id for c in r.boxes.cls.tolist()):
            keep.append(spr)
    return keep


def road_background():
    bg = np.full((H, W, 3), (95, 105, 100), np.uint8)              # verge
    cv2.rectangle(bg, (0, 120), (W, 255), (70, 70, 72), -1)        # top carriageway
    cv2.rectangle(bg, (0, 285), (W, 420), (70, 70, 72), -1)        # bottom carriageway
    cv2.rectangle(bg, (0, 255), (W, 285), (60, 120, 70), -1)       # median
    for x in range(0, W, 60):
        cv2.line(bg, (x, 187), (x + 30, 187), (220, 220, 220), 2)
        cv2.line(bg, (x, 352), (x + 30, 352), (220, 220, 220), 2)
    noise = np.random.default_rng(1).integers(0, 12, (H, W, 3), dtype=np.uint8)
    return cv2.add(bg, noise)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--coco", default="coco128")
    ap.add_argument("--out", default="sample_synthetic.mp4")
    ap.add_argument("--seconds", type=int, default=45)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--verify", action="store_true", help="keep only sprites YOLO detects")
    a = ap.parse_args()
    random.seed(a.seed)

    bg = road_background()
    cars = load_sprites(a.coco, 2, 45, max_n=60)
    bikes = load_sprites(a.coco, 3, 30, max_n=60)
    if a.verify:
        cars = verify_sprites(cars, 2, 125, bg)
        bikes = verify_sprites(bikes, 3, 100, bg)
    print(f"sprites: {len(cars)} cars, {len(bikes)} motorcycles")

    lanes = {  # carriageway lanes: (y_bottom, direction)
        "top_a": (178, +1), "top_b": (245, +1),
        "bot_a": (343, -1), "bot_b": (410, -1),
    }
    vehicles, wrong_truth = [], 0
    total = a.seconds * FPS
    next_spawn = {k: random.randint(0, 20) for k in lanes}
    writer = cv2.VideoWriter(a.out, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))

    for f in range(total):
        for lane, (yb, d) in lanes.items():
            if f >= next_spawn[lane]:
                is_bike = random.random() < 0.55
                spr = random.choice(bikes if is_bike else cars)
                target_w = random.randint(95, 108) if is_bike else random.randint(115, 140)
                s = target_w / spr.shape[1]
                spr = cv2.resize(spr, (target_w, max(10, int(spr.shape[0] * s))))
                direction = d
                wrong = False
                # ~40% of bikes in the near lane of the top carriageway go wrong-side,
                # but only in the first 85% of the clip so every one fully crosses.
                if is_bike and lane == "top_b" and random.random() < 0.4 and f < total * 0.85:
                    direction, wrong = -d, True
                    wrong_truth += 1
                speed = random.uniform(5, 8) * (0.9 if is_bike else 1.0)
                x = -spr.shape[1] if direction > 0 else W
                vehicles.append({"spr": spr, "x": float(x), "yb": yb, "v": speed * direction, "wrong": wrong})
                next_spawn[lane] = f + random.randint(28, 55)

        frame = bg.copy()
        for v in vehicles:
            v["x"] += v["v"]
            spr = v["spr"]
            sh, sw = spr.shape[:2]
            x0, y0 = int(v["x"]), v["yb"] - sh
            X0, X1 = max(0, x0), min(W, x0 + sw)
            Y0, Y1 = max(0, y0), min(H, y0 + sh)
            if X1 > X0 and Y1 > Y0:
                frame[Y0:Y1, X0:X1] = spr[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0]
        vehicles = [v for v in vehicles if -300 < v["x"] < W + 300]
        writer.write(frame)

    writer.release()
    print(f"wrote {a.out}: {a.seconds}s, ground truth wrong-side motorcycles = {wrong_truth}")


if __name__ == "__main__":
    main()
