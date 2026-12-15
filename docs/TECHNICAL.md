# SahiDisha — wrong-side riding, measured

> **Fines treat the symptom. SahiDisha finds the missing U-turn that causes it.**

SahiDisha turns ordinary CCTV or phone footage of a road into evidence of wrong-side two-wheeler riding. It learns the legal direction of traffic, flags every two-wheeler going against it, measures how often it happens, and calculates the detour riders avoid by doing it, so the road authority can fix the road instead of only issuing fines.

Built for the **IIT Madras CoERS Road Safety Hackathon**. Runs entirely on a laptop CPU, with no paid hardware.

---

## 1. Theme and problem

**Theme:** Protecting Two-Wheeler Riders and Pedestrians.

**Problem:** Two-wheeler riders in Indian cities routinely ride on the wrong side of divided roads, because the nearest legal U-turn or median gap is too far away. That puts them head-on against vehicles, and in the path of pedestrians who only look toward the traffic they expect. Today's response is fines, which punish the behaviour but never fix the road design that causes it. There is no low-cost way for road authorities to measure where wrong-side riding happens and find the missing crossing behind it.

**Who gets hurt, where and when:** two-wheeler riders (mostly 18–45, including commuters and delivery riders), plus the pedestrians and riders they collide with. It happens on urban arterial roads with long medians, service lanes beside flyovers and highways, and near markets and residential colonies, especially at peak hours.

> **Evidence (fill in before submitting):** MoRTH's annual *Road Accidents in India* report lists "driving on the wrong side" as its own cause of crashes and deaths. Quote the 2024 figure from that report, plus two-wheeler and pedestrian shares of deaths (46.2% and 20.6% in 2024, from the hackathon theme statement).

## 2. Solution overview

**What it does**
1. **Detects and tracks** every vehicle and pedestrian in the video (YOLOv8n + ByteTrack).
2. **Learns the legal direction** of each part of the road automatically from the flow of cars, buses and trucks, which almost never go wrong-side. Alternatively, you draw lanes and arrows yourself.
3. **Flags each two-wheeler** moving against the legal direction, with a snapshot and the exact point where it joined and left the wrong side.
4. **Measures** wrong-side riders per hour and the share of all two-wheelers.
5. **Finds the root cause:** using OpenStreetMap routing, it measures the legal route (to the nearest U-turn and back) and compares it with the wrong-side shortcut.
6. **Writes a recommendation brief** for the Traffic Police and the road agency, in **English and Hindi**, using **Sarvam AI** (Indian LLM, `sarvam-105b`). Without an API key it falls back to built-in templates.
7. **Near-miss severity:** when a wrong-side rider comes close to a pedestrian, or is closing in head-on on another vehicle, it scores a near-miss using time-to-collision (TTC) and gap. Pedestrians are told apart from riders automatically.
8. **Speed estimate** for each wrong-side rider, using the vehicle's own size as a ruler (approximate, ±30%).
9. **Live mode:** webcam, CCTV stream (RTSP/HTTP), or a real-time replay of a recorded clip, with an annotated live feed and counters. When stopped, it becomes a normal analysis.
10. **Before/after with a significance test:** record the same location again after a fix. An exact Poisson rate test tells you whether the drop is real or could be chance.
11. **Printable evidence report** (A4, English and Hindi) for the Traffic Police / PWD, with snapshots, paths, actions, method, measured accuracy and a signature block.
12. **City hotspot map:** every analysed spot, sized by rate and coloured by risk, with a fix-first priority list.
13. **Accuracy checker:** count wrong-side riders yourself on a box-free copy of the video; SahiDisha computes precision, recall and F1 against its detections.
14. **Privacy by design:** faces and likely number-plate areas are pixelated in every output video and snapshot (on by default).
15. **Voice summary:** a short spoken brief in Hindi or English for field officers, via Sarvam's Bulbul text-to-speech.

**Who uses it:** Traffic Police, municipal / PWD / NHAI road engineers, and smart-city command-and-control centres that already run CCTV.

**Novelty:** existing systems treat wrong-side riding as an enforcement problem (detect → fine). SahiDisha treats it as a **design problem**: it locates where riders join the wrong side, quantifies the detour that drives the behaviour, and recommends the engineering fix, with a before/after metric to prove it worked. Auto-calibration means it works on any camera with no setup.

## 3. How it works

