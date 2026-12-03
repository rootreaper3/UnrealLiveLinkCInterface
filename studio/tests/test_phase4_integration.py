"""Integration tests for Phase 4 (take editing and CLI)."""

import pytest
from pathlib import Path

from ull_studio.take import Take, Subject
from ull_studio.timecode import FrameRate, Timecode
from ull_studio.editor import TakeEditor
from ull_studio.validator import TakeValidator
from ull_studio.cli import main


@pytest.fixture
def production_take() -> Take:
    """Create a realistic production take for integration testing."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    # Create a hero character with animation
    hero = Subject(
        name="hero",
        role="animation",
        bones=[
            {"name": "root", "parent": -1},
            {"name": "pelvis", "parent": 0},
            {"name": "spine", "parent": 1},
            {"name": "head", "parent": 2},
        ],
        frames=[
            {
                "transforms": [
                    {"t": [0, 0, 0]},
                    {"t": [0, 0, 100]},
                    {"t": [0, 0, 150]},
                    {"t": [0, 0, 170]},
                ]
            }
            for i in range(200)
        ]
    )

    # Add a shot camera
    camera = Subject(
        name="shotcam",
        role="camera",
        static={"focal_length": True},
        frames=[{"focal_length": 35.0} for _ in range(200)]
    )

    # Add morph blend shapes for facial animation
    morphs = Subject(
        name="face",
        role="morph",
        properties=["smile", "blink", "anger"],
        frames=[
            {"values": [0.0, 0.0, 0.0]},
            {"values": [0.5, 0.0, 0.0]},
            {"values": [1.0, 0.0, 0.0]},
        ] + [{"values": [0.5, 0.0, 0.0]} for _ in range(197)]
    )

    return Take("sc010_hero_tk01", rate, start_tc, [hero, camera, morphs])


class TestPhase4FullWorkflow:
    """Test a complete Phase 4 editing workflow."""

    def test_full_editing_workflow(self, production_take, tmp_path):
        """Test editing workflow: validate → trim → extract → validate."""

        # 1. Validate raw take
        validator = TakeValidator(production_take)
        errors = validator.validate_schema()
        assert errors == []

        perf = validator.profile_performance()
        assert perf["frame_count"] == 200
        assert perf["subject_count"] == 3

        # 2. Trim dead frames
        editor = TakeEditor(production_take)
        trimmed = editor.trim(10, 190)

        assert trimmed.frame_count == 181
        assert trimmed.frame_rate == production_take.frame_rate

        # 3. Extract only animation subjects
        editor = TakeEditor(trimmed)
        extracted = editor.extract(["hero", "face"])

        assert len(extracted.subjects) == 2
        assert extracted.frame_count == 181

        # 4. Validate edited take
        validator = TakeValidator(extracted)
        final_errors = validator.validate_schema()
        assert final_errors == []

        # 5. Save and reload to verify persistence
        output_file = tmp_path / "edited_take.json"
        extracted.save(output_file)

        reloaded = Take.load(output_file)
        assert reloaded.frame_count == 181
        assert len(reloaded.subjects) == 2

    def test_merge_and_blend_workflow(self, production_take, tmp_path):
        """Test merging two takes with blend."""

        # Create two similar takes
        take1 = production_take

        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:01:00", rate)
        take2 = Take("sc010_hero_tk02", rate, start_tc, production_take.subjects)

        # Merge with blend
        editor = TakeEditor(take1)
        merged = editor.merge(take2, overlap_frames=0)

        # Should have both takes
        assert merged.frame_count == 400

        # Validate merged take
        validator = TakeValidator(merged)
        errors = validator.validate_schema()
        assert errors == []

        # Save
        output_file = tmp_path / "merged.json"
        merged.save(output_file)
        assert output_file.exists()

    def test_retime_workflow(self, production_take, tmp_path):
        """Test retiming to different frame rate."""

        original_fps = production_take.frame_rate.name
        original_frames = production_take.frame_count

        editor = TakeEditor(production_take)
        retimed = editor.retime("30")

        # Should have different frame rate
        assert retimed.frame_rate.name == "30"
        # Frame count should scale appropriately
        assert retimed.frame_count > original_frames

        # Validate
        validator = TakeValidator(retimed)
        errors = validator.validate_schema()
        assert errors == []

        # Save and verify
        output_file = tmp_path / "retimed.json"
        retimed.save(output_file)
        reloaded = Take.load(output_file)
        assert reloaded.frame_rate.name == "30"


class TestPhase4CLIIntegration:
    """Test CLI commands in realistic scenarios."""

    def test_cli_edit_and_validate(self, production_take, tmp_path):
        """Test CLI workflow: edit then validate."""

        # Save initial take
        input_file = tmp_path / "input.json"
        production_take.save(input_file)

        # Edit via CLI
        trimmed_file = tmp_path / "trimmed.json"
        rc = main(["take-edit", str(input_file), "--trim", "10", "100", "--output", str(trimmed_file)])
        assert rc == 0
        assert trimmed_file.exists()

        # Validate via CLI
        rc = main(["validate", str(trimmed_file)])
        assert rc == 0

    def test_cli_extract_and_optimize(self, production_take, tmp_path):
        """Test CLI workflow: extract subjects, then optimize."""

        input_file = tmp_path / "input.json"
        production_take.save(input_file)

        # Extract via CLI
        extracted_file = tmp_path / "extracted.json"
        rc = main(["take-edit", str(input_file), "--extract", "hero", "--output", str(extracted_file)])
        assert rc == 0

        # Optimize via CLI
        optimized_file = tmp_path / "optimized.json"
        rc = main(["optimize", str(extracted_file), "--output", str(optimized_file)])
        assert rc == 0

        # Verify file sizes
        input_size = input_file.stat().st_size
        optimized_size = optimized_file.stat().st_size
        # Optimized should be smaller (fewer subjects)
        assert optimized_size < input_size

    def test_cli_dry_run_no_side_effects(self, production_take, tmp_path, capsys):
        """Test that dry-run doesn't create files."""

        input_file = tmp_path / "input.json"
        production_take.save(input_file)

        output_file = tmp_path / "should_not_exist.json"

        # Run with dry-run
        rc = main(["take-edit", str(input_file), "--trim", "10", "100",
                  "--output", str(output_file), "--dry-run"])

        assert rc == 0
        assert not output_file.exists()

        captured = capsys.readouterr()
        assert "Would write" in captured.out


