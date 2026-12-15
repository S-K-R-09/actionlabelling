# Framewise Studio 2.0 — interface upgrade

## Recommended: keep your existing workspace
Stop your existing server with Ctrl+C. Back up your current `actlabel/ui.html`, then replace only that file with the updated `actlabel/ui.html` from this archive (or the standalone HTML supplied alongside it). Do not replace your `workspace`, `sync_workspace`, `sync_test`, or `experiments` directories. Restart your usual command, e.g. `python -m actlabel serve workspace --annotator bob`, and hard refresh the browser (Ctrl+Shift+R).

Default theme: light with navy sidebar, royal blue actions and teal success accents. Dark mode is available in the sidebar and persists locally. All original API endpoints and Python source files are unchanged. No new dependencies, network fonts or CDN assets.

## Validation
JavaScript syntax checked with Node. Eight existing non-browser pytest tests passed. Synthetic demo generation, ingestion (two cameras, sensor CSV) and signal proposal generation passed. Existing browser test could not navigate to localhost because the execution environment blocked it (ERR_BLOCKED_BY_ADMINISTRATOR); local visual and keyboard regression tests remain necessary.

## Design references
- Linear UI refresh: https://linear.app/changelog/2026-03-12-ui-refresh
- Adobe Premiere workspace panels: https://helpx.adobe.com/in/premiere/desktop/get-started/tour-the-workspace/what-are-workspaces.html

This is an interface refresh, not a change to model accuracy, synchronization algorithms or experiment results.
