import pytest

from ull_studio import FrameRate, Timecode


@pytest.mark.parametrize(
    ("frames", "expected"),
    [
        (0, "00:00:00;00"),
        (1799, "00:00:59;29"),
        (1800, "00:01:00;02"),  # frames 00 and 01 are dropped at the minute
        (17981, "00:09:59;29"),
        (17982, "00:10:00;00"),  # every tenth minute keeps them
        (107892, "01:00:00;00"),
    ],
)
def test_drop_frame_29_97(frames, expected):
    tc = Timecode.from_frames(frames, "29.97df")
    assert str(tc) == expected
    assert tc.to_frames() == frames


def test_drop_frame_59_94_drops_four():
    assert str(Timecode.from_frames(3600, "59.94df")) == "00:01:00;04"


@pytest.mark.parametrize("rate", ["23.98", "24", "25", "29.97df", "30", "59.94df", "60", "120"])
def test_round_trip_every_frame(rate):
    for frame in range(0, 40000, 7):
        assert Timecode.from_frames(frame, rate).to_frames() == frame


def test_parse_and_add():
    tc = Timecode.parse("01:00:00:00", "24")
    assert str(tc + 24) == "01:00:01:00"
    assert (tc + 24).as_tuple() == (1, 0, 1, 0, 2)


def test_parse_rejects_bad_input():
    with pytest.raises(ValueError):
        Timecode.parse("00:00:00:24", "24")
    with pytest.raises(ValueError):
        Timecode.parse("00:01:00;00", "29.97df")  # does not exist in drop frame
    with pytest.raises(ValueError):
        Timecode.parse("garbage", "24")


def test_wraps_at_24_hours():
    assert str(Timecode.from_frames(24 * 3600 * 24, "24")) == "00:00:00:00"


def test_frame_rate_lookup():
    assert FrameRate.get("29.97df").format_id == 5
    assert FrameRate.get("23.976").name == "23.98"
    assert FrameRate.get(24).format_id == 2
    with pytest.raises(ValueError):
        FrameRate.get("31")
