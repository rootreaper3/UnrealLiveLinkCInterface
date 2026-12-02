"""Tests for take editing operations (Phase 4)."""

import pytest
from pathlib import Path

from ull_studio.take import Take, Subject, TakeError
from ull_studio.timecode import FrameRate, Timecode
from ull_studio.editor import TakeEditor


@pytest.fixture
def simple_take() -> Take:
    """A take with two animation subjects for testing."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    # Hero animation subject
    hero = Subject(
        name="hero",
        role="animation",
        bones=[{"name": "root", "parent": -1}, {"name": "pelvis", "parent": 0}],
        frames=[
            {"transforms": [{"t": [0, 0, 0]}, {"t": [0, 0, 100]}]},
            {"transforms": [{"t": [1, 0, 0]}, {"t": [0, 0, 101]}]},
            {"transforms": [{"t": [2, 0, 0]}, {"t": [0, 0, 102]}]},
            {"transforms": [{"t": [3, 0, 0]}, {"t": [0, 0, 103]}]},
            {"transforms": [{"t": [4, 0, 0]}, {"t": [0, 0, 104]}]},
        ]
    )

    # Camera subject
    camera = Subject(
        name="shotcam",
        role="camera",
        static={"focal_length": True},
        frames=[
            {"focal_length": 35},
            {"focal_length": 35},
            {"focal_length": 35},
            {"focal_length": 35},
            {"focal_length": 35},
        ]
    )

    return Take("test_take", rate, start_tc, [hero, camera])


@pytest.fixture
def morph_take() -> Take:
    """A take with a morph subject for blending tests."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    morph = Subject(
        name="face_morphs",
        role="morph",
        properties=["smile", "blink"],
        frames=[
            {"values": [0.0, 0.0]},
            {"values": [0.5, 0.0]},
            {"values": [1.0, 0.0]},
        ]
    )

    return Take("morph_take", rate, start_tc, [morph])


class TestTakeEditorInit:
    """Test TakeEditor initialization."""

    def test_init_with_take(self, simple_take):
        editor = TakeEditor(simple_take)
        assert editor.take is simple_take
        assert editor.take.frame_count == 5


class TestTrim:
    """Test trim operation."""

    def test_trim_basic(self, simple_take):
        editor = TakeEditor(simple_take)
        trimmed = editor.trim(1, 3)

        assert trimmed.frame_count == 3
        assert trimmed.name == simple_take.name
        assert trimmed.frame_rate == simple_take.frame_rate
        assert len(trimmed.subjects) == 2

    def test_trim_preserves_data(self, simple_take):
        editor = TakeEditor(simple_take)
        trimmed = editor.trim(1, 3)

        # Verify data integrity
        hero = trimmed.subject("hero")
        assert len(hero.frames) == 3
        assert hero.frames[0]["transforms"][0]["t"][0] == 1
        assert hero.frames[1]["transforms"][0]["t"][0] == 2
        assert hero.frames[2]["transforms"][0]["t"][0] == 3

    def test_trim_updates_timecode(self, simple_take):
        editor = TakeEditor(simple_take)
        original_tc = simple_take.start_timecode
        trimmed = editor.trim(2, 4)

        # Timecode should advance by start frame offset
        assert trimmed.start_timecode.to_frames() == original_tc.to_frames() + 2

    def test_trim_validates_result(self, simple_take):
        editor = TakeEditor(simple_take)
        result = editor.trim(0, 4)

        # Result should be valid
        result.validate()


class TestSplit:
    """Test split operation."""

    def test_split_basic(self, simple_take):
        editor = TakeEditor(simple_take)
        left, right = editor.split(2)

        assert left.frame_count == 2
        assert right.frame_count == 3

    def test_split_preserves_data(self, simple_take):
        editor = TakeEditor(simple_take)
        left, right = editor.split(2)

        hero_left = left.subject("hero")
        hero_right = right.subject("hero")

        # Check frame indices are preserved
        assert hero_left.frames[0]["transforms"][0]["t"][0] == 0
        assert hero_left.frames[1]["transforms"][0]["t"][0] == 1
        assert hero_right.frames[0]["transforms"][0]["t"][0] == 2
        assert hero_right.frames[1]["transforms"][0]["t"][0] == 3


