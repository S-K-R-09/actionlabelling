# 14 · actlabel — Action Labelling for Physical AI

Robot-learning models (imitation learning, vision-language-action models) need
robot episodes cut into **actions**: *reach → grasp → move → place → retract*, each
with a short language instruction. `actlabel` is a small, frame-accurate labelling
tool for that job:

- **ingest** multi-camera episodes (`ep01__front.mp4`, `ep01__wrist.mp4`) plus robot
  signals (`ep01.csv`: joint/end-effector/gripper over time);
- builds **all-intra, constant-frame-rate proxies** so every frame is exactly and instantly
  seekable in a browser, **sprite strips** for the timeline, and **motion energy**;
- **proposes** segments automatically (robot signals + gripper grammar, or video motion)
  so annotators correct rather than start from zero;
- a **web UI** (launched from the CLI) with synced camera views, keyboard-driven
  segmenting, draggable boundaries, signal plots, per-segment object/instruction/success;
- **validate**, **export** (JSON, CSV, per-frame JSONL, ActivityNet, LeRobot-style
  subtask sidecar) and **inter-annotator agreement** (kappa, edit score, F1@10/25/50).

![actlabel UI](docs/ui.png)

```
 videos + signals ──► ingest ──► proxies (all-intra CFR) · sprites · motion.json · meta.json
                                         │
                       propose ──► labels/auto/*.json  (signals → reach/grasp/move/place/retract)
                                         │
 annotators ◄──► serve (web UI, HTTP ranges) ──► labels/<annotator>/*.json
                                         │
                   validate · agree · export (json | csv | frames | activitynet | lerobot-subtasks)
```

| Doc | Content |
|-----|---------|
| [docs/ASSIGNMENT.md](docs/ASSIGNMENT.md) | Student brief, milestones, experiments, grading |
| [docs/DESIGN.md](docs/DESIGN.md) | Frame accuracy, proposals, data model, decisions |
| [docs/INTERFACE.md](docs/INTERFACE.md) | CLI, project.toml, label schema, HTTP API, export formats |
| [AGENTS.md](AGENTS.md) | Exact steps for AI coding agents |

## Requirements

Python ≥ 3.11 (standard library only), FFmpeg + ffprobe ≥ 6, a Chromium-based browser or
Firefox. Optional for the browser test: `pip install playwright` and Google Chrome.

## Install

```bash
cd mini_projects/14-action-labeller
make install && source .venv/bin/activate
make test        # unit + pipeline tests (~10 s)
make selftest    # synthetic robot episodes end to end → PASS
make demo        # builds a demo project and opens the UI at http://localhost:8070
```

## Use with your own robot data

```bash
actlabel init mylab                                   # project.toml with the default ontology
actlabel ingest mylab ~/recordings/                   # ep01__front.mp4, ep01__wrist.mp4, ep01.csv ...
actlabel propose mylab                                # automatic draft segments (annotator "auto")
actlabel serve mylab --annotator alice                # http://localhost:8070  (press "use proposals")
actlabel validate mylab
actlabel agree mylab --a alice --b bob                # inter-annotator agreement
actlabel export mylab --annotator alice --format lerobot-subtasks --out subtasks.jsonl
```

Edit `project.toml` to change the action vocabulary (name, key, colour, description).
Signals CSV: a `t` (seconds) or `frame` column plus numeric channels; a channel whose name
contains `grip` is treated as gripper opening.

## Layout

```
actlabel/project.py  project layout, project.toml, ontology
actlabel/media.py    probe, all-intra CFR proxies, sprites, motion energy, signals, ingest
actlabel/propose.py  activity detection (Otsu), gripper grammar, proposals
actlabel/labels.py   label documents: normalise, validate, atomic save, exports
actlabel/metrics.py  frame accuracy, Cohen's kappa, edit score, F1@k, boundary agreement
actlabel/server.py   JSON API + media with HTTP Range;  ui.html (vanilla JS)
actlabel/demo.py     synthetic pick-and-place episodes with ground truth
actlabel/cli.py      command line
```
