"""Build takes tick by tick from any source: a mocap SDK, a solver, procedural animation."""

from __future__ import annotations

from typing import Any

from .take import Subject, Take
from .timecode import FrameRate, Timecode


class TakeRecorder:
    """Collects frames for several subjects into one take.

    ```python
    rec = TakeRecorder("sc010_tk03", frame_rate="24", start_timecode="01:00:00:00")
    rec.add_subject("hero", "animation", bones=[{"name": "root", "parent": -1}])
    rec.add_subject("shotcam", "camera", static={"focal_length": True})
    for sample in mocap_stream():
        rec.capture({"hero": {"transforms": sample.pose}, "shotcam": {"focal_length": sample.lens}})
    rec.take().save("sc010_tk03.json")
    ```
    """

    def __init__(self, name: str, *, frame_rate: str | FrameRate = "24", start_timecode: str = "00:00:00:00",
                 metadata: dict[str, str] | None = None) -> None:
        rate = FrameRate.get(frame_rate)
        self._take = Take(name, rate, Timecode.parse(start_timecode, rate), [], dict(metadata or {}))
        self._frames = 0

    @property
    def frame_count(self) -> int:
        return self._frames

    def add_subject(self, name: str, role: str, *, properties: list[str] | None = None,
                    bones: list[dict[str, Any]] | None = None, static: dict[str, Any] | None = None) -> Subject:
        subject = Subject(name, role, list(properties or []), list(bones or []), dict(static or {}),
                          [None] * self._frames)
        subject.frames = list(subject.frames)
        self._take.subjects.append(subject)
        self._take.validate()
        return subject

    def add_subject_morph(self, name: str, properties: list[str]) -> Subject:
        """Add a morph (blend shape) subject."""
        subject = Take.create_morph_subject(name, properties)
        subject.frames = [None] * self._frames
        self._take.subjects.append(subject)
        self._take.validate()
        return subject

    def add_subject_material(self, name: str, parameters: list[str]) -> Subject:
        """Add a material subject."""
        subject = Take.create_material_subject(name, parameters)
        subject.frames = [None] * self._frames
        self._take.subjects.append(subject)
        self._take.validate()
        return subject

    def capture(self, frames: dict[str, dict[str, Any]]) -> int:
        """Record one tick. Subjects missing from `frames` get no data on this tick. Returns the frame index."""
        unknown = set(frames) - {s.name for s in self._take.subjects}
        if unknown:
            raise KeyError(f"unknown subjects {sorted(unknown)}; call add_subject first")
        for subject in self._take.subjects:
            subject.frames.append(frames.get(subject.name))
        index = self._frames
        self._frames += 1
        for subject in self._take.subjects:
            if subject.frames[index] is not None:
                try:
                    Subject(subject.name, subject.role, subject.properties, subject.bones, subject.static,
                            [subject.frames[index]]).validate()
                except ValueError:
                    for s in self._take.subjects:
                        s.frames.pop()
                    self._frames -= 1
                    raise
        return index

    def take(self) -> Take:
        self._take.validate()
        return self._take
