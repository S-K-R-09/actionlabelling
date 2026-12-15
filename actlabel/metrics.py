"""Agreement / accuracy metrics used in temporal action segmentation research.

- frame accuracy and Cohen's kappa (chance-corrected agreement between two labelers)
- segmental edit score (penalises over-segmentation; Lea et al. 2017)
- segmental F1@k for IoU thresholds k = 0.10, 0.25, 0.50
- boundary agreement: fraction of boundaries within ±t frames
"""
from __future__ import annotations

from collections import Counter


def segments_from_frames(labels: list[str]) -> list[tuple[str, int, int]]:
    out = []
    for i, l in enumerate(labels):
        if out and out[-1][0] == l:
            out[-1] = (l, out[-1][1], i + 1)
        else:
            out.append((l, i, i + 1))
    return [s for s in out if s[0]]  # drop unlabelled runs


def frame_accuracy(a: list[str], b: list[str]) -> float:
    n = min(len(a), len(b))
    return sum(1 for i in range(n) if a[i] == b[i]) / n if n else 0.0


def cohen_kappa(a: list[str], b: list[str]) -> float:
    n = min(len(a), len(b))
    if not n:
        return 0.0
    po = frame_accuracy(a, b)
    ca, cb = Counter(a[:n]), Counter(b[:n])
    pe = sum(ca[k] * cb.get(k, 0) for k in ca) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def edit_score(a: list[str], b: list[str]) -> float:
    """100 * (1 - normalised Levenshtein distance between the segment label sequences)."""
    x = [s[0] for s in segments_from_frames(a)]
    y = [s[0] for s in segments_from_frames(b)]
    if not x and not y:
        return 100.0
    d = list(range(len(y) + 1))
    for i in range(1, len(x) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(y) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (x[i - 1] != y[j - 1]))
            prev, d[j] = d[j], cur
    return 100.0 * (1 - d[len(y)] / max(len(x), len(y)))


def f1_at(pred: list[str], gt: list[str], iou: float) -> float:
    p, g = segments_from_frames(pred), segments_from_frames(gt)
    used = [False] * len(g)
    tp = 0
    for lab, s, e in p:
        best, bj = 0.0, -1
        for j, (gl, gs, ge) in enumerate(g):
            if gl != lab or used[j]:
                continue
            inter = max(0, min(e, ge) - max(s, gs))
            union = max(e, ge) - min(s, gs)
            if union and inter / union > best:
                best, bj = inter / union, j
        if bj >= 0 and best >= iou:
            tp += 1
            used[bj] = True
    fp, fn = len(p) - tp, len(g) - tp
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return 2 * prec * rec / (prec + rec) if prec + rec else 0.0


def boundaries(labels: list[str]) -> list[int]:
    return [i for i in range(1, len(labels)) if labels[i] != labels[i - 1]]


def boundary_agreement(a: list[str], b: list[str], tol: int) -> float:
    ba, bb = boundaries(a), boundaries(b)
    if not ba and not bb:
        return 1.0
    hit = sum(1 for x in ba if any(abs(x - y) <= tol for y in bb))
    hit_b = sum(1 for y in bb if any(abs(x - y) <= tol for x in ba))
    return (hit + hit_b) / (len(ba) + len(bb))


def compare(a: list[str], b: list[str], fps: float = 25.0) -> dict:
    tol = max(1, round(0.2 * fps))
    return {"frames": min(len(a), len(b)), "frame_accuracy": round(frame_accuracy(a, b), 4),
            "kappa": round(cohen_kappa(a, b), 4), "edit": round(edit_score(a, b), 2),
            "f1@10": round(f1_at(a, b, 0.10), 4), "f1@25": round(f1_at(a, b, 0.25), 4),
            "f1@50": round(f1_at(a, b, 0.50), 4), f"boundary@{tol}f": round(boundary_agreement(a, b, tol), 4)}
