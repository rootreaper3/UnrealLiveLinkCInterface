"""Tests for binary take format."""

import json
import pytest
from pathlib import Path
import tempfile
import struct

from ull_studio import Take, Subject, TakeBinary


class TestBinaryFormatDetection:
    """Tests for format detection."""

    def test_detect_format_binary(self):
        """Verify format detection for binary files."""
        with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
            # Write magic bytes
            f.write(b"ULK\x01")
            utk_path = f.name

        try:
            assert TakeBinary.detect_format(utk_path) == "binary"
        finally:
            Path(utk_path).unlink()

    def test_detect_format_json(self):
        """Verify format detection for JSON files."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"format": "ull-take"}, f)
            json_path = f.name

        try:
            assert TakeBinary.detect_format(json_path) == "json"
        finally:
            Path(json_path).unlink()

    def test_detect_format_unknown(self):
        """Verify format detection for unknown files."""
        with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
            f.write(b"INVALID")
            unknown_path = f.name

        try:
            assert TakeBinary.detect_format(unknown_path) == "unknown"
        finally:
            Path(unknown_path).unlink()
