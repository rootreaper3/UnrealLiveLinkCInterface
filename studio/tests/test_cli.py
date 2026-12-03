"""Tests for CLI commands (Phase 4 Tasks 6-7)."""

import pytest
import tempfile
from pathlib import Path

from ull_studio.take import Take, Subject
from ull_studio.timecode import FrameRate, Timecode
from ull_studio.cli import main


@pytest.fixture
def test_take_file(tmp_path):
    """Create a temporary test take file."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:00:00", rate)

    take = Take("test", rate, start_tc, [
        Subject(
            name="hero",
            role="animation",
            bones=[{"name": "root", "parent": -1}],
            frames=[{"transforms": [{"t": [float(i), 0, 0]}]} for i in range(100)]
        ),
        Subject(
            name="camera",
            role="camera",
            static={},
            frames=[{"focal_length": 35} for _ in range(100)]
        )
    ])

    test_file = tmp_path / "test.json"
    take.save(test_file)
    return test_file


@pytest.fixture
def test_take_file2(tmp_path):
    """Create a second temporary test take file."""
    rate = FrameRate.get("24")
    start_tc = Timecode.parse("00:00:01:00", rate)

    take = Take("test2", rate, start_tc, [
        Subject(
            name="hero",
            role="animation",
            bones=[{"name": "root", "parent": -1}],
            frames=[{"transforms": [{"t": [float(i + 100), 0, 0]}]} for i in range(50)]
        ),
        Subject(
            name="camera",
            role="camera",
            static={},
            frames=[{"focal_length": 35} for _ in range(50)]
        )
    ])

    test_file = tmp_path / "test2.json"
    take.save(test_file)
    return test_file


class TestTakeEditCommand:
    """Test take-edit CLI command."""

    def test_take_edit_trim(self, test_take_file, tmp_path):
        """Test trim operation via CLI."""
        output = tmp_path / "trimmed.json"
        rc = main(["take-edit", str(test_take_file), "--trim", "10", "50", "--output", str(output)])

        assert rc == 0
        assert output.exists()

        result = Take.load(output)
        assert result.frame_count == 41  # 50 - 10 + 1

    def test_take_edit_extract(self, test_take_file, tmp_path):
        """Test extract operation via CLI."""
        output = tmp_path / "hero_only.json"
        rc = main(["take-edit", str(test_take_file), "--extract", "hero", "--output", str(output)])

        assert rc == 0
        assert output.exists()

        result = Take.load(output)
        assert len(result.subjects) == 1
        assert result.subject("hero").name == "hero"

    def test_take_edit_retime(self, test_take_file, tmp_path):
        """Test retime operation via CLI."""
        output = tmp_path / "retimed.json"
        rc = main(["take-edit", str(test_take_file), "--retime", "30", "--output", str(output)])

        assert rc == 0
        assert output.exists()

        result = Take.load(output)
        assert result.frame_rate.name == "30"

    def test_take_edit_merge(self, test_take_file, test_take_file2, tmp_path):
        """Test merge operation via CLI."""
        output = tmp_path / "merged.json"
        rc = main(["take-edit", str(test_take_file), "--merge", str(test_take_file2), "--output", str(output)])

        assert rc == 0
        assert output.exists()

        result = Take.load(output)
        assert result.frame_count == 150  # 100 + 50

    def test_take_edit_dry_run(self, test_take_file, tmp_path, capsys):
        """Test dry-run mode."""
        output = tmp_path / "not_created.json"
        rc = main(["take-edit", str(test_take_file), "--trim", "10", "20", "--output", str(output), "--dry-run"])

        assert rc == 0
        assert not output.exists()  # File should not be created in dry-run

        captured = capsys.readouterr()
        assert "Would write" in captured.out


class TestValidateCommand:
    """Test validate CLI command."""

    def test_validate_valid_take(self, test_take_file, capsys):
        """Test validating a valid take."""
        rc = main(["validate", str(test_take_file)])

        assert rc == 0
        captured = capsys.readouterr()
        assert "Valid!" in captured.out

    def test_validate_verbose(self, test_take_file, capsys):
        """Test verbose validation output."""
        rc = main(["validate", str(test_take_file), "--verbose"])

        assert rc == 0
        captured = capsys.readouterr()
        assert "Memory estimate" in captured.out
        assert "compressed" in captured.out.lower()

    def test_validate_nonexistent_file(self):
        """Test validating nonexistent file."""
        rc = main(["validate", "/nonexistent/file.json"])

        assert rc == 1


class TestOptimizeCommand:
    """Test optimize CLI command."""

    def test_optimize_basic(self, test_take_file, tmp_path, capsys):
        """Test basic optimization."""
        output = tmp_path / "optimized.json"
        rc = main(["optimize", str(test_take_file), "--output", str(output)])

        assert rc == 0
        assert output.exists()

        captured = capsys.readouterr()
        assert "optimized" in captured.out.lower()
        assert "bytes" in captured.out or "MB" in captured.out
