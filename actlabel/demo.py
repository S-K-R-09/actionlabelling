"""Synthetic pick-and-place episodes with ground truth, so everything can be tested offline.

Each episode has two camera views (front, wrist), a robot-signal CSV (end-effector
x/y and gripper opening) and a ground-truth label file. Frames are drawn in
Python and piped to FFmpeg as raw RGB.
"""
from __future__ import annotations

import csv
import json
import random
import subprocess
from pathlib import Path

W, H, FPS = 320, 240, 25


def _rect(buf: bytearray, x0: int, y0: int, x1: int, y1: int, rgb: tuple[int, int, int]) -> None:
    x0, x1 = max(0, x0), min(W, x1)
    y0, y1 = max(0, y0), min(H, y1)
    if x1 <= x0:
        return
    row = bytes(rgb) * (x1 - x0)
    for y in range(y0, y1):
        o = (y * W + x0) * 3
        buf[o:o + len(row)] = row


def _phases(rnd: random.Random) -> list[tuple[str, float]]:
    return [("idle", rnd.uniform(1.0, 2.0)), ("reach", rnd.uniform(1.5, 2.5)), ("grasp", rnd.uniform(0.6, 1.0)),
            ("move", rnd.uniform(2.0, 3.0)), ("place", rnd.uniform(0.6, 1.0)), ("retract", rnd.uniform(1.2, 2.0)),
            ("idle", rnd.uniform(1.0, 2.0))]


def make_episode(out_dir: Path, name: str, seed: int) -> dict:
    rnd = random.Random(seed)
    phases = _phases(rnd)
    home, obj, goal = (40, 60), (rnd.randint(150, 200), rnd.randint(150, 180)), (rnd.randint(240, 280), rnd.randint(60, 100))
    gt, t_acc = [], 0.0
    for lab, d in phases:
        s = round(t_acc * FPS)
        t_acc += d
        gt.append({"start": s, "end": round(t_acc * FPS), "label": lab, "source": "ground_truth",
                   "object": "red block" if lab not in ("idle",) else "", "instruction": "", "success": True})
    n = gt[-1]["end"]
    procs = {}
    for cam in ("front", "wrist"):
        procs[cam] = subprocess.Popen(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                       "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "ultrafast",
                                       "-g", "50", "-pix_fmt", "yuv420p", str(out_dir / f"{name}__{cam}.mp4")],
                                      stdin=subprocess.PIPE)
    rows = []
    lerp = lambda a, b, u: (round(a[0] + (b[0] - a[0]) * u), round(a[1] + (b[1] - a[1]) * u))
    for f in range(n):
        seg = next(s for s in gt if s["start"] <= f < s["end"])
        u = (f - seg["start"]) / max(1, seg["end"] - seg["start"])
        lab = seg["label"]
        first_idle = seg is gt[0]
        if lab == "idle":
            ee, grip, carried = home, 1.0, (not first_idle)
        elif lab == "reach":
            ee, grip, carried = lerp(home, obj, u), 1.0, False
        elif lab == "grasp":
            ee, grip, carried = obj, 1.0 - u * 0.8, False
        elif lab == "move":
            ee, grip, carried = lerp(obj, goal, u), 0.2, True
        elif lab == "place":
            ee, grip, carried = goal, 0.2 + u * 0.8, True
        else:  # retract
            ee, grip, carried = lerp(goal, home, u), 1.0, False
        block = ee if lab in ("move", "place") else (goal if (carried or lab == "retract" or (lab == "idle" and not first_idle)) else obj)
        front = bytearray(bytes((70, 70, 80)) * (W * H))
        _rect(front, 0, 200, W, H, (110, 90, 60))                           # table edge
        _rect(front, goal[0] - 22, goal[1] - 22, goal[0] + 22, goal[1] + 22, (40, 40, 160))  # target zone
        _rect(front, block[0] - 10, block[1] - 10, block[0] + 10, block[1] + 10, (210, 40, 40))  # red block
        gw = round(8 + 10 * grip)
        _rect(front, ee[0] - gw, ee[1] - 26, ee[0] - gw + 5, ee[1] - 6, (235, 235, 235))     # gripper fingers
        _rect(front, ee[0] + gw - 5, ee[1] - 26, ee[0] + gw, ee[1] - 6, (235, 235, 235))
        _rect(front, ee[0] - 4, 0, ee[0] + 4, ee[1] - 26, (180, 180, 180))                    # arm
        dist = abs(ee[0] - block[0]) + abs(ee[1] - block[1])
        wrist = bytearray(bytes((50, 55, 60)) * (W * H))
        size = max(6, 110 - dist // 2)
        _rect(wrist, W // 2 - size // 2, H // 2 - size // 2, W // 2 + size // 2, H // 2 + size // 2, (210, 40, 40))
        _rect(wrist, 20, 30, 20 + round(60 * grip), 50, (235, 235, 235))
        procs["front"].stdin.write(front)
        procs["wrist"].stdin.write(wrist)
        rows.append([round(f / FPS, 4), ee[0], ee[1], round(grip, 3)])
    for p in procs.values():
        p.stdin.close()
        p.wait()
    with open(out_dir / f"{name}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["t", "ee_x", "ee_y", "gripper"])
        w.writerows(rows)
    truth = {"episode": name, "annotator": "ground_truth", "fps": float(FPS), "frames": n,
             "task": "put the red block on the blue square", "status": "done", "segments": gt}
    return truth


def make_demo(out_dir: Path, episodes: int = 3, seed: int = 7) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ground_truth").mkdir(exist_ok=True)
    truths = []
    for i in range(episodes):
        name = f"ep{i + 1:03d}"
        t = make_episode(out_dir, name, seed + i)
        (out_dir / "ground_truth" / f"{name}.json").write_text(json.dumps(t, indent=1))
        truths.append(t)
    return truths
