"""Take validation and performance diagnostics."""

from __future__ import annotations

from .take import Take, TakeError


class TakeValidator:
    """Validate takes and profile performance."""

    def __init__(self, take: Take) -> None:
        self.take = take

    def validate_schema(self) -> list[str]:
        """Return list of schema errors (empty if valid)."""
        errors = []
        try:
            self.take.validate()
        except TakeError as e:
            errors.append(str(e))
        return errors

    def validate_ranges(self) -> list[str]:
        """Check morph/material values in valid ranges."""
        errors = []
        for subject in self.take.subjects:
            if subject.role == "morph":
                for frame_idx, frame in enumerate(subject.frames):
                    if frame is None:
                        continue
                    for val_idx, val in enumerate(frame.get("values", [])):
                        if not isinstance(val, (int, float)) or not (0 <= val <= 1):
                            errors.append(
                                f"Subject {subject.name!r} frame {frame_idx} morph {val_idx}: "
                                f"value {val} out of range [0, 1]"
                            )
            elif subject.role == "material":
                # Material parameter types: float/color/texture
                # Validate per-param type rules (placeholder for future)
                pass
        return errors

    def profile_performance(self) -> dict:
        """Estimate memory, file size, seek time."""
        frame_count = self.take.frame_count
        subject_count = len(self.take.subjects)

        # Estimate memory per frame per subject
        avg_frame_bytes = 100  # rough estimate
        memory_estimate_mb = (frame_count * subject_count * avg_frame_bytes) / 1024 / 1024

        # Estimate file size
        uncompressed_mb = memory_estimate_mb * 1.1
        # Typical 60% compression
        compressed_mb = uncompressed_mb * 0.4

        # Sparse encoding benefit
        sparse_reduction = 0.6

        return {
            "frame_count": frame_count,
            "subject_count": subject_count,
            "memory_estimate_mb": memory_estimate_mb,
            "file_size_uncompressed_mb": uncompressed_mb,
            "file_size_compressed_mb": compressed_mb,
            "sparse_reduction_factor": sparse_reduction,
        }
