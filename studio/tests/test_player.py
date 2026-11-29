"""End-to-end playback through the real pyUnrealLiveLink module and the mock shared object.

Set PYUNREALLIVELINK_DIR (directory holding the built module) and UNREAL_LIVE_LINK_MOCK_LIBRARY
(path to libUnrealLiveLinkMock); the tests skip otherwise. CI sets both.
"""

import json
import os
import sys

import pytest

from ull_studio import TakePlayer

from test_take import make_take

MODULE_DIR = os.environ.get("PYUNREALLIVELINK_DIR")
MOCK = os.environ.get("UNREAL_LIVE_LINK_MOCK_LIBRARY")

pytestmark = pytest.mark.skipif(not (MODULE_DIR and MOCK), reason="pyUnrealLiveLink build and mock not configured")


@pytest.fixture
def live_link(tmp_path, monkeypatch):
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("UNREAL_LIVE_LINK_MOCK_LOG", str(log))
    monkeypatch.syspath_prepend(MODULE_DIR)
    import pyUnrealLiveLink

    assert pyUnrealLiveLink.load(MOCK) == 0
    pyUnrealLiveLink.start_live_link()
    yield pyUnrealLiveLink, log
    pyUnrealLiveLink.unload()


def read_calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_plays_every_subject_with_timecode(live_link):
    ll, log = live_link
    sent = TakePlayer(make_take(), ll).play(realtime=False)
    ll.unload()
    assert sent == 3

    calls = read_calls(log)
    skeleton = next(c for c in calls if c["call"] == "SetAnimationStructure")
    assert skeleton["bones"] == [{"name": "root", "parent": -1}, {"name": "pelvis", "parent": 0}]
    assert skeleton["properties"] == ["jawOpen"]

    camera_static = next(c for c in calls if c["call"] == "SetCameraStructure")["static"]
    assert camera_static["focal_length"] == 1 and camera_static["film_back"] == [36, 24]

    anim = [c for c in calls if c["call"] == "UpdateAnimationFrame"]
    assert [c["timecode"] for c in anim] == [[1, 0, 0, f, 2] for f in range(3)]
    assert anim[2]["transforms"][1]["t"] == [0, 0, 97]
    assert anim[0]["transforms"][0]["r"] == [0, 0, 0, 1]
    assert anim[1]["values"] == [0.5]
    assert anim[0]["metadata"] == {"take": "sc010_tk03", "frame": "0", "scene": "sc010"}
    assert [c["world_time"] for c in anim] == pytest.approx([0, 1 / 24, 2 / 24])

    lights = [c for c in calls if c["call"] == "UpdateLightFrame"]
    assert len(lights) == 1  # the light only has data on frame 0
    assert lights[0]["intensity"] == 5000 and lights[0]["color"] == [255, 200, 180]

    cams = [c for c in calls if c["call"] == "UpdateCameraFrame"]
    assert [c["focal_length"] for c in cams] == [35, 36, 37]


def test_loop_and_range(live_link):
    ll, log = live_link
    visited = []
    TakePlayer(make_take(), ll).play(start=1, loop=True, max_frames=5, realtime=False, on_frame=visited.append)
    assert visited == [1, 2, 1, 2, 1]


def test_realtime_pacing_uses_absolute_schedule(live_link):
    ll, _ = live_link
    now = [100.0]
    sleeps = []

    def sleep(seconds):
        sleeps.append(round(seconds, 6))
        now[0] += seconds

    def clock():
        now[0] += 0.01  # every call costs 10 ms of "work"
        return now[0]

    TakePlayer(make_take(), ll, clock=clock, sleep=sleep).play()
    # frame 0 is due immediately; later frames are scheduled from the start, not from the last frame
    assert len(sleeps) == 2
    assert all(0 < s < 1 / 24 for s in sleeps)


def test_cli_play(tmp_path, live_link, capsys):
    ll, log = live_link
    ll.unload()
    from ull_studio.cli import main

    take = tmp_path / "t.json"
    make_take().save(take)
    sys.path.insert(0, MODULE_DIR)
    rc = main(["play", str(take), "--library", MOCK, "--no-realtime", "--static-endpoint", "10.0.0.5:6666",
               "--provider", "Stage A"])
    assert rc == 0
    calls = read_calls(log)
    assert {"call": "SetProviderName", "name": "Stage A"} in calls
    assert {"call": "AddStaticEndpoint", "endpoint": "10.0.0.5:6666"} in calls
    assert sum(c["call"] == "UpdateAnimationFrame" for c in calls) == 3