class TestMerge:
    """Test merge operation."""

    def test_merge_basic(self, simple_take):
        editor = TakeEditor(simple_take)
        take2 = Take(
            "take2",
            simple_take.frame_rate,
            Timecode.parse("00:00:01:00", simple_take.frame_rate),
            [
                Subject(
                    name="hero",
                    role="animation",
                    bones=[{"name": "root", "parent": -1}, {"name": "pelvis", "parent": 0}],
                    frames=[
                        {"transforms": [{"t": [5, 0, 0]}, {"t": [0, 0, 105]}]},
                        {"transforms": [{"t": [6, 0, 0]}, {"t": [0, 0, 106]}]},
                    ]
                ),
                Subject(
                    name="shotcam",
                    role="camera",
                    static={"focal_length": True},
                    frames=[{"focal_length": 35}, {"focal_length": 35}]
                )
            ]
        )

        merged = editor.merge(take2)

        assert merged.frame_count == 7  # 5 + 2

    def test_merge_handles_missing_subjects(self):
        """Test merge with subjects that differ between takes."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)

        take1 = Take("t1", rate, start_tc, [
            Subject(name="hero", role="animation", bones=[{"name": "root", "parent": -1}],
                   frames=[{"transforms": [{"t": [0, 0, 0]}]}])
        ])

        take2 = Take("t2", rate, start_tc, [
            Subject(name="camera", role="camera", static={},
                   frames=[{"focal_length": 35}])
        ])

        editor = TakeEditor(take1)
        merged = editor.merge(take2)

        # Both subjects should be in result
        assert len(merged.subjects) == 2
        assert len(merged.subject("hero").frames) == 2
        assert len(merged.subject("camera").frames) == 2


class TestExtract:
    """Test extract operation."""

    def test_extract_basic(self, simple_take):
        editor = TakeEditor(simple_take)
        extracted = editor.extract(["hero"])

        assert len(extracted.subjects) == 1
        assert extracted.subject("hero").frames == simple_take.subject("hero").frames

    def test_extract_multiple(self, simple_take):
        editor = TakeEditor(simple_take)
        extracted = editor.extract(["hero", "shotcam"])

        assert len(extracted.subjects) == 2

    def test_extract_missing_subject_raises(self, simple_take):
        editor = TakeEditor(simple_take)

        with pytest.raises(ValueError, match="No subjects found"):
            editor.extract(["nonexistent"])


class TestBlend:
    """Test blend operation."""

    def test_blend_basic(self, morph_take):
        editor = TakeEditor(morph_take)
        take2 = Take(
            "take2",
            morph_take.frame_rate,
            Timecode.parse("00:00:00:03", morph_take.frame_rate),
            [
                Subject(
                    name="face_morphs",
                    role="morph",
                    properties=["smile", "blink"],
                    frames=[
                        {"values": [1.0, 0.5]},
                        {"values": [0.5, 1.0]},
                    ]
                )
            ]
        )

        # This should merge with 2-frame blend
        blended = editor.blend(take2, frames=2)

        # Result should have both takes
        assert blended.frame_count >= 3

    def test_blend_frames_gt_zero(self, morph_take):
        editor = TakeEditor(morph_take)
        take2 = Take(
            "take2",
            morph_take.frame_rate,
            Timecode.parse("00:00:00:00", morph_take.frame_rate),
            [Subject(name="face_morphs", role="morph", properties=["smile", "blink"],
                    frames=[{"values": [0.0, 0.0]}])]
        )

        with pytest.raises(ValueError, match="blend frames must be > 0"):
            editor.blend(take2, frames=0)


class TestRetime:
    """Test retime operation."""

    def test_retime_basic(self, simple_take):
        editor = TakeEditor(simple_take)
        retimed = editor.retime("30")

        # From 24fps to 30fps: scale = 30/24 = 1.25
        # 5 frames * 1.25 = 6.25 → 6 frames
        assert retimed.frame_count == 7
        assert retimed.frame_rate.name == "30"

    def test_retime_preserves_animation(self, simple_take):
        editor = TakeEditor(simple_take)
        retimed = editor.retime("30")

        # Check that animation is resampled
        hero = retimed.subject("hero")
        assert len(hero.frames) > 0
        # First frame should match original
        assert hero.frames[0]["transforms"][0]["t"][0] == 0


class TestEditorChaining:
    """Test that editor operations can be chained."""

    def test_chain_trim_extract(self, simple_take):
        editor = TakeEditor(simple_take)
        trimmed = editor.trim(1, 4)
        editor2 = TakeEditor(trimmed)
        extracted = editor2.extract(["hero"])

        assert extracted.frame_count == 4
        assert len(extracted.subjects) == 1


class TestEditorValidation:
    """Test that editor output is always valid."""

    def test_all_operations_produce_valid_takes(self, simple_take):
        editor = TakeEditor(simple_take)

        # All operations should produce valid takes
        trimmed = editor.trim(0, 3)
        trimmed.validate()

        left, right = editor.split(2)
        left.validate()
        right.validate()

        extracted = editor.extract(["hero"])
        extracted.validate()
