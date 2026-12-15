# SahiDisha Pocket: your phone as a wrong-side riding detector

> **Fines treat the symptom. SahiDisha finds the missing U-turn that causes it.**

**iQOO Builders Cup – India Edition · Open Innovation track**

Clip a phone to a railing or foot overbridge and press Start. SahiDisha learns the legal direction of traffic by itself, flags every two-wheeler riding on the wrong side, scores near-misses with pedestrians and oncoming vehicles, and tells the road authority **what to fix**, with evidence.

![Results page from our working prototype](docs/screenshots/results.jpg)
<sub>Results page of the working prototype (shown on a synthetic test clip).</sub>

---

## The problem

- Two-wheeler riders and pedestrians are about **two-thirds of India's road deaths** (46.2% and 20.6% in 2024).
- In Indian cities, riders routinely go the **wrong way on divided roads**, head-on into traffic, and into the path of pedestrians who only look the "expected" way.
- They mostly do it because the **nearest legal U-turn is far away**. Riding 150 m the wrong way beats a 1.5 km round trip.
- Today the only response is **fines**. The road design that causes the behaviour never gets fixed, and **nobody measures** where it happens or how often.

**Who has it:** traffic police, municipal / PWD / NHAI road engineers, and the riders and pedestrians who get hit.

## What the app does

1. **Point and start:** any phone, clipped to a railing or overbridge, watching a road.
2. **Learns the rules by itself:** cars, buses and trucks almost never ride wrong-side, so their flow sets the legal direction in each part of the road. No setup.
3. **Flags wrong-side riders** with a snapshot, time, path and speed estimate.
4. **Scores near-misses** using time-to-collision with pedestrians and oncoming vehicles. That turns a count into a measure of danger.
5. **Finds the root cause:** measures the detour riders avoid (legal U-turn route vs wrong-side shortcut, via OpenStreetMap routing).
6. **Recommends the fix** (median gap, U-turn, crossing, refuge island, signage) in a **one-page evidence report in English and Hindi** for the authority.
7. **Proves it worked:** record again after the fix; a statistical test says whether the drop is real.
8. **City hotspot map:** every survey pinned and ranked, so authorities know which road to fix first.

## What the phone does

| Phone capability | How SahiDisha Pocket uses it |
|---|---|
| **Camera + on-device AI** | Object detection (YOLO, TFLite) and tracking run on the phone's AI chip, **offline**. No CCTV, no laptop, no data cost. |
| **Sensors** | Gyroscope and accelerometer check the phone is steady and level before and during recording; shake is the main cause of bad readings. |
| **Location (GPS)** | Every survey is pinned to the hotspot map automatically, and the nearest legal U-turn is found from the phone's position. |
| **Voice** | A spoken summary in **Hindi or English** (Sarvam AI) for officers in the field. |
| **Privacy on device** | Faces and likely number-plate areas are blurred **before** anything is saved or shared. |

## What already works (prototype)

Our working prototype (Python + Next.js, running on a laptop today) already does the full pipeline. Round 2 moves detection onto the phone.

| Feature | Status |
|---|---|
| Wrong-side detection with automatic direction learning | ✅ working |
| Near-miss scoring (time-to-collision) and pedestrian vs rider detection | ✅ working |
| Speed estimate, privacy blur | ✅ working |
| Live mode (camera / stream / real-time replay) | ✅ working |
| Root-cause detour + bilingual recommendation (Sarvam AI) | ✅ working |
| Printable evidence report (English + Hindi) | ✅ working |
| City hotspot map, before/after significance test, accuracy checker | ✅ working |
| 23 unit tests on the core logic | ✅ passing |
| Android app with on-device TFLite detection, GPS, gyro check | 🔜 Round 2 |

<table>
<tr>
<td><img src="docs/screenshots/live.jpg" alt="Live detection"><br><sub>Live detection: annotated feed, counters, latest riders</sub></td>
<td><img src="docs/screenshots/report-page1.jpg" alt="Evidence report"><br><sub>One-page evidence report for the authority</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/before-after.jpg" alt="Before vs after"><br><sub>Before vs after, with a significance test</sub></td>
<td><img src="docs/screenshots/report-hindi.jpg" alt="Hindi report"><br><sub>Hindi section of the report</sub></td>
</tr>
</table>

## Round 2 plan: the phone build

| Days | Build |
|---|---|
| 1–2 | Export YOLOv8n to TFLite (INT8), run detection + tracking on-device in an Android app (CameraX) |
| 2–3 | Port the direction-learning, wrong-side and near-miss logic (already unit-tested) to Kotlin |
| 3–4 | Gyro/accelerometer steadiness check, GPS tagging, on-device blur, local storage |
| 4–5 | Sync results to the dashboard (map, report), Sarvam voice summary, demo on real Delhi roads |

## Impact

- **Any constable or volunteer with a phone** can survey a dangerous stretch in about 10 minutes.
- Road authorities get **evidence and a specific fix**, not just a fine count.
- **Measurable:** wrong-side riders per hour and near-misses, before and after the fix.
- **Scales at zero hardware cost:** the phone is the whole system.

## Tech

YOLOv8n + ByteTrack · Python, FastAPI, OpenCV, SQLite · Next.js 16, Tailwind CSS, Recharts, Leaflet/OpenStreetMap · OSRM routing · Sarvam AI (sarvam-105b briefs, Bulbul voice) · Android + TFLite (Round 2)

## Run the prototype

```bash
# backend
cd backend
python -m venv .venv && .venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                              # add SARVAM_API_KEY (optional)
uvicorn app.main:app --port 8000

# website (second terminal)
cd frontend
npm install && npm run build && npm run start       # http://localhost:3000
```

On Windows, `Start-SahiDisha.bat` does all of this in one click.

📄 **Full technical documentation** (algorithms, API, tests, limitations): [docs/TECHNICAL.md](docs/TECHNICAL.md)

## Team

| Member | Role |
|---|---|
| Bhavik Jaiswal | _role_ |
| _name_ | _role_ |
| _name_ | _role_ |
