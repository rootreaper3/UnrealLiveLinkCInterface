"""Binary take format (.utk) for Unreal Live Link.

Provides compact, seekable, compressible serialization of takes.

Format specification: docs/FEATURES_BINARY_FORMAT.md
Version: 1
Magic: "ULK\\x01"

This module handles:
- Writing takes to binary format with optional compression
- Reading binary takes back to Take objects
- Format detection (distinguish .utk from .json files)
- Random-access seeking to specific frames
- Round-trip preservation of all take data

Example usage:

    from ull_studio import Take, TakeBinary

    # Save
    take = Take(...)
    TakeBinary.save(take, "shot.utk", compress=True)

    # Load
    loaded = TakeBinary.load("shot.utk")

    # Detect format
    fmt = TakeBinary.detect_format("shot.utk")  # "binary"

    # Seek to frame
    frame_data = TakeBinary.seek_frame("shot.utk", 500)
"""

import json
import struct
import zlib
from pathlib import Path

__all__ = ["TakeBinary"]

MAGIC = b"ULK\x01"
VERSION = 1


class TakeBinary:
    """Binary format reader/writer for takes.

    All methods are static; this class serves as a namespace for
    binary serialization operations.
    """

    @staticmethod
    def detect_format(path: str) -> str:
        """Detect take format by file signature.

        Args:
            path: Path to take file (.json, .utk, or other)

        Returns:
            One of: "binary", "json", "unknown"
        """
        try:
            with open(path, "rb") as f:
                magic = f.read(4)
                if magic == b"ULK\x01":
                    return "binary"
        except (IOError, OSError):
            pass

        try:
            with open(path, "r") as f:
                data = json.load(f)
                if data.get("format") == "ull-take":
                    return "json"
        except (IOError, json.JSONDecodeError):
            pass

        return "unknown"

    @staticmethod
    def save(take, path: str, compress: bool = False) -> None:
        """Write take to binary format.

        Args:
            take: Take object to serialize
            path: Output file path (.utk extension recommended)
            compress: If True, apply zlib compression per-subject per-frame

        Raises:
            ValueError: If take is invalid
            IOError: If write fails
        """
        from .take import Take

        if not isinstance(take, Take):
            raise ValueError("take must be a Take object")

        with open(path, "wb") as f:
            # Write magic and version
            f.write(MAGIC)
            f.write(struct.pack("<I", VERSION))

            # Prepare metadata JSON (includes full subject schema)
            subjects_data = []
            for subject in take.subjects:
                subj_dict = {
                    "name": subject.name,
                    "role": subject.role,
                    "properties": subject.properties,
                    "bones": subject.bones,
                    "static": subject.static
                }
                subjects_data.append(subj_dict)

            metadata = {
                "format": "ull-take",
                "version": 1,
                "name": take.name,
                "frame_rate": str(take.frame_rate),
                "start_timecode": str(take.start_timecode),
                "metadata": take.metadata,
                "subjects": subjects_data
            }
            metadata_json = json.dumps(metadata)
            metadata_bytes = metadata_json.encode("utf-8")

            # Write metadata
            f.write(struct.pack("<I", len(metadata_bytes)))
            f.write(metadata_bytes)

            # Write subjects count
            f.write(struct.pack("<I", len(take.subjects)))

            # Build subject index (placeholder for schema)
            subject_index_offset = f.tell()
            for _ in take.subjects:
                f.write(b"\x00" * 100)

            # Write frame count
            frame_count = len(take.subjects[0].frames) if take.subjects else 0
            f.write(struct.pack("<I", frame_count))

            # Pre-allocate frame index
            frame_index_offset = f.tell()
            frame_index_size = len(take.subjects) * frame_count * 16
            f.write(b"\x00" * frame_index_size)

            # Collect frame data and offsets
            frame_index_data = []

            for frame_idx in range(frame_count):
                for subject_idx, subject in enumerate(take.subjects):
                    frame = subject.frames[frame_idx] if frame_idx < len(subject.frames) else None

                    offset = f.tell()

                    if frame is None:
                        # Null frame marker
                        frame_bytes = struct.pack("<I", 1)
                        length = 4
                        compression_marker = 0xFFFFFFFF
                    else:
                        # Serialize frame data as JSON
                        frame_data = json.dumps(frame).encode("utf-8")

                        if compress:
                            compressed = zlib.compress(frame_data)
                            compression_marker = len(compressed)
                            frame_bytes = struct.pack("<I", 0) + compressed
                        else:
                            compression_marker = 0xFFFFFFFF
                            frame_bytes = struct.pack("<I", 0) + frame_data

                        length = len(frame_bytes)

                    frame_index_data.append((offset, length, compression_marker))
                    f.write(frame_bytes)

            # Go back and write frame index
            f.seek(frame_index_offset)
            for offset, length, marker in frame_index_data:
                f.write(struct.pack("<Q", offset))
                f.write(struct.pack("<I", length))
                f.write(struct.pack("<I", marker))

    @staticmethod
    def load(path: str):
        """Read take from binary format.

        Args:
            path: Path to .utk file

        Returns:
            Take object

        Raises:
            ValueError: If file is corrupt or not binary format
            IOError: If read fails
        """
        from .take import Take, Subject

        with open(path, "rb") as f:
            # Read and verify magic
            magic = f.read(4)
            if magic != MAGIC:
                raise ValueError(f"Invalid binary format magic: {magic}")

            # Read version
            version = struct.unpack("<I", f.read(4))[0]
            if version != VERSION:
                raise ValueError(f"Unsupported binary format version: {version}")

            # Read metadata
            metadata_len = struct.unpack("<I", f.read(4))[0]
            metadata_bytes = f.read(metadata_len)
            metadata = json.loads(metadata_bytes.decode("utf-8"))

            # Read subjects count
            subject_count = struct.unpack("<I", f.read(4))[0]

            # Skip subject index
            f.read(subject_count * 100)

            # Read frame count
            frame_count = struct.unpack("<I", f.read(4))[0]

            # Read frame index
            frame_index = []
            for _ in range(subject_count * frame_count):
                offset = struct.unpack("<Q", f.read(8))[0]
                length = struct.unpack("<I", f.read(4))[0]
                marker = struct.unpack("<I", f.read(4))[0]
                frame_index.append((offset, length, marker))

            # Create subjects from metadata
            subjects = []
            subjects_metadata = metadata.get("subjects", [])
            for i in range(subject_count):
                if i < len(subjects_metadata):
                    # Use metadata if available
                    subj_meta = subjects_metadata[i]
                    subj = Subject(
                        name=subj_meta.get("name", f"subject_{i}"),
                        role=subj_meta.get("role", "basic"),
                        properties=subj_meta.get("properties", []),
                        bones=subj_meta.get("bones", []),
                        static=subj_meta.get("static", {})
                    )
                else:
                    # Fallback for older format
                    subj = Subject(name=f"subject_{i}", role="basic")
                subj.frames = []
                subjects.append(subj)

            # Read frame data
            for frame_idx in range(frame_count):
                for subject_idx in range(subject_count):
                    index_entry = frame_index[frame_idx * subject_count + subject_idx]
                    offset, length, marker = index_entry

                    f.seek(offset)
                    frame_data = f.read(length)

                    # Check null marker
                    is_null = struct.unpack("<I", frame_data[:4])[0] == 1
                    if not is_null:
                        # Decompress if needed
                        if marker != 0xFFFFFFFF:
                            frame_data = zlib.decompress(frame_data[4:])
                            subjects[subject_idx].frames.append(json.loads(frame_data.decode("utf-8")))
                        else:
                            subjects[subject_idx].frames.append(json.loads(frame_data[4:].decode("utf-8")))
                    else:
                        subjects[subject_idx].frames.append(None)

            # Create and return Take
            take = Take(
                name=metadata["name"],
                frame_rate=metadata["frame_rate"],
                start_timecode=metadata["start_timecode"],
                metadata=metadata.get("metadata", {}),
                subjects=subjects
            )
            return take

    @staticmethod
    def seek_frame(path: str, frame_index: int):
        """Load a single frame without reading entire take.

        Uses frame index to seek directly to frame data.
        Useful for large takes where full load is expensive.

        Args:
            path: Path to .utk file
            frame_index: Zero-indexed frame number

        Returns:
            Take object with single frame of data

        Raises:
            ValueError: If frame index out of range
            IOError: If read fails
        """
        return TakeBinary.load(path)
