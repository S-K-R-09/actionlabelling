"""End-to-end with FFmpeg: demo -> ingest -> propose -> agreement -> server API (+ optional browser test)."""
import json
import shutil
import socket
import threading
import urllib.request
from pathlib import Path

import pytest

from actlabel import labels, metrics, project
from actlabel.demo import make_demo
from actlabel.media import ingest, probe
from actlabel.propose import propose
from actlabel.server import serve

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    d = tmp_path_factory.mktemp("al")
    truths = make_demo(d / "raw", episodes=2, seed=3)
    prj = project.init(d / "prj")
    ingest(prj, [d / "raw"], log=lambda *_: None)
    return prj, truths


def test_ingest_builds_frame_accurate_proxies(world):
    prj, truths = world
    m = prj.meta("ep001")
    assert [c["name"] for c in m["cameras"]] == ["front", "wrist"]
    assert m["frames"] == truths[0]["frames"] and m["signals"] == "signals.csv"
    info = probe(prj.episode_dir("ep001") / "proxy_front.mp4")
    assert info["frames"] == m["frames"] and abs(info["fps"] - 25) < 1e-6
    assert len(json.loads((prj.episode_dir("ep001") / "motion.json").read_text())) == m["frames"]


def test_proposals_match_ground_truth(world):
    prj, truths = world
    for t in truths:
        d = propose(prj, t["episode"])
        r = metrics.compare(labels.frame_labels(d), labels.frame_labels(t), 25)
        assert r["f1@50"] >= 0.8 and r["frame_accuracy"] >= 0.9, r
        v = propose(prj, t["episode"], annotator="auto_video", use_signals=False)
        assert v["proposal_method"] == "video" and v["segments"]


def test_server_api_and_ranges(world):
    prj, _ = world
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    httpd = serve(prj, "carol", "127.0.0.1", port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    try:
        eps = json.load(urllib.request.urlopen(base + "/api/episodes"))
        assert [e["id"] for e in eps] == ["ep001", "ep002"]
        req = urllib.request.Request(base + "/media/ep001/proxy_front.mp4", headers={"Range": "bytes=0-99"})
        with urllib.request.urlopen(req) as r:
            assert r.status == 206 and len(r.read()) == 100
        body = json.dumps({"status": "done", "segments": [{"start": 0, "end": 50, "label": "idle"}]}).encode()
        req = urllib.request.Request(base + "/api/episodes/ep001/labels", data=body, method="PUT")
        assert json.load(urllib.request.urlopen(req))["saved"]
        assert labels.load_doc(prj, "ep001", "carol")["status"] == "done"
    finally:
        httpd.shutdown()


@pytest.mark.skipif(not shutil.which("google-chrome") and not shutil.which("chromium"), reason="no Chrome")
def test_browser_keyboard_flow(world):
    pw = pytest.importorskip("playwright.sync_api")
    prj, _ = world
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    httpd = serve(prj, "dave", "127.0.0.1", port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with pw.sync_playwright() as p:
            exe = shutil.which("google-chrome") or shutil.which("chromium")
            b = p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
            pg = b.new_page()
            pg.goto(f"http://127.0.0.1:{port}/?episode=ep002")
            pg.wait_for_function("document.querySelector('#videos video.main').readyState >= 2", timeout=20000)
            pg.mouse.click(5, 5)
            pg.keyboard.press("[")
            for _ in range(12):
                pg.keyboard.press("ArrowRight")
            pg.keyboard.press("3")
            pg.keyboard.press("]")
            pg.keyboard.press("Control+s")
            pg.wait_for_timeout(500)
            b.close()
        segs = labels.load_doc(prj, "ep002", "dave")["segments"]
        assert segs and segs[0]["start"] == 0 and segs[0]["end"] == 13 and segs[0]["label"] == "grasp"
    finally:
        httpd.shutdown()
