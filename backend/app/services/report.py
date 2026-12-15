"""
Turns detection results into a recommendation for the road authority.

1. facts()      - numbers only, computed from events (never invented)
2. actions()    - rule-based engineering / enforcement / measurement actions
3. brief        - written by Sarvam AI (English + Hindi) if a key is set,
                  otherwise by the built-in templates below.
"""
from __future__ import annotations

import json
import math

from . import sarvam
from .routing import legal_detour


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def timeline(events: list[dict], duration_s: float, bucket_s: int = 60) -> list[dict]:
    n = max(1, math.ceil((duration_s or 1) / bucket_s))
    buckets = [0] * n
    for e in events:
        i = min(n - 1, int((e.get("t") or 0) // bucket_s))
        buckets[i] += 1
    return [{"start_s": i * bucket_s, "label": f"{i * bucket_s // 60}:{(i * bucket_s) % 60:02d}", "count": c}
            for i, c in enumerate(buckets)]


def facts(analysis: dict, events: list[dict]) -> dict:
    s = analysis.get("summary") or {}
    dur = float(analysis.get("duration") or s.get("duration_s") or 0)
    wrong = int(s.get("wrong_side", len(events)))
    judged = int(s.get("two_wheelers_judged", 0))
    tl = timeline(events, dur)
    peak = max(tl, key=lambda b: b["count"]) if tl else None

    detour = legal_detour(analysis.get("cam_lat"), analysis.get("cam_lon"),
                          analysis.get("uturn_lat"), analysis.get("uturn_lon"))
    shortcut = float(analysis.get("shortcut_m") or 150)
    out = {
        "location": analysis.get("location"),
        "road": analysis.get("road") or None,
        "recorded_at": analysis.get("recorded_at"),
        "video_minutes": round(dur / 60, 1),
        "short_clip_rate_is_extrapolated": dur < 300,
        "wrong_side_riders": wrong,
        "two_wheeler_tracks_judged": judged,
        "wrong_side_share_pct": round(100 * wrong / judged, 1) if judged else None,
        "wrong_side_per_hour": round(wrong / dur * 3600, 1) if dur else None,
        # a "peak" only means something in longer recordings
        "peak_minute": peak["label"] if peak and peak["count"] > 0 and dur >= 180 else None,
        "peak_minute_count": peak["count"] if peak else 0,
        "shortcut_m": round(shortcut),
        "legal_detour_m": detour["meters"] if detour else None,
        "detour_source": detour["source"] if detour else None,
    }
    if detour:
        out["distance_saved_by_violating_m"] = max(0, round(detour["meters"] - shortcut))
    # Safety severity (approximate, single-camera estimates)
    out["near_misses"] = int(s.get("near_misses", 0))
    out["near_misses_high"] = int(s.get("near_misses_high", 0))
    out["pedestrian_conflicts"] = int(s.get("pedestrian_conflicts", 0))
    out["median_wrong_side_speed_kmh"] = s.get("median_wrong_speed_kmh")
    out["near_miss_share_pct"] = round(100 * out["near_misses"] / wrong, 1) if wrong else None
    return out


def risk_level(f: dict) -> str:
    rate = f.get("wrong_side_per_hour") or 0
    share = f.get("wrong_side_share_pct") or 0
    if rate >= 60 or share >= 15 or f.get("near_misses_high", 0) > 0 or f.get("pedestrian_conflicts", 0) > 0:
        return "high"
    if rate >= 15 or share >= 5 or f.get("near_misses", 0) > 0:
        return "medium"
    return "low"


# --------------------------------------------------------------------------- #
# Rule-based actions (bilingual)
# --------------------------------------------------------------------------- #
def actions(f: dict) -> list[dict]:
    acts = []
    saved = f.get("distance_saved_by_violating_m")
    rate = f.get("wrong_side_per_hour") or 0
    if saved is not None and saved >= 400 and rate > 0:
        acts.append({
            "type": "engineering", "priority": "high",
            "en": f"Root cause: riders save about {saved} m by riding wrong-side instead of using the legal U-turn "
                  f"({f['legal_detour_m']} m round trip). Provide a safe legal crossing near the observed entry point: "
                  "a median opening with a U-turn, or a signalised crossing for two-wheelers and pedestrians.",
            "hi": f"मूल कारण: वैध यू-टर्न ({f['legal_detour_m']} मीटर आना-जाना) के बजाय गलत दिशा में चलकर सवार लगभग "
                  f"{saved} मीटर बचाते हैं। जहाँ से सवार गलत दिशा में घुसते हैं, उसके पास सुरक्षित वैध क्रॉसिंग बनाई जाए: "
                  "यू-टर्न वाला मीडियन ओपनिंग, या दोपहिया व पैदल यात्रियों के लिए सिग्नल वाला क्रॉसिंग।",
        })
    elif saved is None:
        acts.append({
            "type": "engineering", "priority": "medium",
            "en": "Mark the nearest legal U-turn on the map to measure the detour riders are avoiding; "
                  "a long detour is the usual root cause of wrong-side riding.",
            "hi": "सवार जिस चक्कर से बच रहे हैं उसे मापने के लिए नक्शे पर निकटतम वैध यू-टर्न चिह्नित करें; "
                  "लंबा चक्कर ही आमतौर पर गलत दिशा में चलने का मूल कारण होता है।",
        })
    peds = f.get("pedestrian_conflicts", 0)
    if peds > 0:
        acts.append({
            "type": "engineering", "priority": "high",
            "en": f"{peds} wrong-side rider(s) came dangerously close to pedestrians. Pedestrians here look only toward "
                  "legal traffic: add a marked crossing with a pedestrian refuge island and 'LOOK BOTH WAYS' markings "
                  "at the conflict point.",
            "hi": f"{peds} गलत दिशा वाले सवार पैदल यात्रियों के बेहद पास से गुज़रे। यहाँ पैदल यात्री केवल वैध दिशा की ओर देखते हैं: "
                  "टकराव वाले स्थान पर ज़ेबरा क्रॉसिंग, बीच में सुरक्षित रिफ्यूज आइलैंड और 'दोनों ओर देखें' का निशान बनाएँ।",
        })
    sp = f.get("median_wrong_side_speed_kmh")
    if sp and sp >= 25:
        acts.append({
            "type": "physical", "priority": "medium",
            "en": f"Wrong-side riders move at about {sp:.0f} km/h (estimate), fast for a head-on path. Add rumble strips "
                  "or a speed table at the wrong-side entry point to slow them while the crossing is built.",
            "hi": f"गलत दिशा वाले सवार लगभग {sp:.0f} किमी/घंटा (अनुमान) की गति से चलते हैं, जो आमने-सामने के रास्ते के लिए तेज़ है। "
                  "क्रॉसिंग बनने तक गति कम करने के लिए प्रवेश बिंदु पर रंबल स्ट्रिप या स्पीड टेबल लगाएँ।",
        })
    if rate > 0:
        acts.append({
            "type": "physical", "priority": "high" if rate >= 30 else "medium",
            "en": "At the entry point, install 'WRONG WAY / NO ENTRY' signs facing the wrong-side riders and "
                  "flexible delineator posts or a kerb so the shortcut is physically harder.",
            "hi": "प्रवेश बिंदु पर गलत दिशा से आने वालों की ओर 'गलत दिशा / प्रवेश निषेध' बोर्ड लगाएँ, और लचीले डेलिनेटर "
                  "पोस्ट या कर्ब लगाएँ ताकि यह शॉर्टकट लेना कठिन हो।",
        })
        peak = f.get("peak_minute")
        acts.append({
            "type": "enforcement", "priority": "medium",
            "en": "Use targeted enforcement and awareness at this spot during the observed peak time"
                  + (f" (busiest minute started at {peak} into the recording)" if peak else "") +
                  ", alongside the engineering fix, not instead of it.",
            "hi": "इस स्थान पर देखे गए व्यस्त समय में लक्षित चालान व जागरूकता अभियान चलाएँ"
                  + (f" (रिकॉर्डिंग में {peak} से शुरू होने वाला मिनट सबसे व्यस्त रहा)" if peak else "") +
                  " — यह इंजीनियरिंग सुधार के साथ हो, उसकी जगह नहीं।",
        })
    acts.append({
        "type": "measurement", "priority": "medium",
        "en": "Re-film the same spot, same day of week and time, after the fix. Target: at least 50% fewer "
              "wrong-side riders per hour.",
        "hi": "सुधार के बाद उसी स्थान को उसी दिन और समय पर फिर से रिकॉर्ड करें। लक्ष्य: प्रति घंटा गलत दिशा वाले "
              "सवारों में कम से कम 50% कमी।",
    })
    return acts


# --------------------------------------------------------------------------- #
# Briefs
# --------------------------------------------------------------------------- #
def template_brief(f: dict, acts: list[dict], lang: str) -> str:
    risk = risk_level(f)
    rate = f.get("wrong_side_per_hour")
    share = f.get("wrong_side_share_pct")
    if lang == "hi":
        risk_hi = {"high": "उच्च", "medium": "मध्यम", "low": "निम्न"}[risk]
        lines = [
            f"विषय: {f['location']}" + (f" ({f['road']})" if f.get("road") else "") + " पर गलत दिशा में दोपहिया वाहन चलाना",
            "",
            f"{f['video_minutes']} मिनट के वीडियो में {f['wrong_side_riders']} दोपहिया सवार गलत दिशा में चलते पाए गए"
            + (f", यानी लगभग {rate} प्रति घंटा" if rate is not None else "")
            + (f"। जिन दोपहिया वाहनों का आकलन हुआ, उनमें से {share}% गलत दिशा में थे" if share is not None else "")
            + f"। जोखिम स्तर: {risk_hi}।"
            + (f" इनमें से {f['near_misses']} सवारों के साथ बाल-बाल बचने (near-miss) की स्थिति बनी"
               + (f", जिनमें {f['pedestrian_conflicts']} बार पैदल यात्री शामिल थे" if f.get("pedestrian_conflicts") else "")
               + "।" if f.get("near_misses") else ""),
            "",
            "सुझाए गए कदम:",
        ]
        lines += [f"{i}. {a['hi']}" for i, a in enumerate(acts, 1)]
        lines += ["", "यह आकलन SahiDisha द्वारा मौजूदा कैमरा फुटेज से स्वचालित रूप से तैयार किया गया है।"]
        return "\n".join(lines)

    lines = [
        f"Subject: Wrong-side two-wheeler riding at {f['location']}" + (f" ({f['road']})" if f.get("road") else ""),
        "",
        f"In {f['video_minutes']} minutes of footage, {f['wrong_side_riders']} two-wheeler riders rode on the wrong side"
        + (f", about {rate} per hour" if rate is not None else "")
        + (f". {share}% of the two-wheelers assessed were riding wrong-side" if share is not None else "")
        + f". Risk level: {risk.upper()}."
        + (f" {f['near_misses']} of these riders had a near-miss"
           + (f", {f['pedestrian_conflicts']} of them with a pedestrian" if f.get("pedestrian_conflicts") else "")
           + "." if f.get("near_misses") else ""),
        "",
        "Recommended actions:",
    ]
    lines += [f"{i}. {a['en']}" for i, a in enumerate(acts, 1)]
    lines += ["", "Generated automatically by SahiDisha from existing camera footage."]
    return "\n".join(lines)


SYSTEM_PROMPT = (
    "You are a road-safety engineer in India writing a short official brief for the Traffic Police and the "
    "road-owning agency (PWD / municipal corporation / NHAI). Use ONLY the numbers in the FACTS JSON; never invent "
    "statistics, names or locations. Plain text, no markdown tables. Structure: a one-line subject, 2-3 sentences "
    "on what was observed and why it is dangerous for two-wheeler riders and pedestrians (head-on conflicts), "
    "then the recommended actions as a numbered list based on the ACTIONS given, then one line on how the outcome "
    "will be measured. 150-220 words."
)


def sarvam_brief(f: dict, acts: list[dict], lang: str) -> str:
    lang_line = ("Write the entire brief in simple formal Hindi (Devanagari script)."
                 if lang == "hi" else "Write the brief in clear, simple English.")
    user = (f"{lang_line}\n\nFACTS:\n{json.dumps(f, ensure_ascii=False, indent=1)}\n\n"
            f"RISK LEVEL: {risk_level(f)}\n\nACTIONS:\n"
            + "\n".join(f"- [{a['type']}, {a['priority']}] {a['en']}" for a in acts))
    return sarvam.chat([{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}])


def spoken_summary(f: dict, acts: list[dict], lang: str) -> str:
    """Short text (well under Sarvam's limit) read aloud for field officers."""
    rate = f.get("wrong_side_per_hour")
    first = acts[0] if acts else None
    if lang == "hi":
        parts = [f"{f['location']} पर {f['video_minutes']} मिनट में {f['wrong_side_riders']} दोपहिया सवार गलत दिशा में चले"
                 + (f", यानी लगभग {rate:.0f} प्रति घंटा।" if rate else "।")]
        if f.get("near_misses"):
            parts.append(f"{f['near_misses']} बार बाल-बाल टक्कर बची"
                         + (f", जिनमें {f['pedestrian_conflicts']} बार पैदल यात्री थे।" if f.get("pedestrian_conflicts") else "।"))
        if f.get("distance_saved_by_violating_m"):
            parts.append(f"सवार गलत दिशा में चलकर लगभग {f['distance_saved_by_violating_m']} मीटर बचाते हैं।")
        if first:
            sents = [x.strip() for x in first["hi"].split("।") if x.strip()]
            if len(sents) > 1 and sents[0].startswith("मूल कारण"):
                sents = sents[1:]
            parts.append("सबसे ज़रूरी कदम: " + sents[0].split(":")[0] + "।")
        return " ".join(parts)
    parts = [f"At {f['location']}, {f['wrong_side_riders']} two-wheeler riders rode on the wrong side in "
             f"{f['video_minutes']} minutes" + (f", about {rate:.0f} per hour." if rate else ".")]
    if f.get("near_misses"):
        parts.append(f"There were {f['near_misses']} near-misses"
                     + (f", {f['pedestrian_conflicts']} involving pedestrians." if f.get("pedestrian_conflicts") else "."))
    if f.get("distance_saved_by_violating_m"):
        parts.append(f"Riders save about {f['distance_saved_by_violating_m']} metres by riding wrong-side.")
    if first:
        sents = [x.strip() for x in first["en"].split(". ") if x.strip()]
        if len(sents) > 1 and sents[0].startswith("Root cause"):
            sents = sents[1:]
        parts.append("Top action: " + sents[0].split(":")[0].rstrip(".") + ".")
    return " ".join(parts)


def build_recommendation(analysis: dict, events: list[dict], use_sarvam: bool = True) -> dict:
    f = facts(analysis, events)
    acts = actions(f)
    rec = {
        "facts": f,
        "risk": risk_level(f),
        "actions": acts,
        "brief": {"en": template_brief(f, acts, "en"), "hi": template_brief(f, acts, "hi")},
        "brief_source": "template",
        "spoken": {"en": spoken_summary(f, acts, "en"), "hi": spoken_summary(f, acts, "hi")},
        "sarvam_error": None,
    }
    if use_sarvam and sarvam.enabled():
        try:
            rec["brief"] = {"en": sarvam_brief(f, acts, "en"), "hi": sarvam_brief(f, acts, "hi")}
            rec["brief_source"] = "sarvam"
        except sarvam.SarvamError as e:
            rec["sarvam_error"] = str(e)
    return rec
