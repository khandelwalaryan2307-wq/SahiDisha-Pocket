"""
SahiDisha API (FastAPI).

Run:  uvicorn app.main:app --port 8000
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db
from .config import CALIB_SECONDS, CORS_ORIGINS, DATA_DIR, MAX_UPLOAD_MB, SARVAM_MODEL
from .cv.direction import Zone, make_grid_zones
from .services import report, sarvam
from .services.stats import compare_rates

app = FastAPI(title="SahiDisha API", version="2.0.0",
              description="Wrong-side two-wheeler detection, near-miss analysis and root-cause recommendations.")
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.mount("/media", StaticFiles(directory=str(DATA_DIR)), name="media")

# One recorded video at a time: a laptop CPU can't usefully run two YOLO jobs in parallel.
worker = ThreadPoolExecutor(max_workers=1)
ALLOWED_EXT = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm"}
_live_manager = None


def live_manager():
    global _live_manager
    if _live_manager is None:
        from .cv.live import LiveManager
        _live_manager = LiveManager()
    return _live_manager


@app.on_event("startup")
def _startup():
    db.init_db()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _dir(aid: str) -> str:
    return os.path.join(str(DATA_DIR), aid)


def _media(aid: str, rel: Optional[str]) -> Optional[str]:
    return f"/media/{aid}/{rel}" if rel else None


def _public(a: dict) -> dict:
    """Add browser-usable URLs to an analysis record."""
    aid = a["id"]
    a["first_frame_url"] = _media(aid, "first.jpg") if os.path.exists(os.path.join(_dir(aid), "first.jpg")) else None
    a["output_video_url"] = _media(aid, a.get("output_video"))
    a["clean_video_url"] = _media(aid, a.get("clean_video"))
    a["flow_preview_url"] = _media(aid, a.get("flow_preview"))
    a["privacy"] = bool(a.get("privacy", 1) if a.get("privacy") is not None else 1)
    return a


def _get_or_404(aid: str) -> dict:
    a = db.get_analysis(aid)
    if not a:
        raise HTTPException(404, "Analysis not found")
    return a


def _finish_success(aid: str, zones: list[Zone], events: list[dict], summary: dict, output_video, clean_video,
                    extra: Optional[dict] = None) -> None:
    from .cv.pipeline import render_flow_preview
    out_dir = _dir(aid)
    if os.path.exists(os.path.join(out_dir, "first.jpg")):
        render_flow_preview(os.path.join(out_dir, "first.jpg"), zones, os.path.join(out_dir, "flow.jpg"))
    db.replace_events(aid, events)
    db.update_analysis(aid, zones=[z.to_dict() for z in zones], summary=summary, output_video=output_video,
                       clean_video=clean_video, flow_preview="flow.jpg", progress=0.97,
                       message="Writing the recommendation…", **(extra or {}))
    a = db.get_analysis(aid)
    rec = report.build_recommendation(a, db.get_events(aid), use_sarvam=True)
    db.update_analysis(aid, recommendation=rec, status="done", progress=1.0, message="Done")


def _process_job(aid: str) -> None:
    from .cv.pipeline import run_pipeline   # heavy import, done in the worker

    a = db.get_analysis(aid)
    if not a:
        return
    db.update_analysis(aid, status="processing", progress=0.01, message="Loading the detection model…")
    last = {"t": 0.0}

    def progress(frac: float, msg: str):
        now = time.time()
        if now - last["t"] > 1.0 or frac >= 0.94:
            db.update_analysis(aid, progress=round(frac, 3), message=msg)
            last["t"] = now

    try:
        zones = [Zone.from_dict(z) for z in (a["zones"] or [])] or make_grid_zones()
        out_dir = _dir(aid)
        shutil.rmtree(os.path.join(out_dir, "snaps"), ignore_errors=True)
        privacy = bool(a.get("privacy", 1) if a.get("privacy") is not None else 1)
        r = run_pipeline(os.path.join(out_dir, a["video_file"]), out_dir, zones, progress,
                         calib_seconds=CALIB_SECONDS, privacy=privacy)
        _finish_success(aid, r.zones, r.events, r.summary, r.output_video, r.clean_video)
    except Exception as e:  # noqa: BLE001 - show any failure to the user
        db.update_analysis(aid, status="error", message=str(e)[:500])


def _enqueue(aid: str) -> None:
    db.update_analysis(aid, status="queued", progress=0.0, message="Waiting in queue…")
    worker.submit(_process_job, aid)


async def _save_upload(video: UploadFile, out_dir: str) -> str:
    ext = os.path.splitext(video.filename or "")[1].lower() or ".mp4"
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported video type {ext}. Use MP4, MOV, AVI, MKV or WEBM.")
    os.makedirs(out_dir, exist_ok=True)
    name = f"input{ext}"
    size = 0
    with open(os.path.join(out_dir, name), "wb") as fh:
        while chunk := await video.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD_MB * 1024 * 1024:
                fh.close()
                shutil.rmtree(out_dir, ignore_errors=True)
                raise HTTPException(413, f"Video is larger than {MAX_UPLOAD_MB} MB")
            fh.write(chunk)
    return name


def _base_record(aid: str, location: str, name: Optional[str], road, notes, recorded_at, mode, status, message,
                 cam_lat, cam_lon, uturn_lat, uturn_lon, shortcut_m, privacy: bool, source_type: str,
                 source: Optional[str] = None) -> dict:
    return {
        "id": aid,
        "name": (name or "").strip() or f"{location.strip()} – {time.strftime('%d %b %Y, %H:%M')}",
        "location": location.strip(), "road": road, "notes": notes,
        "created_at": db.now_iso(), "recorded_at": recorded_at or None,
        "status": status, "progress": 0.0, "message": message, "mode": mode,
        "cam_lat": cam_lat, "cam_lon": cam_lon, "uturn_lat": uturn_lat, "uturn_lon": uturn_lon,
        "shortcut_m": shortcut_m, "privacy": 1 if privacy else 0, "source_type": source_type, "source": source,
    }


# --------------------------------------------------------------------------- #
# Basic routes
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def config():
    return {"sarvam_enabled": sarvam.enabled(), "sarvam_model": SARVAM_MODEL if sarvam.enabled() else None}


@app.get("/api/analyses")
def list_analyses():
    return [_public(a) for a in db.list_analyses()]


@app.post("/api/analyses", status_code=201)
async def create_analysis(
    video: UploadFile = File(...),
    location: str = Form(...),
    name: Optional[str] = Form(None),
    road: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    recorded_at: Optional[str] = Form(None),
    mode: str = Form("auto"),
    cam_lat: Optional[float] = Form(None),
    cam_lon: Optional[float] = Form(None),
    uturn_lat: Optional[float] = Form(None),
    uturn_lon: Optional[float] = Form(None),
    shortcut_m: Optional[float] = Form(150),
    privacy: bool = Form(True),
):
    from .cv.pipeline import probe_video

    if mode not in ("auto", "manual"):
        raise HTTPException(400, "mode must be 'auto' or 'manual'")
    aid = uuid.uuid4().hex[:10]
    out_dir = _dir(aid)
    video_file = await _save_upload(video, out_dir)
    try:
        meta = probe_video(os.path.join(out_dir, video_file), os.path.join(out_dir, "first.jpg"))
    except ValueError as e:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise HTTPException(400, str(e))
    rec = _base_record(aid, location, name, road, notes, recorded_at, mode,
                       "needs_zones" if mode == "manual" else "queued",
                       "Draw the lanes and legal directions" if mode == "manual" else "Waiting in queue…",
                       cam_lat, cam_lon, uturn_lat, uturn_lon, shortcut_m, privacy, "file")
    rec.update({"video_file": video_file, "width": meta["width"], "height": meta["height"],
                "orig_width": meta["orig_width"], "orig_height": meta["orig_height"],
                "fps": meta["fps"], "duration": meta["duration"]})
    db.insert_analysis(rec)
    if mode == "auto":
        db.update_analysis(aid, zones=[z.to_dict() for z in make_grid_zones()])
        _enqueue(aid)
    return _public(db.get_analysis(aid))


@app.get("/api/analyses/{aid}")
def get_analysis(aid: str):
    return _public(_get_or_404(aid))


class ZoneIn(BaseModel):
    name: str = "Lane"
    polygon: list[list[float]] = Field(..., min_length=3)
    direction: Optional[list[float]] = None    # None = learn it automatically


class ZonesIn(BaseModel):
    zones: list[ZoneIn] = Field(..., min_length=1)


@app.put("/api/analyses/{aid}/zones")
def set_zones(aid: str, body: ZonesIn):
    a = _get_or_404(aid)
    if a["status"] in ("queued", "processing", "live"):
        raise HTTPException(409, "This analysis is already being processed")
    if a.get("source_type") not in (None, "file"):
        raise HTTPException(409, "Lanes can be redrawn only for uploaded videos")
    zones = []
    for i, z in enumerate(body.zones):
        for p in z.polygon:
            if len(p) != 2 or not (0 <= p[0] <= 1 and 0 <= p[1] <= 1):
                raise HTTPException(400, "Polygon points must be normalised [x, y] values between 0 and 1")
        zones.append(Zone.from_dict({"id": f"z{i + 1}", "name": z.name, "polygon": z.polygon,
                                     "direction": z.direction, "source": "manual"}).to_dict())
    db.update_analysis(aid, zones=zones, mode="manual")
    _enqueue(aid)
    return _public(db.get_analysis(aid))


@app.post("/api/analyses/{aid}/process")
def reprocess(aid: str, mode: Optional[str] = None):
    """Run again. mode=auto resets to automatic direction learning."""
    a = _get_or_404(aid)
    if a["status"] in ("queued", "processing", "live"):
        raise HTTPException(409, "Already processing")
    if not a.get("video_file"):
        raise HTTPException(409, "Live sessions cannot be re-run; start a new live session instead")
    if mode == "auto" or not a.get("zones") or a["mode"] == "auto":
        db.update_analysis(aid, zones=[z.to_dict() for z in make_grid_zones()], mode="auto")
    _enqueue(aid)
    return _public(db.get_analysis(aid))


@app.get("/api/analyses/{aid}/events")
def events(aid: str):
    _get_or_404(aid)
    evs = db.get_events(aid)
    for e in evs:
        e["snapshot_url"] = _media(aid, e.get("snapshot"))
    return evs


@app.get("/api/analyses/{aid}/stats")
def stats(aid: str, bucket_s: int = 60):
    a = _get_or_404(aid)
    evs = db.get_events(aid)
    bucket_s = max(10, min(bucket_s, 3600))
    return {
        "summary": a.get("summary"),
        "timeline": report.timeline(evs, a.get("duration") or 0, bucket_s),
        "points": [{"entry": e["entry"], "exit": e["exit"], "path": e["path"], "t": e["t"],
                    "near_miss": e.get("near_miss")} for e in evs],
    }


@app.get("/api/analyses/{aid}/events.csv")
def events_csv(aid: str):
    a = _get_or_404(aid)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["event", "time_in_video_s", "vehicle", "track_id", "zone", "entry_x", "entry_y", "exit_x", "exit_y",
                "wrong_side_for_s", "speed_kmh_est", "max_speed_kmh_est", "near_miss_with", "near_miss_severity",
                "near_miss_gap_m", "near_miss_ttc_s", "snapshot"])
    for i, e in enumerate(db.get_events(aid), 1):
        en, ex = e.get("entry") or [None, None], e.get("exit") or [None, None]
        nm = e.get("near_miss") or {}
        w.writerow([i, e["t"], e["cls"], e["track_id"], e["zone_id"], en[0], en[1], ex[0], ex[1], e["duration_s"],
                    e.get("speed_kmh"), e.get("max_speed_kmh"), nm.get("with"), nm.get("severity"), nm.get("gap_m"),
                    nm.get("ttc_s"), e["snapshot"]])
    buf.seek(0)
    fname = f"sahidisha_{a['location'].replace(' ', '_')}_{aid}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


class RecIn(BaseModel):
    cam_lat: Optional[float] = None
    cam_lon: Optional[float] = None
    uturn_lat: Optional[float] = None
    uturn_lon: Optional[float] = None
    shortcut_m: Optional[float] = None
    use_sarvam: bool = True


@app.post("/api/analyses/{aid}/recommendation")
def regenerate_recommendation(aid: str, body: RecIn):
    """Update the map points / shortcut and rebuild the recommendation (Sarvam if enabled)."""
    a = _get_or_404(aid)
    if a["status"] != "done":
        raise HTTPException(409, "Finish processing first")
    upd = {k: v for k, v in body.model_dump().items() if k != "use_sarvam" and v is not None}
    if upd:
        db.update_analysis(aid, **upd)
        a = db.get_analysis(aid)
    rec = report.build_recommendation(a, db.get_events(aid), use_sarvam=body.use_sarvam)
    db.update_analysis(aid, recommendation=rec)
    return _public(db.get_analysis(aid))


@app.delete("/api/analyses/{aid}", status_code=204)
def delete(aid: str):
    a = _get_or_404(aid)
    if a["status"] in ("queued", "processing", "live"):
        raise HTTPException(409, "Wait for processing to finish before deleting")
    db.delete_analysis(aid)
    shutil.rmtree(_dir(aid), ignore_errors=True)


# --------------------------------------------------------------------------- #
# Voice summary (Sarvam text-to-speech)
# --------------------------------------------------------------------------- #
@app.get("/api/analyses/{aid}/audio/{lang}")
def audio(aid: str, lang: str):
    from .services.tts import synthesize

    if lang not in ("en", "hi"):
        raise HTTPException(400, "lang must be en or hi")
    a = _get_or_404(aid)
    rec = a.get("recommendation")
    if not rec:
        raise HTTPException(409, "Finish processing first")
    text = (rec.get("spoken") or {}).get(lang)
    if not text:
        f = rec["facts"]
        text = report.spoken_summary(f, rec["actions"], lang)
    h = hashlib.sha1(text.encode()).hexdigest()[:10]
    path = os.path.join(_dir(aid), f"audio_{lang}_{h}.wav")
    if not os.path.exists(path):
        if not sarvam.enabled():
            raise HTTPException(503, "Add SARVAM_API_KEY to backend/.env to enable the voice summary")
        try:
            synthesize(text, lang, path)
        except sarvam.SarvamError as e:
            raise HTTPException(502, str(e))
    return FileResponse(path, media_type="audio/wav")


# --------------------------------------------------------------------------- #
# Accuracy checker
# --------------------------------------------------------------------------- #
class EvalIn(BaseModel):
    marks: list[float] = Field(default_factory=list)      # seconds in the video where a human saw a wrong-side rider
    tolerance_s: float = Field(3.0, ge=0.5, le=15)


def _score(event_times: list[float], marks: list[float], tol: float) -> dict:
    """Greedy one-to-one matching of human marks to system events within ±tol seconds."""
    ev = sorted(event_times)
    used = [False] * len(ev)
    pairs = []
    for m in sorted(marks):
        best, best_d = None, None
        for i, t in enumerate(ev):
            if used[i]:
                continue
            d = abs(t - m)
            if d <= tol and (best_d is None or d < best_d):
                best, best_d = i, d
        if best is not None:
            used[best] = True
            pairs.append({"mark": round(m, 2), "event": round(ev[best], 2)})
    tp = len(pairs)
    fp = len(ev) - tp
    fn = len(marks) - tp
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else None
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": round(precision, 3) if precision is not None else None,
        "recall": round(recall, 3) if recall is not None else None,
        "f1": round(f1, 3) if f1 is not None else None,
        "matched": pairs,
        "unmatched_events": [round(t, 2) for i, t in enumerate(ev) if not used[i]],
        "missed_marks": [round(m, 2) for m in sorted(marks) if m not in {p["mark"] for p in pairs}],
    }


@app.get("/api/analyses/{aid}/evaluation")
def get_evaluation(aid: str):
    a = _get_or_404(aid)
    return a.get("evaluation") or {"marks": [], "tolerance_s": 3.0, "result": None}


@app.put("/api/analyses/{aid}/evaluation")
def save_evaluation(aid: str, body: EvalIn):
    a = _get_or_404(aid)
    if a["status"] != "done":
        raise HTTPException(409, "Finish processing first")
    times = [e["t"] for e in db.get_events(aid)]
    result = _score(times, body.marks, body.tolerance_s) if body.marks else None
    ev = {"marks": sorted(round(m, 2) for m in body.marks), "tolerance_s": body.tolerance_s, "result": result,
          "updated_at": db.now_iso()}
    db.update_analysis(aid, evaluation=ev)
    return ev


@app.get("/api/accuracy")
def accuracy_overall():
    """Pooled precision/recall over every analysis that has been checked by hand."""
    tp = fp = fn = 0
    n = 0
    for a in db.list_analyses():
        r = (a.get("evaluation") or {}).get("result")
        if r:
            tp, fp, fn, n = tp + r["tp"], fp + r["fp"], fn + r["fn"], n + 1
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    return {"videos": n, "tp": tp, "fp": fp, "fn": fn,
            "precision": round(p, 3) if p is not None else None, "recall": round(r, 3) if r is not None else None}


# --------------------------------------------------------------------------- #
# Before / after with a significance test
# --------------------------------------------------------------------------- #
@app.get("/api/locations/{location}/compare")
def compare(location: str):
    rows = [a for a in db.list_analyses() if a["location"].lower() == location.lower() and a["status"] == "done"]
    rows.sort(key=lambda a: a.get("recorded_at") or a["created_at"])
    out = []
    for a in rows:
        s = a.get("summary") or {}
        out.append({"id": a["id"], "name": a["name"], "recorded_at": a.get("recorded_at") or a["created_at"],
                    "rate_per_hour": s.get("rate_per_hour"), "share": s.get("share"),
                    "wrong_side": s.get("wrong_side"), "duration_s": s.get("duration_s"),
                    "near_misses": s.get("near_misses")})
    change = test = None
    if len(out) >= 2:
        first, last = out[0], out[-1]
        if first["rate_per_hour"]:
            change = round(100 * (last["rate_per_hour"] - first["rate_per_hour"]) / first["rate_per_hour"], 1)
        if first["duration_s"] and last["duration_s"]:
            test = compare_rates(first["wrong_side"] or 0, first["duration_s"] / 3600,
                                 last["wrong_side"] or 0, last["duration_s"] / 3600)
    return {"location": location, "analyses": out, "change_pct_first_to_last": change, "test": test}


# --------------------------------------------------------------------------- #
# Live mode
# --------------------------------------------------------------------------- #
def _live_finished(session) -> None:
    aid = session.aid
    if session.error and not (session.proc and session.proc.events):
        db.update_analysis(aid, status="error", message=session.error)
        return
    s = session.proc.summary() if session.proc else {"wrong_side": 0, "two_wheelers_judged": 0, "share": 0}
    s["duration_s"] = round(session.duration, 2)
    s["rate_per_hour"] = round(s["wrong_side"] / session.duration * 3600, 1) if session.duration else 0.0
    _finish_success(aid, session.zones, session.proc.event_dicts() if session.proc else [], s,
                    session.output_video, session.clean_video,
                    extra={"width": session.width, "height": session.height, "duration": session.duration,
                           "fps": session.proc.proc_fps if session.proc else None})


@app.post("/api/live", status_code=201)
async def live_start(
    location: str = Form(...),
    source_type: str = Form(...),            # webcam | stream | replay
    source: Optional[str] = Form(None),      # webcam index, or stream URL
    video: Optional[UploadFile] = File(None),
    name: Optional[str] = Form(None),
    road: Optional[str] = Form(None),
    cam_lat: Optional[float] = Form(None),
    cam_lon: Optional[float] = Form(None),
    uturn_lat: Optional[float] = Form(None),
    uturn_lon: Optional[float] = Form(None),
    shortcut_m: Optional[float] = Form(150),
    privacy: bool = Form(True),
    calib_seconds: float = Form(45),
    zones_from: Optional[str] = Form(None),  # reuse directions from an earlier analysis of the same camera view
):
    from .cv.live import LiveSession

    if source_type not in ("webcam", "stream", "replay"):
        raise HTTPException(400, "source_type must be webcam, stream or replay")
    mgr = live_manager()
    if mgr.active():
        raise HTTPException(409, "A live session is already running. Stop it first.")
    aid = uuid.uuid4().hex[:10]
    out_dir = _dir(aid)
    os.makedirs(out_dir, exist_ok=True)
    src = source or ""
    video_file = None
    if source_type == "replay":
        if video is None:
            raise HTTPException(400, "Choose a video file to replay")
        video_file = await _save_upload(video, out_dir)
        src = os.path.join(out_dir, video_file)
    elif source_type == "stream":
        if not src.lower().startswith(("rtsp://", "rtsps://", "http://", "https://")):
            raise HTTPException(400, "Enter an rtsp:// or http(s):// stream address")
    else:
        src = src or "0"
        if not src.isdigit():
            raise HTTPException(400, "Webcam must be a number (0 = built-in camera)")

    zones = make_grid_zones()
    mode = "auto"
    if zones_from:
        prev = db.get_analysis(zones_from)
        prev_zones = [Zone.from_dict(z) for z in (prev or {}).get("zones") or []]
        if not any(z.direction for z in prev_zones):
            raise HTTPException(400, "That analysis has no learned or drawn directions to reuse")
        zones = prev_zones                 # judged from the first frame, no learning period
        mode = prev.get("mode") or "auto"

    rec = _base_record(aid, location, name, road, None, db.now_iso(), mode, "live", "Live session running",
                       cam_lat, cam_lon, uturn_lat, uturn_lon, shortcut_m, privacy, source_type,
                       None if source_type == "replay" else src)
    rec["video_file"] = None
    db.insert_analysis(rec)
    db.update_analysis(aid, zones=[z.to_dict() for z in zones])
    session = LiveSession(aid, source_type, src, out_dir, zones, privacy, max(10.0, calib_seconds), _live_finished)
    mgr.start(session)
    return _public(db.get_analysis(aid))


@app.get("/api/live/active")
def live_active():
    s = live_manager().active()
    return {"id": s.aid if s else None}


@app.get("/api/live/{aid}/state")
def live_state(aid: str):
    s = live_manager().get(aid)
    if not s:
        a = _get_or_404(aid)
        return {"status": "done" if a["status"] == "done" else a["status"], "message": a.get("message")}
    st = s.snapshot_state()
    for e in st.get("recent_events", []):
        e["snapshot_url"] = _media(aid, e.get("snapshot"))
    if st["status"] in ("done", "error") and not s.is_alive():
        a = db.get_analysis(aid)
        st["analysis_status"] = a["status"] if a else None
    return st


@app.get("/api/live/{aid}/stream")
def live_stream(aid: str):
    s = live_manager().get(aid)
    if not s:
        raise HTTPException(404, "No live session")

    def gen():
        last = None
        idle = 0
        while s.is_alive() or s.latest_jpeg is not last:
            frame = s.latest_jpeg
            if frame is not None and frame is not last:
                last = frame
                idle = 0
                yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n"
            else:
                idle += 1
                if idle > 600:          # nothing new for a minute
                    break
                time.sleep(0.05)
            if not s.is_alive() and frame is last:
                break

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/api/live/{aid}/stop")
def live_stop(aid: str):
    s = live_manager().get(aid)
    if not s:
        raise HTTPException(404, "No live session")
    s.stop()
    return {"ok": True}
