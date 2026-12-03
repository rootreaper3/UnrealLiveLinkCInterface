"""End-to-end integration tests for Phase 2: Morphs & Materials."""

from pathlib import Path
import tempfile
from ull_studio import Take, TakeRecorder, TakeBinary


def test_morph_recording_to_binary_to_playback():
    """Full workflow: record morphs → save binary → load → verify."""
    rec = TakeRecorder("e2e_morph", frame_rate="24", start_timecode="01:00:00:00")
    rec.add_subject_morph("face", ["jawOpen", "eyeBlink"])

    for i in range(5):
        rec.capture({"face": {"values": [i * 0.1, (4-i) * 0.1]}})

    take = rec.take()
    assert take.frame_count == 5

    with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
        utk_path = f.name

    try:
        TakeBinary.save(take, utk_path, compress=True)
        loaded = TakeBinary.load(utk_path)

        assert loaded.frame_count == 5
        assert loaded.subject("face").role == "morph"
        assert loaded.subject("face").frames[0]["values"] == [0.0, 0.4]
        assert loaded.subject("face").frames[4]["values"] == [0.4, 0.0]
    finally:
        Path(utk_path).unlink()


def test_material_recording_to_binary():
    """Full workflow: record materials → save binary → load → verify."""
    rec = TakeRecorder("e2e_material", frame_rate="24", start_timecode="01:00:00:00")
    rec.add_subject_material("armor", ["BaseColor"])

    for i in range(3):
        rec.capture({"armor": {"values": [[[255-i*10, 200, 180, 255]]]}})

    take = rec.take()

    with tempfile.NamedTemporaryFile(suffix=".utk", delete=False) as f:
        utk_path = f.name

    try:
        TakeBinary.save(take, utk_path, compress=True)
        loaded = TakeBinary.load(utk_path)

        assert loaded.subject("armor").role == "material"
        assert loaded.subject("armor").frames[0]["values"] == [[[255, 200, 180, 255]]]
    finally:
        Path(utk_path).unlink()


def test_mixed_subjects_morph_material_animation():
    """Test take with mixed subject types: animation + morph + material."""
    rec = TakeRecorder("mixed", frame_rate="24", start_timecode="01:00:00:00")
    rec.add_subject("hero", "animation", bones=[{"name": "root", "parent": -1}])
    rec.add_subject_morph("face", ["smile"])
    rec.add_subject_material("armor", ["Metallic"])

    rec.capture({
        "hero": {"transforms": [{"t": [0, 0, 0]}]},
        "face": {"values": [0.5]},
        "armor": {"values": [0.8]}
    })

    take = rec.take()
    assert take.frame_count == 1
    assert len(take.subjects) == 3

    # Verify each subject type
    assert take.subject("hero").role == "animation"
    assert take.subject("face").role == "morph"
    assert take.subject("armor").role == "material"
