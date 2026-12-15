# Mini Project 14 — Action Labelling Software for Physical AI

**Topics:** frame-accurate video (GOP, keyframes, CFR/VFR, timebases), browser media
(HTTP range requests, `requestVideoFrameCallback`), multi-camera sync, sensor/video
alignment, temporal action segmentation, annotation quality metrics.
**Language:** Python + a little JavaScript. **Duration:** 2 weeks, teams of 3.

## Problem statement

Robot foundation models are trained on episodes of camera video plus robot signals.
Build `actlabel`, a command-line tool with a local web UI that lets annotators split
episodes into actions (*reach, grasp, move, place, retract, …*) with language
instructions — **exactly to the frame** — and exports the labels for training.
A reference implementation is provided; yours must meet [INTERFACE.md](INTERFACE.md).

**Data:** the built-in synthetic generator (`actlabel demo`), your own recordings of
the college robot arm / a phone filming someone doing pick-and-place, and (optional)
an open LeRobot dataset from the Hugging Face Hub.

## Milestones

| # | Deliverable | Evidence |
|---|-------------|----------|
| M1 | `ingest`: proxies, sprites, motion energy; explain each FFmpeg flag | `make test` |
| M2 | UI: play, frame-step, mark in/out, label, save; secondary camera synced | screen recording |
| M3 | Frame-accuracy proof (below) | report section |
| M4 | `propose` with signals and video-only; measure vs ground truth | `agree` output |
| M5 | Two students label the same 10 real episodes; agreement report | `agree` + discussion |
| M6 | Exports; load the per-frame export next to robot data in pandas | notebook |

## Frame-accuracy proof (required)

1. Encode a test clip with a burnt-in frame counter
   (`ffmpeg -f lavfi -i testsrc2=rate=30 -vf "drawtext=text='%{frame_num}':fontsize=64:x=20:y=20" ...`)
   with a 250-frame GOP and B-frames. Ingest it.
2. In the UI step to frames 0, 1, 2, 149, 150, 151 and the last frame; screenshot each.
   The counter must equal the UI frame number.
3. Repeat with the *original* file instead of the proxy (hack the UI) and with
   `currentTime = n / fps` instead of `(n + 0.5) / fps`. Report every mismatch and explain it.
4. Do the same for a VFR phone video. What does the CFR proxy change?

## Experiments

1. **Proxy trade-offs.** Size, ingest time and seek latency (measure in the browser with
   `performance.now()` around `seeked`) for `-g 1`, `-g 10`, `-g 250`, at 360p/480p/720p.
2. **Proposal quality.** Signals vs video-only on synthetic and real episodes:
   F1@10/25/50, edit score, and *annotation time saved* (time to finish from scratch vs
   from proposals, 5 episodes each).
3. **Agreement.** Where do annotators disagree — boundaries or labels? Plot boundary
   offsets (frames) between two annotators. Propose labelling guidelines that improve κ,
   apply them, measure again.
4. **Sync.** Record a two-camera episode with phones; measure the offset between views
   with a clap (audio) or a flash (video) and implement a per-camera offset in `meta.json`.

## Questions

1. Why does a long GOP make browser seeking slow *and* inexact? What does all-intra cost?
2. Why seek to `(n + 0.5)/fps`? What goes wrong at exactly `n/fps`?
3. Why must the media server answer `Range` requests with 206? What does Chrome do otherwise?
4. Why store labels as frame indices, and how do you map them to robot data recorded at
   a different rate (e.g. joints at 100 Hz, video at 30 fps)?
5. Explain F1@50 and the edit score. Which one punishes over-segmentation?

## Stretch goals (pick one)

- LeRobot v3 reader (episodes inside shared MP4/parquet shards via `from/to` timestamps).
- ML proposer (e.g. a small temporal CNN on motion + signals, or a VLM on keyframes) and
  an active-learning queue.
- Review mode: show two annotators' timelines and jump between disagreements.
- Hierarchical labels: episode task → subtask → motion primitive.

## Grading

| Criterion | Weight |
|-----------|--------|
| Works end to end (`make selftest`, real episodes labelled, exports) | 35% |
| Frame-accuracy proof + experiments + answers | 35% |
| Design/interface docs, reproducibility | 20% |
| Stretch goal | 10% |
