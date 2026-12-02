import json
from pathlib import Path

import pytest

from ull_studio import Take, TakeError, TakeRecorder
from ull_studio.cli import main

MANNY = Path(__file__).resolve().parents[2] / "pyUnrealLiveLink" / "examples" / "manny_run.json"

BONES = [{"name": "root", "parent": -1}, {"name": "pelvis", "parent": 0}]


def make_take():
    rec = TakeRecorder("sc010_tk03", frame_rate="24", start_timecode="01:00:00:00", metadata={"scene": "sc010"})
    rec.add_subject("hero", "animation", properties=["jawOpen"], bones=BONES)
    rec.add_subject("shotcam", "camera", static={"focal_length": True, "film_back": [36, 24]})
    rec.add_subject("key", "light", static={"intensity": True})
    for i in range(3):
        rec.capture({
            "hero": {"transforms": [{}, {"t": [0, 0, 95 + i]}], "values": [i / 2]},
            "shotcam": {"transform": {"t": [0, -300, 160]}, "focal_length": 35 + i},
            **({"key": {"intensity": 5000, "light_color": [255, 200, 180]}} if i == 0 else {}),
        })
    return rec.take()


def test_round_trip(tmp_path):
    take = make_take()
    path = tmp_path / "take.json"
    take.save(path)
    loaded = Take.load(path)
    assert loaded.to_json() == take.to_json()
    assert loaded.frame_count == 3
    assert loaded.subject("key").frames[1] is None
    assert str(loaded.timecode_at(2)) == "01:00:00:02"


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d["subjects"][0]["frames"][0]["transforms"].pop(), "transforms for 2 bones"),
        (lambda d: d["subjects"][0]["frames"][0].update(values=[1, 2]), "2 values for 1 properties"),
        (lambda d: d["subjects"][0]["bones"][0].update(parent=1), "parents must come first"),
        (lambda d: d["subjects"][1].update(role="mesh"), "role 'mesh'"),
        (lambda d: d["subjects"][1]["static"].update(zoom=True), "unknown static keys"),
        (lambda d: d["subjects"][1]["frames"][0]["transform"].update(r=[0, 0, 1]), "'r' must be 4"),
        (lambda d: d["subjects"].append(dict(d["subjects"][0])), "duplicate subject names"),
        (lambda d: d.update(format="fbx"), "not a take file"),
    ],
)
def test_validation(mutate, message):
    data = json.loads(json.dumps(make_take().to_json()))
    mutate(data)
    with pytest.raises(TakeError, match=message):
        Take.from_json(data)


def test_recorder_rejects_bad_frame_and_keeps_state():
    rec = TakeRecorder("t")
    rec.add_subject("hero", "animation", bones=BONES)
    rec.capture({"hero": {"transforms": [{}, {}]}})
    with pytest.raises(TakeError):
        rec.capture({"hero": {"transforms": [{}]}})
    with pytest.raises(KeyError):
        rec.capture({"villain": {}})
    assert rec.frame_count == 1
    assert len(rec.take().subject("hero").frames) == 1


def test_late_subject_is_padded():
    rec = TakeRecorder("t")
    rec.add_subject("a", "basic", properties=["x"])
    rec.capture({"a": {"values": [1]}})
    rec.add_subject("b", "transform")
    rec.capture({"b": {"transform": {}}})
    assert rec.take().subject("b").frames == [None, {"transform": {}}]


def test_convert_manny(tmp_path, capsys):
    out = tmp_path / "manny.json"
    assert main(["convert-skeleton", str(MANNY), str(out), "--subject", "manny"]) == 0
    take = Take.load(out)
    hero = take.subject("manny")
    assert hero.bones[0] == {"name": "root", "parent": -1}
    assert take.frame_count > 0
    assert main(["info", str(out)]) == 0
    assert "manny" in capsys.readouterr().out


def test_cli_reports_bad_take(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    assert main(["info", str(bad)]) == 1
    assert "not a take file" in capsys.readouterr().err


def test_morph_subject_creation():
    """Verify morph subjects can be created and validated."""
    from ull_studio import Subject
    morph_subj = Subject(
        name="face_morphs",
        role="morph",
        properties=["jawOpen", "eyeBlink"],
        frames=[
            {"values": [0.5, 0.0]},
            {"values": [0.3, 1.0]},
        ]
    )
    morph_subj.validate()
    assert morph_subj.role == "morph"
    assert len(morph_subj.properties) == 2


def test_morph_validation_rejects_out_of_range_values():
    """Verify morph values must be in [0, 1]."""
    from ull_studio import Subject
    bad_morph = Subject(
        name="bad",
        role="morph",
        properties=["test"],
        frames=[{"values": [1.5]}]
    )
    with pytest.raises(TakeError, match="morph value 1.5 out of range"):
        bad_morph.validate()


def test_create_morph_subject():
    """Verify Take.create_morph_subject() creates valid morph subjects."""
    morph = Take.create_morph_subject("face", ["jawOpen", "eyeBlink"])
    assert morph.name == "face"
    assert morph.role == "morph"
    assert morph.properties == ["jawOpen", "eyeBlink"]
    morph.validate()


def test_create_material_subject():
    """Verify Take.create_material_subject() creates valid material subjects."""
    material = Take.create_material_subject("armor", ["BaseColor", "Metallic"])
    assert material.name == "armor"
    assert material.role == "material"
    assert material.properties == ["BaseColor", "Metallic"]
    material.validate()


def test_recorder_add_subject_morph():
    """Verify recorder can add morph subjects."""
    rec = TakeRecorder("morph_test")
    rec.add_subject_morph("face", ["jawOpen", "eyeBlink"])

    assert len(rec._take.subjects) == 1
    assert rec._take.subjects[0].name == "face"
    assert rec._take.subjects[0].role == "morph"


def test_recorder_capture_morph():
    """Verify recorder can capture morph frames."""
    rec = TakeRecorder("morph_test")
    rec.add_subject_morph("face", ["jawOpen", "eyeBlink"])

    rec.capture({"face": {"values": [0.5, 0.0]}})
    rec.capture({"face": {"values": [0.3, 1.0]}})

    take = rec.take()
    assert len(take.subject("face").frames) == 2
    assert take.subject("face").frames[0]["values"] == [0.5, 0.0]


def test_recorder_add_subject_material():
    """Verify recorder can add material subjects."""
    rec = TakeRecorder("material_test")
    rec.add_subject_material("armor", ["BaseColor", "Metallic"])

    assert len(rec._take.subjects) == 1
    assert rec._take.subjects[0].name == "armor"
    assert rec._take.subjects[0].role == "material"


def test_recorder_capture_material():
    """Verify recorder can capture material frames."""
    rec = TakeRecorder("material_test")
    rec.add_subject_material("armor", ["BaseColor", "Metallic"])

    rec.capture({"armor": {"values": [[255, 200, 180, 255], 0.8]}})
    rec.capture({"armor": {"values": [[250, 210, 190, 255], 0.9]}})

    take = rec.take()
    assert len(take.subject("armor").frames) == 2
