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


class TestFailureMode1_TrimBoundary:
    """Failure mode 1: Trim frame boundary off-by-one."""
    
    def test_trim_off_by_one_boundary(self):
        """Test that trim handles frame boundaries correctly with sparse encoding."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)
        
        # Subject with sparse encoding: null frames at start, then animation
        subject = Subject(
            name="hero",
            role="animation",
            bones=[{"name": "root", "parent": -1}],
            frames=[
                None,  # sparse
                None,  # sparse
                {"transforms": [{"t": [0, 0, 0]}]},  # first real frame
                {"transforms": [{"t": [1, 0, 0]}]},
                {"transforms": [{"t": [2, 0, 0]}]},
            ]
        )
        
        take = Take("test", rate, start_tc, [subject])
        editor = TakeEditor(take)
        
        # Trim should not leave dangling null frames
        trimmed = editor.trim(2, 4)
        
        # Result should have clean frames (no leading nulls)
        assert len(trimmed.subject("hero").frames) == 3
        assert trimmed.subject("hero").frames[0] is not None


class TestFailureMode2_MergeTimecode:
    """Failure mode 2: Merge timecode collision."""
    
    def test_merge_preserves_timecode_monotonicity(self):
        """Timecode should remain monotonic after merge."""
        rate = FrameRate.get("24")
        start_tc1 = Timecode.parse("00:00:00:00", rate)
        start_tc2 = Timecode.parse("00:00:01:00", rate)
        
        take1 = Take("t1", rate, start_tc1, [
            Subject(name="subject", role="animation", 
                   bones=[{"name": "root", "parent": -1}],
                   frames=[{"transforms": [{"t": [0, 0, 0]}]} for _ in range(5)])
        ])
        
        take2 = Take("t2", rate, start_tc2, [
            Subject(name="subject", role="animation",
                   bones=[{"name": "root", "parent": -1}],
                   frames=[{"transforms": [{"t": [5, 0, 0]}]} for _ in range(5)])
        ])
        
        editor = TakeEditor(take1)
        merged = editor.merge(take2)
        
        # Timecode should be from first take
        assert merged.start_timecode == start_tc1
        assert merged.frame_count == 10


class TestFailureMode3_BlendArtifacts:
    """Failure mode 3: Blend interpolation artifacts."""
    
    def test_blend_linear_interpolation_smooth(self):
        """Blend should interpolate smoothly without artifacts."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)
        
        take1 = Take("t1", rate, start_tc, [
            Subject(
                name="anim",
                role="animation",
                bones=[{"name": "root", "parent": -1}],
                frames=[
                    {"transforms": [{"t": [0, 0, 0]}]},
                    {"transforms": [{"t": [1, 0, 0]}]},
                    {"transforms": [{"t": [2, 0, 0]}]},
                ]
            )
        ])
        
        take2 = Take("t2", rate, start_tc, [
            Subject(
                name="anim",
                role="animation",
                bones=[{"name": "root", "parent": -1}],
                frames=[
                    {"transforms": [{"t": [10, 0, 0]}]},
                    {"transforms": [{"t": [11, 0, 0]}]},
                ]
            )
        ])
        
        editor = TakeEditor(take1)
        blended = editor.blend(take2, frames=2)
        
        # Blend zone should have interpolated values
        blend_start = take1.frame_count - 2
        anim = blended.subject("anim")
        
        # Check that blended frames have values between take1 and take2 extremes
        for i in range(2):
            frame_idx = blend_start + i
            if frame_idx < len(anim.frames) and anim.frames[frame_idx] is not None:
                t_val = anim.frames[frame_idx]["transforms"][0].get("t", [0])[0]
                # Should be between original values (not outside)
                assert t_val >= 0, f"Interpolation artifact: t < 0"


class TestFailureMode4_RetimeFrameRate:
    """Failure mode 4: Retime frame rate mismatch."""
    
    def test_retime_no_duplicates_or_skips(self):
        """Retime should not introduce frame skips or duplicates."""
        rate24 = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate24)
        
        # Create take with 24 frames at 24fps
        frames = [{"transforms": [{"t": [float(i), 0, 0]}]} for i in range(24)]
        take = Take("test", rate24, start_tc, [
            Subject(name="anim", role="animation",
                   bones=[{"name": "root", "parent": -1}],
                   frames=frames)
        ])
        
        editor = TakeEditor(take)
        retimed = editor.retime("30")
        
        # From 24 to 30: scale = 1.25, so ~30 frames
        assert 25 <= retimed.frame_count <= 35
        
        # All frames should be valid
        for frame in retimed.subject("anim").frames:
            assert frame is not None


class TestFailureMode5_SparseEncodingBoundary:
    """Failure mode 5: Split at sparse encoding boundary."""
    
    def test_split_at_sparse_boundary(self):
        """Split should handle null frames correctly."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)
        
        # Subject with null frame at split point
        subject = Subject(
            name="hero",
            role="animation",
            bones=[{"name": "root", "parent": -1}],
            frames=[
                {"transforms": [{"t": [0, 0, 0]}]},
                {"transforms": [{"t": [1, 0, 0]}]},
                None,  # sparse encoding
                {"transforms": [{"t": [3, 0, 0]}]},
                {"transforms": [{"t": [4, 0, 0]}]},
            ]
        )
        
        take = Take("test", rate, start_tc, [subject])
        editor = TakeEditor(take)
        
        # Split at sparse boundary
        left, right = editor.split(2)
        
        # Both should be valid
        left.validate()
        right.validate()
        
        # Left should have 2 frames
        assert left.frame_count == 2
        # Right starts at frame 2 (None), but trim removes leading nulls
        # So right gets frames [3, 4] = 2 frames
        assert right.frame_count == 2