```
Video ─► YOLOv8n ─► ByteTrack ─► Direction learning ─► Wrong-side judge ─► Events + stats ─► Recommendation
         (detect)   (track IDs)   (FlowLearner)         (cosine test)        (SQLite)          (OSRM + Sarvam)
```

**Direction learning (auto mode).** The frame is split into a 6×4 grid. During the first 90 seconds, each vehicle contributes one net-movement vector per cell. Four-wheelers are preferred, since they almost never ride wrong-side. A cell gets a legal direction only if enough vehicles agree (mean unit-vector length ≥ 0.55). Cells with two-way or turning traffic are left unjudged rather than guessed.

**Wrong-side test.** For each two-wheeler, the movement over the last ~0.7 s is compared with the legal direction of the zone it is in, using cosine similarity:

- cos ≈ +1 means correct direction, cos ≈ −1 means wrong-side.
- A rider is flagged only when cos < −0.5 (more than 120° off) for about 0.5 s in a row. It must also move more than 25% of its own box height, which makes the test perspective-aware and ignores parked or jittering bikes.

All of this works in image coordinates, so no camera calibration is needed.

**Near-miss (surrogate safety measure).** For every two-wheeler currently riding wrong-side, each nearby road user is checked:
- *Gap* = distance between the two, in metres. The rider's box height (about 1.1 m for a motorcycle) is used as the scale.
- *Time-to-collision* = gap ÷ closing speed, computed from both tracks' velocities.
- **High** if TTC < 1.0 s or gap < 1 m; **medium** if TTC < 1.5 s or gap < 2 m; **low** if TTC < 2.5 s within 12 m.
- Vehicles count only when actually closing in (head-on), not when riding alongside. Pedestrians count on closeness alone.
- A person whose feet sit on a two-wheeler's box is a rider, not a pedestrian.

**Root cause.** The legal route is the OSRM road distance camera → U-turn → camera. Distance saved by violating = legal route − wrong-side shortcut. If the routing server is unreachable, a labelled straight-line estimate (×1.25) is used.

**Architecture**

| Part | Tech |
|---|---|
| Detection and tracking | Python, Ultralytics YOLOv8n (COCO classes: bicycle, motorcycle, car, bus, truck), ByteTrack, OpenCV |
| API | FastAPI, SQLite, background worker (one job at a time) |
| Recommendation | Rule engine + Sarvam AI chat completions (`sarvam-105b`, English and Hindi) |
| Routing | OSRM on OpenStreetMap (free public server) |
| Dashboard | Next.js 16, React 19, Tailwind CSS 4, Recharts, Leaflet / OpenStreetMap |

```
sahidisha/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI routes
│   │   ├── db.py                # SQLite
│   │   ├── config.py
│   │   ├── cv/direction.py      # zones, FlowLearner, WrongSideJudge (pure logic, unit-tested)
│   │   ├── cv/pipeline.py       # video → detections → events → annotated video
│   │   └── services/            # report.py, sarvam.py, routing.py
│   ├── tests/test_direction.py  # 12 unit tests with synthetic tracks
│   └── tools/make_synthetic_clip.py
└── frontend/                    # Next.js dashboard
```

**API** (interactive docs at `http://localhost:8000/docs`)

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/analyses` | Upload video + location, camera / U-turn points, mode |
| GET | `/api/analyses`, `/api/analyses/{id}` | List / detail (status, progress, summary, recommendation) |
| PUT | `/api/analyses/{id}/zones` | Save hand-drawn lanes and start processing |
| POST | `/api/analyses/{id}/process` | Re-run (`?mode=auto` to re-learn directions) |
| GET | `/api/analyses/{id}/events`, `/events.csv`, `/stats` | Events, CSV export, timeline + path data |
| POST | `/api/analyses/{id}/recommendation` | Update map points and regenerate the brief (Sarvam) |
| GET | `/api/locations/{location}/compare` | Before/after across recordings, with the significance test |
| POST | `/api/live` | Start a live session (webcam / stream / replay) |
| GET | `/api/live/{id}/stream`, `/state` · POST `/stop` | MJPEG live feed, live counters, stop and save |
| GET/PUT | `/api/analyses/{id}/evaluation` · GET `/api/accuracy` | Hand-count accuracy check (per video and pooled) |
| GET | `/api/analyses/{id}/audio/{en\|hi}` | Spoken summary (Sarvam TTS) |

## 4. Setup and run

**Windows, one click:** double-click `Start-SahiDisha.bat` next to the `sahidisha` folder. It installs everything the first time, then starts the backend and the website and opens **http://localhost:3000**. Run it again any time to restart.

**Show it to judges on their devices:** while it's running, double-click `Share-Online.bat`. It opens a free Cloudflare quick tunnel and prints a temporary public link (`https://….trycloudflare.com`). Anyone with that link can use the site, so share it only with the judges, and close the window afterwards. The link stops when the window closes or the laptop sleeps.

