"""Automatic segment proposals so annotators correct instead of starting from zero.

1. An activity signal separates idle from active frames (threshold + minimum
   durations). It comes from the robot signals (sum of normalised joint /
   end-effector changes) when the episode has them, else from video motion energy.
2. If there is a gripper channel, active spans are split with the
   pick-and-place grammar (closing run = grasp, opening run = place):
       reach -> grasp (gripper closing) -> move (closed) -> place (opening) -> retract
Proposals are saved as an annotator document (default annotator "auto") with
source="auto" on every segment.
"""
from __future__ import annotations

import json
import statistics

from .labels import save_doc
from .media import read_signals
from .project import Project


def smooth(x: list[float], k: int) -> list[float]:
    if k <= 1:
        return list(x)
    out, acc, q = [], 0.0, []
    for v in x:
        q.append(v)
        acc += v
        if len(q) > k:
            acc -= q.pop(0)
        out.append(acc / len(q))
    shift = k // 2  # centre the window
    return out[shift:] + [out[-1]] * shift


def runs(mask: list[bool]) -> list[tuple[bool, int, int]]:
    out = []
    for i, m in enumerate(mask):
        if out and out[-1][0] == m:
            out[-1] = (m, out[-1][1], i + 1)
        else:
            out.append((m, i, i + 1))
    return out


def otsu(values: list[float], bins: int = 64) -> float:
    """Threshold that best separates two classes (Otsu 1979) - idle vs active."""
    lo, hi = min(values), max(values)
    if hi - lo < 1e-9:
        return hi + 1
    hist = [0] * bins
    for v in values:
        hist[min(bins - 1, int((v - lo) / (hi - lo) * bins))] += 1
    total, sum_all = len(values), sum(i * h for i, h in enumerate(hist))
    best, thr, w0, sum0 = -1.0, 0, 0, 0.0
    for i, h in enumerate(hist):
        w0 += h
        if w0 == 0 or w0 == total:
            continue
        sum0 += i * h
        m0, m1 = sum0 / w0, (sum_all - sum0) / (total - w0)
        between = w0 * (total - w0) * (m0 - m1) ** 2
        if between > best:
            best, thr = between, i
    return lo + (thr + 1) * (hi - lo) / bins


def clean(mask: list[bool], min_frames: int) -> list[bool]:
    """Flip runs shorter than min_frames (except at the ends) until none is left."""
    mask = list(mask)
    changed = True
    while changed:
        changed = False
        r = runs(mask)
        for k, (val, s, t) in enumerate(r):
            if t - s < min_frames and 0 < k < len(r) - 1:
                for i in range(s, t):
                    mask[i] = not val
                changed = True
                break
    return mask


def active_mask(energy: list[float], fps: float, min_frames: int) -> list[bool]:
    e = smooth(energy, max(1, round(0.2 * fps)))
    if not e:
        return []
    # Otsu separates two classes; robot motion often has three speed levels
    # (fast reach, slower transport, still), so cap the threshold at 25 % of the
    # typical peak to keep slow-but-real motion "active".
    p95 = sorted(e)[int(0.95 * (len(e) - 1))]
    thr = min(otsu(e), 0.25 * p95) if p95 > 0 else otsu(e)
    return clean([v > thr for v in e], min_frames)


def per_frame(sig: dict, fps: float, frames: int) -> dict[str, list[float]]:
    """Resample every signal channel to one value per video frame (sample-and-hold)."""
    out = {c: [] for c in sig["channels"]}
    times, j = sig["time"], 0
    for f in range(frames):
        t = f / fps if sig["time_kind"] == "seconds" else f
        while j + 1 < len(times) and times[j + 1] <= t:
            j += 1
        for c in out:
            v = sig["channels"][c][j] if times else None
            out[c].append(v if v is not None else (out[c][-1] if out[c] else 0.0))
    return out


def signal_energy(ch: dict[str, list[float]]) -> list[float]:
    """Sum of normalised absolute per-frame changes over all robot channels."""
    n = len(next(iter(ch.values()))) if ch else 0
    e = [0.0] * n
    for vals in ch.values():
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            continue
        for i in range(1, n):
            e[i] += abs(vals[i] - vals[i - 1]) / (hi - lo)
    if n > 1:
        e[0] = e[1]
    return e


def propose(prj: Project, eid: str, annotator: str = "auto", moving_label: str = "move", idle_label: str = "idle",
            use_signals: bool = True) -> dict:
    m = prj.meta(eid)
    d = prj.episode_dir(eid)
    fps, n = float(m["fps"]), int(m["frames"])
    minf = max(int(prj.cfg["project"]["min_segment_frames"]), round(0.25 * fps))
    ch = per_frame(read_signals(d / "signals.csv"), fps, n) if (use_signals and m.get("signals")) else {}
    if ch:   # proprioception is the strongest cue in robot data
        energy, method = signal_energy(ch), "signals"
    else:    # fall back to video motion energy
        energy, method = json.loads((d / "motion.json").read_text())[:n], "video"
    act = active_mask(energy, fps, minf)
    gname = next((c for c in ch if "grip" in c.lower()), None)
    grip = ch.get(gname) if gname else None
    names = set(prj.label_names)
    segs: list[dict] = []

    def add(s, e, lab):
        if e > s:
            segs.append({"start": s, "end": e, "label": lab if lab in names else moving_label, "source": f"auto:{method}",
                         "object": "", "instruction": "", "success": True})

    if grip:
        rng = (max(grip) - min(grip)) or 1.0
        dg = [0.0] + [(grip[i] - grip[i - 1]) / rng for i in range(1, n)]
        eps = 0.002
        closing = clean([x < -eps for x in dg], max(2, minf // 2))
        opening = clean([x > eps for x in dg], max(2, minf // 2))
    for is_active, s, e in runs(act):
        if not is_active:
            add(s, e, idle_label)
            continue
        if not grip:
            add(s, e, moving_label)
            continue
        cl = [(a, b) for v, a, b in runs(closing[s:e]) if v]
        op = [(a, b) for v, a, b in runs(opening[s:e]) if v]
        cur = s
        if cl:
            a, b = cl[0][0] + s, cl[0][1] + s
            add(cur, a, "reach"); add(a, b, "grasp"); cur = b
        if op and op[-1][0] + s >= cur:
            a, b = op[-1][0] + s, op[-1][1] + s
            add(cur, a, "move" if cl else moving_label); add(a, b, "place"); cur = b
        add(cur, e, "retract" if op else moving_label)
    merged: list[dict] = []
    for sg in segs:
        if merged and (merged[-1]["label"] == sg["label"] or sg["end"] - sg["start"] < minf):
            merged[-1]["end"] = sg["end"]
        else:
            merged.append(sg)
    doc = {"episode": eid, "annotator": annotator, "fps": fps, "frames": n, "task": "", "status": "in_progress",
           "segments": merged, "proposal_method": method}
    save_doc(prj, doc)
    return doc
