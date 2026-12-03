"""Tests for take validation and performance diagnostics (Phase 4 Task 5)."""

import pytest

from ull_studio.take import Take, Subject, TakeError
from ull_studio.timecode import FrameRate, Timecode
from ull_studio.validator import TakeValidator


@pytest.fixture
def valid_take() -> Take:
    """A valid take for testing."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    return Take("test", rate, start_tc, [
        Subject(
            name="hero",
            role="animation",
            bones=[{"name": "root", "parent": -1}],
            frames=[{"transforms": [{"t": [0, 0, 0]}]} for _ in range(100)]
        )
    ])


@pytest.fixture
def invalid_take_duplicate_names() -> Take:
    """Take with duplicate subject names."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    return Take("test", rate, start_tc, [
        Subject(name="hero", role="animation", bones=[{"name": "root", "parent": -1}],
               frames=[{"transforms": [{"t": [0, 0, 0]}]}]),
        Subject(name="hero", role="animation", bones=[{"name": "root", "parent": -1}],
               frames=[{"transforms": [{"t": [1, 0, 0]}]}]),
    ])


@pytest.fixture
def morph_take_valid() -> Take:
    """Valid morph subject take."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    return Take("test", rate, start_tc, [
        Subject(
            name="morphs",
            role="morph",
            properties=["smile", "blink"],
            frames=[
                {"values": [0.0, 0.0]},
                {"values": [0.5, 0.5]},
                {"values": [1.0, 1.0]},
            ]
        )
    ])


@pytest.fixture
def morph_take_invalid() -> Take:
    """Morph subject with out-of-range values."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    return Take("test", rate, start_tc, [
        Subject(
            name="morphs",
            role="morph",
            properties=["smile", "blink"],
            frames=[
                {"values": [0.0, 0.0]},
                {"values": [1.5, 0.5]},  # Out of range!
                {"values": [1.0, 1.0]},
            ]
        )
    ])


class TestTakeValidatorInit:
    """Test validator initialization."""

    def test_init_with_take(self, valid_take):
        validator = TakeValidator(valid_take)
        assert validator.take is valid_take


class TestValidateSchema:
    """Test schema validation."""

    def test_valid_take_no_errors(self, valid_take):
        validator = TakeValidator(valid_take)
        errors = validator.validate_schema()
        assert errors == []

    def test_invalid_take_duplicate_names(self, invalid_take_duplicate_names):
        validator = TakeValidator(invalid_take_duplicate_names)
        errors = validator.validate_schema()
        assert len(errors) > 0
        assert any("duplicate" in str(e).lower() for e in errors)


class TestValidateRanges:
    """Test range validation."""

    def test_morph_valid_ranges(self, morph_take_valid):
        validator = TakeValidator(morph_take_valid)
        errors = validator.validate_ranges()
        assert errors == []

    def test_morph_invalid_ranges(self, morph_take_invalid):
        validator = TakeValidator(morph_take_invalid)
        errors = validator.validate_ranges()
        assert len(errors) > 0
        assert any("out of range" in str(e).lower() for e in errors)


class TestProfilePerformance:
    """Test performance profiling."""

    def test_profile_basic(self, valid_take):
        validator = TakeValidator(valid_take)
        perf = validator.profile_performance()

        assert isinstance(perf, dict)
        assert "frame_count" in perf
        assert "subject_count" in perf
        assert "memory_estimate_mb" in perf
        assert "file_size_uncompressed_mb" in perf
        assert "file_size_compressed_mb" in perf
        assert "sparse_reduction_factor" in perf

    def test_profile_values_reasonable(self, valid_take):
        validator = TakeValidator(valid_take)
        perf = validator.profile_performance()

        # Verify counts
        assert perf["frame_count"] == 100
        assert perf["subject_count"] == 1

        # Verify file sizes are positive and ordered
        assert perf["memory_estimate_mb"] > 0
        assert perf["file_size_uncompressed_mb"] > 0
        assert perf["file_size_compressed_mb"] > 0
        assert perf["file_size_compressed_mb"] < perf["file_size_uncompressed_mb"]

    def test_profile_scales_with_frames(self):
        """Test that profile scales appropriately with frame count."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)

        # Small take
        small_take = Take("small", rate, start_tc, [
            Subject(name="subj", role="animation", bones=[{"name": "root", "parent": -1}],
                   frames=[{"transforms": [{"t": [0, 0, 0]}]} for _ in range(10)])
        ])

        # Large take
        large_take = Take("large", rate, start_tc, [
            Subject(name="subj", role="animation", bones=[{"name": "root", "parent": -1}],
                   frames=[{"transforms": [{"t": [0, 0, 0]}]} for _ in range(1000)])
        ])

        small_perf = TakeValidator(small_take).profile_performance()
        large_perf = TakeValidator(large_take).profile_performance()

        # Larger take should have larger memory estimate (roughly 100x)
        ratio = large_perf["memory_estimate_mb"] / small_perf["memory_estimate_mb"]
        assert 50 < ratio < 150  # Allow some variance


class TestValidationIntegration:
    """Integration tests for validation."""

    def test_validate_all_checks(self, valid_take):
        """Test running all validation checks together."""
        validator = TakeValidator(valid_take)

        schema_errors = validator.validate_schema()
        range_errors = validator.validate_ranges()
        perf = validator.profile_performance()

        # Valid take should pass all checks
        assert schema_errors == []
        assert range_errors == []
        assert perf["frame_count"] > 0

    def test_validate_after_edit(self):
        """Test validation after editing a take."""
        from ull_studio.editor import TakeEditor

        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)

        take = Take("test", rate, start_tc, [
            Subject(name="hero", role="animation", bones=[{"name": "root", "parent": -1}],
                   frames=[{"transforms": [{"t": [i, 0, 0]}]} for i in range(50)])
        ])

        editor = TakeEditor(take)
        trimmed = editor.trim(10, 40)

        validator = TakeValidator(trimmed)
        errors = validator.validate_schema()

        # Edited take should still be valid
        assert errors == []
        assert validator.profile_performance()["frame_count"] == 31


class TestPerformanceEstimates:
    """Test performance estimate accuracy."""

    def test_sparse_reduction_factor(self, valid_take):
        """Test sparse reduction factor is in reasonable range."""
        validator = TakeValidator(valid_take)
        perf = validator.profile_performance()

        # Sparse reduction should be between 0 and 1
        assert 0 < perf["sparse_reduction_factor"] < 1

    def test_compression_estimate(self, valid_take):
        """Test compression estimate is reasonable."""
        validator = TakeValidator(valid_take)
        perf = validator.profile_performance()

        # Compression should achieve typical 60% reduction
        compressed = perf["file_size_compressed_mb"]
        uncompressed = perf["file_size_uncompressed_mb"]

        compression_ratio = compressed / uncompressed
        assert 0.3 < compression_ratio < 0.5
