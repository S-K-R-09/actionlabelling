# Instructions for AI coding agents

Goal: install `actlabel` and prove the pipeline works on synthetic robot episodes
(generated locally, with ground truth). No dataset download is needed.

## Install and verify (copy exactly)

```bash
cd mini_projects/14-action-labeller
ffmpeg -version | head -1
make install
make test        # expect: 9 passed (the browser test is skipped without Chrome + playwright)
make selftest    # expect last line: PASS: ingest, proposals (F1@50 = ...), ...
```

## Rules

- `actlabel serve` blocks: run it in the background or pass `--duration N`.
- All label times are **frame indices of the CFR proxy** (`start` inclusive, `end`
  exclusive). Never store seconds in label documents; exports convert.
- Keep `start`/`end` integers and non-overlapping; `labels.validate` is the contract.
- The UI is a single file (`actlabel/ui.html`, vanilla JS, no build step). After editing,
  check syntax: `python3 -c "import re;print(re.search(r'<script>(.*)</script>',open('actlabel/ui.html').read(),re.S).group(1))" > /tmp/ui.js && node --check /tmp/ui.js`
  and run `tests/test_pipeline.py::test_browser_keyboard_flow` if Chrome is available.
- Media endpoints must keep HTTP Range (206) support; browsers cannot seek without it.
- Standard library only at runtime.

## Where to change things

| Task | File |
|------|------|
| ontology defaults | `actlabel/project.py` (`DEFAULT_TOML`) |
| proxies / sprites / ingest naming | `actlabel/media.py` |
| proposal algorithm | `actlabel/propose.py` |
| schema, validation, export formats | `actlabel/labels.py` (+ docs/INTERFACE.md) |
| metrics | `actlabel/metrics.py` |
| API | `actlabel/server.py` |
