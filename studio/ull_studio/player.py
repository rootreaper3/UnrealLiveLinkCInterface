"""Stream a take to Unreal Live Link through the `pyUnrealLiveLink` module."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from .take import Subject, Take


class TakePlayer:
    """Plays every subject of a take with timecode and slate metadata on each frame.

    Args:
        take: the take to play.
        live_link: the loaded `pyUnrealLiveLink` module (or any object with the same functions).
        clock: monotonic time source in seconds, injectable for tests.
        sleep: sleep function, injectable for tests.
    """

    def __init__(self, take: Take, live_link: Any, *, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.take = take
        self.ll = live_link
        self._clock = clock
        self._sleep = sleep
        self._structures_sent = False

    def send_structures(self) -> None:
        """Declare every subject's static data. Called automatically by `play`."""
        ll = self.ll
        for subject in self.take.subjects:
            props = self._properties(subject)
            if subject.role == "basic":
                ll.set_basic_structure(subject.name, props)
            elif subject.role == "transform":
                ll.set_transform_structure(subject.name, props)
            elif subject.role == "animation":
                skeleton = ll.AnimationStatic()
                for bone in subject.bones:
                    b = ll.Bone()
                    b.name = bone["name"]
                    b.parent_index = bone.get("parent", -1)
                    skeleton.append(b)
                ll.set_animation_structure(subject.name, props, skeleton)
            elif subject.role == "camera":
                ll.set_camera_structure(subject.name, props, self._camera_static(subject.static))
            elif subject.role == "light":
                ll.set_light_structure(subject.name, props, self._light_static(subject.static))
        self._structures_sent = True

    def send_frame(self, index: int, world_time: float) -> int:
        """Send take frame `index` for every subject that has data on it. Returns subjects sent."""
        ll = self.ll
        metadata = self._metadata(index)
        sent = 0
        for subject in self.take.subjects:
            if index >= len(subject.frames) or subject.frames[index] is None:
                continue
            frame = subject.frames[index]
            values = ll.PropertyValues([float(v) for v in frame.get("values", [])])
            if subject.role == "basic":
                ll.update_basic_frame(subject.name, world_time, metadata, values)
            elif subject.role == "transform":
                ll.update_transform_frame(subject.name, world_time, metadata, values,
                                          self._transform(frame.get("transform", {})))
            elif subject.role == "animation":
                pose = ll.Animation()
                for transform in frame["transforms"]:
                    pose.append(self._transform(transform))
                ll.update_animation_frame(subject.name, world_time, metadata, values, pose)
            elif subject.role == "camera":
                ll.update_camera_frame(subject.name, world_time, metadata, values, self._camera(frame))
            elif subject.role == "light":
                ll.update_light_frame(subject.name, world_time, metadata, values, self._light(frame))
            sent += 1
        return sent

    def play(self, *, start: int = 0, end: int | None = None, loop: bool = False, realtime: bool = True,
             max_frames: int | None = None, on_frame: Callable[[int], None] | None = None) -> int:
        """Play frames `[start, end)`; returns the number of frames sent.

        With `realtime`, frames are paced to the take's frame rate against a monotonic clock, so
        a slow frame does not accumulate drift. `loop` repeats until `max_frames` (or forever).
        """
        if not self._structures_sent:
            self.send_structures()
        end = self.take.frame_count if end is None else min(end, self.take.frame_count)
        if not 0 <= start < end:
            return 0
        duration = self.take.frame_rate.frame_duration
        began = self._clock()
        sent = 0
        index = start
        while max_frames is None or sent < max_frames:
            if realtime:
                delay = began + sent * duration - self._clock()
                if delay > 0:
                    self._sleep(delay)
            self.send_frame(index, sent * duration)
            if on_frame:
                on_frame(index)
            sent += 1
            index += 1
            if index >= end:
                if not loop:
                    break
                index = start
        return sent

    def _metadata(self, index: int) -> Any:
        ll = self.ll
        metadata = ll.Metadata()
        tc = self.take.timecode_at(index)
        timecode = ll.Timecode()
        timecode.hours, timecode.minutes, timecode.seconds, timecode.frames = tc.hours, tc.minutes, tc.seconds, tc.frames
        timecode.format = ll.TimecodeFormat(tc.rate.format_id)
        metadata.timecode = timecode
        pairs = {"take": self.take.name, "frame": str(index), **self.take.metadata}
        key_values = []
        for key, value in pairs.items():
            kv = ll.KeyValue()
            kv.key, kv.value = str(key), str(value)
            key_values.append(kv)
        metadata.key_values = key_values
        return metadata

    def _properties(self, subject: Subject) -> Any:
        return self.ll.Properties(list(subject.properties))

    def _transform(self, data: dict[str, Any]) -> Any:
        transform = self.ll.Transform()
        if "r" in data:
            transform.rotation = [float(v) for v in data["r"]]
        if "t" in data:
            transform.translation = [float(v) for v in data["t"]]
        if "s" in data:
            transform.scale = [float(v) for v in data["s"]]
        return transform

    def _camera_static(self, static: dict[str, Any]) -> Any:
        cs = self.ll.CameraStatic()
        for key in ("field_of_view", "aspect_ratio", "focal_length", "projection_mode", "aperture", "focus_distance"):
            setattr(cs, f"is_{key}_supported", int(bool(static.get(key, False))))
        if "film_back" in static:
            cs.film_back_width, cs.film_back_height = (float(v) for v in static["film_back"])
        return cs

    def _camera(self, frame: dict[str, Any]) -> Any:
        camera = self.ll.Camera()
        camera.transform = self._transform(frame.get("transform", {}))
        for key in ("field_of_view", "aspect_ratio", "focal_length", "aperture", "focus_distance"):
            if key in frame:
                setattr(camera, key, float(frame[key]))
        if "is_perspective" in frame:
            camera.is_perspective = int(bool(frame["is_perspective"]))
        return camera

    def _light_static(self, static: dict[str, Any]) -> Any:
        ls = self.ll.LightStatic()
        for key in ("temperature", "intensity", "light_color", "inner_cone_angle", "outer_cone_angle",
                    "attenuation_radius", "source_length", "source_radius", "soft_source_radius"):
            setattr(ls, f"is_{key}_supported", int(bool(static.get(key, False))))
        return ls

    def _light(self, frame: dict[str, Any]) -> Any:
        light = self.ll.Light()
        light.transform = self._transform(frame.get("transform", {}))
        for key in ("temperature", "intensity", "inner_cone_angle", "outer_cone_angle", "attenuation_radius",
                    "source_radius", "soft_source_radius", "source_length"):
            if key in frame:
                setattr(light, key, float(frame[key]))
        if "light_color" in frame:
            light.light_color = [max(0, min(255, int(v))) for v in frame["light_color"]]
        return light
