"""actlabel command line."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import threading
from pathlib import Path

from . import __version__
from .labels import export, frame_labels, load_doc, normalise, validate
from .metrics import compare
from .project import init, load


def cmd_init(a) -> int:
    prj = init(a.project, force=a.force)
    print(json.dumps({"project": str(prj.root), "labels": prj.label_names}))
    return 0


def cmd_demo(a) -> int:
    from .demo import make_demo
    truths = make_demo(Path(a.out), a.episodes, a.seed)
    print(json.dumps({"out": a.out, "episodes": [t["episode"] for t in truths],
                      "ground_truth": str(Path(a.out) / "ground_truth")}))
    return 0


def cmd_ingest(a) -> int:
    from .media import ingest
    prj = load(a.project)
    eps = ingest(prj, [Path(x) for x in a.inputs], camera_sep=a.camera_sep, log=lambda m: print(m, file=sys.stderr))
    print(json.dumps({"ingested": eps, "total_episodes": len(prj.episode_ids())}))
    return 0


def cmd_propose(a) -> int:
    from .propose import propose
    prj = load(a.project)
    out = {}
    for e in a.episode or prj.episode_ids():
        d = propose(prj, e, annotator=a.annotator, use_signals=not a.video_only)
        out[e] = {"segments": len(d["segments"]), "method": d["proposal_method"]}
    print(json.dumps(out))
    return 0


def cmd_import_labels(a) -> int:
    """Import label documents (e.g. demo ground truth) for an annotator."""
    from .labels import save_doc
    prj = load(a.project)
    n = 0
    for f in sorted(Path(a.folder).glob("*.json")):
        doc = json.loads(f.read_text())
        if doc.get("episode") in prj.episode_ids():
            doc["annotator"] = a.annotator
            save_doc(prj, doc)
            n += 1
    print(json.dumps({"imported": n, "annotator": a.annotator}))
    return 0


def cmd_serve(a) -> int:
    from .server import serve
    prj = load(a.project)
    httpd = serve(prj, a.annotator, a.host, a.port)
    print(f"actlabel UI: http://{'localhost' if a.host in ('0.0.0.0', '127.0.0.1') else a.host}:{a.port}/  "
          f"(annotator: {a.annotator})", file=sys.stderr)
    if a.duration:
        threading.Timer(a.duration, httpd.shutdown).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_validate(a) -> int:
    prj = load(a.project)
    report, bad = {}, 0
    for who in ([a.annotator] if a.annotator else prj.annotators()):
        for e in prj.episode_ids():
            if not prj.labels_path(who, e).exists():
                continue
            errs = validate(prj, normalise(load_doc(prj, e, who)))
            report[f"{who}/{e}"] = errs
            bad += bool(errs)
    print(json.dumps({"documents": len(report), "with_errors": bad, "errors": {k: v for k, v in report.items() if v}}, indent=1))
    return 0 if bad == 0 else 1


def cmd_export(a) -> int:
    prj = load(a.project)
    text = export(prj, a.annotator, a.format, only_done=a.done_only)
    if a.out:
        Path(a.out).write_text(text)
        print(json.dumps({"out": a.out, "format": a.format, "bytes": len(text)}))
    else:
        sys.stdout.write(text)
    return 0


def cmd_agree(a) -> int:
    """Compare two annotators (or annotator vs ground truth / proposals) per episode."""
    prj = load(a.project)
    rows, agg = {}, {}
    for e in prj.episode_ids():
        pa, pb = prj.labels_path(a.a, e), prj.labels_path(a.b, e)
        if not (pa.exists() and pb.exists()):
            continue
        da, db = load_doc(prj, e, a.a), load_doc(prj, e, a.b)
        r = compare(frame_labels(da), frame_labels(db), float(da["fps"]))
        rows[e] = r
        for k, v in r.items():
            if k != "frames":
                agg.setdefault(k, []).append(v)
    mean = {k: round(sum(v) / len(v), 4) for k, v in agg.items()}
    print(json.dumps({"a": a.a, "b": a.b, "episodes": rows, "mean": mean}, indent=1))
    return 0 if rows else 1


def cmd_stats(a) -> int:
    prj = load(a.project)
    out = {"episodes": len(prj.episode_ids()), "annotators": {}}
    for who in prj.annotators():
        counts, frames, done = {}, 0, 0
        for e in prj.episode_ids():
            d = load_doc(prj, e, who)
            done += d.get("status") == "done"
            for s in d["segments"]:
                counts[s["label"]] = counts.get(s["label"], 0) + (s["end"] - s["start"])
                frames += s["end"] - s["start"]
        out["annotators"][who] = {"done": done, "labelled_frames": frames,
                                  "label_share": {k: round(v / frames, 3) for k, v in sorted(counts.items())} if frames else {}}
    print(json.dumps(out, indent=1))
    return 0


def cmd_doctor(a) -> int:
    ok = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    print(f"actlabel {__version__}; ffmpeg: {shutil.which('ffmpeg') or 'MISSING'}; ffprobe: {shutil.which('ffprobe') or 'MISSING'}")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="actlabel", description="Frame-accurate action labelling for robot / physical-AI episodes")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init", help="create a project with the default action ontology")
    s.add_argument("project"); s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_init)
    s = sub.add_parser("demo", help="generate synthetic pick-and-place episodes + ground truth")
    s.add_argument("out"); s.add_argument("--episodes", type=int, default=3); s.add_argument("--seed", type=int, default=7)
    s.set_defaults(fn=cmd_demo)
    s = sub.add_parser("ingest", help="add videos (files or folders) as episodes; builds proxies, sprites, motion")
    s.add_argument("project"); s.add_argument("inputs", nargs="+")
    s.add_argument("--camera-sep", default="__", help="ep01__wrist.mp4 -> episode ep01, camera wrist")
    s.set_defaults(fn=cmd_ingest)
    s = sub.add_parser("propose", help="automatic segment proposals (annotator 'auto')")
    s.add_argument("project"); s.add_argument("--episode", action="append")
    s.add_argument("--annotator", default="auto"); s.add_argument("--video-only", action="store_true")
    s.set_defaults(fn=cmd_propose)
    s = sub.add_parser("import-labels", help="import label JSON files for an annotator")
    s.add_argument("project"); s.add_argument("folder"); s.add_argument("--annotator", required=True)
    s.set_defaults(fn=cmd_import_labels)
    s = sub.add_parser("serve", help="start the labelling web UI")
    s.add_argument("project"); s.add_argument("--annotator", required=True)
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8070)
    s.add_argument("--duration", type=float); s.set_defaults(fn=cmd_serve)
    s = sub.add_parser("validate", help="check label documents against the rules")
    s.add_argument("project"); s.add_argument("--annotator"); s.set_defaults(fn=cmd_validate)
    s = sub.add_parser("export", help="export labels")
    s.add_argument("project"); s.add_argument("--annotator", required=True)
    s.add_argument("--format", choices=["json", "csv", "frames", "activitynet", "lerobot-subtasks"], default="json")
    s.add_argument("--out"); s.add_argument("--done-only", action="store_true"); s.set_defaults(fn=cmd_export)
    s = sub.add_parser("agree", help="agreement metrics between two annotators")
    s.add_argument("project"); s.add_argument("--a", required=True); s.add_argument("--b", required=True)
    s.set_defaults(fn=cmd_agree)
    s = sub.add_parser("stats", help="progress and label distribution"); s.add_argument("project"); s.set_defaults(fn=cmd_stats)
    sub.add_parser("doctor", help="check ffmpeg/ffprobe").set_defaults(fn=cmd_doctor)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (FileNotFoundError, FileExistsError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
