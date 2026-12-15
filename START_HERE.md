# Framewise
Install Python 3.11+ and FFmpeg/ffprobe (on PATH). On Windows double-click start.bat, or run from this directory:

    python -m actlabel init workspace
    python -m actlabel serve workspace --annotator alice

Open http://localhost:8070. Import Dataset accepts real videos and optional CSV. Use unique episode names and upload all cameras together. Uploads are retained and ingest reprocesses the upload folder; avoid replacing previously labelled recordings. Local trusted use only; no authentication. For a second annotator stop server and restart with --annotator bob. Original CLI and experiments are documented in README.md and docs/. Synthetic demo is optional, not preloaded.

UI adapts the supplied design rather than reproducing every control: proposal review uses bulk replacement in Studio; export covers all episodes for current annotator; agreement and import are browser-enabled extensions. Browser end-to-end test blocked by environment policy; eight original non-browser tests passed. JS syntax checked. Real-world camera alignment and frame-counter proof still require user testing.
