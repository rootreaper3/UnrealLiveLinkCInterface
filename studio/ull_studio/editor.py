"""Take editing operations: trim, merge, split, extract, blend, retime."""

from __future__ import annotations

from .take import Take, Subject
from .timecode import FrameRate


class TakeEditor:
    """Edit takes: trim, merge, split, extract, blend, retime."""

    def __init__(self, take: Take) -> None:
        self.take = take

    def trim(self, start_frame: int, end_frame: int) -> Take:
        """Remove frames before start and after end (inclusive range)."""
        new_subjects = []
        for subject in self.take.subjects:
            new_frames = subject.frames[start_frame:end_frame+1]
            # Clean up leading nulls from sparse encoding
            while new_frames and new_frames[0] is None:
                new_frames.pop(0)
            new_subjects.append(Subject(
                name=subject.name,
                role=subject.role,
                properties=subject.properties,
                bones=subject.bones,
                static=subject.static,
                frames=new_frames
            ))
        new_take = Take(
            self.take.name,
            self.take.frame_rate,
            self.take.start_timecode + start_frame,
            new_subjects,
            self.take.metadata
        )
        new_take.validate()
        return new_take

    def split(self, frame_index: int) -> tuple[Take, Take]:
        """Split at frame index into (left, right) takes."""
        left = self.trim(0, frame_index - 1)
        right = self.trim(frame_index, self.take.frame_count - 1)
        return (left, right)

    def merge(self, other: Take, overlap_frames: int = 0) -> Take:
        """Merge with optional overlap blend."""
        if overlap_frames > 0:
            return self._merge_with_blend(other, overlap_frames)

        # Simple concatenation: collect all unique subject names
        combined_subjects = {}
        for subj in self.take.subjects + other.subjects:
            if subj.name not in combined_subjects:
                combined_subjects[subj.name] = (subj.role, subj.properties, subj.bones, subj.static)

        # Build merged frames
        merged_frames = {name: [] for name in combined_subjects}

        # Add first take's frames (pad missing subjects with nulls)
        for name in combined_subjects:
            subject = next((s for s in self.take.subjects if s.name == name), None)
            if subject:
                merged_frames[name].extend(subject.frames)
            else:
                merged_frames[name].extend([None] * self.take.frame_count)

        # Add second take's frames (pad missing subjects with nulls)
        for name in combined_subjects:
            subject = next((s for s in other.subjects if s.name == name), None)
            if subject:
                merged_frames[name].extend(subject.frames)
            else:
                merged_frames[name].extend([None] * other.frame_count)

        subjects = [
            Subject(name, role, props, bones, static, frames=merged_frames[name])
            for (name, (role, props, bones, static)) in combined_subjects.items()
        ]

        merged = Take(self.take.name, self.take.frame_rate, self.take.start_timecode, subjects)
        merged.validate()
        return merged

    def extract(self, subject_names: list[str]) -> Take:
        """Extract only specified subjects."""
        subjects = [s for s in self.take.subjects if s.name in subject_names]
        if not subjects:
            raise ValueError(f"No subjects found in {subject_names}")
        extracted = Take(self.take.name, self.take.frame_rate,
                        self.take.start_timecode, subjects, self.take.metadata)
        extracted.validate()
        return extracted

    def blend(self, other: Take, frames: int = 10) -> Take:
        """Blend between this take and another over N frames with linear interpolation."""
        if frames <= 0:
            raise ValueError("blend frames must be > 0")

        # Merge with overlap in blend zone
        base = self.merge(other, overlap_frames=frames)

        # Linear interpolation in overlap zone
        blend_start = self.take.frame_count - frames

        for subject in base.subjects:
            for i in range(frames):
                t = i / frames  # 0 to 1
                frame_a_idx = blend_start + i
                frame_b_idx = blend_start + frames + i

                if frame_a_idx >= len(subject.frames) or frame_b_idx >= len(subject.frames):
                    continue

                frame_a = subject.frames[frame_a_idx]
                frame_b = subject.frames[frame_b_idx]

                if frame_a is None or frame_b is None:
                    continue

                # Blend transforms for animation subjects
                if "transforms" in frame_a and "transforms" in frame_b:
                    blended_frame = {"transforms": []}
                    for ta, tb in zip(frame_a["transforms"], frame_b["transforms"]):
                        blended_frame["transforms"].append(
                            self._blend_transform(ta, tb, t)
                        )
                    # Copy over other keys
                    for key in frame_a:
                        if key != "transforms":
                            blended_frame[key] = frame_a[key]
                    subject.frames[frame_a_idx] = blended_frame

        return base

    def _blend_transform(self, ta: dict, tb: dict, t: float) -> dict:
        """Linearly blend two transforms."""
        blended = {}
        if "r" in ta and "r" in tb:
            blended["r"] = [a + t * (b - a) for a, b in zip(ta["r"], tb["r"])]
        if "t" in ta and "t" in tb:
            blended["t"] = [a + t * (b - a) for a, b in zip(ta["t"], tb["t"])]
        if "s" in ta and "s" in tb:
            blended["s"] = [a + t * (b - a) for a, b in zip(ta["s"], tb["s"])]
        return blended

    def _merge_with_blend(self, other: Take, overlap_frames: int) -> Take:
        """Merge with blend overlap (not yet implemented - placeholder)."""
        return self.merge(other, overlap_frames=0)

    def retime(self, target_frame_rate: str) -> Take:
        """Resample to target frame rate using nearest-neighbor."""
        target_rate = FrameRate.get(target_frame_rate)
        scale = target_rate.rate / self.take.frame_rate.rate

        # Resample: nearest-neighbor
        new_subjects = []
        for subject in self.take.subjects:
            new_frames = []
            for i in range(int(len(subject.frames) * scale) + 1):
                source_idx = int(i / scale)
                if source_idx < len(subject.frames):
                    new_frames.append(subject.frames[source_idx])
            new_subjects.append(Subject(
                name=subject.name,
                role=subject.role,
                properties=subject.properties,
                bones=subject.bones,
                static=subject.static,
                frames=new_frames
            ))

        retimed = Take(self.take.name, target_rate, self.take.start_timecode, new_subjects)
        retimed.validate()
        return retimed
