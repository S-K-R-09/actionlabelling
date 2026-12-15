# actlabel — Interface Specification

## 1. Command line

| Command | Purpose | Options | stdout |
|---------|---------|---------|--------|
| `init PROJECT` | Create project with default ontology | `--force` | JSON |
| `demo OUT` | Synthetic episodes + `OUT/ground_truth/*.json` | `--episodes 3`, `--seed 7` | JSON |
| `ingest PROJECT INPUT…` | Files or folders → episodes | `--camera-sep "__"` | JSON; progress on stderr |
| `propose PROJECT` | Draft segments as annotator `auto` | `--episode ID` (repeatable), `--annotator`, `--video-only` | JSON per episode |
| `import-labels PROJECT FOLDER` | Import label JSONs for an annotator | `--annotator NAME` | JSON |
| `serve PROJECT` | Web UI | `--annotator NAME` (required), `--host 127.0.0.1`, `--port 8070`, `--duration S` | – |
| `validate PROJECT` | Check documents | `--annotator` | JSON; exit 1 if errors |
| `export PROJECT` | Export | `--annotator`, `--format json\|csv\|frames\|activitynet\|lerobot-subtasks`, `--out`, `--done-only` | data or JSON |
| `agree PROJECT` | Agreement metrics | `--a NAME --b NAME` | JSON per episode + mean |
| `stats PROJECT` | Progress, label share | – | JSON |
| `doctor` | Check ffmpeg/ffprobe | – | text |

Exit codes: 0 ok · 1 error · 2 usage.

## 2. Inputs

**Videos**: any FFmpeg-readable file (`.mp4 .mov .mkv .webm .avi .m4v`). File stem
`EPISODE<sep>CAMERA` (default sep `__`) groups views; a stem without the separator is
episode `stem`, camera `main`.

**Signals** (optional): `EPISODE.csv` or `EPISODE<sep>signals.csv` next to the first view.
Header row; a time column named `t`/`time`/`timestamp`/`time_s` (seconds) **or**
`frame`/`frame_index`; other numeric columns are channels. A channel containing `grip`
= gripper opening (larger = more open).

## 3. project.toml

| Key | Default | Meaning |
|-----|---------|---------|
| `project.name` | | Shown in the UI |
| `project.fps` | 0 | Force proxy fps (0 = source fps) |
| `project.min_segment_frames` | 3 | Validation minimum |
| `project.require_full_coverage` | false | Gaps are errors |
| `proxy.height` / `crf` / `all_intra` | 480 / 26 / true | Proxy encoding |
| `[[label]] name, key, color, description` | 7 labels | Ontology; `key` = UI shortcut |

## 4. Project layout

```
PROJECT/project.toml
PROJECT/episodes/<id>/meta.json            fps, frames, duration, cameras[{name, proxy, sprite{...}, frames}], source{cam: probe}, signals?
PROJECT/episodes/<id>/proxy_<cam>.mp4      H.264 all-intra CFR, no audio, +faststart
PROJECT/episodes/<id>/sprite_<cam>.jpg     thumbnail grid (sprite meta: every, count, cols, rows, thumb_w, thumb_h)
PROJECT/episodes/<id>/motion.json          [float] per frame (0..255)
PROJECT/episodes/<id>/signals.csv          copy of the input signals
PROJECT/labels/<annotator>/<id>.json       label document
```

## 5. Label document

```json
{"episode": "ep001", "annotator": "alice", "fps": 25.0, "frames": 232,
 "task": "put the red block on the blue square", "status": "todo|in_progress|done",
 "updated": "2026-11-20T10:15:00",
 "segments": [{"start": 33, "end": 75, "label": "reach", "object": "red block",
               "instruction": "reach for the red block", "success": true, "source": "human|auto:signals|auto:video"}]}
```

Rules: `0 ≤ start < end ≤ frames`, `end − start ≥ min_segment_frames`, label in ontology,
sorted, no overlaps; with `require_full_coverage`, no gaps. `status: done` is rejected
(HTTP 422) unless valid.

## 6. HTTP API (`serve`)

| Method/Path | Query/Body | Response |
|-------------|-----------|----------|
| `GET /` | `?episode=ID` | UI |
| `GET /api/project` | | `{name, labels, annotator, annotators, min_segment_frames}` |
| `GET /api/episodes` | `annotator` | `[{id, frames, fps, cameras, segments, status}]` |
| `GET /api/episodes/<id>` | `annotator` | `{meta, labels}` |
| `GET /api/episodes/<id>/signals` | | `{signals:{time_kind, time, channels}, motion:[...]}` |
| `GET /api/episodes/<id>/labels/<annotator>` | | label document (e.g. `auto`) |
| `PUT /api/episodes/<id>/labels` | label document JSON (≤ 5 MB) | 200 `{saved, errors}` · 422 not saved · 400 bad JSON |
| `GET /media/<id>/<file>` | `Range: bytes=a-b` / `bytes=-n` | 200 or 206 with `Content-Range`, 416 if unsatisfiable |

Binds to 127.0.0.1 by default (no authentication). Use `--host 0.0.0.0` only on a trusted LAN.

## 7. Export formats

| Format | Shape |
|--------|-------|
| `json` | `{project, labels (ontology), annotator, episodes:[label documents]}` |
| `csv` | `episode,start_frame,end_frame,start_s,end_s,label,object,instruction,success,source,task` |
| `frames` | JSONL, one line per frame: `{episode, frame_index, timestamp, action, instruction, task}` |
| `activitynet` | `{version, taxonomy:[{nodeName}], database:{episode:{duration, subset, annotations:[{segment:[s,e], label}]}}}` |
| `lerobot-subtasks` | JSONL per frame: `{episode_index, episode, frame_index, timestamp, task, subtask, subtask_index}`; `episode_index` = digits of the episode id; join with LeRobot `data/*.parquet` on `(episode_index, frame_index)`; `subtask` = instruction or label; `subtask_index` = ontology index (−1 unlabelled). A sidecar, not an official LeRobot file. |

## 8. Metrics (`agree`)

`frame_accuracy`, `kappa` (Cohen), `edit` (0–100, segment-sequence Levenshtein),
`f1@10`, `f1@25`, `f1@50` (segmental F1 at IoU 0.10/0.25/0.50), `boundary@Nf`
(boundaries matched within N = 0.2 s frames).
