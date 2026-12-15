"""Label documents: schema, normalisation, validation, exports.

A label document is one annotator's segmentation of one episode:

  {"episode": "ep01", "annotator": "alice", "fps": 25.0, "frames": 300,
   "task": "put the red block in the bowl",           # episode-level instruction
   "status": "in_progress" | "done",
   "segments": [{"start": 0, "end": 42, "label": "reach", "object": "red block",
                 "instruction": "reach for the red block", "success": true, "source": "human"}]}

`start` is inclusive and `end` exclusive, in frames of the episode's CFR proxy.
"""
from __future__ import annotations

import csv
import io
import json
import time
from pathlib import Path

from .project import Project

SEG_FIELDS = ("start", "end", "label", "object", "instruction", "success", "source")


def empty(prj: Project, eid: str, annotator: str) -> dict:
    m = prj.meta(eid)
    return {"episode": eid, "annotator": annotator, "fps": m["fps"], "frames": m["frames"], "task": "",
            "status": "todo", "segments": [], "updated": None}


def load_doc(prj: Project, eid: str, annotator: str) -> dict:
    p = prj.labels_path(annotator, eid)
    return json.loads(p.read_text()) if p.exists() else empty(prj, eid, annotator)


def normalise(doc: dict) -> dict:
    segs = []
    for s in doc.get("segments", []):
        seg = {k: s.get(k) for k in SEG_FIELDS}
        seg["start"], seg["end"] = int(seg["start"]), int(seg["end"])
        seg["object"] = (seg["object"] or "").strip()
        seg["instruction"] = (seg["instruction"] or "").strip()
        seg["success"] = True if seg["success"] is None else bool(seg["success"])
        seg["source"] = seg["source"] or "human"
        segs.append(seg)
    doc["segments"] = sorted(segs, key=lambda s: (s["start"], s["end"]))
    return doc


def validate(prj: Project, doc: dict) -> list[str]:
    errs = []
    n = int(doc["frames"])
    minf = int(prj.cfg["project"]["min_segment_frames"])
    names = set(prj.label_names)
    prev_end = 0
    for i, s in enumerate(doc["segments"]):
        tag = f"segment {i} [{s['start']},{s['end']})"
        if not (0 <= s["start"] < s["end"] <= n):
            errs.append(f"{tag}: outside 0..{n} or empty")
        if s["end"] - s["start"] < minf:
            errs.append(f"{tag}: shorter than {minf} frames")
        if s["label"] not in names:
            errs.append(f"{tag}: unknown label {s['label']!r}")
        if s["start"] < prev_end:
            errs.append(f"{tag}: overlaps the previous segment")
        elif prj.cfg["project"]["require_full_coverage"] and s["start"] > prev_end:
            errs.append(f"gap [{prev_end},{s['start']}) not labelled")
        prev_end = max(prev_end, s["end"])
    if prj.cfg["project"]["require_full_coverage"] and doc["status"] == "done" and prev_end < n:
        errs.append(f"gap [{prev_end},{n}) not labelled")
    return errs


def save_doc(prj: Project, doc: dict) -> list[str]:
    doc = normalise(doc)
    errs = validate(prj, doc)
    if errs and doc.get("status") == "done":
        return errs  # cannot mark done with errors; drafts may be saved
    doc["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    p = prj.labels_path(doc["annotator"], doc["episode"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=1))
    tmp.replace(p)  # atomic: a crash never leaves half a file
    return errs


def frame_labels(doc: dict, background: str = "") -> list[str]:
    out = [background] * int(doc["frames"])
    for s in doc["segments"]:
        for f in range(max(0, s["start"]), min(len(out), s["end"])):
            out[f] = s["label"]
    return out


# ------------------------------------------------------------------- exports
def export(prj: Project, annotator: str, fmt: str, only_done: bool = False) -> str:
    docs = [load_doc(prj, e, annotator) for e in prj.episode_ids()]
    if only_done:
        docs = [d for d in docs if d.get("status") == "done"]
    if fmt == "json":
        return json.dumps({"project": prj.cfg["project"].get("name"), "labels": prj.labels, "annotator": annotator,
                           "episodes": docs}, indent=1)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["episode", "start_frame", "end_frame", "start_s", "end_s", "label", "object", "instruction",
                    "success", "source", "task"])
        for d in docs:
            for s in d["segments"]:
                w.writerow([d["episode"], s["start"], s["end"], round(s["start"] / d["fps"], 4),
                            round(s["end"] / d["fps"], 4), s["label"], s["object"], s["instruction"],
                            s["success"], s["source"], d.get("task", "")])
        return buf.getvalue()
    if fmt == "frames":  # one row per frame: easy join with robot data on (episode, frame_index)
        lines = []
        for d in docs:
            labels = frame_labels(d)
            seg_of = {}
            for s in d["segments"]:
                for f in range(s["start"], s["end"]):
                    seg_of[f] = s
            for f, lab in enumerate(labels):
                s = seg_of.get(f, {})
                lines.append(json.dumps({"episode": d["episode"], "frame_index": f, "timestamp": round(f / d["fps"], 6),
                                         "action": lab or None, "instruction": s.get("instruction") or None,
                                         "task": d.get("task") or None}))
        return "\n".join(lines) + "\n"
    if fmt == "activitynet":  # temporal action localisation benchmarks (ActivityNet / THUMOS style)
        db = {}
        for d in docs:
            db[d["episode"]] = {"duration": round(d["frames"] / d["fps"], 4), "subset": "training",
                                "annotations": [{"segment": [round(s["start"] / d["fps"], 4), round(s["end"] / d["fps"], 4)],
                                                 "label": s["label"]} for s in d["segments"]]}
        return json.dumps({"version": "actlabel-1", "taxonomy": [{"nodeName": n} for n in prj.label_names],
                           "database": db}, indent=1)
    if fmt == "lerobot-subtasks":
        # Sidecar for LeRobot-style datasets: per-frame subtask text and index keyed by
        # (episode_index, frame_index). Episode ids "ep000012"/"episode_000012" map to 12.
        names = prj.label_names
        lines = []
        for d in docs:
            digits = "".join(ch for ch in d["episode"] if ch.isdigit())
            ep_index = int(digits) if digits else None
            seg_of = {}
            for s in d["segments"]:
                for f in range(s["start"], s["end"]):
                    seg_of[f] = s
            for f in range(int(d["frames"])):
                s = seg_of.get(f)
                text = (s["instruction"] or s["label"]) if s else None
                lines.append(json.dumps({"episode_index": ep_index, "episode": d["episode"], "frame_index": f,
                                         "timestamp": round(f / d["fps"], 6), "task": d.get("task") or None,
                                         "subtask": text, "subtask_index": names.index(s["label"]) if s else -1}))
        return "\n".join(lines) + "\n"
    raise ValueError(f"unknown export format {fmt!r}")
