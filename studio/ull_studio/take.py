"""The studio take format: a JSON file holding every Live Link subject of one take.

```json
{
  "format": "ull-take",
  "version": 1,
  "name": "sc010_tk03",
  "frame_rate": "24",
  "start_timecode": "01:00:00:00",
  "metadata": {"scene": "sc010", "take": "3"},
  "subjects": [
    {"name": "hero", "role": "animation",
     "properties": ["jawOpen"],
     "bones": [{"name": "root", "parent": -1}, {"name": "pelvis", "parent": 0}],
     "frames": [{"transforms": [{"r": [0, 0, 0, 1], "t": [0, 0, 0]}, {"t": [0, 0, 95]}], "values": [0.2]}]},
    {"name": "shotcam", "role": "camera", "static": {"focal_length": true},
     "frames": [{"transform": {"t": [0, -300, 160]}, "focal_length": 35}]}
  ]
}
```

Transforms are `{"r": [x, y, z, w], "t": [x, y, z], "s": [x, y, z]}` in Unreal units (cm) and
any key may be left out (identity rotation, zero translation, unit scale).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .timecode import FrameRate, Timecode

FORMAT = "ull-take"
VERSION = 1
ROLES = ("basic", "transform", "animation", "camera", "light", "morph", "material")

CAMERA_STATIC_KEYS = (
    "field_of_view", "aspect_ratio", "focal_length", "projection_mode", "aperture", "focus_distance", "film_back",
)
CAMERA_FRAME_KEYS = ("field_of_view", "aspect_ratio", "focal_length", "aperture", "focus_distance", "is_perspective")
LIGHT_KEYS = (
    "temperature", "intensity", "light_color", "inner_cone_angle", "outer_cone_angle",
    "attenuation_radius", "source_length", "source_radius", "soft_source_radius",
)


class TakeError(ValueError):
    """A take file is malformed."""


@dataclass
class Subject:
    name: str
    role: str
    properties: list[str] = field(default_factory=list)
    bones: list[dict[str, Any]] = field(default_factory=list)
    static: dict[str, Any] = field(default_factory=dict)
    frames: list[dict[str, Any] | None] = field(default_factory=list)

    def validate(self) -> None:
        where = f"subject {self.name!r}"
        if not self.name:
            raise TakeError("subject has no name")
        if self.role not in ROLES:
            raise TakeError(f"{where}: role {self.role!r} is not one of {', '.join(ROLES)}")
        if self.role == "animation":
            if not self.bones:
                raise TakeError(f"{where}: animation subjects need a bones list")
            for index, bone in enumerate(self.bones):
                parent = bone.get("parent", -1)
                if not isinstance(parent, int) or parent >= index or parent < -1:
                    raise TakeError(f"{where}: bone {bone.get('name')!r} has parent {parent!r}; parents must come first")
        allowed = {"camera": CAMERA_STATIC_KEYS, "light": LIGHT_KEYS}.get(self.role, ())
        unknown = set(self.static) - set(allowed)
        if unknown:
            raise TakeError(f"{where}: unknown static keys {sorted(unknown)}")
        for number, frame in enumerate(self.frames):
            if frame is None:
                continue
            values = frame.get("values")
            if values is not None and len(values) != len(self.properties):
                raise TakeError(
                    f"{where} frame {number}: {len(values)} values for {len(self.properties)} properties")
            if self.role == "animation":
                transforms = frame.get("transforms")
                if transforms is None or len(transforms) != len(self.bones):
                    count = None if transforms is None else len(transforms)
                    raise TakeError(f"{where} frame {number}: {count} transforms for {len(self.bones)} bones")
                for transform in transforms:
                    _check_transform(transform, where, number)
            elif self.role == "morph":
                values = frame.get("values", [])
                for val_idx, val in enumerate(values):
                    if not isinstance(val, (int, float)) or not (0 <= val <= 1):
                        raise TakeError(
                            f"{where} frame {number} property {val_idx}: "
                            f"morph value {val} out of range [0, 1]")
            elif self.role in ("transform", "camera", "light"):
                _check_transform(frame.get("transform", {}), where, number)

    def to_json(self) -> dict[str, Any]:
        data: dict[str, Any] = {"name": self.name, "role": self.role}
        if self.properties:
            data["properties"] = self.properties
        if self.bones:
            data["bones"] = self.bones
        if self.static:
            data["static"] = self.static
        data["frames"] = self.frames
        return data


@dataclass
class Take:
    name: str
    frame_rate: FrameRate
    start_timecode: Timecode
    subjects: list[Subject] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def frame_count(self) -> int:
        return max((len(s.frames) for s in self.subjects), default=0)

    @property
    def duration(self) -> float:
        return self.frame_count * self.frame_rate.frame_duration

    def subject(self, name: str) -> Subject:
        for subject in self.subjects:
            if subject.name == name:
                return subject
        raise KeyError(name)

    def validate(self) -> None:
        names = [s.name for s in self.subjects]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise TakeError(f"duplicate subject names: {duplicates}")
        for subject in self.subjects:
            subject.validate()

    def timecode_at(self, frame: int) -> Timecode:
        return self.start_timecode + frame

    def to_json(self) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "version": VERSION,
            "name": self.name,
            "frame_rate": self.frame_rate.name,
            "start_timecode": str(self.start_timecode),
            "metadata": self.metadata,
            "subjects": [s.to_json() for s in self.subjects],
        }

    def save(self, path: str | Path) -> None:
        self.validate()
        Path(path).write_text(json.dumps(self.to_json(), indent=1) + "\n", encoding="utf-8")

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Take":
        if data.get("format") != FORMAT:
            raise TakeError(f"not a take file (format is {data.get('format')!r}, expected {FORMAT!r})")
        if data.get("version") != VERSION:
            raise TakeError(f"unsupported take version {data.get('version')!r}")
        try:
            rate = FrameRate.get(data.get("frame_rate", "24"))
            start = Timecode.parse(data.get("start_timecode", "00:00:00:00"), rate)
        except ValueError as exc:
            raise TakeError(str(exc)) from None
        subjects = [
            Subject(
                name=s.get("name", ""),
                role=s.get("role", ""),
                properties=list(s.get("properties", [])),
                bones=list(s.get("bones", [])),
                static=dict(s.get("static", {})),
                frames=list(s.get("frames", [])),
            )
            for s in data.get("subjects", [])
        ]
        take = cls(data.get("name", "take"), rate, start, subjects, dict(data.get("metadata", {})))
        take.validate()
        return take

    @classmethod
    def load(cls, path: str | Path) -> "Take":
        from .binary import TakeBinary

        # Auto-detect format
        format_type = TakeBinary.detect_format(str(path))

        if format_type == "binary":
            return TakeBinary.load(str(path))

        # Try JSON (default for unknown or explicit json)
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise TakeError(f"{path}: invalid JSON ({exc})") from None
        return cls.from_json(data)

    @classmethod
    def create_morph_subject(cls, name: str, properties: list[str]) -> Subject:
        """Create a morph subject with given blend shape properties."""
        if not name or not properties:
            raise ValueError("Morph subject requires name and properties")
        return Subject(
            name=name,
            role="morph",
            properties=properties,
            bones=[],
            static={},
            frames=[]
        )

    @classmethod
    def create_material_subject(cls, name: str, parameters: list[str]) -> Subject:
        """Create a material subject with given parameter names."""
        if not name or not parameters:
            raise ValueError("Material subject requires name and parameters")
        return Subject(
            name=name,
            role="material",
            properties=parameters,
            bones=[],
            static={},
            frames=[]
        )

    @classmethod
    def from_skeleton_json(cls, data: dict[str, Any], *, subject: str, name: str = "take",
                           frame_rate: str = "24", start_timecode: str = "00:00:00:00") -> "Take":
        """Convert the nested `{"skeleton": ..., "animation": {bone: [{"t", "r"}]}}` export format
        used by `pyUnrealLiveLink/examples/manny_run.json` into a take."""
        parents: dict[str, str | None] = {}

        def walk(tree: dict[str, Any], parent: str | None) -> None:
            for bone, children in tree.items():
                parents[bone] = parent
                if children:
                    walk(children, bone)

        walk(data["skeleton"], None)
        order = list(parents)
        bones = [{"name": b, "parent": -1 if parents[b] is None else order.index(parents[b])} for b in order]
        animation = data["animation"]
        missing = [b for b in order if b not in animation]
        if missing:
            raise TakeError(f"bones without animation: {missing}")
        count = min(len(animation[b]) for b in order)
        frames = [
            {"transforms": [{k: animation[b][i][k] for k in ("t", "r", "s") if k in animation[b][i]} for b in order]}
            for i in range(count)
        ]
        rate = FrameRate.get(frame_rate)
        take = cls(name, rate, Timecode.parse(start_timecode, rate),
                   [Subject(subject, "animation", bones=bones, frames=frames)])
        take.validate()
        return take


def _check_transform(transform: dict[str, Any], where: str, number: int) -> None:
    for key, size in (("r", 4), ("t", 3), ("s", 3)):
        value = transform.get(key)
        if value is None:
            continue
        if len(value) != size or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in value):
            raise TakeError(f"{where} frame {number}: transform {key!r} must be {size} finite numbers, got {value!r}")
