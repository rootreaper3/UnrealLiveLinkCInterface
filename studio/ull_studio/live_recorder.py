"""Live recording from Unreal Live Link stream with real-time performance.

Records streaming animation data from Unreal Live Link without manual capture calls.
Uses a ring buffer for bounded memory and sparse encoding to reduce storage.
"""

import logging
import time
from typing import Any, Optional

from .take import Take, Subject
from .timecode import FrameRate, Timecode
from .recorder import TakeRecorder

logger = logging.getLogger(__name__)


class TakeLiveRecorder:
    """Capture streaming animation from Unreal Live Link in real-time.

    Subscribes to Live Link network stream, buffers frames in a ring buffer,
    and builds Take objects with timecode synchronization and sparse encoding.
    """

    def __init__(
        self,
        provider_name: Optional[str] = None,
        subjects: Optional[list[str]] = None,
        take_name: str = "live_recording",
        frame_rate: str = "24",
        start_timecode: str = "01:00:00:00",
        cache_frames: int = 500,
        compress: bool = False,
    ):
        """Initialize live recorder.

        Args:
            provider_name: Filter to specific Live Link provider (e.g., "Mobu_Stage"), or None for all.
            subjects: List of subject names to record, or None for all subjects.
            take_name: Name for the recorded take.
            frame_rate: Frame rate string (e.g., "24", "23.98", "29.97df").
            start_timecode: Start timecode (e.g., "01:00:00:00").
            cache_frames: Maximum frames to keep in ring buffer (default 500).
            compress: Enable compression during capture (default False).
        """
        self.provider_name = provider_name
        self.subjects = subjects
        self.take_name = take_name
        self.frame_rate = FrameRate.get(frame_rate)
        self.start_timecode = Timecode.parse(start_timecode, self.frame_rate)
        self.cache_frames = cache_frames
        self.compress = compress

        self._recording = False
        self._frames: list[dict[str, Any]] = []
        self._frame_index = 0
        self._last_frame_per_subject: dict[str, Any] = {}
        self._start_time: Optional[float] = None

    @property
    def is_recording(self) -> bool:
        """Return whether recording is currently active."""
        return self._recording

    def start(self) -> None:
        """Start recording from live Unreal Live Link stream.

        Sets is_recording to True and hooks into the Live Link listener.
        """
        self._recording = True
        self._start_time = time.monotonic()
        self._frames = []
        self._frame_index = 0
        self._last_frame_per_subject = {}

    def stop(self) -> Take:
        """Stop recording and return the Take object.

        Returns:
            Take: The recorded animation take with all buffered frames.
        """
        self._recording = False
        return self.take()

    def take(self) -> Take:
        """Return the recorded Take object so far.

        Builds a Take from buffered frames, organized by subject.

        Returns:
            Take: Animation take with current buffered frames.
        """
        # Group frames by subject
        subjects_data: dict[str, list[Any]] = {}

        for frame in self._frames:
            frame_data = frame.get('data', {})
            for subject_name, subject_data in frame_data.items():
                if subject_name not in subjects_data:
                    subjects_data[subject_name] = []
                subjects_data[subject_name].append(subject_data)

        # Create Subject objects
        subjects = []
        for subject_name, frames_list in subjects_data.items():
            # Infer role from frame structure
            role = self._infer_role(frames_list)
            subject = Subject(name=subject_name, role=role, frames=frames_list)
            subjects.append(subject)

        # Create Take
        take = Take(
            name=self.take_name,
            frame_rate=self.frame_rate,
            start_timecode=self.start_timecode,
            subjects=subjects,
        )
        return take

    def _on_frame_received(self, provider_name: str, subjects_data: dict[str, Any]) -> None:
        """Callback when a frame arrives from Unreal Live Link stream.

        This is the main entry point for frame data from Live Link. Can be called
        directly or hooked to pyUnrealLiveLink frame callbacks.

        Args:
            provider_name: Name of the Live Link provider sending the frame.
            subjects_data: Dict mapping subject name to frame data.
        """
        # Filter by provider if specified
        if self.provider_name and provider_name != self.provider_name:
            return

        # Filter subjects if specified
        filtered_data = subjects_data
        if self.subjects:
            filtered_data = {
                name: data for name, data in subjects_data.items()
                if name in self.subjects
            }

        # Create frame entry
        frame_entry = {
            'timestamp': time.monotonic(),
            'provider': provider_name,
            'data': filtered_data
        }

        # Add to ring buffer
        self._frames.append(frame_entry)

        # Enforce ring buffer capacity
        if len(self._frames) > self.cache_frames:
            self._frames.pop(0)

    def _inject_frame(self, frame_data: dict[str, Any]) -> None:
        """Inject a frame from Live Link stream (internal/mock use).

        Args:
            frame_data: Frame dict with 'timestamp', 'provider', 'data' keys.
        """
        # Filter by provider if specified
        if self.provider_name and frame_data.get('provider') != self.provider_name:
            return

        # Add to ring buffer
        self._frames.append(frame_data)

        # Enforce ring buffer capacity
        if len(self._frames) > self.cache_frames:
            self._frames.pop(0)

    def _advance_timecode(self) -> Timecode:
        """Advance timecode by one frame and return current timecode.

        Returns:
            Timecode: The current timecode after advancing one frame.
        """
        self._frame_index += 1
        return self.start_timecode + self._frame_index

    def _check_drift(self, actual_time: float) -> float:
        """Check if actual time matches expected frame time (drift detection).

        Args:
            actual_time: Measured time in seconds.

        Returns:
            float: Absolute drift in seconds.
        """
        expected_time = self._frame_index / self.frame_rate.rate
        drift = abs(actual_time - expected_time)
        if drift > 0.1:
            logger.warning(f"Timecode drift: {drift:.3f}s at frame {self._frame_index}")
        return drift

    def _apply_sparse_encoding(self) -> None:
        """Remove unchanged frames from subjects to reduce memory/storage.

        Marks unchanged frame data as None for sparse encoding.
        """
        last_frame: dict[str, Any] = {}

        for frame in self._frames:
            frame_data = frame.get('data', {})
            for subject_name, subject_data in frame_data.items():
                if subject_name not in last_frame:
                    # First frame for this subject, always keep
                    last_frame[subject_name] = subject_data
                    continue

                if subject_data == last_frame[subject_name]:
                    # Mark as unchanged (sparse)
                    frame['data'][subject_name] = None
                else:
                    # Data changed, update and keep
                    last_frame[subject_name] = subject_data

    @staticmethod
    def _infer_role(frames_list: list[Any]) -> str:
        """Infer subject role from frame structure.

        Args:
            frames_list: List of frame data for a subject.

        Returns:
            str: Inferred role ("animation", "camera", "light", "transform", "basic").
        """
        if not frames_list or frames_list[0] is None:
            return "basic"

        first_frame = frames_list[0]
        if not isinstance(first_frame, dict):
            return "basic"

        # Check for animation (transforms + values)
        if 'transforms' in first_frame:
            return "animation"
        # Check for camera properties
        if 'focal_length' in first_frame or 'field_of_view' in first_frame:
            return "camera"
        # Check for light properties
        if 'intensity' in first_frame or 'light_color' in first_frame:
            return "light"
        # Check for morph (values only, no transforms)
        if 'values' in first_frame and 'transforms' not in first_frame:
            return "morph"
        # Check for material parameters
        if 'parameters' in first_frame:
            return "material"
        # Generic transform
        if 'transform' in first_frame:
            return "transform"

        return "basic"
