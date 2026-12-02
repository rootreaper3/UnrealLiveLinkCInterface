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


class TestBinaryWriteRead:
    """Tests for binary format read/write round-trips."""
    
    def test_binary_write_read_roundtrip(self):
        """Verify binary write and read preserve take data."""
        take = Take(
            name="test_roundtrip",
            frame_rate="24",
            start_timecode="01:00:00:00",
            metadata={"scene": "010"},
            subjects=[
                Subject(
                    name="hero",
                    role="animation",
                    bones=[{"name": "root", "parent": -1}],
                    frames=[
                        {"transforms": [{"r": [0, 0, 0, 1], "t": [0, 0, 0]}]},
                        {"transforms": [{"r": [0, 0, 0, 1], "t": [10, 0, 0]}]},
                    ]
                )
            ]
        )
        
        with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
            utk_path = f.name
        
        try:
            TakeBinary.save(take, utk_path, compress=False)
            assert Path(utk_path).exists()
            
            loaded = TakeBinary.load(utk_path)
            assert loaded.name == "test_roundtrip"
            assert loaded.frame_rate == "24"
            assert len(loaded.subjects) == 1
        finally:
            Path(utk_path).unlink()
    
    def test_binary_compression(self):
        """Verify binary compression reduces file size."""
        take = Take(
            name="compress_test",
            frame_rate="24",
            start_timecode="01:00:00:00",
            metadata={},
            subjects=[
                Subject(
                    name="hero",
                    role="animation",
                    bones=[{"name": "root", "parent": -1}],
                    frames=[{"transforms": [{"r": [0, 0, 0, 1], "t": [i, 0, 0]}]} for i in range(50)]
                )
            ]
        )
        
        with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
            uncompressed_path = f.name
        with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
            compressed_path = f.name
        
        try:
            TakeBinary.save(take, uncompressed_path, compress=False)
            TakeBinary.save(take, compressed_path, compress=True)
            
            size_uncompressed = Path(uncompressed_path).stat().st_size
            size_compressed = Path(compressed_path).stat().st_size
            
            assert size_compressed < size_uncompressed
        finally:
            Path(uncompressed_path).unlink()
            Path(compressed_path).unlink()

    def test_binary_serialization_with_morphs(self):
        """Verify binary format serializes morph subjects with compression."""
        take = Take(
            name="morph_test",
            frame_rate="24",
            start_timecode="01:00:00:00",
            subjects=[
                Subject(
                    name="face",
                    role="morph",
                    properties=["jawOpen", "eyeBlink"],
                    frames=[
                        {"values": [0.5, 0.0]},
                        {"values": [0.3, 1.0]},
                    ]
                )
            ]
        )

        with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
            utk_path = f.name

        try:
            TakeBinary.save(take, utk_path, compress=True)
            loaded = TakeBinary.load(utk_path)

            assert loaded.subjects[0].name == "face"
            assert loaded.subjects[0].role == "morph"
            assert loaded.subjects[0].frames[0]["values"] == [0.5, 0.0]
            assert loaded.subjects[0].frames[1]["values"] == [0.3, 1.0]
        finally:
            Path(utk_path).unlink()

    def test_binary_serialization_with_materials(self):
        """Verify binary format serializes material subjects."""
        take = Take(
            name="material_test",
            frame_rate="24",
            start_timecode="01:00:00:00",
            subjects=[
                Subject(
                    name="armor",
                    role="material",
                    properties=["BaseColor", "Metallic"],
                    frames=[
                        {"values": [[255, 200, 180, 255], 0.8]},
                        {"values": [[250, 210, 190, 255], 0.9]},
                    ]
                )
            ]
        )

        with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
            utk_path = f.name

        try:
            TakeBinary.save(take, utk_path, compress=True)
            loaded = TakeBinary.load(utk_path)

            assert loaded.subjects[0].role == "material"
            assert loaded.subjects[0].frames[0]["values"] == [[255, 200, 180, 255], 0.8]
        finally:
            Path(utk_path).unlink()