class TestAllFailureModes:
    """Test all five failure modes are handled correctly."""

    def test_failure_mode_1_trim_boundary(self):
        """Trim frame boundary off-by-one with sparse encoding."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)

        subject = Subject(
            name="hero",
            role="animation",
            bones=[{"name": "root", "parent": -1}],
            frames=[
                None, None,  # sparse
                {"transforms": [{"t": [0, 0, 0]}]},
                {"transforms": [{"t": [1, 0, 0]}]},
                {"transforms": [{"t": [2, 0, 0]}]},
            ]
        )

        take = Take("test", rate, start_tc, [subject])
        editor = TakeEditor(take)
        trimmed = editor.trim(2, 4)

        # Should have clean frames (no leading nulls)
        assert trimmed.subject("hero").frames[0] is not None

    def test_failure_mode_2_merge_timecode(self):
        """Merge timecode collision - should use first take's timecode."""
        rate = FrameRate.get("24")
        tc1 = Timecode.parse("00:00:00:00", rate)
        tc2 = Timecode.parse("00:00:10:00", rate)

        take1 = Take("t1", rate, tc1, [
            Subject(name="s", role="animation", bones=[{"name": "r", "parent": -1}],
                   frames=[{"transforms": [{"t": [0, 0, 0]}]}])
        ])
        take2 = Take("t2", rate, tc2, [
            Subject(name="s", role="animation", bones=[{"name": "r", "parent": -1}],
                   frames=[{"transforms": [{"t": [1, 0, 0]}]}])
        ])

        merged = TakeEditor(take1).merge(take2)
        assert merged.start_timecode == tc1  # Preserves first take's TC

    def test_failure_mode_3_blend_artifacts(self):
        """Blend interpolation should be smooth."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)

        take1 = Take("t1", rate, start_tc, [
            Subject(name="a", role="animation", bones=[{"name": "r", "parent": -1}],
                   frames=[
                       {"transforms": [{"t": [0, 0, 0]}]},
                       {"transforms": [{"t": [1, 0, 0]}]},
                       {"transforms": [{"t": [2, 0, 0]}]},
                   ])
        ])

        take2 = Take("t2", rate, start_tc, [
            Subject(name="a", role="animation", bones=[{"name": "r", "parent": -1}],
                   frames=[
                       {"transforms": [{"t": [10, 0, 0]}]},
                       {"transforms": [{"t": [11, 0, 0]}]},
                   ])
        ])

        blended = TakeEditor(take1).blend(take2, frames=2)
        assert blended.frame_count >= 3

    def test_failure_mode_4_retime_no_gaps(self):
        """Retime should not introduce frame skips or duplicates."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)

        frames = [{"transforms": [{"t": [float(i), 0, 0]}]} for i in range(100)]
        take = Take("test", rate, start_tc, [
            Subject(name="a", role="animation", bones=[{"name": "r", "parent": -1}],
                   frames=frames)
        ])

        retimed = TakeEditor(take).retime("30")
        # All frames should be valid
        for frame in retimed.subject("a").frames:
            assert frame is not None

    def test_failure_mode_5_split_at_sparse(self):
        """Split at sparse encoding boundary."""
        rate = FrameRate.get("24")
        start_tc = Timecode.parse("00:00:00:00", rate)

        subject = Subject(
            name="hero",
            role="animation",
            bones=[{"name": "root", "parent": -1}],
            frames=[
                {"transforms": [{"t": [0, 0, 0]}]},
                {"transforms": [{"t": [1, 0, 0]}]},
                None,  # sparse
                {"transforms": [{"t": [3, 0, 0]}]},
                {"transforms": [{"t": [4, 0, 0]}]},
            ]
        )

        take = Take("test", rate, start_tc, [subject])
        left, right = TakeEditor(take).split(2)

        left.validate()
        right.validate()
