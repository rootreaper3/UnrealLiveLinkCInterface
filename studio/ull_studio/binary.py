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

__all__ = ["TakeBinary"]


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
        raise NotImplementedError()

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
        raise NotImplementedError()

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
        raise NotImplementedError()
