#!/usr/bin/env bash
# End-to-end self test: synthetic robot episodes -> ingest -> proposals -> agreement with
# ground truth -> validation -> all export formats -> UI server + HTTP range check.
set -euo pipefail
PORT=${PORT:-18070}
TMP=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$TMP"' EXIT
actlabel doctor
actlabel demo "$TMP/raw" --episodes 3 >/dev/null
actlabel init "$TMP/prj" >/dev/null
actlabel ingest "$TMP/prj" "$TMP/raw"
actlabel propose "$TMP/prj"
actlabel import-labels "$TMP/prj" "$TMP/raw/ground_truth" --annotator truth
actlabel agree "$TMP/prj" --a auto --b truth > "$TMP/agree.json"
actlabel validate "$TMP/prj" >/dev/null
for f in json csv frames activitynet lerobot-subtasks; do
  actlabel export "$TMP/prj" --annotator truth --format $f --out "$TMP/export.$f" >/dev/null
done
actlabel serve "$TMP/prj" --annotator selftest --port "$PORT" --duration 20 2>/dev/null &
sleep 1
code=$(curl -s -o /dev/null -w "%{http_code}" -H "Range: bytes=0-1023" "http://127.0.0.1:$PORT/media/ep001/proxy_front.mp4")
[ "$code" = "206" ] || { echo "FAIL: range request returned $code"; exit 1; }
page=$(curl -sf "http://127.0.0.1:$PORT/")
case "$page" in *"<title>actlabel</title>"*) ;; *) echo "FAIL: UI not served"; exit 1;; esac
python3 - "$TMP/agree.json" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))["mean"]
print("proposals vs ground truth:", m)
assert m["f1@50"] >= 0.8 and m["frame_accuracy"] >= 0.9, m
print("PASS: ingest, proposals (F1@50 = %.2f), validation, 5 export formats, UI server with HTTP ranges" % m["f1@50"])
PY
