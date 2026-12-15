"""Project layout, configuration (project.toml) and the label ontology."""
from __future__ import annotations

import copy
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_TOML = '''# actlabel project. Labels are the action vocabulary annotators can use.
[project]
name = "Robot manipulation actions"
fps = 0                    # 0 = keep each episode's own frame rate
min_segment_frames = 3     # shorter segments are rejected by `validate`
require_full_coverage = false   # true = every frame must belong to a segment

[proxy]                    # browser-friendly, frame-accurate copies of the source videos
height = 480
crf = 26
all_intra = true           # every frame is a keyframe -> exact, instant seeking

# key = keyboard shortcut in the UI; color = timeline colour
[[label]]
name = "idle"
key = "1"
color = "#9e9e9e"
description = "robot not acting on the scene"

[[label]]
name = "reach"
key = "2"
color = "#42a5f5"
description = "end effector moves towards an object"

[[label]]
name = "grasp"
key = "3"
color = "#ef5350"
description = "gripper closes on an object"

[[label]]
name = "move"
key = "4"
color = "#ffa726"
description = "object transported while grasped"

[[label]]
name = "place"
key = "5"
color = "#66bb6a"
description = "object put down and released"

[[label]]
name = "retract"
key = "6"
color = "#ab47bc"
description = "end effector moves away / back home"

[[label]]
name = "failure"
key = "9"
color = "#212121"
description = "drop, collision, missed grasp"
'''


@dataclass
class Project:
    root: Path
    cfg: dict[str, Any]

    @property
    def labels(self) -> list[dict]:
        return self.cfg.get("label", [])

    @property
    def label_names(self) -> list[str]:
        return [l["name"] for l in self.labels]

    def episodes_dir(self) -> Path:
        return self.root / "episodes"

    def episode_dir(self, eid: str) -> Path:
        return self.episodes_dir() / eid

    def episode_ids(self) -> list[str]:
        d = self.episodes_dir()
        return sorted(p.name for p in d.iterdir() if (p / "meta.json").exists()) if d.exists() else []

    def meta(self, eid: str) -> dict:
        return json.loads((self.episode_dir(eid) / "meta.json").read_text())

    def labels_path(self, annotator: str, eid: str) -> Path:
        return self.root / "labels" / safe_name(annotator) / f"{eid}.json"

    def annotators(self) -> list[str]:
        d = self.root / "labels"
        return sorted(p.name for p in d.iterdir() if p.is_dir()) if d.exists() else []


def safe_name(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.-]+", "_", s.strip())
    if not s or s.startswith("."):
        raise ValueError(f"invalid name {s!r}")
    return s


def init(root: str | Path, force: bool = False) -> Project:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    cfg = root / "project.toml"
    if cfg.exists() and not force:
        raise FileExistsError(f"{cfg} exists (use --force)")
    cfg.write_text(DEFAULT_TOML)
    for d in ("episodes", "labels"):
        (root / d).mkdir(exist_ok=True)
    return load(root)


def load(root: str | Path) -> Project:
    root = Path(root)
    p = root / "project.toml"
    if not p.exists():
        raise FileNotFoundError(f"{p} not found: run `actlabel init {root}` first")
    with open(p, "rb") as f:
        cfg = tomllib.load(f)
    names = [l.get("name") for l in cfg.get("label", [])]
    if len(names) != len(set(names)) or not names:
        raise ValueError("project.toml: labels must be non-empty and unique")
    keys = [l.get("key") for l in cfg.get("label", []) if l.get("key")]
    if len(keys) != len(set(keys)):
        raise ValueError("project.toml: label keys must be unique")
    cfg.setdefault("project", {}).setdefault("min_segment_frames", 3)
    cfg["project"].setdefault("require_full_coverage", False)
    cfg.setdefault("proxy", {"height": 480, "crf": 26, "all_intra": True})
    return Project(root.resolve(), copy.deepcopy(cfg))
