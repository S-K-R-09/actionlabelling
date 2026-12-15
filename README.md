# Framewise — Physical AI Dataset Annotation Platform

**Every frame matters. Turn robot recordings into structured action datasets.**

Framewise is a browser-based annotation platform for preparing robot manipulation datasets for Physical AI, imitation learning and vision-language-action research. It brings video preprocessing, action segmentation, human review, annotation quality analysis and dataset export into a single workspace.

Built with Python, JavaScript and FFmpeg, Framewise uses a lightweight client–server architecture without requiring a separate database or frontend build system.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white) ![FFmpeg](https://img.shields.io/badge/FFmpeg-6%2B-007808?logo=ffmpeg&logoColor=white) ![JavaScript](https://img.shields.io/badge/JavaScript-Vanilla-F7DF1E?logo=javascript&logoColor=black) ![Status](https://img.shields.io/badge/Status-Local%20prototype-2563EB)

## Contents

- [Features](#features)
- [Technology stack](#technology-stack)
- [System architecture](#system-architecture)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Annotation workflow](#annotation-workflow)
- [HTTP API](#http-api)
- [Data model and exports](#data-model-and-exports)
- [Quality evaluation](#quality-evaluation)
- [Testing](#testing)
- [Security and deployment](#security-and-deployment)
- [Documentation](#documentation)

## Features

### Dataset ingestion and media processing
- Import robot recordings and optional sensor CSV files through the browser or CLI.
- Group multiple camera views into a single episode using consistent filenames.
- Generate H.264 constant-frame-rate (CFR) proxies with all-intra encoding by default.
- Generate thumbnail sprites, motion-energy traces and video metadata.
- Deliver video using HTTP byte-range requests for efficient seeking.

### Annotation Studio
- Navigate recordings frame by frame with a visual timeline and keyboard shortcuts.
- Create and adjust temporal action segments.
- Attach object names, natural-language instructions and success indicators.
- Display multiple camera views and available robot sensor signals.
- Track annotation status and validate completed episodes.

### Automatic action proposals
- Use robot signals and gripper-state rules when suitable signals are available.
- Fall back to video motion-energy analysis when signals are unavailable.
- Review and correct automatically generated draft segments instead of starting from scratch.
- Keep automatic proposals separate from human annotation records.

### Analytics and exports
- Track episode progress and action distribution.
- Compare annotation profiles using frame accuracy, Cohen's kappa, edit score, segmental F1 and boundary agreement.
- Export JSON, segment-level CSV, per-frame JSONL, ActivityNet-style JSON and LeRobot-compatible subtask sidecars.

### User interface
- Overview dashboard, Import Dataset, Episodes, Annotation Studio, Action Proposals, Agreement Analytics and Export Center.
- Light and dark themes with a persistent local theme preference.
- Browser-native playback and interactive annotation controls.

## Technology stack

| Layer | Technology | Responsibility |
|---|---|---|
| Frontend | HTML5, CSS3, JavaScript | Interface, timeline and annotation interactions |
| Browser media | HTML5 video, Fetch API | Playback and HTTP communication |
| Backend | Python 3.11+, `http.server` | API routing and application logic |
| Concurrency | `ThreadingHTTPServer`, threading locks | Concurrent requests and selected write operations |
| Media processing | FFmpeg | Proxy encoding, thumbnails and motion analysis |
| Media inspection | FFprobe | Frame rate, duration and stream metadata |
| Proposal engine | Python, motion thresholds, gripper rules | Draft action segmentation |
| Configuration | TOML | Project settings and action ontology |
| Storage | JSON, CSV, local filesystem | Episodes, annotations and sensor data |
| Testing | pytest | Unit and pipeline tests |
| Version control | Git, GitHub | Source management |

The runtime uses the Python standard library; no Flask, Django, Node.js or external database is required.

## System architecture

```mermaid
flowchart TD
    A[Robot videos and sensor CSV] --> B[Python ingestion pipeline]
    B --> C[FFmpeg and FFprobe]
    C --> D[CFR proxies, sprites, metadata and motion energy]
    D --> E[Rule-based proposal engine]
    E --> F[Automatic draft annotations]
    D --> G[Python HTTP server]
    F --> G
    G <-->|HTTP GET, POST, PUT and Range| H[Framewise browser interface]
    G --> I[Per-annotator JSON storage]
    I --> J[Validation and agreement metrics]
    I --> K[Dataset exports]
```

### Request flow

1. JavaScript sends an HTTP request to the Python server.
2. The server selects the appropriate API handler.
3. Media operations invoke FFmpeg or FFprobe where necessary.
4. The backend reads or updates the project workspace.
5. Structured information is returned as JSON; media is returned as binary content.
6. The browser updates the interface using the response.

### Video engineering

| Concept | Implementation |
|---|---|
| Constant frame rate | Regular frame timestamps simplify frame-index mapping |
| All-intra encoding | GOP 1 by default reduces dependencies between decoded frames |
| Proxy video | Lower-resolution working copy for interactive annotation |
| Sprite strip | Thumbnail grid used for visual navigation |
| Motion energy | Frame-change information used in draft segmentation |
| HTTP Range | Partial video responses using `206 Partial Content` |

## Project structure

```text
Framewise/
├── actlabel/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── project.py
│   ├── media.py
│   ├── propose.py
│   ├── labels.py
│   ├── metrics.py
│   ├── server.py
│   ├── demo.py
│   └── ui.html
├── docs/
│   ├── ASSIGNMENT.md
│   ├── DESIGN.md
│   └── INTERFACE.md
├── scripts/
│   └── selftest.sh
├── tests/
│   ├── test_core.py
│   └── test_pipeline.py
├── .gitignore
├── Makefile
├── pyproject.toml
├── start.bat
├── START_HERE.md
├── UI_UPGRADE.md
└── README.md
```

### Backend modules

| Module | Responsibility |
|---|---|
| `cli.py` | Command-line operations |
| `project.py` | Workspace configuration, ontology and paths |
| `media.py` | Ingestion, encoding, sprites and sensor handling |
| `propose.py` | Rule-based automatic proposals |
| `labels.py` | Annotation normalization, validation, storage and export |
| `metrics.py` | Agreement and segmentation metrics |
| `server.py` | HTTP API, concurrency and range-enabled media delivery |
| `demo.py` | Synthetic pick-and-place recordings and ground truth |
| `ui.html` | Frontend markup, styles, state and API interactions |

## Getting started

### Prerequisites

Install Python 3.11 or newer, FFmpeg and FFprobe 6 or newer, Git and a modern browser. Ensure the command-line tools are available on PATH.

```bash
python --version
ffmpeg -version
ffprobe -version
git --version
```

### 1. Clone the repository

Replace the placeholder with the actual repository URL, or extract the supplied project ZIP and open its `Framewise` directory.

```bash
git clone https://github.com/YOUR_USERNAME/Framewise.git
cd Framewise
```

### 2. Check the environment

Run from the directory containing `actlabel/` and `pyproject.toml`:

```bash
python -m actlabel doctor
```

### 3. Initialize a workspace

For a new project only:

```bash
python -m actlabel init workspace
```

If you already have an initialized workspace, skip this step and use its directory in subsequent commands.

### 4. Start Framewise

```bash
python -m actlabel serve workspace --annotator alice
```

Open **[http://localhost:8070](http://localhost:8070)** in your browser. Keep the terminal running; press Ctrl+C to stop the server.

### Optional: generate a demonstration dataset

```bash
python -m actlabel demo demo_data --episodes 2
python -m actlabel init demo_workspace
python -m actlabel ingest demo_workspace demo_data
python -m actlabel propose demo_workspace
python -m actlabel serve demo_workspace --annotator alice
```

This creates synthetic multi-camera pick-and-place episodes with sensor data and separate ground-truth annotations. No demo recordings are preloaded in the source ZIP.

## Annotation workflow

1. Create or open a workspace.
2. Import recordings and optional sensor files.
3. Generate proxies, metadata and automatic action proposals.
4. Open an episode in Annotation Studio and review the draft proposals.
5. Correct action boundaries and add semantic information.
6. Save the annotation and validate completed episodes.
7. Compare annotation profiles and export the dataset.

### Input naming convention

```text
recordings/
├── ep001__front.mp4
├── ep001__wrist.mp4
└── ep001.csv
```

The double underscore separates episode and camera names. Upload all views belonging to an episode together. Sensor CSV files use a time or frame column plus numeric signal channels; a channel containing `grip` is interpreted as gripper opening.

```bash
python -m actlabel ingest workspace recordings
python -m actlabel propose workspace
python -m actlabel validate workspace
python -m actlabel stats workspace
```

### Default action ontology

| Action | Meaning |
|---|---|
| `idle` | Robot is inactive |
| `reach` | Approaches the target object |
| `grasp` | Grasps the object |
| `move` | Transports the object |
| `place` | Places or releases the object |
| `retract` | Withdraws from the target |
| `failure` | Marks an unsuccessful action |

Customize the ontology and proxy settings in `workspace/project.toml`.

## HTTP API

Framewise exposes a lightweight JSON API using Python's standard HTTP server. The following endpoints are implemented in `actlabel/server.py`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/project` | Project configuration and annotators |
| GET | `/api/episodes` | List episodes and annotation status |
| GET | `/api/episodes/{id}` | Episode metadata and labels |
| GET | `/api/episodes/{id}/signals` | Sensor signals and motion energy |
| GET | `/api/episodes/{id}/labels/{annotator}` | Retrieve annotation document |
| POST | `/api/upload?name=robot.mp4` | Upload binary video or CSV data |
| POST | `/api/ingest` | Process uploaded recordings and generate proposals |
| POST | `/api/propose` | Regenerate automatic proposals |
| PUT | `/api/episodes/{id}/labels` | Save an annotation document |
| GET | `/api/agreement?a=alice&b=bob` | Compare annotation profiles |
| GET | `/api/export?format=json&annotator=alice` | Export text and validation results |
| GET | `/media/{id}/{file}` | Retrieve media, including byte ranges |

### Example: retrieving episode information

```http
GET /api/episodes?annotator=alice
```

Illustrative response (`200 OK`):

```json
[{"id":"ep001","frames":232,"fps":25.0,"cameras":["front","wrist"],"segments":6,"status":"done"}]
```

### Example: partial video delivery

```http
GET /media/ep001/proxy_front.mp4
Range: bytes=0-1023
```

For a valid range, the server responds with `206 Partial Content`, a `Content-Range` header and the requested bytes.

| HTTP status | Meaning |
|---|---|
| 200 | Successful operation |
| 206 | Partial media content |
| 400 | Invalid request |
| 404 | Resource not found |
| 413 | Request exceeds accepted size |
| 416 | Unsatisfiable byte range |
| 422 | Completed annotation fails validation |

## Data model and exports

Workspaces are generated at runtime and are not required to be committed to Git.

```text
workspace/
├── project.toml
├── uploads/                        # created by browser uploads
├── episodes/
│   └── ep001/
│       ├── meta.json
│       ├── proxy_front.mp4
│       ├── sprite_front.jpg
│       ├── motion.json
│       └── signals.csv             # when provided
└── labels/
    ├── auto/ep001.json
    └── alice/ep001.json
```

Annotation segments use half-open frame intervals `[start, end)`. The end frame is excluded. Validation checks permitted labels, bounds, minimum duration and overlap; full coverage is configurable.

### Supported exports

| Format argument | Output |
|---|---|
| `json` | Project and episode annotation documents |
| `csv` | One row per action segment |
| `frames` | One JSONL record per frame |
| `activitynet` | ActivityNet-style temporal annotations |
| `lerobot-subtasks` | Per-frame subtask sidecar for downstream joining |

```bash
python -m actlabel export workspace --annotator alice --format json --out annotations.json
python -m actlabel export workspace --annotator alice --format csv --out annotations.csv
python -m actlabel export workspace --annotator alice --format frames --out frames.jsonl
python -m actlabel export workspace --annotator alice --format activitynet --out activitynet.json
python -m actlabel export workspace --annotator alice --format lerobot-subtasks --out subtasks.jsonl
```

The LeRobot export is a sidecar, not an official complete LeRobot dataset.

## Quality evaluation

| Metric | Purpose |
|---|---|
| Frame accuracy | Proportion of matching frame labels |
| Cohen's kappa | Agreement adjusted for chance |
| Edit score | Similarity of action sequences |
| F1@10 / 25 / 50 | Segment matching at temporal IoU thresholds |
| Boundary agreement | Transition matches within a time tolerance |

To compare two annotators, save separate annotations for the same episode using the `alice` and `bob` profiles. Stop the running server before restarting it under another profile.

```bash
python -m actlabel serve workspace --annotator bob
```

After saving Bob's annotations and stopping the server:

```bash
python -m actlabel agree workspace --a alice --b bob
python -m actlabel agree workspace --a alice --b auto
```

Automatic proposals are heuristic drafts, not trained AI model predictions. Human review is essential. Independent annotators are needed for meaningful inter-annotator evaluation. Exact multi-camera capture-offset correction and exhaustive browser frame-seeking validation remain evaluation tasks.

## Testing

Create an optional development environment and install the test extras:

```bash
python -m venv .venv
source .venv/Scripts/activate  # Windows Git Bash
python -m pip install -e '.[test]'
python -m pytest -q
```

On macOS or Linux, activate with `source .venv/bin/activate`. On Windows PowerShell, use `.\.venv\Scripts\Activate.ps1` instead.

The suite includes core and media pipeline tests. See [UI_UPGRADE.md](UI_UPGRADE.md) for prior test results and browser-testing limitations.

## Security and deployment

Framewise is currently a **trusted-local-use prototype**. Annotator IDs organize separate label documents but do not authenticate users. The server binds to `127.0.0.1` by default. Do not expose the current server directly to the public internet.

Before public deployment:

- Implement user authentication, session management and server-side authorization.
- Add stricter resource quotas, upload limits and validation suitable for a hosted service.
- Protect recordings, credentials and annotation data; use HTTPS.
- Configure persistent storage, backups and annotation conflict handling.
- Package Python and FFmpeg in a deployment container and test on the target cloud platform.

GitHub hosts source code, not the running Python service. Docker-based cloud deployment is planned; a live hosted URL is not currently provided.

## Documentation

| Document | Description |
|---|---|
| [START_HERE.md](START_HERE.md) | Quick startup guide |
| [docs/ASSIGNMENT.md](docs/ASSIGNMENT.md) | Original project brief and evaluation requirements |
| [docs/DESIGN.md](docs/DESIGN.md) | Media processing and design decisions |
| [docs/INTERFACE.md](docs/INTERFACE.md) | CLI, configuration and data formats |
| [UI_UPGRADE.md](UI_UPGRADE.md) | Studio 2.0 interface upgrade notes |

## Project purpose

Framewise was developed as an Applied Media Technology academic project to explore practical media engineering for robot-learning datasets. It demonstrates frame-oriented video processing, client–server communication, temporal annotation, rule-based segmentation, dataset interoperability and annotation quality evaluation.

**Framewise Studio 2.0 — Applied Media Technology**  
JSS Science and Technology University

Retain the original assignment documentation and applicable upstream attribution when publishing the repository. Review source and dataset redistribution permissions before making it public.

---

*Built with Python, JavaScript and FFmpeg. Every frame matters.*