**Manual setup (any OS):** needs Python 3.10+ and Node.js 20+. No GPU.

**Backend**
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env      # macOS/Linux: cp .env.example .env
# open .env and paste your key:  SARVAM_API_KEY=sk_...
uvicorn app.main:app --port 8000
```
The first run downloads `yolov8n.pt` (6 MB) automatically. To make PyTorch smaller on a CPU-only laptop, you can first install `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`.

**Frontend** (second terminal)
```bash
cd frontend
npm install
copy .env.example .env.local    # macOS/Linux: cp .env.example .env.local (optional)
npm run build
npm run start            # or: npm run dev  while developing
```
Open **http://localhost:3000** → **New analysis** → upload a video, or **Live** to run on a camera or replay a clip in real time.

**Tests**
```bash
cd backend
python -m pytest -q
```

**Filming tips:** film from a foot overbridge or the pavement, never from the road. Keep the camera steady (a tripod or wall), and the road at a slight angle from above. Bikes should appear at least ~60 px tall at 960 px width. Record 10–15 minutes at peak hour.

## 5. Data and components

| Item | Cost |
|---|---|
| Footage | Your own phone video, or existing CCTV, ₹0 |
| YOLOv8n pretrained on COCO (no training needed) | ₹0 (AGPL-3.0) |
| OpenStreetMap tiles + OSRM routing | ₹0 |
| Sarvam AI API | Free credits on signup; optional |
| Hardware | Existing laptop (tested target: Ryzen 5 5500U, 16 GB RAM, no GPU) |

`tools/make_synthetic_clip.py` builds a **synthetic** smoke-test clip from COCO photos. It tests the software only and is **not** evidence.

## 6. Results

**Unit tests:** 23/23 pass. They cover:
- **Direction logic:** correct and wrong directions, stationary bikes, short backward wiggles, cars being ignored, out-of-zone tracks, auto-learning when wrong-side bikes are present, rejection of mixed-direction cells, and two-way roads.
- **Safety logic:** riders told apart from pedestrians, time-to-collision on a head-on path, no TTC when moving apart, severity levels, pedestrian conflicts, riders alongside not counted, and the speed estimate.
- **Statistics:** binomial p-values, a clear drop flagged as significant, small counts not significant, and unequal durations.

**Synthetic smoke test** (50 s, 960×540, two-way road, 2-core cloud CPU):
- Auto-calibration learned the correct direction for both carriageways (top →, bottom ←).
- Wrong-side flagged: **6**, matching the 6 in ground truth (count-level match; events were not matched one by one).
- Processing time: ~95–130 s on 2 cores, including the calibration pass.
- Live replay of the same clip: about 10–12 frames analysed per second on 2 cores. Riders in the first learning period (default 45 s) are not judged unless directions are reused from an earlier analysis.

**Real-footage evaluation (to do on your clips):** open **Check accuracy** on 3–4 analyses, mark every wrong-side rider you see, and report the precision and recall it gives (also printed in each report).

**Where it fails / limits**
- Small, distant bikes are missed by YOLOv8n. Move the camera closer or zoom in.
- Heavy occlusion (buses blocking bikes) and night footage reduce detection.
- Tracker ID switches in dense traffic inflate the two-wheeler track count, which lowers the "share" figure. The wrong-side count is more reliable.
- Auto mode needs mostly-compliant traffic in each area. Where wrong-side riding is the majority, draw the lanes manually.
- Camera shake breaks direction estimates. Use a tripod.
- Per-hour rates from clips under 5 minutes are extrapolations (the app warns about this).
- Speeds and near-miss distances are single-camera estimates (about ±30%). Riders and pedestrians partly hidden behind vehicles may be missed.
- Plate blurring covers the zone where plates usually sit; it is not a plate detector.
- Live mode on a laptop CPU handles one stream at about 10–12 frames per second.

## 7. Demo and pitch links

- Demo video: _add Google Drive link_
- Pitch deck: _add Google Drive link_

## 8. Team

| Member | Built |
|---|---|
| _name_ | _e.g. CV pipeline_ |
| _name_ | _e.g. dashboard_ |
| _name_ | _e.g. field recording and evidence_ |
