"""Video engineering for labelling: probing, frame-accurate proxies, sprite strips, motion energy, signals.

Why proxies? Browsers seek to the nearest *keyframe* and decode forward; with a
long GOP a seek can land several frames off and is slow. An all-intra proxy
(every frame a keyframe) at modest resolution makes every frame instantly and
exactly addressable. VFR sources are converted to CFR so frame index <-> time is
a simple multiplication.
"""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

from .project import Project, safe_name

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def _run(args: list[str]) -> str:
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {r.stderr.strip()[-400:]}")
    return r.stdout


def probe(path: Path) -> dict:
    j = json.loads(_run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                         "stream=width,height,avg_frame_rate,r_frame_rate,nb_read_packets,codec_name:format=duration",
                         "-of", "json", str(path)]))
    s = j["streams"][0]
    avg, r = Fraction(s.get("avg_frame_rate", "0/1") or "0/1"), Fraction(s.get("r_frame_rate", "0/1") or "0/1")
    fps = avg if avg else r
    dur = float(j["format"].get("duration", 0))
    frames = int(s.get("nb_read_packets", 0))
    vfr = bool(avg and r and abs(float(avg) - float(r)) > 0.01)
    return {"width": s["width"], "height": s["height"], "fps": float(fps), "fps_fraction": f"{fps.numerator}/{fps.denominator}",
            "frames": frames, "duration": dur, "codec": s.get("codec_name"), "vfr": vfr}


def make_proxy(src: Path, out: Path, fps: str, height: int = 480, crf: int = 26, all_intra: bool = True) -> dict:
    """CFR, all-intra H.264 proxy without audio, faststart for HTTP range playback."""
    gop = ["-g", "1", "-keyint_min", "1"] if all_intra else ["-g", "15"]
    _run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(src), "-an", "-sn",
          "-vf", f"fps={fps},scale=-2:{height}:flags=bicubic,format=yuv420p",
          "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), *gop, "-bf", "0",
          "-movflags", "+faststart", str(out)])
    return probe(out)


def make_sprite(proxy: Path, out: Path, frames: int, max_thumbs: int = 200, cols: int = 20, thumb_w: int = 160) -> dict:
    every = max(1, -(-frames // max_thumbs))
    count = -(-frames // every)
    rows = -(-count // cols)
    _run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(proxy), "-vf",
          f"select='not(mod(n\\,{every}))',scale={thumb_w}:-2,tile={cols}x{rows}", "-frames:v", "1",
          "-q:v", "5", str(out)])
    p = probe(out)
    return {"file": out.name, "every": every, "count": count, "cols": cols, "rows": rows,
            "thumb_w": thumb_w, "thumb_h": p["height"] // rows}


def motion_energy(proxy: Path, w: int = 64, h: int = 36) -> list[float]:
    """Mean absolute difference between consecutive tiny grey frames (0..255), one value per frame."""
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(proxy), "-vf",
                          f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    n = w * h
    prev = None
    out: list[float] = []
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        if prev is None:
            out.append(0.0)
        else:
            out.append(round(sum(abs(a - b) for a, b in zip(buf, prev)) / n, 3))
        prev = buf
    p.wait()
    return out


def read_signals(path: Path) -> dict:
    """CSV with a time column (t, time, timestamp [s]) or frame column, plus numeric channels."""
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return {"time": [], "channels": {}}
    cols = list(rows[0].keys())
    tcol = next((c for c in cols if c.lower() in ("t", "time", "timestamp", "time_s")), None)
    fcol = next((c for c in cols if c.lower() in ("frame", "frame_index")), None)
    chans = {c: [] for c in cols if c not in (tcol, fcol)}
    times = []
    for r in rows:
        times.append(float(r[tcol]) if tcol else float(r[fcol]))
        for c in chans:
            try:
                chans[c].append(float(r[c]))
            except (TypeError, ValueError):
                chans[c].append(None)
    chans = {c: v for c, v in chans.items() if any(x is not None for x in v)}
    return {"time_kind": "seconds" if tcol else "frames", "time": times, "channels": chans}


def split_camera(stem: str, sep: str) -> tuple[str, str]:
    if sep and sep in stem:
        ep, cam = stem.rsplit(sep, 1)
        return ep, cam
    return stem, "main"


def ingest(prj: Project, inputs: list[Path], camera_sep: str = "__", log=print) -> list[str]:
    """Create episodes from video files (or folders of them).
    `ep01__front.mp4` + `ep01__wrist.mp4` -> episode ep01 with cameras front, wrist.
    `ep01.csv` (or `ep01__signals.csv`) next to the video -> robot signals for the episode."""
    files: list[Path] = []
    for i in inputs:
        files += sorted(x for x in i.rglob("*") if x.suffix.lower() in VIDEO_EXT) if i.is_dir() else [i]
    groups: dict[str, dict[str, Path]] = {}
    for f in files:
        ep, cam = split_camera(f.stem, camera_sep)
        groups.setdefault(safe_name(ep), {})[safe_name(cam)] = f
    pc = prj.cfg["proxy"]
    done = []
    for eid, cams in groups.items():
        d = prj.episode_dir(eid)
        d.mkdir(parents=True, exist_ok=True)
        first = next(iter(cams.values()))
        src_info = probe(first)
        fps = prj.cfg["project"].get("fps") or src_info["fps_fraction"]
        meta = {"id": eid, "cameras": [], "source": {}, "fps": None, "frames": None}
        for cam, f in cams.items():
            info = make_proxy(f, d / f"proxy_{cam}.mp4", str(fps), pc.get("height", 480), pc.get("crf", 26),
                              pc.get("all_intra", True))
            sprite = make_sprite(d / f"proxy_{cam}.mp4", d / f"sprite_{cam}.jpg", info["frames"])
            meta["cameras"].append({"name": cam, "proxy": f"proxy_{cam}.mp4", "sprite": sprite,
                                    "width": info["width"], "height": info["height"], "frames": info["frames"]})
            meta["source"][cam] = {"path": str(f.resolve()), **probe(f)}
            if meta["fps"] is None:
                meta["fps"], meta["fps_fraction"] = info["fps"], info["fps_fraction"]
                meta["frames"], meta["duration"] = info["frames"], round(info["frames"] / info["fps"], 4)
        lens = {c["name"]: c["frames"] for c in meta["cameras"]}
        meta["camera_frame_mismatch"] = max(lens.values()) - min(lens.values())
        meta["frames"] = min(lens.values())  # label space = frames present in every view
        main = d / f"proxy_{meta['cameras'][0]['name']}.mp4"
        (d / "motion.json").write_text(json.dumps(motion_energy(main)))
        for cand in (first.with_suffix(".csv"), first.parent / f"{eid}.csv", first.parent / f"{eid}{camera_sep}signals.csv"):
            if cand.exists():
                shutil.copy(cand, d / "signals.csv")
                meta["signals"] = "signals.csv"
                break
        (d / "meta.json").write_text(json.dumps(meta, indent=1))
        log(f"{eid}: {len(cams)} camera(s), {meta['frames']} frames @ {meta['fps']:.3f} fps"
            + (", signals" if "signals" in meta else "") + (" (VFR source converted to CFR)" if src_info["vfr"] else ""))
        done.append(eid)
    return done
