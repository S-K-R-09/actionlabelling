"""Unit tests: metrics, validation, exports (no FFmpeg needed)."""
import json

import pytest

from actlabel import labels, metrics, project


def test_metrics_identity_and_shift():
    gt = ["idle"] * 10 + ["reach"] * 20 + ["grasp"] * 10
    assert metrics.compare(gt, gt)["kappa"] == 1.0
    shifted = ["idle"] * 12 + ["reach"] * 20 + ["grasp"] * 8
    r = metrics.compare(shifted, gt, fps=25)
    assert 0.85 <= r["frame_accuracy"] < 1 and r["edit"] == 100.0 and r["f1@50"] == 1.0
    oversplit = ["idle"] * 10 + ["reach"] * 5 + ["idle"] * 2 + ["reach"] * 13 + ["grasp"] * 10
    assert metrics.edit_score(oversplit, gt) < 100
    assert metrics.f1_at(oversplit, gt, 0.5) < 1.0


def test_kappa_chance_level():
    a = ["x", "y"] * 50
    b = ["x", "x", "y", "y"] * 25
    assert abs(metrics.cohen_kappa(a, b)) < 0.05


@pytest.fixture()
def prj(tmp_path):
    p = project.init(tmp_path / "p")
    ep = p.episode_dir("ep007")
    ep.mkdir(parents=True)
    (ep / "meta.json").write_text(json.dumps({"id": "ep007", "fps": 10.0, "frames": 50, "cameras": []}))
    return p


def test_validation_rules(prj):
    doc = labels.empty(prj, "ep007", "bob")
    doc["segments"] = [{"start": 0, "end": 10, "label": "idle"}, {"start": 8, "end": 9, "label": "nope"},
                       {"start": 40, "end": 60, "label": "reach"}]
    errs = labels.validate(prj, labels.normalise(doc))
    assert any("overlaps" in e for e in errs) and any("unknown label" in e for e in errs)
    assert any("outside" in e for e in errs) and any("shorter" in e for e in errs)


def test_done_requires_valid(prj):
    doc = labels.empty(prj, "ep007", "bob")
    doc.update(status="done", segments=[{"start": 0, "end": 2, "label": "idle"}])
    assert labels.save_doc(prj, doc)                       # rejected
    assert not prj.labels_path("bob", "ep007").exists()
    doc["status"] = "in_progress"
    labels.save_doc(prj, doc)                              # drafts are saved even with warnings
    assert prj.labels_path("bob", "ep007").exists()


def test_exports(prj):
    doc = labels.empty(prj, "ep007", "bob")
    doc.update(status="done", task="stack cubes", segments=[
        {"start": 0, "end": 20, "label": "reach", "instruction": "reach for the cube"},
        {"start": 20, "end": 50, "label": "grasp"}])
    assert labels.save_doc(prj, doc) == []
    csv_text = labels.export(prj, "bob", "csv")
    assert "ep007,0,20,0.0,2.0,reach" in csv_text
    frames = [json.loads(l) for l in labels.export(prj, "bob", "frames").splitlines()]
    assert len(frames) == 50 and frames[19]["action"] == "reach" and frames[20]["action"] == "grasp"
    lr = [json.loads(l) for l in labels.export(prj, "bob", "lerobot-subtasks").splitlines()]
    assert lr[0]["episode_index"] == 7 and lr[0]["subtask"] == "reach for the cube" and lr[30]["subtask"] == "grasp"
    an = json.loads(labels.export(prj, "bob", "activitynet"))
    assert an["database"]["ep007"]["annotations"][1]["segment"] == [2.0, 5.0]
