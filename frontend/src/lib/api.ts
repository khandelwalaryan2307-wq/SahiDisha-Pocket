// Typed client for the SahiDisha FastAPI backend.
// Empty = same address as the website; next.config.ts forwards /api and /media to the backend.
// Set NEXT_PUBLIC_SAHIDISHA_API_URL only if you want the browser to call the backend directly.
export const API_URL = (process.env.NEXT_PUBLIC_SAHIDISHA_API_URL || "").replace(/\/$/, "");

export const mediaUrl = (path?: string | null) => (path ? `${API_URL}${path}` : undefined);

export type Status = "needs_zones" | "queued" | "processing" | "live" | "done" | "error";

export interface Zone {
  id: string;
  name: string;
  polygon: number[][]; // normalised [x, y]
  direction: number[] | null; // unit vector, image coords
  source: "manual" | "grid";
  learned: boolean;
  samples: number;
  consistency: number;
}

export interface Summary {
  two_wheelers_judged: number;
  wrong_side: number;
  share: number;
  per_zone: Record<string, { two_wheelers: number; wrong_side: number }>;
  duration_s: number;
  rate_per_hour: number;
  near_misses?: number;
  near_misses_high?: number;
  pedestrian_conflicts?: number;
  median_wrong_speed_kmh?: number | null;
}

export interface NearMiss {
  with: "pedestrian" | "vehicle" | "two-wheeler";
  severity: "high" | "medium" | "low";
  gap_m: number;
  ttc_s: number | null;
  t: number;
}

export interface Action {
  type: "engineering" | "physical" | "enforcement" | "measurement";
  priority: "high" | "medium" | "low";
  en: string;
  hi: string;
}

export interface Facts {
  location: string;
  road: string | null;
  recorded_at: string | null;
  video_minutes: number;
  wrong_side_riders: number;
  two_wheeler_tracks_judged: number;
  wrong_side_share_pct: number | null;
  wrong_side_per_hour: number | null;
  peak_minute: string | null;
  peak_minute_count: number;
  shortcut_m: number;
  legal_detour_m: number | null;
  detour_source: string | null;
  distance_saved_by_violating_m?: number;
  near_misses?: number;
  near_misses_high?: number;
  pedestrian_conflicts?: number;
  median_wrong_side_speed_kmh?: number | null;
  near_miss_share_pct?: number | null;
}

export interface Recommendation {
  facts: Facts;
  risk: "high" | "medium" | "low";
  actions: Action[];
  brief: { en: string; hi: string };
  brief_source: "sarvam" | "template";
  sarvam_error: string | null;
  spoken?: { en: string; hi: string };
}

export interface EvalResult {
  tp: number;
  fp: number;
  fn: number;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  matched: { mark: number; event: number }[];
  unmatched_events: number[];
  missed_marks: number[];
}

export interface Evaluation {
  marks: number[];
  tolerance_s: number;
  result: EvalResult | null;
  updated_at?: string;
}

export interface Analysis {
  id: string;
  name: string;
  location: string;
  road: string | null;
  notes: string | null;
  created_at: string;
  recorded_at: string | null;
  status: Status;
  progress: number;
  message: string | null;
  mode: "auto" | "manual";
  width: number;
  height: number;
  fps: number;
  duration: number;
  cam_lat: number | null;
  cam_lon: number | null;
  uturn_lat: number | null;
  uturn_lon: number | null;
  shortcut_m: number | null;
  zones?: Zone[] | null;
  summary: Summary | null;
  recommendation: Recommendation | null;
  first_frame_url: string | null;
  output_video_url: string | null;
  clean_video_url: string | null;
  flow_preview_url: string | null;
  privacy: boolean;
  source_type: "file" | "webcam" | "stream" | "replay" | null;
  evaluation?: Evaluation | null;
}

export interface EventItem {
  id: number;
  track_id: number;
  cls: string;
  t: number;
  zone_id: string | null;
  entry: number[] | null;
  exit: number[] | null;
  path: number[][] | null;
  snapshot_url?: string;
  duration_s: number;
  speed_kmh: number | null;
  max_speed_kmh: number | null;
  near_miss: NearMiss | null;
}

export interface Stats {
  summary: Summary | null;
  timeline: { start_s: number; label: string; count: number }[];
  points: { entry: number[] | null; exit: number[] | null; path: number[][] | null; t: number; near_miss: NearMiss | null }[];
}

export interface RateTest {
  ok: boolean;
  before: { count: number; hours: number; rate_per_hour: number };
  after: { count: number; hours: number; rate_per_hour: number };
  change_pct: number | null;
  rate_ratio: number;
  ci95: [number, number];
  p_value: number;
  significant: boolean;
  verdict: string;
  method: string;
}

export interface LiveState {
  status: "starting" | "running" | "finishing" | "done" | "error" | string;
  message?: string | null;
  t?: number;
  fps?: number;
  calibrating?: boolean;
  wrong_side?: number;
  two_wheelers_judged?: number;
  near_misses?: number;
  pedestrian_conflicts?: number;
  rate_per_hour?: number | null;
  recent_events?: { t: number; cls: string; speed_kmh: number | null; near_miss: NearMiss | null; snapshot_url?: string }[];
  analysis_status?: string | null;
}

