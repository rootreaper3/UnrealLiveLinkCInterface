# ull-studio

Animation studio toolkit for the Unreal Live Link C Interface. It records, stores and streams **takes**: one JSON file holding every Live Link subject of a shot (character skeletons, shot cameras, lights, props and generic curves), with SMPTE timecode and slate metadata on every frame.

It is pure Python (3.9+, standard library only) and drives the `pyUnrealLiveLink` module built from this repository.

## Install

```bash
cmake -S .. -B ../build -DPYTHON_MODULE_VERSION=3.12
cmake --build ../build
pip install .
export PYTHONPATH=$PWD/../build/pyUnrealLiveLink:$PYTHONPATH
```

## Command line

### Record, convert, play

```bash
# validate a take and list its subjects
ull-studio info sc010_tk03.json

# convert a nested skeleton/animation export (see pyUnrealLiveLink/examples/manny_run.json)
ull-studio convert-skeleton manny_run.json manny_run_take.json --subject manny --frame-rate 24 --start-timecode 01:00:00:00

# stream to the Unreal editor on this machine
ull-studio play sc010_tk03.json --library /path/to/libUnrealLiveLinkCInterface.so

# stream several takes as one provider to two stage machines, looping
ull-studio play hero.json shotcam.json --provider "Stage A" \
    --static-endpoint 192.168.1.20:6666 --static-endpoint 192.168.1.21:6666 --loop
```

### Edit and optimize takes

```bash
# trim unwanted frames
ull-studio take-edit capture.json --trim 10 500 --output trimmed.json

# extract specific subjects
ull-studio take-edit full_take.json --extract hero shotcam --output subjects_only.json

# merge two takes with blend
ull-studio take-edit take1.json --merge take2.json --blend 15 --output merged.json

# retime to different frame rate
ull-studio take-edit capture.json --retime 30 --output retimed.json

# validate a take with performance diagnostics
ull-studio validate capture.json --verbose

# optimize for storage (compression)
ull-studio optimize capture.json --compress --output optimized.utk
```

See [FEATURES_TAKE_EDITING.md](../docs/FEATURES_TAKE_EDITING.md) for detailed workflows.

## Python API

### Manual Recording (TakeRecorder)

```python
from ull_studio import TakeRecorder, TakePlayer, Take
import pyUnrealLiveLink

rec = TakeRecorder("sc010_tk03", frame_rate="23.98", start_timecode="01:00:00:00", metadata={"scene": "sc010"})
rec.add_subject("hero", "animation", properties=["jawOpen"], bones=[{"name": "root", "parent": -1}])
rec.add_subject("shotcam", "camera", static={"focal_length": True, "film_back": [36, 24]})
for sample in my_mocap_stream():
    rec.capture({
        "hero": {"transforms": [{"t": sample.root_pos, "r": sample.root_quat}], "values": [sample.jaw]},
        "shotcam": {"transform": {"t": sample.cam_pos, "r": sample.cam_quat}, "focal_length": sample.lens},
    })
rec.take().save("sc010_tk03.json")

pyUnrealLiveLink.load()
pyUnrealLiveLink.start_live_link()
TakePlayer(Take.load("sc010_tk03.json"), pyUnrealLiveLink).play(loop=True)
```

### Live Recording (TakeLiveRecorder)

Record directly from the Unreal Live Link stream without manual capture calls:

```python
from ull_studio import TakeLiveRecorder

# Start live recording from Unreal Live Link
recorder = TakeLiveRecorder(
    provider_name="Mobu_Stage",
    subjects=["hero", "shotcam"],
    frame_rate="23.98",
    start_timecode="01:00:00:00"
)

recorder.start()
# Frames arrive automatically from Live Link stream...
time.sleep(300)  # Record for 5 minutes
take = recorder.stop()
take.save("live_recording.utk", sparse=True, compress=True)
```

See [FEATURES_LIVE_RECORDING.md](../docs/FEATURES_LIVE_RECORDING.md) for details on real-time recording, timecode sync, and performance tuning.

### Playback

Playback is paced against a monotonic clock, so a slow frame does not add drift. A subject with no data on a frame (`null`) is skipped for that frame, which allows sparse subjects such as a light cue.

## Take format

See the docstring of `ull_studio/take.py`. Roles map one to one onto Live Link roles: `basic`, `transform`, `animation`, `camera` and `light`. Transforms are `{"r": [x, y, z, w], "t": [x, y, z], "s": [x, y, z]}` in Unreal units (cm). Every key is optional.

Each frame carries this metadata:

| Key | Value |
| --- | --- |
| timecode | take start timecode plus the frame index, in the take's rate (drop-frame for `29.97df` and `59.94df`) |
| `take` | the take name |
| `frame` | the frame index within the take |
| anything in `metadata` | for example scene, shot, performer |

## Tests

```bash
PYUNREALLIVELINK_DIR=../build/pyUnrealLiveLink \
UNREAL_LIVE_LINK_MOCK_LIBRARY=../build/mock/libUnrealLiveLinkMock.so \
python -m pytest
```

Without those two variables, the end-to-end playback tests are skipped.
