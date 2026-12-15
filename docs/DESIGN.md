# actlabel — Design

## 1. Problem

Physical-AI models learn from *episodes*: synchronized camera streams plus robot
state/action signals recorded during teleoperation or autonomous runs. To train
hierarchical policies and vision-language-action models, and to evaluate them, the
episodes need **temporal action labels** (what the robot is doing on every frame) and
**language** (the episode task and per-segment sub-instructions). Labelling is slow
and error-prone unless the tool is frame-exact, keyboard-driven and starts from good
proposals.

## 2. Architecture

```mermaid
flowchart LR
  V[camera videos<br/>ep__cam.mp4] --> I[ingest]
  C[signals ep.csv] --> I
  I --> P[proxy_cam.mp4<br/>CFR, all-intra, faststart]
  I --> SP[sprite_cam.jpg]
  I --> M[motion.json]
  I --> META[meta.json]
  META & M & C --> PR[propose] --> LA[(labels/auto/ep.json)]
  P & SP & META --> SRV[server<br/>JSON API + HTTP Range]
  LA --> SRV
  SRV <--> UI[browser UI<br/>ui.html]
  SRV --> LH[(labels/annotator/ep.json)]
  LH --> VAL[validate] & AG[agree] & EX[export]
```

## 3. Frame accuracy — the video-engineering core

| Problem | Cause | Solution |
|---------|-------|----------|
| Seeking lands on the wrong frame or is slow | Browsers seek to a keyframe and decode forward; long GOPs | Proxy with **every frame a keyframe** (`-g 1`, no B-frames) |
| Frame index ↔ time is ambiguous | VFR sources (phones, some robot loggers) | Proxy forced to **CFR** with the `fps` filter; label space = proxy frames |
| `currentTime = n/fps` shows frame n−1 | Floating-point rounding at the exact frame instant | Seek to the **middle** of the frame interval: `(n + 0.5)/fps` |
| UI shows the time of the last paint, not the frame | `timeupdate` is coarse | `requestVideoFrameCallback` → `mediaTime` of the presented frame |
| Seeking not possible at all | Server without byte ranges | Server implements **206 Partial Content** (incl. suffix ranges) |
| Camera views drift | Independent `<video>` clocks | Secondary views re-synced when off by > ½ frame; label space = min frame count of all views |

The browser test (`tests/test_pipeline.py`) and the instructor check in ASSIGNMENT
draw the displayed frame to a canvas and compare it with FFmpeg's decode of frames
n−1, n, n+1: the best match must be n.

## 4. Proposals

1. **Activity** per frame from robot signals (sum of normalised |Δ| over channels) if
   available — proprioception is precise and cheap — otherwise from **video motion
   energy** (mean absolute difference of 64×36 grey frames).
2. Smooth (0.2 s), threshold with **Otsu**, capped at 25 % of the 95th percentile so
   slower transport motion is still "active", remove runs shorter than
   `max(min_segment_frames, 0.25 s)`.
3. With a gripper channel, split each active span by the **pick-and-place grammar**:
   first closing run = *grasp* (before it *reach*), last opening run = *place*
   (between them *move*, after it *retract*). Idle spans are *idle*.

Proposals are saved as annotator `auto` with `source = "auto:signals"|"auto:video"`;
annotators load them with *use proposals* and fix them. `actlabel agree --a auto --b alice`
measures how much correction was needed — a useful metric for improving the proposer.

## 5. Data model

One JSON document per (annotator, episode) — easy to diff, merge, review and to
compute agreement. Segments are half-open frame intervals `[start, end)`, sorted and
non-overlapping (single-track temporal segmentation, the standard in action
segmentation research). Writes are atomic (temp file + rename). Drafts may be saved
with warnings; status `done` requires a valid document.

## 6. Key decisions

| Decision | Alternatives | Reason |
|----------|--------------|--------|
| Local web UI launched by the CLI | Desktop GUI (Qt), CVAT/Label Studio | Zero install beyond Python; works on lab PCs; one file of vanilla JS students can read |
| Proxies instead of source files | Play sources directly | Frame-exact seeking, smaller files, any source codec |
| Frames, not seconds, in labels | Seconds | No rounding ambiguity; robot data is indexed by frame |
| One file per annotator per episode | Database | Git-friendly, multi-annotator agreement is trivial |
| Exports to common formats | Only native JSON | ActivityNet for TAL benchmarks; per-frame JSONL/LeRobot-style sidecar to join with robot data on `(episode, frame_index)` |
| Signals-first proposals | Train a model | Works on day 1; ML proposer is a stretch goal and can be measured against it |

## 7. Extension points

ML proposals (temporal convolution or a VLM on keyframes), active learning (label the
episodes where the proposer is least confident), LeRobot v3 dataset reader (episode
offsets from `meta/episodes/*.parquet`), hierarchical labels (task → subtask →
primitive), multi-track labels (left/right arm), review mode showing two annotators'
timelines and their disagreements.