export interface Compare {
  location: string;
  analyses: {
    id: string;
    name: string;
    recorded_at: string;
    rate_per_hour: number | null;
    share: number | null;
    wrong_side: number | null;
    near_misses?: number | null;
  }[];
  change_pct_first_to_last: number | null;
  test: RateTest | null;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new Error("Cannot reach the SahiDisha backend. Is its window (port 8000) still open?");
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {}
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  config: () => req<{ sarvam_enabled: boolean; sarvam_model: string | null }>("/api/config"),
  list: () => req<Analysis[]>("/api/analyses"),
  get: (id: string) => req<Analysis>(`/api/analyses/${id}`),
  events: (id: string) => req<EventItem[]>(`/api/analyses/${id}/events`),
  stats: (id: string, bucket = 60) => req<Stats>(`/api/analyses/${id}/stats?bucket_s=${bucket}`),
  compare: (location: string) => req<Compare>(`/api/locations/${encodeURIComponent(location)}/compare`),
  setZones: (id: string, zones: { name: string; polygon: number[][]; direction: number[] | null }[]) =>
    req<Analysis>(`/api/analyses/${id}/zones`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ zones }),
    }),
  reprocess: (id: string, mode?: "auto") =>
    req<Analysis>(`/api/analyses/${id}/process${mode ? `?mode=${mode}` : ""}`, { method: "POST" }),
  recommendation: (
    id: string,
    body: Partial<{ cam_lat: number; cam_lon: number; uturn_lat: number; uturn_lon: number; shortcut_m: number; use_sarvam: boolean }>,
  ) =>
    req<Analysis>(`/api/analyses/${id}/recommendation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  remove: (id: string) => req<void>(`/api/analyses/${id}`, { method: "DELETE" }),
  csvUrl: (id: string) => `${API_URL}/api/analyses/${id}/events.csv`,
  audioUrl: (id: string, lang: "en" | "hi") => `${API_URL}/api/analyses/${id}/audio/${lang}`,
  evaluation: (id: string) => req<Evaluation>(`/api/analyses/${id}/evaluation`),
  saveEvaluation: (id: string, marks: number[], tolerance_s: number) =>
    req<Evaluation>(`/api/analyses/${id}/evaluation`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ marks, tolerance_s }),
    }),
  accuracy: () =>
    req<{ videos: number; tp: number; fp: number; fn: number; precision: number | null; recall: number | null }>("/api/accuracy"),
  liveActive: () => req<{ id: string | null }>("/api/live/active"),
  liveState: (id: string) => req<LiveState>(`/api/live/${id}/state`),
  liveStop: (id: string) => req<{ ok: boolean }>(`/api/live/${id}/stop`, { method: "POST" }),
  liveStreamUrl: (id: string) => `${API_URL}/api/live/${id}/stream`,
};

/**
 * Upload with progress (fetch can't report upload progress).
 * Videos are large, so they go straight to the backend (port 8000) first; the website's
 * /api forwarder buffers request bodies in memory. If the browser blocks the direct call,
 * we fall back to the forwarder (limit set in next.config.ts).
 */
function directUploadUrl(): string {
  if (process.env.NEXT_PUBLIC_UPLOAD_URL) return process.env.NEXT_PUBLIC_UPLOAD_URL.replace(/\/$/, "");
  if (API_URL) return API_URL;
  if (typeof window === "undefined") return "";
  return `${window.location.protocol}//${window.location.hostname}:8000`;
}

function xhrUpload(base: string, form: FormData, onProgress: (frac: number) => void, path = "/api/analyses"): Promise<Analysis> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${base}${path}`);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      try {
        const body = JSON.parse(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) resolve(body);
        else reject(Object.assign(new Error(body?.detail || `Upload failed (${xhr.status})`), { http: true }));
      } catch {
        reject(Object.assign(new Error(`Upload failed (${xhr.status})`), { http: true }));
      }
    };
    xhr.onerror = () => reject(new Error("network"));
    xhr.send(form);
  });
}

export async function uploadAnalysis(
  form: FormData,
  onProgress: (frac: number) => void,
  path: "/api/analyses" | "/api/live" = "/api/analyses",
): Promise<Analysis> {
  const direct = directUploadUrl();
  if (direct) {
    try {
      return await xhrUpload(direct, form, onProgress, path);
    } catch (e) {
      if ((e as { http?: boolean }).http) throw e; // the backend answered with an error: show it
      // otherwise the browser blocked the direct call: use the forwarder below
    }
  }
  try {
    return await xhrUpload(API_URL, form, onProgress, path);
  } catch (e) {
    if ((e as { http?: boolean }).http) throw e;
    throw new Error("Cannot reach the SahiDisha backend. Is its window (port 8000) still open?");
  }
}

export const fmtTime = (s: number) => {
  const m = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  return `${m}:${ss.toString().padStart(2, "0")}`;
};
